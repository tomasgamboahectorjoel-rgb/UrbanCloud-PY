import re
from html import unescape
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.configuracion.ajustes import ajustes
from app.configuracion.base import Base, sesion_bd
from app.main import crear_app
from app.modelos.dominio import (
    Area, Auditoria, Rol, SesionRenovacion, Usuario, ahora,
)
from app.seguridad.sesiones import hash_clave, verificar_clave
from app.servicios import planes


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'identidad.sqlite').as_posix()}"
    secreto = "secreto-compartido-solo-en-estas-pruebas-aisladas"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SECRET_KEY", secreto)
    monkeypatch.setenv("FRONTEND_ORIGIN", "http://localhost:5173")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    ajustes.cache_clear()
    motor = (create_engine(url, connect_args={"check_same_thread": False}).execution_options(schema_translate_map={'uc_identidad': None, 'uc_catalogos': None, 'uc_incidencias': None, 'uc_notificaciones': None, 'uc_auditoria': None, 'uc_integracion': None}))
    Base.metadata.create_all(motor)
    fabrica = sessionmaker(motor, expire_on_commit=False)
    with fabrica() as db:
        roles = ["Ciudadano", "Operador", "Supervisor", "Personal técnico", "Administrador"]
        db.add_all([Rol(id=i, nombre=nombre) for i, nombre in enumerate(roles, 1)])
        db.add(Area(id=1, nombre="Alumbrado público", activo=True))
        clave = hash_clave("Clave1234!")
        for i, nombre in enumerate(roles, 1):
            db.add(Usuario(
                id=i, nombre=nombre, email=f"rol{i}@example.com",
                password=clave, rol_id=i, area_id=1 if i == 4 else None,
                activo=True,
            ))
        db.commit()

    def db_prueba():
        with fabrica() as sesion:
            yield sesion

    app = crear_app()
    app.dependency_overrides[sesion_bd] = db_prueba
    with TestClient(app) as cliente:
        yield cliente, fabrica, secreto
    ajustes.cache_clear()
    motor.dispose()


def csrf(cliente):
    token = cliente.get("/sesion/csrf").json()["token"]
    return {"X-CSRF-TOKEN": token}


def entrar(cliente, correo):
    cabecera = csrf(cliente)
    respuesta = cliente.post("/login", headers=cabecera,
                             json={"email": correo, "password": "Clave1234!"})
    assert respuesta.status_code == 200, respuesta.text
    return cabecera


def test_registro_solo_ciudadano_validacion_duplicado_y_contrato(entorno):
    cliente, fabrica, _ = entorno
    cabecera = csrf(cliente)
    datos = {"nombre": "Ana", "email": "ANA@gmail.com",
             "password": "Clave1234!", "password_confirmation": "Clave1234!"}
    respuesta = cliente.post("/registro", headers=cabecera, json=datos)
    assert respuesta.status_code == 201
    assert respuesta.json()["usuario"]["rol"] == "Ciudadano"
    assert respuesta.json()["usuario"]["correo"] == "ana@gmail.com"
    assert respuesta.json()["correo_verificacion_enviado"] is False
    assert cliente.post("/registro", headers=cabecera, json=datos).status_code == 422
    for correo in ("hector@a", "hector@ga", "hector..perez@gmail.com"):
        assert cliente.post("/registro", headers=cabecera,
                            json={**datos, "email": correo}).status_code == 422
    assert cliente.post("/registro", headers=cabecera,
                        json={**datos, "email": "otra@gmail.com",
                              "password_confirmation": "distinta"}).status_code == 422
    with fabrica() as db:
        assert db.scalar(select(Usuario).where(Usuario.email == "ana@gmail.com")).rol_id == 1


