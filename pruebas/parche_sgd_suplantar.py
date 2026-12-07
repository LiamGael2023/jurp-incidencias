# -*- coding: utf-8 -*-
"""Soporte: el superusuario puede entrar al perfil de un usuario, en solo lectura.

    cd /opt/sgd
    curl -sO https://raw.githubusercontent.com/LiamGael2023/jurp-incidencias/<SHA>/pruebas/parche_sgd_suplantar.py
    python3 parche_sgd_suplantar.py . --dry-run
    sudo python3 parche_sgd_suplantar.py .
    sudo docker compose build && sudo docker compose up -d --force-recreate

QUE HACE
--------
En la lista de usuarios aparece un boton «Entrar como» -solo para el
superusuario-. Al pulsarlo, el SGD se recarga viendose como esa persona:
sus expedientes, su bandeja, sus permisos. Abajo queda una banda ambar
que lo recuerda, con un boton «Volver a mi cuenta» que no pide
contrasena. La sesion suplantada caduca en una hora por si cualquiera se
olvida de volver.

SOLO LECTURA, Y DONDE SE GARANTIZA
----------------------------------
Mientras se suplanta, cualquier peticion que no sea GET, HEAD u OPTIONS
se rechaza con 403. Eso impide firmar, derivar o borrar en nombre de
otro sin darse cuenta -que es justo lo que hace peligrosa esta clase de
funcion-.

El control NO esta en un permiso de DRF, esta en la clase de
autenticacion. Motivo: cada vista del SGD declara sus propias
`permission_classes`, y en Django REST eso REEMPLAZA las globales. Un
permiso global no se aplicaria a casi ninguna vista. La autenticacion,
en cambio, es una sola para todo el proyecto y ninguna vista la pisa.

QUE NO IMPIDE. El superusuario ya podia cambiar cualquier cosa desde su
propia cuenta. Esto no le quita poder: evita que lo ejerza por error con
el nombre de otro, y deja en la auditoria quien entro, a quien y cuando.

NOTA. Si alguna pantalla hace POST para algo de solo mirar -marcar un
aviso como leido al abrirlo, por ejemplo-, al suplantar saldra el 403
con su mensaje. No rompe nada, pero avisame y la dejo pasar.

SIN MIGRACION
-------------
No hay modelo nuevo ni columna nueva. La marca de suplantacion viaja
dentro del propio token (campo `sup`) y el registro se escribe con el
`auditar()` que ya existe, igual que hace el reseteo de contrasena.

FICHEROS
--------
    backend/tramite/auth_suplantacion.py   nuevo   la clase de autenticacion
    backend/tramite/views_cuenta.py        editado dos acciones nuevas
    backend/config/settings.py             editado apunta a la clase nueva
    frontend/src/lib/suplantacion.js       nuevo   estado, banda y caducidad
    frontend/src/main.jsx                  editado importa ese modulo
    frontend/src/pages/admin/Usuarios.jsx  editado el boton y su manejador

Del ultimo no se como es por dentro, asi que este parche lo LEE: busca
el manejador del reseteo de contrasena, el boton que lo llama, la ruta
de la API que usa y los nombres con que importa `api` y `confirmar`, y
calca todo eso. Si algo no cuadra, no escribe nada y dice que no
encontro.

DEJA COPIA de cada fichero tocado, con sufijo .bak_sup.
"""
from __future__ import print_function

import argparse
import io
import os
import re
import shutil
import sys


# ---------------------------------------------------------------- backend

