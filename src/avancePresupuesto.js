// ═══════════════════════════════════════════════════════════════════════════
//  De qué se mide el avance
// ═══════════════════════════════════════════════════════════════════════════
//
// El modal «Avance del presupuesto» leía `partidas`, que es lo que devuelve
// /partidas/. Para una actividad de obra eso viene acotado por `?obra=`, pero
// una incidencia NO TIENE OBRA —nace de un canal, no de un presupuesto—, así
// que el filtro no se aplicaba nunca y el modal enseñaba el presupuesto de
// otra obra: 141 partidas y S/ 1.7 millones para una incidencia cuyo
// programado eran seis líneas escritas a mano.
//
// Vive aparte del componente para poder probarlo: es una decisión con tres
// caminos y una regla de precedencia, y equivocarse aquí no se ve en pantalla
// hasta que alguien cuadra una valorización.

const num = (x) => parseFloat(x) || 0;

/**
 * Las partidas contra las que se mide el avance de ESTE sujeto.
 *
 * Por orden de preferencia:
 *
 *   1. Lo programado (`progDetalle`), sin los títulos. Es lo que el sujeto
 *      tiene que hacer, y en una incidencia es además lo único que existe:
 *      sus partidas se escriben ahí y pueden no estar en /partidas/.
 *   2. Si no hay programado, lo que ya ofrece el parte diario, que trae su
 *      propia red de seguridad.
 *
 * Cuando una partida programada también está en el catálogo se mezclan las
 * dos, y MANDA LA DEL SUJETO: el `ejecutado` del catálogo es el de todo el
 * mundo contra esa partida, y meterlo aquí inflaría el avance de esta
 * incidencia con trabajo de otra. Del catálogo solo interesan la ruta del
 * árbol y los descuadres de unidad, que lo programado no trae.
 */
export function baseDelAvance({ progDetalle = [], partidas = [], partidasDelParte = [] }) {
  const hojas = progDetalle.filter((p) => !p.es_titulo);
  if (!hojas.length) return partidasDelParte;
  return hojas.map((h) => {
    const enCatalogo = partidas.find((p) => String(p.id) === String(h.id));
    return enCatalogo ? { ...enCatalogo, ...h } : h;
  });
}

/**
 * Los números de la cabecera.
 *
 * Las partidas que se escriben en una incidencia suelen nacer SIN PRECIO: se
 * apunta que hay que descolmatar 700 m3, no a cuánto sale el m3. Con todo a
 * cero la cabecera decía «Presupuestado S/ 0.00 · Avance 0.00%» aunque el
 * trabajo estuviera hecho, que es peor que no decir nada.
 *
 * Sin precios se mide por metrado. No se pueden sumar m3 con Km, así que es
 * el promedio del avance de cada partida —no una suma—, y cada partida cuenta
 * como mucho el 100%: una que va al 300% no puede tapar a dos que no se han
 * empezado.
 */
export function resumenAvance(base) {
  const presupuestado = base.reduce((s, p) => s + num(p.metrado) * num(p.precio), 0);
  const ejecutado = base.reduce((s, p) => s + num(p.ejecutado) * num(p.precio), 0);
  const conMetrado = base.filter((p) => num(p.metrado) > 0);
  const avanceMedio = conMetrado.length
    ? (conMetrado.reduce(
      (s, p) => s + Math.min(num(p.ejecutado) / num(p.metrado), 1), 0,
    ) / conMetrado.length) * 100
    : 0;
  return {
    presupuestado,
    ejecutado,
    sinPrecios: presupuestado === 0,
    avanceMedio,
    avance: presupuestado ? (ejecutado / presupuestado) * 100 : avanceMedio,
  };
}
