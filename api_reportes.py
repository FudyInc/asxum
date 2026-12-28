"""Aviso antes de vincular y reportes que el negocio comparte con ASXUM."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool

from api_conectar import _api, _negocio
from zero import config, reportes
from zero.aviso_datos import aviso

router = APIRouter()


class Aceptacion(BaseModel):
    version: str
    acepto: StrictBool


@router.get("/api/conectar/aviso")
def leer_aviso(request: Request, client: str):
    _negocio(request, client)
    return aviso(client)


@router.post("/api/conectar/aviso")
def aceptar_aviso(request: Request, client: str, body: Aceptacion):
    _cliente(request, client)       # un administrador no puede consentir por el negocio
    if not body.acepto or body.version != config.AVISO_DATOS["version"]:
        raise HTTPException(409, "Lee y acepta el aviso vigente antes de vincular WhatsApp.")
    return aviso(client, aceptar=body.version)


def _cliente(request, client):
    memoria = _negocio(request, client, cambia=True)
    if (getattr(request.state, "auth", None) or {}).get("role") != "cliente":
        raise HTTPException(403, "Esto solo lo puede hacer el negocio desde su cuenta.")
    return memoria.clients[client]


@router.get("/api/conectar/reportes/mensajes")
def mensajes(request: Request, client: str, chat: str):
    negocio = _cliente(request, client)
    if not _api()._WHATSAPP_CHAT_ID_RE.fullmatch(chat):
        raise HTTPException(404, "Chat no encontrado.")
    datos = _api().whatsapp_web_messages(chat, limit=config.REPORTES["historial"], client=client)
    indice = negocio.get("envios_agente", {})
    for item in datos["messages"]:
        item["reportable"] = bool(item.get("fromMe") and item.get("body") and item.get("id")
                                  and reportes.huella(client, item["id"]) in indice)
    datos["largo"] = config.REPORTES["largo"]
    return datos


class Reporte(BaseModel):
    chat: str
    mensaje: str
    comentario: str = Field("", max_length=config.REPORTES["largo"])
    confirmar: StrictBool = False
    visto: dict | None = None


@router.post("/api/conectar/reportes")
def reportar(request: Request, client: str, body: Reporte):
    negocio = _cliente(request, client)
    identificador = reportes.huella(client, body.mensaje)
    contacto = negocio.get("envios_agente", {}).get(identificador)
    if not contacto or not _api()._WHATSAPP_CHAT_ID_RE.fullmatch(body.chat):
        raise HTTPException(404, "Respuesta no encontrada.")
    datos = _api().whatsapp_web_messages(body.chat, limit=config.REPORTES["historial"], client=client)
    registro = _api().make_crm(_api().CRM_PATH).get(client, contacto) or {}
    nombres = [datos["chat"].get("name"), registro.get("name"),
               negocio.get("whatsapp_display_names", {}).get(contacto)]
    caso = reportes.fragmento(datos["messages"], body.mensaje, body.comentario, nombres)
    if not caso:
        raise HTTPException(404, "La respuesta ya no está en el chat.")
    if not body.confirmar:
        return caso
    if body.visto != caso:
        raise HTTPException(409, "El contenido cambió. Revisa el reporte otra vez.")
    try:
        reportes.guardar(client, identificador, caso)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"guardado": True}


def _admin(request, client):
    if (getattr(request.state, "auth", None) or {}).get("role") != "admin":
        raise HTTPException(403, "Solo el administrador puede consultar los reportes.")
    _negocio(request, client)


@router.get("/api/reportes")
def listar(request: Request, client: str):
    _admin(request, client)
    return reportes.lista(client)


@router.post("/api/reportes/{identificador}/resolver")
def resolver(request: Request, client: str, identificador: str):
    _admin(request, client)
    if not reportes.resolver(client, identificador):
        raise HTTPException(404, "Reporte no encontrado.")
    return {"resuelto": True}