def test_login_refresh_rotacion_logout_cookies_y_rechazos(entorno):
    cliente, fabrica, secreto = entorno
    cabecera = csrf(cliente)
    assert cliente.post("/login", headers=cabecera,
                        json={"email": "rol1@example.com", "password": "mal"}).status_code == 422
    respuesta = cliente.post("/login", headers=cabecera,
                             json={"email": "rol1@example.com", "password": "Clave1234!"})
    assert respuesta.status_code == 200
    assert respuesta.json()["destino"] == "/ciudadano"
    cookies = respuesta.headers.get_list("set-cookie")
    assert len(cookies) == 2
    assert all("httponly" in valor.lower() and "samesite=lax" in valor.lower()
               for valor in cookies)
    access = cliente.cookies.get("uc_access")
    anterior = cliente.cookies.get("uc_refresh")
    assert jwt.decode(access, secreto, algorithms=["HS256"])["typ"] == "access"
    assert cliente.get("/dashboard").json()["usuario"]["rol"] == "Ciudadano"
    cliente.cookies.delete("uc_access")
    assert cliente.get("/dashboard").status_code == 401
    assert cliente.post("/auth/refresh", headers=cabecera).status_code == 200
    assert cliente.cookies.get("uc_refresh") != anterior
    assert cliente.get("/dashboard").status_code == 200
    cliente.cookies.set("uc_refresh", anterior)
    assert cliente.post("/auth/refresh", headers=cabecera).status_code == 401
    assert cliente.post("/logout", headers=cabecera).status_code == 200
    assert cliente.get("/dashboard").status_code == 401


def test_expiracion_inactividad_roles_y_cabeceras_falsas(entorno):
    cliente, fabrica, secreto = entorno
    for i, panel in enumerate(
        ("ciudadano", "operador", "supervisor", "tecnico", "administrador"), 1,
    ):
        cliente.cookies.clear()
        entrar(cliente, f"rol{i}@example.com")
        assert cliente.get(f"/dashboard/{panel}",
                           headers={"X-Rol": "Administrador", "X-Usuario": "5"}).status_code == 200
        assert cliente.get("/dashboard/administrador").status_code == (
            200 if i == 5 else 403)
        assert cliente.get("/administracion/usuarios", headers={
            "X-Rol": "Administrador", "X-Usuario": "5",
        }).status_code == (200 if i == 5 else 403)
    cliente.cookies.clear()
    entrar(cliente, "rol2@example.com")
    with fabrica() as db:
        usuario = db.get(Usuario, 2)
        usuario.activo = False
        db.commit()
    assert cliente.get("/dashboard").status_code == 401
    cliente.cookies.clear()
    assert cliente.get("/dashboard", headers={
        "X-Rol": "Administrador", "X-Usuario": "5",
    }).status_code == 401
    expirado = jwt.encode({"sub": "5", "sid": "00000000-0000-0000-0000-000000000000",
                           "typ": "access", "exp": 1}, secreto, algorithm="HS256")
    cliente.cookies.set("uc_access", expirado)
    assert cliente.get("/dashboard").status_code == 401


def test_csrf_cors_y_compatibilidad_bcrypt(entorno):
    cliente, _, _ = entorno
    assert cliente.post("/login", json={"email": "rol1@example.com",
                                       "password": "Clave1234!"}).status_code == 419
    assert cliente.options("/login", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
    }).headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" in cliente.options("/login", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
    }).headers
    hash_b = hash_clave("Clave1234!")
    assert verificar_clave("Clave1234!", hash_b)
    assert verificar_clave("Clave1234!", hash_b.replace("$2b$", "$2y$", 1))
    assert not verificar_clave("otra", hash_b)


def test_administracion_crear_activar_desactivar_y_restablecer(entorno):
    cliente, fabrica, _ = entorno
    entrar(cliente, "rol4@example.com")
    acceso_anterior = cliente.cookies.get("uc_access")
    cliente.cookies.clear()
    cabecera = entrar(cliente, "rol5@example.com")
    datos = {"nombre": "Nuevo técnico", "email": "tecnico@gmail.com",
             "password": "Clave1234!", "password_confirmation": "Clave1234!",
             "rol_id": 4, "area_id": 1}
    creado = cliente.post("/administracion/usuarios", headers=cabecera, json=datos)
    assert creado.status_code == 201, creado.text
    uid = creado.json()["usuario"]["id"]
    assert creado.json()["usuario"]["rol"] == "Personal técnico"
    assert cliente.post("/administracion/usuarios", headers=cabecera,
                        json={**datos, "email": "invalido@ga"}).status_code == 422
    assert cliente.post("/administracion/usuarios", headers=cabecera,
                        json={**datos, "email": "otro@gmail.com", "rol_id": 1}).status_code == 422
    assert cliente.patch("/administracion/usuarios/5/estado", headers=cabecera,
                        json={"activo": False}).status_code == 422
    assert cliente.patch(f"/administracion/usuarios/{uid}/estado", headers=cabecera,
                        json={"activo": False}).json()["usuario"]["activo"] is False
    assert cliente.get("/administracion/usuarios?activo=false").json()["total"] == 1
    assert cliente.patch(f"/administracion/usuarios/{uid}/estado", headers=cabecera,
                        json={"activo": True}).status_code == 200
    assert cliente.patch("/administracion/usuarios/4/clave", headers=cabecera,
                        json={"password": "NuevaClave123!",
                              "password_confirmation": "NuevaClave123!"}).status_code == 200
    with fabrica() as db:
        assert db.scalar(select(Auditoria)).accion == "clave_personal_restablecida"
    cliente.cookies.clear()
    cliente.cookies.set("uc_access", acceso_anterior)
    assert cliente.get("/dashboard").status_code == 401


