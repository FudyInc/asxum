"""El panel opera solo sobre propuestas del negocio autorizado, nunca sobre destinos del navegador."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import api_privacidad
from api_conectar import _api, _negocio
from zero import aprendiz, config

router = APIRouter(prefix="/api/conectar/aprendiz")


def _autorizar(request, client):
    memory = _negocio(request, client)
    api_privacidad.exigir(request, client)      # las propuestas y ejemplos llevan mensajes de sus clientes
    if client == "losetaschile":
        raise HTTPException(409, "Aprendiz no está disponible para este negocio.")
    return memory


@router.get("")
def ver(request: Request, client: str):
    memory = _autorizar(request, client)
    panel = aprendiz.panel(client)
    nombres = memory.clients[client].get("whatsapp_display_names", {})
    for propuesta in panel["pendientes"]:
        propuesta["nombre"] = nombres.get(propuesta.pop("contacto"), "")
    return panel


class Envio(BaseModel):
    correccion: str | None = Field(None, max_length=config.APRENDIZ_MAX_RESPUESTA)


@router.post("/{ident}/enviar")
def enviar(request: Request, client: str, ident: str, body: Envio):
    memory = _autorizar(request, client)
    outbox = _api().make_outbox()
    outbox.retry_attempts = 1
    try:
        aprendiz.enviar(memory, client, ident, body.correccion, outbox)
    except aprendiz.Conflicto as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"enviada": True}


@router.post("/{ident}/descartar")
def descartar(request: Request, client: str, ident: str):
    _autorizar(request, client)
    try:
        aprendiz.descartar(client, ident)
    except aprendiz.Conflicto as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"descartada": True}


@router.post("/ejemplos/{ident}/borrar")
def borrar(request: Request, client: str, ident: int):
    _autorizar(request, client)
    aprendiz.borrar(client, ident)
    return {"borrado": True}
