/* El orden en arbol de la pantalla de oficinas.
 *
 *   node pruebas/oficinas_arbol.prueba.mjs [ruta/a/Oficinas.jsx]
 *
 * No importa el componente -es JSX y arrastraria medio frontend-: saca
 * `enArbol` del fichero tal como se despliega y la prueba con las 23
 * oficinas reales de JURP y con los tres casos que podrian romperla.
 */
import fs from 'node:fs'

const RUTA = process.argv[2] || 'pruebas/.replica/sgd/frontend/src/pages/admin/Oficinas.jsx'
const fuente = fs.readFileSync(RUTA, 'utf8')
const ini = fuente.indexOf('function enArbol')
const fin = fuente.indexOf('\nfunction Editor')
if (ini < 0 || fin < 0) {
  console.error('no encuentro enArbol en %s', RUTA)
  process.exit(2)
}
const enArbol = new Function(fuente.slice(ini, fin) + '\nreturn enArbol')()

const fallos = []
const comprobar = (q, c) => {
  console.log((c ? 'ok   ' : 'FALLO') + '  ' + q)
  if (!c) fallos.push(q)
}

// Las 23 de JURP, con los ids barajados y en el orden alfabetico por
// siglas en que las manda el backend: el peor caso para armar un arbol.
const crudas = [
  [11, 'AC', 'Archivo Central', 4],
  [4, 'ADM', 'Administración', 2],
  [1, 'AG', 'Asamblea General', null],
  [7, 'AL', 'Asesoría Legal', 2],
  [12, 'ALM', 'Almacén', 4],
  [8, 'ATRH', 'Asesoría Técnica en Recursos Hídricos', 2],
  [20, 'CAL', 'Calidad de Agua', 5],
  [3, 'CD', 'Consejo Directivo', 1],
  [22, 'CE', 'Capacitación y Extensión', 6],
  [13, 'CONT', 'Contabilidad', 4],
  [21, 'DAA', 'Distribución y Abastecimiento de Agua', 5],
  [6, 'DAG', 'Desarrollo Agrícola', 2],
  [19, 'DP', 'Desarrollo de Proyectos', 5],
  [9, 'GAC', 'Gerencia de Asuntos Corporativos', 3],
  [2, 'GT', 'Gerencia Técnica', 3],
  [23, 'LAB', 'Laboratorio', 6],
  [14, 'LOG', 'Logística', 4],
  [10, 'MP', 'Mesa de Partes', 4],
  [18, 'PMF', 'Programa Mosca de la Fruta', 6],
  [5, 'OYM', 'Operación y Mantenimiento', 2],
  [15, 'SSOMA', 'SSOMA', 4],
  [16, 'TES', 'Tesorería', 4],
  [17, 'TIC', 'Tecnologías de la Información', 4],
]
const lista = crudas.map(([id, siglas, nombre, padre]) => ({ id, siglas, nombre, padre, activo: true }))

const orden = enArbol(lista).map((o) => `${'  '.repeat(o.nivel)}${o.siglas}`)
console.log('')
console.log(orden.join('\n'))
console.log('')

const sal = enArbol(lista)
const pos = (s) => sal.findIndex((o) => o.siglas === s)
const nivel = (s) => sal[pos(s)].nivel

comprobar('no se pierde ni se duplica ninguna', sal.length === lista.length)
comprobar('la Asamblea General abre y está en la raíz', sal[0].siglas === 'AG' && nivel('AG') === 0)
comprobar('el Consejo Directivo va debajo, un nivel más adentro',
  pos('CD') === 1 && nivel('CD') === 1)
comprobar('Gerencia Técnica cuelga del Consejo Directivo', nivel('GT') === 2)
comprobar('Administración, de Gerencia Técnica', nivel('ADM') === 3)
comprobar('Almacén y Mesa de Partes, de Administración',
  nivel('ALM') === 4 && nivel('MP') === 4)
comprobar('Archivo Central también', nivel('AC') === 4)
comprobar('Laboratorio cuelga de Desarrollo Agrícola', nivel('LAB') === 4 && nivel('DAG') === 3)
comprobar('cada hija va después de su padre',
  lista.every((o) => !o.padre || pos(o.siglas) > sal.findIndex((x) => x.id === o.padre)))
comprobar('las hermanas van alfabéticas',
  pos('ALM') < pos('CONT') && pos('CONT') < pos('LOG') && pos('LOG') < pos('TES'))

// --- un padre que no esta en la lista -----------------------------------
const huerfana = [...lista, { id: 99, siglas: 'XX', nombre: 'Área nueva', padre: 404, activo: true }]
const r1 = enArbol(huerfana)
comprobar('una oficina con padre ausente no desaparece',
  r1.length === huerfana.length && r1.some((o) => o.siglas === 'XX' && o.nivel === 0))

// --- un ciclo ------------------------------------------------------------
const ciclo = [
  { id: 1, siglas: 'A', nombre: 'A', padre: 2, activo: true },
  { id: 2, siglas: 'B', nombre: 'B', padre: 1, activo: true },
  { id: 3, siglas: 'C', nombre: 'C', padre: null, activo: true },
]
let r2 = null
const reloj = setTimeout(() => { console.error('se colgó con un ciclo'); process.exit(1) }, 3000)
r2 = enArbol(ciclo)
clearTimeout(reloj)
comprobar('un ciclo no cuelga la pantalla y nadie se pierde', r2.length === 3)
comprobar('las del ciclo salen marcadas', r2.filter((o) => o.suelta).length === 2)

// --- lista vacia ---------------------------------------------------------
comprobar('una lista vacía no revienta', enArbol([]).length === 0)

console.log('')
console.log(fallos.length ? fallos.length + ' FALLO(S)' : 'todo bien')
process.exit(fallos.length ? 1 : 0)