def test_correo_simulado_verificacion_recuperacion_y_revocacion(entorno, monkeypatch):
    cliente, fabrica, _ = entorno
    envios = []

    class Respuesta:
        def raise_for_status(self):
            pass

    def enviar(_url, **opciones):
        envios.append(opciones["json"])
        return Respuesta()

    monkeypatch.setenv("RESEND_API_KEY", "clave-de-pruebas")
    ajustes.cache_clear()
    monkeypatch.setattr("app.servicios.correo.httpx.post", enviar)
    cabecera = csrf(cliente)
    creado = cliente.post("/registro", headers=cabecera, json={
        "nombre": "Ana", "email": "ana@gmail.com", "password": "Clave1234!",
        "password_confirmation": "Clave1234!",
    })
    assert creado.status_code == 201
    assert creado.json()["correo_verificacion_enviado"] is True
    assert envios[0]["to"] == ["ana@gmail.com"]

    def token_enviado():
        enlace = unescape(re.search(r'href="([^"]+)"', envios[-1]["html"]).group(1))
        return parse_qs(urlparse(enlace).query)["token"][0]

    token = token_enviado()
    assert cliente.post("/clave/recuperacion/solicitar", headers=cabecera,
                        json={"email": "ana@gmail.com"}).status_code == 200
    assert len(envios) == 1
    assert cliente.post("/correo/verificar", headers=cabecera,
                        json={"token": token}).status_code == 200
    assert cliente.post("/correo/verificar", headers=cabecera,
                        json={"token": token}).status_code == 422
    assert cliente.post("/clave/recuperacion/solicitar", headers=cabecera,
                        json={"email": "ana@gmail.com"}).status_code == 200
    assert len(envios) == 2
    nuevo = {"token": token_enviado(), "password": "NuevaClave123!",
             "password_confirmation": "NuevaClave123!"}
    assert cliente.post("/clave/recuperacion/confirmar", headers=cabecera,
                        json=nuevo).status_code == 200
    assert cliente.post("/clave/recuperacion/confirmar", headers=cabecera,
                        json=nuevo).status_code == 422
    assert cliente.post("/login", headers=cabecera, json={
        "email": "ana@gmail.com", "password": "NuevaClave123!",
    }).status_code == 200


def test_inactivo_con_sesion_existente_y_cambio_clave(entorno):
    cliente, fabrica, _ = entorno
    cabecera = entrar(cliente, "rol1@example.com")
    cambio = {"current_password": "Clave1234!", "password": "NuevaClave123!",
              "password_confirmation": "NuevaClave123!"}
    assert cliente.post("/cuenta/cambiar-clave", headers=cabecera,
                        json=cambio).status_code == 200
    assert cliente.get("/dashboard").status_code == 401
    cliente.cookies.clear()
    entrar(cliente, "rol2@example.com")
    assert cliente.post("/cuenta/cambiar-clave", headers=csrf(cliente),
                        json=cambio).status_code == 403
    with fabrica() as db:
        db.get(Usuario, 2).activo = False
        db.commit()
    assert cliente.get("/dashboard").status_code == 401


def test_fallo_resend_no_filtra_secreto_ni_afirma_envio(entorno, monkeypatch):
    import httpx

    cliente, fabrica, _ = entorno
    monkeypatch.setenv("RESEND_API_KEY", "secreto-solo-de-prueba")
    ajustes.cache_clear()

    def fallar(*_args, **_kwargs):
        raise httpx.ConnectError("detalle privado del proveedor")

    monkeypatch.setattr("app.servicios.correo.httpx.post", fallar)
    respuesta = cliente.post("/registro", headers=csrf(cliente), json={
        "nombre": "Ana", "email": "ana@hotmail.com", "password": "Clave1234!",
        "password_confirmation": "Clave1234!",
    })
    assert respuesta.status_code == 201
    assert respuesta.json()["correo_verificacion_enviado"] is False
    assert "secreto-solo-de-prueba" not in respuesta.text
    assert "detalle privado" not in respuesta.text


