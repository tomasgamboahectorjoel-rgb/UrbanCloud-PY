"""Contrato de paginación del listado administrativo actual."""

import math

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def pagina(db: Session, consulta: Select, numero: int = 1,
           transformar=None, por_pagina: int = 20) -> dict:
    numero = max(1, numero)
    total = db.scalar(select(func.count()).select_from(
        consulta.order_by(None).subquery())) or 0
    elementos = db.scalars(consulta.limit(por_pagina).offset(
        (numero - 1) * por_pagina)).all()
    datos = [transformar(item) if transformar else item for item in elementos]
    return {"data": datos, "current_page": numero,
            "last_page": max(1, math.ceil(total / por_pagina)),
            "per_page": por_pagina, "total": total,
            "from": (numero - 1) * por_pagina + 1 if total else None,
            "to": min(numero * por_pagina, total) if total else None}