AUTH_PY = '''# -*- coding: utf-8 -*-
"""La suplantacion es de solo lectura, y aqui es donde eso se garantiza.

POR QUE AQUI Y NO EN UN PERMISO. Cada vista del SGD declara sus propias
`permission_classes`, y en Django REST eso reemplaza las globales: un
permiso puesto en `DEFAULT_PERMISSION_CLASSES` no llegaria a ejecutarse
en casi ninguna vista del proyecto. La autenticacion es la unica pieza
por la que pasan todas las peticiones y que ninguna vista redefine.

El token de una sesion suplantada lleva el campo `sup` con el id del
administrador que entro. Mientras ese campo este, solo se dejan pasar
los metodos que no cambian nada.
"""
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

METODOS_SEGUROS = ("GET", "HEAD", "OPTIONS")


class JWTConSuplantacion(JWTAuthentication):
    """La de SimpleJWT, mas una comprobacion."""

    def authenticate(self, request):
        resultado = super(JWTConSuplantacion, self).authenticate(request)
        if resultado is None:
            return None

        usuario, token = resultado
        payload = getattr(token, "payload", None) or {}
        if payload.get("sup") and request.method not in METODOS_SEGUROS:
            raise PermissionDenied(
                "Está viendo el sistema como %s para dar soporte. La "
                "suplantación es de solo lectura: para cambiar algo, vuelva "
                "a su cuenta." % (getattr(usuario, "username", "otra persona"),)
            )
        return resultado
'''

IMPORTS_VISTAS = [
    "from datetime import timedelta",
    "from rest_framework_simplejwt.tokens import RefreshToken",
]

ACCIONES = '''    # ---- soporte: entrar al perfil de un usuario ------------------------
    #
    # Solo el superusuario, solo de lectura y con fecha de caducidad. La
    # marca va dentro del token (campo `sup`), asi que no hace falta
    # tabla nueva: quien mande ese token es, para el resto del sistema,
    # el usuario suplantado, y la clase de autenticacion
    # (tramite/auth_suplantacion.py) es la que impide que escriba.
    #
    # No se devuelve token de refresco a proposito: cuando pase la hora,
    # la sesion muere y el navegador vuelve solo a la cuenta del
    # administrador, que nunca se perdio.

    SUPLANTACION_DURA = timedelta(hours=1)

    @action(detail=False, methods=["get"], url_path="puedo-suplantar")
    def puedo_suplantar(self, request):
        """Para que el frontend sepa si pintar el boton. La autoridad es esta,
        no el rol que traiga el navegador."""
        return Response({"puede": bool(getattr(request.user, "is_superuser", False))})

    @action(detail=True, methods=["post"], url_path="suplantar")
    def suplantar(self, request, pk=None):
        if not getattr(request.user, "is_superuser", False):
            return Response(
                {"detail": "Solo el superusuario puede entrar a otros perfiles."},
                status=403,
            )

        payload = getattr(getattr(request, "auth", None), "payload", None) or {}
        if payload.get("sup"):
            return Response(
                {"detail": "Ya está suplantando. Vuelva a su cuenta primero."},
                status=403,
            )

        u = self.get_object()
        if u.pk == request.user.pk:
            return Response({"detail": "Ya está en su propia cuenta."}, status=400)
        if getattr(u, "is_superuser", False):
            return Response(
                {"detail": "No se puede entrar al perfil de otro superusuario."},
                status=403,
            )
        if not getattr(u, "is_active", True):
            return Response({"detail": "Esa cuenta está desactivada."}, status=400)

        token = RefreshToken.for_user(u).access_token
        token["sup"] = request.user.pk
        token["sup_nombre"] = request.user.username
        token.set_exp(lifetime=self.SUPLANTACION_DURA)

        auditar(request.user, "SUPLANTAR", u, ip_de(request))

        nombre = ""
        if hasattr(u, "get_full_name"):
            try:
                nombre = (u.get_full_name() or "").strip()
            except Exception:
                nombre = ""
        return Response({
            "access": str(token),
            "usuario": {
                "id": u.pk,
                "username": u.username,
                "nombre": nombre or u.username,
            },
            "dura_segundos": int(self.SUPLANTACION_DURA.total_seconds()),
        })

'''

AUTH_VIEJA = '"rest_framework_simplejwt.authentication.JWTAuthentication"'
AUTH_NUEVA = '"tramite.auth_suplantacion.JWTConSuplantacion"'


# --------------------------------------------------------------- frontend

