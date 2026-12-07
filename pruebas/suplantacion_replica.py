# -*- coding: utf-8 -*-
"""Monta un SGD de mentira con la forma de los ficheros que toca el parche.

    python3 pruebas/suplantacion_replica.py
    python3 pruebas/parche_sgd_suplantar.py pruebas/.replica/sgd

No es el SGD: es lo justo para que el parche tenga donde morder y se pueda
comprobar lo que escribe sin tocar el servidor.
"""
import io
import os
import shutil
import sys

BASE = sys.argv[1] if len(sys.argv) > 1 else 'pruebas/.replica/sgd'

FICHEROS = {
'backend/config/settings.py': '''import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
AUTH_USER_MODEL = "tramite.Usuario"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}
''',

'backend/tramite/views_cuenta.py': '''# -*- coding: utf-8 -*-
import secrets

from django.contrib.auth import get_user_model
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import IntentoLogin, Usuario
from .serializers_cuenta import AdminUsuarioSerializer
from .services.flujo import auditar


def ip_de(request):
    return request.META.get("REMOTE_ADDR", "")


class EsAdminSGD(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and (u.rol == Usuario.Rol.ADMIN or u.is_superuser))


class AdminUsuarioViewSet(viewsets.ModelViewSet):
    serializer_class = AdminUsuarioSerializer
    permission_classes = [EsAdminSGD]
    queryset = Usuario.objects.all().order_by("username")

    @action(detail=True, methods=["post"], url_path="reset-clave")
    def reset_clave(self, request, pk=None):
        u = self.get_object()
        temporal = secrets.token_urlsafe(8)
        u.set_password(temporal)
        u.debe_cambiar_clave = True
        u.save(update_fields=["password", "debe_cambiar_clave"])
        IntentoLogin.objects.create(username=u.username, ip=ip_de(request), exito=True)
        auditar(request.user, "RESET_CLAVE_ADMIN", u, ip_de(request))
        return Response({"clave_temporal": temporal})

    @action(detail=True, methods=["post"], url_path="activar")
    def activar(self, request, pk=None):
        u = self.get_object()
        u.is_active = True
        u.save(update_fields=["is_active"])
        return Response({"ok": True})
''',

'frontend/src/aviso.js': '''import Swal from 'sweetalert2'
export async function confirmar(t, o) { return true }
export async function avisar(t, o) { return undefined }
''',

'frontend/src/lib/api.js': '''import axios from 'axios'
const TK = 'sgd_tokens'
export const tokens = {
  get() { try { return JSON.parse(sessionStorage.getItem(TK) || localStorage.getItem(TK) || 'null') } catch (e) { return null } },
}
const api = axios.create({ baseURL: '/api' })
export default api
''',

'frontend/src/main.jsx': '''import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import './app.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <BrowserRouter><App /></BrowserRouter>
)
''',

'frontend/src/pages/admin/Usuarios.jsx': '''import { useState } from 'react'
import api from '../../lib/api'
import { confirmar } from '../../aviso'

export default function Usuarios() {
  const [lista, setLista] = useState([])
  const [cargando, setCargando] = useState(false)

  const cargar = async () => {
    setCargando(true)
    const r = await api.get('/admin/usuarios/')
    setLista(r.data.results || r.data)
    setCargando(false)
  }

  const resetClave = async (u) => {
    if (!await confirmar(`¿Generar una nueva contraseña temporal para ${u.username}?`,
      { texto: 'La contraseña actual dejará de funcionar.',
        accion: 'Generar contraseña', peligro: true })) return
    const r = await api.post(`/admin/usuarios/${u.id}/reset-clave/`)
    alert(r.data.clave_temporal)
  }

  const alternar = async (u) => {
    await api.post(`/admin/usuarios/${u.id}/activar/`)
    cargar()
  }

  return (
    <div className="card">
      <table className="table">
        <tbody>
          {lista.map((u) => (
            <tr key={u.id}>
              <td>{u.username}</td>
              <td className="text-end">
                <button className="btn btn-sm btn-outline-secondary" onClick={() => editar(u)}>Editar</button>
                <button className="btn btn-sm btn-icon me-1 btn-outline-warning" onClick={() => resetClave(u)}>Contraseña</button>
                <button className="btn btn-sm btn-outline-danger" onClick={() => alternar(u)}>Desactivar</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {cargando && <div>Cargando...</div>}
    </div>
  )
}
''',
}

if os.path.isdir(BASE):
    shutil.rmtree(BASE)
for rel, contenido in FICHEROS.items():
    ruta = os.path.join(BASE, rel)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with io.open(ruta, 'w', encoding='utf-8') as f:
        f.write(contenido)
print('replica en %s' % BASE)
