/* La suplantacion del SGD, probada en un navegador de verdad.
 *
 *   node pruebas/suplantacion_navegador.prueba.mjs /ruta/a/suplantacion.js
 *
 * Sin argumento, prueba el fichero que deja parche_sgd_suplantar.py en la
 * replica (pruebas/suplantacion_replica.py).
 *
 * Levanta su propio servidor -el modulo es ESM y hace falta un origen con
 * almacenamiento- y comprueba lo que un usuario veria: que la sesion del
 * administrador se aparca y vuelve intacta, que la banda sale al recargar
 * en cualquier pantalla, y que al caducar la hora se vuelve sola.
 */
import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'

const { chromium } = createRequire(import.meta.url)('playwright')

const MODULO = process.argv[2] || 'pruebas/.replica/sgd/frontend/src/lib/suplantacion.js'
if (!fs.existsSync(MODULO)) {
  console.error('no encuentro %s', MODULO)
  process.exit(2)
}

const PAGINA = `<!doctype html><html><head><meta charset="utf-8"><title>SGD</title></head>
<body><div id="pantalla">una pantalla cualquiera del SGD</div>
<script type="module">import * as sup from './suplantacion.js'; window.sup = sup</script>
</body></html>`

const servidor = http.createServer((req, res) => {
  if (req.url.startsWith('/suplantacion.js')) {
    res.writeHead(200, { 'content-type': 'text/javascript' })
    res.end(fs.readFileSync(path.resolve(MODULO)))
  } else {
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' })
    res.end(PAGINA)
  }
})
await new Promise((r) => servidor.listen(0, '127.0.0.1', r))
const URL = 'http://127.0.0.1:' + servidor.address().port + '/index.html'

const jwt = (segundos) => 'x.' + Buffer.from(JSON.stringify({
  exp: Math.floor(Date.now() / 1000) + segundos, user_id: 7, sup: 1,
})).toString('base64url') + '.y'

const b = await chromium.launch()
const pg = await b.newPage()
const fallos = []
const comprobar = (q, c) => {
  console.log((c ? 'ok   ' : 'FALLO') + '  ' + q)
  if (!c) fallos.push(q)
}
// entrar() y volver() recargan la pagina a proposito: hay que dejarlas.
const asentar = async () => { await pg.waitForTimeout(350); await pg.goto(URL) }
const estado = () => pg.evaluate(() => ({
  tk: sessionStorage.getItem('sgd_tokens'),
  admin: sessionStorage.getItem('sgd_sup_admin'),
  quien: sessionStorage.getItem('sgd_sup_quien'),
  adminLocal: localStorage.getItem('sgd_sup_admin'),
  banda: !!document.getElementById('sgd-banda-sup'),
}))

await pg.goto(URL)

// 1. El administrador entra al perfil de otro.
await pg.evaluate(() => sessionStorage.setItem('sgd_tokens',
  JSON.stringify({ access: 'TOKEN-ADMIN', refresh: 'REF-ADMIN' })))
await pg.evaluate((t) => window.sup.entrar(t, { nombre: 'Rosa Diaz', username: 'rdiaz' }),
  jwt(3600)).catch(() => {})
await asentar()
let st = await estado()
comprobar('aparca la sesion del administrador', JSON.parse(st.admin).access === 'TOKEN-ADMIN')
comprobar('pone el token suplantado', JSON.parse(st.tk).access.startsWith('x.'))
comprobar('no toca localStorage', st.adminLocal === null)
comprobar('guarda a quien se ve', JSON.parse(st.quien).nombre === 'Rosa Diaz')

// 2. La banda sale al recargar, este donde este.
const banda = await pg.$('#sgd-banda-sup')
comprobar('sale la banda al recargar', !!banda)
if (banda) {
  const txt = await banda.innerText()
  comprobar('dice a quien se ve', txt.includes('Rosa Diaz'))
  comprobar('dice que es de lectura', /solo lectura/.test(txt))
  comprobar('dice hasta cuando', /hasta las \d\d:\d\d/.test(txt))
  const caja = await pg.evaluate(() => {
    const r = document.getElementById('sgd-banda-sup').getBoundingClientRect()
    return {
      ancho: Math.round(r.width),
      abajo: Math.round(window.innerHeight - r.bottom),
      pantalla: window.innerWidth,
      pad: document.body.style.paddingBottom,
    }
  })
  comprobar('pegada abajo y de lado a lado',
    caja.abajo === 0 && caja.ancho === caja.pantalla)
  comprobar('deja hueco al contenido', caja.pad === '56px')
  comprobar('marca el borde de la pantalla', !!(await pg.$('#sgd-marco-sup')))
}

// 3. Volver no pide contrasena y deja la sesion como estaba.
await pg.click('#sgd-banda-sup button').catch(() => {})
await asentar()
st = await estado()
comprobar('devuelve la sesion del administrador', JSON.parse(st.tk).access === 'TOKEN-ADMIN')
comprobar('conserva su token de refresco', JSON.parse(st.tk).refresh === 'REF-ADMIN')
comprobar('borra el rastro', st.admin === null && st.quien === null)
comprobar('la banda desaparece', st.banda === false)

// 4. Pasada la hora vuelve sola, sin que nadie pulse nada.
await pg.evaluate((t) => {
  sessionStorage.setItem('sgd_sup_admin', JSON.stringify({ access: 'TOKEN-ADMIN' }))
  sessionStorage.setItem('sgd_tokens', JSON.stringify({ access: t }))
}, jwt(-10))
await pg.goto(URL)
await asentar()
st = await estado()
comprobar('al caducar vuelve sola',
  JSON.parse(st.tk).access === 'TOKEN-ADMIN' && st.admin === null)
comprobar('y no deja banda', st.banda === false)

// 5. Sin suplantacion, el modulo no se nota.
await pg.evaluate(() => { sessionStorage.clear(); localStorage.clear() })
await pg.goto(URL)
comprobar('sin suplantar no pinta nada',
  !(await pg.$('#sgd-banda-sup')) && !(await pg.$('#sgd-marco-sup')))

// 6. Si el administrador habia marcado «recordarme», se aparca donde toca.
await pg.evaluate(() => localStorage.setItem('sgd_tokens',
  JSON.stringify({ access: 'TOKEN-ADMIN-L' })))
await pg.evaluate((t) => window.sup.entrar(t, { username: 'rdiaz' }), jwt(3600)).catch(() => {})
await asentar()
st = await estado()
comprobar('si marco recordarme, aparca en localStorage',
  st.adminLocal !== null && st.admin === null)

await b.close()
servidor.close()
console.log('')
console.log(fallos.length ? fallos.length + ' FALLO(S)' : 'todo bien')
process.exit(fallos.length ? 1 : 0)