SUPLANTACION_JS = '''/* SUPLANTACION: ver el SGD como lo ve un usuario, para darle soporte.
 *
 * Todo lo de aqui es del navegador: aparcar la sesion del administrador,
 * poner la del usuario, pintar la banda que recuerda donde estas y
 * devolverte a tu cuenta. Quien decide si puedes hacerlo es el backend.
 *
 * POR QUE LA BANDA SE PINTA A MANO Y NO ES UN COMPONENTE. Porque tiene
 * que salir en TODAS las pantallas, tambien si recargas en medio de una
 * cualquiera, y porque no debe poder quedarse fuera por un layout que
 * alguien cambie el mes que viene. Es el unico sitio del frontend que
 * toca el DOM directamente, y lo hace a proposito.
 *
 * LA SESION DEL ADMINISTRADOR NO SE PIERDE. Se guarda tal cual en otra
 * clave y se devuelve al volver, asi que no hay que teclear la
 * contrasena otra vez. Se guarda en el mismo almacen donde estaba
 * (sessionStorage o localStorage, segun hubiera marcado «recordarme»),
 * para que no sobreviva mas de lo que ella misma iba a sobrevivir.
 */
const TK = 'sgd_tokens'        // donde el SGD guarda la sesion
const ADMIN = 'sgd_sup_admin'  // la del administrador, aparcada
const QUIEN = 'sgd_sup_quien'  // a quien se esta viendo

function seguro(fn, sino) {
  try { return fn() } catch (e) { return sino }
}

function almacenes() {
  const l = []
  const s = seguro(() => window.sessionStorage, null)
  const g = seguro(() => window.localStorage, null)
  if (s) l.push(s)
  if (g) l.push(g)
  return l
}

function dondeEsta(clave) {
  for (const st of almacenes()) {
    if (seguro(() => st.getItem(clave), null) !== null) return st
  }
  return null
}

function leerJSON(st, clave) {
  return seguro(() => JSON.parse(st.getItem(clave) || 'null'), null)
}

/** Cuando caduca un access token, en milisegundos. 0 si no se puede saber. */
function caduca(access) {
  const p = seguro(() => JSON.parse(
    atob(String(access).split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))
  ), null)
  return p && p.exp ? p.exp * 1000 : 0
}

/** Entra al perfil de `usuario` con el token que dio el backend. */
export function entrar(access, usuario) {
  const st = dondeEsta(TK) || almacenes()[0]
  if (!st || !access) return
  const mios = seguro(() => st.getItem(TK), null)
  if (mios) st.setItem(ADMIN, mios)
  st.setItem(QUIEN, JSON.stringify(usuario || {}))
  st.setItem(TK, JSON.stringify({ access }))
  window.location.replace('/')
}

export function suplantando() {
  return dondeEsta(ADMIN) !== null
}

/** Devuelve la sesion del administrador y recarga. */
export function volver() {
  const st = dondeEsta(ADMIN)
  if (st) {
    const mios = seguro(() => st.getItem(ADMIN), null)
    if (mios) st.setItem(TK, mios)
    else st.removeItem(TK)
    st.removeItem(ADMIN)
    st.removeItem(QUIEN)
  }
  window.location.replace('/')
}

const CSS_BANDA = [
  'position:fixed', 'left:0', 'right:0', 'bottom:0', 'z-index:2147483000',
  'background:#f59f00', 'color:#1d2125',
  'font:14px/1.35 system-ui,-apple-system,Segoe UI,Roboto,sans-serif',
  'padding:9px 14px', 'display:flex', 'align-items:center', 'gap:12px',
  'flex-wrap:wrap', 'box-shadow:0 -2px 10px rgba(0,0,0,.25)',
].join(';')

const CSS_BOTON = [
  'background:#1d2125', 'color:#fff', 'border:0', 'border-radius:4px',
  'padding:6px 12px', 'font:inherit', 'font-weight:600', 'cursor:pointer',
].join(';')

const CSS_MARCO = [
  'position:fixed', 'inset:0', 'border:3px solid #f59f00',
  'pointer-events:none', 'z-index:2147482999',
].join(';')

function hora(ms) {
  if (!ms) return ''
  const d = new Date(ms)
  const dd = (n) => (n < 10 ? '0' : '') + n
  return dd(d.getHours()) + ':' + dd(d.getMinutes())
}

function banda(quien, fin) {
  if (!document.body || document.getElementById('sgd-banda-sup')) return

  const marco = document.createElement('div')
  marco.id = 'sgd-marco-sup'
  marco.setAttribute('style', CSS_MARCO)

  const b = document.createElement('div')
  b.id = 'sgd-banda-sup'
  b.setAttribute('style', CSS_BANDA)
  b.setAttribute('role', 'status')

  const texto = document.createElement('div')
  texto.style.flex = '1 1 auto'
  const nombre = (quien && (quien.nombre || quien.username)) || 'otro usuario'
  texto.innerHTML = 'Soporte · está viendo el SGD como <strong></strong>' +
    ' — solo lectura<span style="opacity:.75"></span>'
  texto.querySelector('strong').textContent = nombre
  if (fin) texto.querySelector('span').textContent = ', hasta las ' + hora(fin)

  const boton = document.createElement('button')
  boton.type = 'button'
  boton.setAttribute('style', CSS_BOTON)
  boton.textContent = 'Volver a mi cuenta'
  boton.addEventListener('click', volver)

  b.appendChild(texto)
  b.appendChild(boton)
  document.body.appendChild(marco)
  document.body.appendChild(b)
  document.body.style.paddingBottom = '56px'
}

function arrancar() {
  if (!suplantando()) return

  const st = dondeEsta(TK)
  const t = st ? leerJSON(st, TK) : null
  const fin = t && t.access ? caduca(t.access) : 0

  // Caducada: devolver la cuenta del administrador sin preguntar. Esto es
  // lo que hace que la hora de limite se cumpla sola.
  if (!t || !t.access || (fin && fin <= Date.now())) {
    volver()
    return
  }

  banda(leerJSON(dondeEsta(QUIEN) || st, QUIEN), fin)

  if (fin) {
    const falta = fin - Date.now()
    setTimeout(volver, falta > 2147483000 ? 2147483000 : falta)
  }
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', arrancar)
  } else {
    arrancar()
  }
}
'''