def _plan_con_tope(monkeypatch, tope, estado):
    """Simula el servicio de suscripciones; estado["caido"] lo hace fallar."""
    def responder(solicitud: httpx.Request) -> httpx.Response:
        if estado.get("caido"):
            raise httpx.ConnectError("sin conexión")
        assert solicitud.headers["x-evento-token"] == "token-prueba"
        return httpx.Response(200, json={"plan": {"codigo": "basico", "limites": {"cuentas_internas": tope}}})
    monkeypatch.setenv("SUSCRIPCIONES_URL", "http://suscripciones.interno")
    monkeypatch.setenv("EVENTOS_TOKEN", "token-prueba")
    ajustes.cache_clear()
    planes.olvidar()
    monkeypatch.setattr(planes, "_TRANSPORTE", httpx.MockTransport(responder))


def _nuevo(numero, rol_id=2):
    return {"nombre": f"Operador {numero}", "email": f"operador{numero}@gmail.com",
            "password": "Clave1234!", "password_confirmation": "Clave1234!", "rol_id": rol_id}


def test_tope_de_cuentas_internas_del_plan(entorno, monkeypatch):
    cliente, _, _ = entorno
    _plan_con_tope(monkeypatch, 5, {})   # ya hay 4 cuentas internas activas
    cabecera = entrar(cliente, "rol5@example.com")
    assert cliente.post("/administracion/usuarios", headers=cabecera, json=_nuevo(1)).status_code == 201
    lleno = cliente.post("/administracion/usuarios", headers=cabecera, json=_nuevo(2))
    assert lleno.status_code == 403
    assert "hasta 5 cuentas internas" in lleno.json()["mensaje"]
    # una cuenta creada como inactiva no usa cupo
    assert cliente.post("/administracion/usuarios", headers=cabecera,
                        json={**_nuevo(3), "activo": False}).status_code == 201
    # reactivarla sí lo necesita; desactivar otra libera el cupo
    inactiva = cliente.get("/administracion/usuarios?activo=false").json()["data"][0]["id"]
    assert cliente.patch(f"/administracion/usuarios/{inactiva}/estado", headers=cabecera,
                         json={"activo": True}).status_code == 403
    assert cliente.patch("/administracion/usuarios/2/estado", headers=cabecera,
                         json={"activo": False}).status_code == 200
    assert cliente.patch(f"/administracion/usuarios/{inactiva}/estado", headers=cabecera,
                         json={"activo": True}).status_code == 200


def test_el_tope_es_un_dato_y_cambia_con_el_plan(entorno, monkeypatch):
    cliente, _, _ = entorno
    estado = {}
    _plan_con_tope(monkeypatch, 4, estado)   # 4 internas ya creadas: sin cupo
    cabecera = entrar(cliente, "rol5@example.com")
    assert cliente.post("/administracion/usuarios", headers=cabecera, json=_nuevo(1)).status_code == 403
    # el tope es un dato: al subirlo en suscripciones, pasa a haber cupo sin tocar código
    _plan_con_tope(monkeypatch, 10, estado)
    assert cliente.post("/administracion/usuarios", headers=cabecera, json=_nuevo(1)).status_code == 201


def test_si_suscripciones_cae_se_usa_la_ultima_respuesta_y_sin_respuesta_no_se_limita(entorno, monkeypatch):
    cliente, _, _ = entorno
    estado = {}
    _plan_con_tope(monkeypatch, 5, estado)
    cabecera = entrar(cliente, "rol5@example.com")
    assert planes.limite_cuentas_internas() == 5
    estado["caido"] = True
    planes._cache["momento"] = 0.0          # la copia guardada ya venció
    assert planes.limite_cuentas_internas() == 5   # se reutiliza la última respuesta buena
    planes.olvidar()                        # nunca respondió: no hay límite que aplicar
    assert planes.limite_cuentas_internas() is None
    assert cliente.post("/administracion/usuarios", headers=cabecera, json=_nuevo(1)).status_code == 201


def test_sin_url_de_suscripciones_no_hay_tope(entorno, monkeypatch):
    cliente, _, _ = entorno
    monkeypatch.delenv("SUSCRIPCIONES_URL", raising=False)
    ajustes.cache_clear()
    planes.olvidar()
    assert planes.limite_cuentas_internas() is None

