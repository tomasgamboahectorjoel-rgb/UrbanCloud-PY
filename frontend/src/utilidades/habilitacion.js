/** Tras cambiar de plan, cada servicio tarda hasta 30 s en enterarse: mientras, responde que la
 *  función no está incluida aunque la pantalla ya la muestre. Solo para funciones que la pantalla
 *  dio por incluidas. */
export const PAUSA_HABILITACION = 5000;
const INTENTOS = 9; // 45 segundos, con margen sobre los 30

const sinFuncionTodavia = (fallo) => fallo?.estado === 403 && /^Tu plan actual no incluye/.test(fallo.message);

export async function conHabilitacion(pedir, alEsperar) {
  alEsperar(false);
  for (let intento = 0; ; intento += 1) {
    try {
      return await pedir();
    } catch (fallo) {
      if (intento >= INTENTOS || !sinFuncionTodavia(fallo)) throw fallo;
      alEsperar(true);
      await new Promise((seguir) => setTimeout(seguir, PAUSA_HABILITACION));
    }
  }
}