IMPORT_MAIN = "import './lib/suplantacion'"


# ------------------------------------------------------------------ utiles

def leer(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


def escribir(p, s):
    with io.open(p, 'w', encoding='utf-8') as f:
        f.write(s)


def meter_import_js(texto, linea):
    """Coloca un import de JS despues del ultimo que ya haya."""
    if linea in texto:
        return texto
    lineas = texto.split('\n')
    ultimo = None
    for i, l in enumerate(lineas):
        if l.startswith('import ') or l.startswith('import('):
            ultimo = i
    if ultimo is None:
        return linea + '\n' + texto
    lineas.insert(ultimo + 1, linea)
    return '\n'.join(lineas)


def meter_imports_py(texto, lineas_nuevas):
    """Coloca imports de Python despues del ultimo import de cabecera."""
    lineas = texto.split('\n')
    ultimo = None
    for i, l in enumerate(lineas):
        if re.match(r'^(import|from)\s+\S', l):
            ultimo = i
        elif re.match(r'^(class|def|@)\s*\S', l):
            break
    if ultimo is None:
        return None
    for nueva in reversed(lineas_nuevas):
        if nueva in texto:
            continue
        lineas.insert(ultimo + 1, nueva)
    return '\n'.join(lineas)


def sangria(texto, pos):
    """La sangria de la linea en la que cae `pos`."""
    ini = texto.rfind('\n', 0, pos) + 1
    m = re.match(r'[ \t]*', texto[ini:pos])
    return m.group(0) if m else ''


def inicio_de_linea(texto, pos):
    return texto.rfind('\n', 0, pos) + 1


def literal_en(texto, pos):
    """La cadena -con sus comillas- que contiene `pos`. None si no la hay."""
    for comilla in ('`', "'", '"'):
        ini = texto.rfind(comilla, 0, pos)
        if ini < 0:
            continue
        fin = texto.find(comilla, pos)
        if fin < 0:
            continue
        # Que no haya salto de linea de por medio: entonces no es una cadena.
        if '\n' in texto[ini:fin]:
            continue
        return texto[ini:fin + 1], ini, fin + 1
    return None, -1, -1


# --------------------------------------------------- lectura de Usuarios.jsx

class NoCuadra(Exception):
    pass


def mirar_usuarios(texto):
    """Saca de Usuarios.jsx todo lo que hace falta para calcar su estilo.

    Devuelve un diccionario. Levanta NoCuadra con el motivo si el fichero
    no es como este parche espera.
    """
    d = {}

    # 1. La llamada al reseteo de contrasena. De ahi sale la ruta de la API.
    i = texto.find('reset-clave')
    if i < 0:
        raise NoCuadra("no encuentro la llamada a 'reset-clave'")
    lit, lit_ini, _ = literal_en(texto, i)
    if lit is None:
        raise NoCuadra("'reset-clave' no esta dentro de una cadena")
    d['url_suplantar'] = lit.replace('reset-clave', 'suplantar')

    dentro = lit[1:-1]
    m = re.match(r'^(.*?)\$\{([^}]+)\}/reset-clave/?$', dentro)
    if not m:
        raise NoCuadra("la ruta %s no tiene la forma que esperaba" % lit)
    prefijo = m.group(1).rstrip('/')
    d['url_puedo'] = "'%s/puedo-suplantar/'" % prefijo

    # 2. El manejador que contiene esa llamada: su nombre y su parametro.
    ult = None
    for mm in re.finditer(
            r'const\s+([A-Za-z_$][\w$]*)\s*=\s*(async\s*)?\(\s*([A-Za-z_$][\w$]*)\s*\)\s*=>',
            texto[:lit_ini]):
        ult = mm
    if ult is None:
        raise NoCuadra("no encuentro la funcion que llama a 'reset-clave'")
    d['manejador'] = ult.group(1)
    d['param'] = ult.group(3)
    d['pos_manejador'] = inicio_de_linea(texto, ult.start())
    d['sangria_manejador'] = sangria(texto, ult.start())

    # Que el `${...}` de la ruta use ese mismo parametro: si no, el boton y
    # el manejador no hablan del mismo objeto y mejor no adivinar.
    if not re.match(r'^%s\b' % re.escape(d['param']), m.group(2).strip()):
        raise NoCuadra("la ruta usa ${%s} pero la funcion recibe `%s`"
                       % (m.group(2).strip(), d['param']))
    d['id_expr'] = m.group(2).strip()

    # 3. El boton que llama al manejador. Se copia su className.
    mb = re.search(r'onClick=\{\s*\(\)\s*=>\s*%s\s*\(\s*([^)]*)\s*\)'
                   % re.escape(d['manejador']), texto)
    if mb is None:
        raise NoCuadra("no encuentro el boton con onClick de %s()" % d['manejador'])
    arg = mb.group(1).strip()
    if not re.match(r'^[A-Za-z_$][\w$]*$', arg):
        arg_obj = re.sub(r'\.(id|pk)$', '', arg)
        if not re.match(r'^[A-Za-z_$][\w$]*$', arg_obj):
            raise NoCuadra("el boton pasa `%s`, que no se como convertir en el "
                           "usuario completo" % arg)
        arg = arg_obj
    d['arg_boton'] = arg

    etiqueta_ini = texto.rfind('<', 0, mb.start())
    cierre = texto.find('>', mb.end())
    if etiqueta_ini < 0 or cierre < 0:
        raise NoCuadra("no consigo delimitar la etiqueta de ese boton")
    apertura = texto[etiqueta_ini:cierre + 1]
    mc = re.search(r'className="([^"]*)"', apertura)
    clase = mc.group(1) if mc else 'btn btn-sm'
    # Mismo tamano que sus vecinos -para eso se copia la clase- pero otro
    # color: un boton que entra a la cuenta de otro no debe parecerse al de
    # al lado, que solo cambia una contrasena.
    # `btn-icon` es para botones cuadrados de solo icono: el nuestro lleva
    # texto, y dentro de esa clase saldria apretado.
    clase = re.sub(r'\s*\bbtn-(icon|square)\b', '', clase).strip()
    colores = r'btn-(primary|secondary|success|danger|warning|info|dark|light)\b'
    if 'btn-outline-' in clase:
        clase = re.sub(r'btn-outline-[\w-]+', 'btn-outline-primary', clase)
    elif re.search(colores, clase):
        clase = re.sub(colores, 'btn-primary', clase)
    else:
        clase = clase + ' btn-outline-primary'
    d['clase'] = clase
    d['pos_boton'] = inicio_de_linea(texto, etiqueta_ini)
    d['sangria_boton'] = sangria(texto, etiqueta_ini)

    # 4. Con que nombre importa el cliente de la API.
    mi = re.search(r'import\s+([^\n]*?)\s*from\s*[\'"]((?:\.\./)+lib/api)[\'"]', texto)
    if mi is None:
        raise NoCuadra("no encuentro el import de lib/api")
    clausula = mi.group(1).strip()
    if clausula.startswith('{'):
        nombres = [x.strip() for x in clausula.strip('{} ').split(',')]
        d['api'] = nombres[0].split(' as ')[-1].strip()
    else:
        d['api'] = clausula.split(',')[0].strip()
    if not re.match(r'^[A-Za-z_$][\w$]*$', d['api'] or ''):
        raise NoCuadra("no entiendo el import de lib/api: %s" % mi.group(0))
    d['ruta_lib'] = mi.group(2).replace('lib/api', 'lib/suplantacion')

    # 5. El import de aviso.js, que el parche anterior ya dejo puesto.
    ma = re.search(r'import\s*\{([^}]*)\}\s*from\s*[\'"]((?:\.\./)+aviso)[\'"]', texto)
    if ma is None:
        raise NoCuadra("no encuentro el import de aviso. ¿Se aplico "
                       "parche_sgd_sweetalert.py?")
    d['aviso_match'] = ma

    # 6. Los hooks de React.
    mr = re.search(r'import\s+([^\n]*?)\s*from\s*[\'"]react[\'"]', texto)
    if mr is None:
        raise NoCuadra("no encuentro el import de react")
    d['react_match'] = mr
    return d


def asegurar_llaves(texto, m, nuevos):
    """Mete `nuevos` en las llaves de un import que ya existe."""
    entero = m.group(0)
    mll = re.search(r'\{([^}]*)\}', entero)
    if mll is None:
        # `import React from 'react'` sin llaves.
        nuevo = entero.replace(
            m.group(1).strip(),
            m.group(1).strip() + ', { %s }' % ', '.join(nuevos), 1)
        return texto.replace(entero, nuevo, 1)
    dentro = [x.strip() for x in mll.group(1).split(',') if x.strip()]
    falta = [n for n in nuevos if n not in dentro]
    if not falta:
        return texto
    dentro = sorted(set(dentro + falta))
    nuevo = entero.replace(mll.group(0), '{ %s }' % ', '.join(dentro), 1)
    return texto.replace(entero, nuevo, 1)


def tejer_usuarios(texto, d):
    """Devuelve Usuarios.jsx con el boton y su manejador puestos."""
    s = d['sangria_manejador']
    manejador = (
        "%(s)s// ---- soporte: entrar al perfil de este usuario ----------------\n"
        "%(s)s//\n"
        "%(s)s// Quien puede hacerlo lo dice el backend, no el rol que traiga\n"
        "%(s)s// este navegador: por eso se pregunta en vez de deducirlo.\n"
        "%(s)sconst [puedeSuplantar, setPuedeSuplantar] = useState(false)\n"
        "%(s)suseEffect(() => {\n"
        "%(s)s  %(api)s.get(%(url_puedo)s)\n"
        "%(s)s    .then((r) => setPuedeSuplantar(!!(r.data && r.data.puede)))\n"
        "%(s)s    .catch(() => setPuedeSuplantar(false))\n"
        "%(s)s}, [])\n"
        "\n"
        "%(s)sconst suplantarUsuario = async (%(param)s) => {\n"
        "%(s)s  if (!await confirmar(`¿Entrar al SGD como ${%(param)s.username}?`, {\n"
        "%(s)s    texto: 'Verá el sistema como lo ve esa persona. La sesión es de '\n"
        "%(s)s      + 'solo lectura, dura una hora y queda registrada.',\n"
        "%(s)s    accion: 'Entrar como ' + %(param)s.username,\n"
        "%(s)s  })) return\n"
        "%(s)s  try {\n"
        "%(s)s    const r = await %(api)s.post(%(url_suplantar)s)\n"
        "%(s)s    entrarComo(r.data.access, r.data.usuario)\n"
        "%(s)s  } catch (e) {\n"
        "%(s)s    avisar((e && e.response && e.response.data && e.response.data.detail)\n"
        "%(s)s      || 'No se pudo entrar a esa cuenta.', { tipo: 'error' })\n"
        "%(s)s  }\n"
        "%(s)s}\n"
        "\n"
    ) % dict(d, s=s)

    b = d['sangria_boton']
    boton = (
        '%(b)s{puedeSuplantar && (\n'
        '%(b)s  <button className="%(clase)s" type="button"\n'
        '%(b)s    title="Entrar a su perfil para dar soporte (solo lectura)"\n'
        '%(b)s    onClick={() => suplantarUsuario(%(arg_boton)s)}>Entrar como</button>\n'
        '%(b)s)}\n'
    ) % dict(d, b=b)

    # De atras hacia adelante, para que las posiciones no se muevan.
    primero, segundo = sorted([(d['pos_manejador'], manejador),
                               (d['pos_boton'], boton)], reverse=True)
    s2 = texto[:primero[0]] + primero[1] + texto[primero[0]:]
    s2 = s2[:segundo[0]] + segundo[1] + s2[segundo[0]:]

    s2 = asegurar_llaves(s2, d['react_match'], ['useEffect', 'useState'])
    s2 = asegurar_llaves(s2, d['aviso_match'], ['avisar', 'confirmar'])
    s2 = meter_import_js(s2, "import { entrar as entrarComo } from '%s'"
                         % d['ruta_lib'])
    return s2


# -------------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raiz', help='carpeta del SGD (la que tiene backend/ y frontend/)')
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()

    raiz = args.raiz.rstrip('/') or '.'
    rutas = {
        'auth': os.path.join(raiz, 'backend/tramite/auth_suplantacion.py'),
        'vistas': os.path.join(raiz, 'backend/tramite/views_cuenta.py'),
        'ajustes': os.path.join(raiz, 'backend/config/settings.py'),
        'modulo': os.path.join(raiz, 'frontend/src/lib/suplantacion.js'),
        'main': os.path.join(raiz, 'frontend/src/main.jsx'),
        'usuarios': os.path.join(raiz, 'frontend/src/pages/admin/Usuarios.jsx'),
        'aviso': os.path.join(raiz, 'frontend/src/aviso.js'),
    }

    faltan = [r for k, r in rutas.items()
              if k not in ('auth', 'modulo') and not os.path.exists(r)]
    if faltan:
        print('no encuentro estos ficheros:', file=sys.stderr)
        for f in faltan:
            print('  - %s' % f, file=sys.stderr)
        print('', file=sys.stderr)
        print('¿Estas en /opt/sgd?', file=sys.stderr)
        return 2

    plan = []
    quejas = []

    # 1. La clase de autenticacion.
    if os.path.exists(rutas['auth']):
        print('OK  backend/tramite/auth_suplantacion.py ya existe')
    else:
        plan.append(('crear', rutas['auth'], AUTH_PY))

    # 2. Las dos acciones del ViewSet.
    vistas = leer(rutas['vistas'])
    if 'def suplantar' in vistas:
        print('OK  views_cuenta.py ya tiene la accion')
    else:
        ancla = re.search(r'^[ \t]*@action\([^\n]*url_path="reset-clave"\)',
                          vistas, re.M)
        if ancla is None:
            quejas.append('views_cuenta.py: no encuentro la accion reset-clave, '
                          'que es donde iban al lado las nuevas')
        else:
            con_imports = meter_imports_py(vistas, IMPORTS_VISTAS)
            if con_imports is None:
                quejas.append('views_cuenta.py: no veo imports de cabecera')
            else:
                ancla = re.search(r'^[ \t]*@action\([^\n]*url_path="reset-clave"\)',
                                  con_imports, re.M)
                i = inicio_de_linea(con_imports, ancla.start())
                plan.append(('editar', rutas['vistas'],
                             con_imports[:i] + ACCIONES + con_imports[i:]))

    # 3. settings.py.
    ajustes = leer(rutas['ajustes'])
    if AUTH_NUEVA in ajustes:
        print('OK  settings.py ya apunta a la clase nueva')
    elif ajustes.count(AUTH_VIEJA) != 1:
        quejas.append('settings.py: esperaba %s una vez y aparece %d veces'
                      % (AUTH_VIEJA, ajustes.count(AUTH_VIEJA)))
    else:
        plan.append(('editar', rutas['ajustes'],
                     ajustes.replace(AUTH_VIEJA, AUTH_NUEVA)))

    # 4. El modulo del frontend.
    if os.path.exists(rutas['modulo']):
        print('OK  frontend/src/lib/suplantacion.js ya existe')
    else:
        plan.append(('crear', rutas['modulo'], SUPLANTACION_JS))

    # 5. main.jsx. Que el modulo este cargado en todas las pantallas, no solo
    #    en la de usuarios: si recargas en medio, la banda tiene que salir.
    principal = leer(rutas['main'])
    if 'lib/suplantacion' in principal:
        print('OK  main.jsx ya importa el modulo')
    else:
        plan.append(('editar', rutas['main'],
                     meter_import_js(principal, IMPORT_MAIN)))

    # 6. La pantalla de usuarios: leerla antes de tocarla.
    usuarios = leer(rutas['usuarios'])
    if 'suplantarUsuario' in usuarios:
        print('OK  Usuarios.jsx ya tiene el boton')
    else:
        try:
            d = mirar_usuarios(usuarios)
        except NoCuadra as e:
            quejas.append('Usuarios.jsx: %s' % e)
        else:
            print('')
            print('Usuarios.jsx, lo que he encontrado:')
            print('    manejador del reseteo .. %s(%s)' % (d['manejador'], d['param']))
            print('    ruta de la API ......... %s' % d['url_suplantar'])
            print('    consulta de permiso .... %s' % d['url_puedo'])
            print('    cliente de la API ...... %s' % d['api'])
            print('    el boton pasa .......... %s' % d['arg_boton'])
            print('    clase del boton ........ %s' % d['clase'])
            plan.append(('editar', rutas['usuarios'], tejer_usuarios(usuarios, d)))

    if quejas:
        print('', file=sys.stderr)
        print('NO SE TOCA NADA. Esto no es como esperaba:', file=sys.stderr)
        for q in quejas:
            print('  - %s' % q, file=sys.stderr)
        return 1

    if not plan:
        print('')
        print('Ya esta todo aplicado.')
        return 0

    print('')
    for accion, ruta, _ in plan:
        print('%-7s %s' % (accion, ruta))

    if args.dry_run:
        print('')
        print('--dry-run: no se ha escrito nada.')
        return 0

    print('')
    for accion, ruta, contenido in plan:
        if accion == 'editar':
            shutil.copy2(ruta, ruta + '.bak_sup')
        escribir(ruta, contenido)
        print('escrito %s' % ruta)

    print('')
    print('Ahora:')
    print('')
    print('    cd %s' % (raiz if raiz != '.' else '/opt/sgd'))
    print('    sudo docker compose build')
    print('    sudo docker compose up -d --force-recreate')
    return 0


if __name__ == '__main__':
    sys.exit(main())
