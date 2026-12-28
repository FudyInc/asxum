"""Separación entre los permisos de rol y la autorización temporal del negocio."""
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StrictBool

from zero import config, planes, privacidad, saldo

router = APIRouter()


def ocultar_url(record):
    # Uvicorn registra la URL completa, incluso en errores 403. Las claves de CRM
    # y WhatsApp pueden contener teléfonos, correos o palabras de una búsqueda.
    if isinstance(record.args, tuple) and len(record.args) == 5:
        origen, metodo, ruta, protocolo, estado = record.args
        if isinstance(ruta, str) and ruta.startswith("/api/"):
            ruta = ruta.partition("?")[0]
            for base in ("/api/whatsapp/web/chats/", "/api/leads/"):
                if ruta.startswith(base):
                    ruta = base + "…"
            record.args = (origen, metodo, ruta, protocolo, estado)
    return True


logging.getLogger("uvicorn.access").addFilter(ocultar_url)


def identidad(request):
    return getattr(request.state, "auth", None) or {}


def titular(request, client):
    user = identidad(request)
    return user.get("role") == "cliente" and client in (user.get("clients") or [])


def autorizado(request, client):
    import api
    if privacidad.propio(client) or titular(request, client):
        return True
    if not identidad(request):
        return False
    return privacidad.consultar(api.STATE_PATH, client, revisar=api._current_identity_label(request))["activo"]


def exigir(request, client):
    if not autorizado(request, client):
        raise HTTPException(403, config.PRIVACIDAD_DENEGADA)


def sensible(path, method):
    if path.startswith("/api/whatsapp/"):
        return path not in {"/api/whatsapp/status", "/api/whatsapp/web/status",
                            "/api/whatsapp/readiness", "/api/whatsapp/privacidad",
                            "/api/whatsapp/simulate", "/api/whatsapp/response-mode"}
    return path == "/api/conversation" or (path == "/api/leads" and method == "DELETE")


def proteger(request: Request):
    """Dependencia global después de auth_guard. Usa la ruta resuelta por FastAPI."""
    path = request.scope["route"].path
    client = request.query_params.get("client")
    if sensible(path, request.method):
        if client is None:
            raise HTTPException(422, "Falta indicar el negocio.")
        if path == "/api/leads" and request.query_params.get("confirm", "").strip() != client.strip():
            raise HTTPException(400, "Para confirmar, repite el nombre del negocio.")
        exigir(request, client)
    elif client and (path.startswith("/api/knowledge") or path.startswith("/api/onboarding/entrada")
                     or path in {"/api/onboarding/preview", "/api/onboarding/apply"}):
        if not privacidad.propio(client) and not titular(request, client):
            import api
            revisar_ficha(request, client, api.make_memory(api.STATE_PATH), versiones=path.startswith("/api/knowledge/"))


def revisar_ficha(request, client, memory, versiones=False):
    # Atención copia preguntas textuales al bloque de respuestas aprobadas.
    from zero.attention import ENCABEZADO
    if privacidad.propio(client) or titular(request, client):
        return
    if (ENCABEZADO in memory.get_client_knowledge(client)
            or (versiones and any(ENCABEZADO in (v.get("knowledge") or "")
                                  for v in memory.list_client_knowledge_versions(client)))):
        exigir(request, client)


def vista(request, client):
    import api
    crm = api._crm()
    if autorizado(request, client):
        return crm
    return privacidad.vista(crm, api.make_memory(api.STATE_PATH, fresh=True), client)


def ficha(request, client, crm, key, *, ausente=404):
    import api
    rec = crm.get(client, key.lower())
    if not rec or rec["client_id"] != client:
        raise HTTPException(ausente, "lead no encontrado")
    if autorizado(request, client):
        return rec
    visible = privacidad.prospecto(rec, api.make_memory(api.STATE_PATH, fresh=True))
    if not visible:
        raise HTTPException(403, config.PRIVACIDAD_DENEGADA)
    return visible


def funcion(fn):
    if fn.get("solo_prospectos") or privacidad.propio(fn["lookup_scope"]["client_id"]):
        return fn
    # Puede haber resultados de ejecuciones anteriores a la restricción.
    return {**fn, "last_run": None}


def resumen(memory, client):
    from api_conectar import _estado_whatsapp
    from zero.whatsapp_event_review import list_event_reviews
    from zero.client_integrations import whatsapp_provider
    items = memory.list_knowledge_gaps(client) + list_event_reviews(memory, client)
    usadas = (saldo.estado(client)["usadas"] if planes.es_prepago(memory, client)
              else planes.estado(memory, client)["conversaciones"]["usadas"])
    conectado = None
    if whatsapp_provider(client) == "web":
        estado = _estado_whatsapp(client)
        numero = memory.get_client_agent_profile(client).get("whatsapp_number")
        conectado = bool(numero and estado["state"] == "ready" and estado["account"] == numero)
    else:
        from zero.client_integrations import configured
        conectado = None if configured(client, "whatsapp") else False
    return {"conectado": conectado, "usadas": usadas,
            "pendientes": sum(i.get("estado") == "abierta" for i in items)}


@router.get("/api/whatsapp/privacidad")
def estado(request: Request, client: str):
    import api
    from api_conectar import _negocio
    if privacidad.propio(client):
        return {"propio": True, "visible": True}
    memory = _negocio(request, client)
    negocio = titular(request, client)
    datos = privacidad.consultar(api.STATE_PATH, client, historial=negocio)
    datos.update(client=client, visible=negocio or (bool(identidad(request)) and datos["activo"]),
                 inicial=bool(identidad(request).get("inicial")))
    if not datos["visible"]:
        datos.update(resumen(memory, client))
    return datos


class Permiso(BaseModel):
    permitir: StrictBool


@router.post("/api/whatsapp/privacidad")
def permiso(request: Request, client: str, body: Permiso):
    import api
    from api_conectar import _negocio
    if not titular(request, client) or privacidad.propio(client):
        raise HTTPException(403, "Solo el negocio puede cambiar este permiso.")
    _negocio(request, client)
    if body.permitir and identidad(request).get("inicial"):
        raise HTTPException(403, config.PRIVACIDAD_CLAVE)
    privacidad.cambiar(api.STATE_PATH, client, api._current_identity_label(request), body.permitir)
    return estado(request, client)


def marcar_resultado(fn):
    if not privacidad.propio(fn["lookup_scope"]["client_id"]):
        fn["solo_prospectos"] = True


def seguimientos(request, client, crm, memory):
    if autorizado(request, client):
        return None
    visibles = privacidad.vista(crm, memory, client)
    return lambda s: visibles.get(client, s["lead_key"]) is not None


def estado_puente(client, estado):
    if privacidad.propio(client):
        return estado
    return {k: estado.get(k) for k in ("state", "qr", "account", "pendingInbound")}
