"""Messenger e Instagram: recibir, responder con el agente del negocio y derivar.

Camino propio, separado de `Zero.handle_inbound`: ese flujo identifica al cliente por teléfono y
revisa el chat en el puente de WhatsApp Web, y aquí no hay ninguno de los dos. Comparte con
WhatsApp lo que importa: el agente, los precios, la ficha, los topes de gasto y la cola en disco.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import re
import urllib.error
import urllib.request
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional

from . import config, planes, privacidad
from .client_integrations import configured, credentials
from .whatsapp_inbound import verify_meta_signature

CANALES = {"page": "messenger", "instagram": "instagram"}
NOMBRES = {"messenger": "Messenger", "instagram": "Instagram"}
KIND = "meta_message"
_log = logging.getLogger("zero.meta_mensajes")


# --- recepción ---------------------------------------------------------------

def verificar_token(token: Optional[str]) -> bool:
    esperado = os.environ.get("META_MENSAJES_VERIFY_TOKEN") or ""
    return bool(esperado and token) and hmac.compare_digest(esperado.encode(), str(token).encode())


def firma_valida(raw: bytes, cabecera: Optional[str]) -> bool:
    return verify_meta_signature(raw, cabecera, os.environ.get("META_APP_SECRET") or "")


def activo(client: str) -> bool:
    return (configured(client, "meta_mensajes")
            and credentials(client, "meta_mensajes").get("META_MENSAJES_ACTIVO") == "1")


def falta_para_encender(client: str, memory: Any) -> str:
    """Lo que impide encender el agente en este canal, o "" si está todo."""
    if not configured(client, "meta_mensajes"):
        return "Guarda primero el ID y el token de la Página"
    if not (os.environ.get("META_APP_SECRET") and os.environ.get("META_MENSAJES_VERIFY_TOKEN")):
        return "Falta META_APP_SECRET o META_MENSAJES_VERIFY_TOKEN en el servidor"
    if (memory.get_client_agent_profile(client).get("response_mode") or "automatic") != "automatic":
        return "El agente de este negocio no está en modo automático"
    if not (memory.get_client_knowledge(client) or "").strip():
        return "Primero cuéntale al agente sobre el negocio en Conectar"
    return ""


def _cliente(canal: str, cuenta: str, clientes: Iterable[str]) -> Optional[str]:
    """El negocio encendido dueño de esa Página o cuenta de Instagram, si es exactamente uno."""
    campo = "META_PAGE_ID" if canal == "messenger" else "META_IG_ID"
    hallados = [c for c in clientes
                if cuenta and activo(c) and credentials(c, "meta_mensajes").get(campo) == cuenta]
    return hallados[0] if len(hallados) == 1 else None


def _texto(evento: Dict[str, Any], mensaje: Dict[str, Any]) -> str:
    texto = mensaje.get("text") or (evento.get("postback") or {}).get("title")
    if isinstance(texto, str) and texto.strip():
        return texto.strip()[:4096]
    adjuntos = [a for a in mensaje.get("attachments") or [] if isinstance(a, dict)]
    if any((a.get("payload") or {}).get("sticker_id") for a in adjuntos):
        return "[sticker]"
    if adjuntos:
        return f"[{adjuntos[0].get('type') or 'adjunto'}]"
    return "[adjunto]" if mensaje.get("is_unsupported") else ""


def leer_eventos(payload: Any, clientes: Iterable[str]) -> List[Dict[str, Any]]:
    """Mensajes de clientes y respuestas del equipo, solo de negocios encendidos. Nunca levanta."""
    canal = CANALES.get(payload.get("object")) if isinstance(payload, dict) else None
    if not canal:
        return []
    salida = []
    for entrada in payload.get("entry") or []:
        for evento in (entrada.get("messaging") or []) if isinstance(entrada, dict) else []:
            try:
                mensaje = evento.get("message") or {}
                mid = str(mensaje.get("mid") or (evento.get("postback") or {}).get("mid") or "")
                if not mid or mensaje.get("is_deleted"):
                    continue
                eco = bool(mensaje.get("is_echo"))
                emisor, receptor = str(evento["sender"]["id"]), str(evento["recipient"]["id"])
                cuenta, persona = (emisor, receptor) if eco else (receptor, emisor)
                client = _cliente(canal, cuenta, clientes)
                texto = _texto(evento, mensaje)
                if not client or not persona or not (texto or eco):
                    continue
                salida.append({
                    "id": f"meta:{mid}", "mid": mid, "kind": KIND, "client": client, "canal": canal,
                    "persona": persona, "chat": f"{canal}:{persona}", "text": texto, "eco": eco,
                    "app_id": str(mensaje.get("app_id") or ""),
                    "timestamp": float(evento["timestamp"]) / 1000.0})
            except (AttributeError, KeyError, TypeError, ValueError):
                _log.warning("evento de Meta con forma inesperada, descartado")
    return salida


# --- envío -------------------------------------------------------------------

def partir(texto: str, limite: int) -> List[str]:
    """Trozos de hasta `limite` bytes UTF-8, cortando en párrafo, línea o espacio."""
    partes, resto = [], (texto or "").strip()
    while len(resto.encode("utf-8")) > limite:
        cabe = resto.encode("utf-8")[:limite].decode("utf-8", "ignore")
        corte = next((c for c in (cabe.rfind(s) for s in ("\n\n", "\n", " ")) if c > 0), len(cabe))
        partes.append(resto[:corte].strip())
        resto = resto[corte:].strip()
    return [p for p in partes + [resto] if p]


class MetaMessageSender:
    """Responde por la Página. Instagram usa el mismo endpoint con el ID de Instagram.

    No levanta: un corte puede ocurrir con el mensaje ya entregado y el reintento del Outbox lo
    duplicaría. `ids` trae lo que Meta confirmó, aunque el resto haya fallado."""
    name = "meta_mensajes"

    def __init__(self, page_id: str, token: str) -> None:
        self.page_id, self.token = page_id, token

    def send(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        from .channels import _result
        ids: List[str] = []
        error = None if msg.get("to") else "sin destinatario"
        try:
            for parte in partir(msg.get("body") or "", config.META_MENSAJES_MAX_BYTES) if not error else []:
                ids.append(self._enviar(str(msg["to"]), parte))
        except urllib.error.HTTPError as exc:
            try:
                error = "Meta: " + str(json.load(exc)["error"]["message"])[:200]
            except (ValueError, KeyError, TypeError, OSError):
                error = f"Meta: HTTP {exc.code}"
        except (OSError, ValueError) as exc:
            error = f"Envío sin confirmar: {exc}"
        if not ids and not error:
            error = "mensaje vacío"
        return {**_result(msg["channel"], msg.get("to"), "error" if error else "sent",
                          id=ids[-1] if ids else None, error=error, via=self.name), "ids": ids}

    def _enviar(self, persona: str, texto: str) -> str:
        cuerpo = {"recipient": {"id": persona}, "messaging_type": "RESPONSE", "message": {"text": texto}}
        req = urllib.request.Request(
            f"https://graph.facebook.com/{config.META_OAUTH_VERSION}/{self.page_id}/messages",
            data=json.dumps(cuerpo).encode("utf-8"), method="POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as res:
            return str(json.load(res).get("message_id") or "")


# --- proceso (lo llama el trabajador de la cola, de a un mensaje) ---------------

def _marca_enviado(mid: str) -> str:
    return f"meta-enviado:{mid}"


def _es_nuestro(evento: Dict[str, Any]) -> bool:
    """Eco de algo que mandó el agente. Instagram no documenta `app_id`: decide el ID guardado."""
    from .whatsapp_web import _connect_events
    if evento.get("app_id") and evento["app_id"] == os.environ.get("META_APP_ID"):
        return True
    with closing(_connect_events()) as db:
        return db.execute("SELECT 1 FROM received WHERE id=?",
                          (_marca_enviado(evento["mid"]),)).fetchone() is not None


def _pendiente(evento: Dict[str, Any]) -> Optional[str]:
    """Qué llegó a este chat mientras tanto: «equipo», «cliente» o nada."""
    from .whatsapp_web import _connect_events
    with closing(_connect_events()) as db:
        filas = db.execute("SELECT payload FROM received WHERE status='pending' AND id LIKE 'meta:%'").fetchall()
    otros = [o for o in (json.loads(f[0]) for f in filas if f[0]) if o.get("chat") == evento["chat"]]
    if any(o["eco"] and not _es_nuestro(o) for o in otros):
        return "equipo"
    return "cliente" if any(not o["eco"] and o["text"] != "[sticker]" for o in otros) else None


_FRASE = re.compile(r"(?<=[.!?])\s+")
_MATERIAL = re.compile(r"cat[aá]logo|gama de colores", re.IGNORECASE)


def _material_por_whatsapp(res: Dict[str, Any], numero: str) -> Optional[str]:
    """Aquí no salen PDF ni imágenes: en vez de prometerlos, se da el WhatsApp donde sí salen.

    Devuelve None si hay material que entregar y el negocio no tiene número."""
    from .losetas_agent import _CATALOGO_ENVIADO
    from .whatsapp_format import separate_agent_question
    reply = "" if (res.get("reply") or "").strip() == "." else (res.get("reply") or "").strip()
    documento = res.get("catalog_document")
    if not documento and not res.get("media_asset") and not _MATERIAL.search(reply):
        return reply
    if not numero:
        return None
    # El nombre exacto queda en el historial y el agente no vuelve a ofrecer el mismo catálogo.
    nombre = (f"El {_CATALOGO_ENVIADO['catalogo_' + documento['category']]}" if documento else
              "La gama de colores" if res.get("media_asset") else "El catálogo")
    enlace = f"{nombre} se lo enviamos por WhatsApp: https://wa.me/{numero}"
    parrafos = [" ".join(f for f in _FRASE.split(p) if not _MATERIAL.search(f)).strip()
                for p in separate_agent_question(reply).split("\n\n")]
    parrafos = [p for p in parrafos if p]
    cola = [parrafos.pop()] if parrafos and parrafos[-1].endswith("?") else []
    return "\n\n".join(parrafos + [enlace] + cola)


def _presupuesto(res: Dict[str, Any], canal: str, data: Any) -> Optional[str]:
    if res.get("presupuesto"):
        from .presupuestos import formatear_borrador
        return formatear_borrador(res["presupuesto"], empresa=data.rules()["display_name"],
                                  cliente=f"Cliente de {NOMBRES[canal]}", telefono="")
    from .losetas_budget import format_internal_budget, format_paver_order_draft
    sin_numero = "00000000"   # el formato exige un teléfono y aquí no hay: se cambia por el canal
    texto = (format_internal_budget(res["quote"], profile_name=None, phone=sin_numero,
                                    tone=res.get("selected_tone"), data=data) if res.get("quote") else
             format_paver_order_draft(res["paver_order"], profile_name=None, phone=sin_numero, data=data))
    return texto and texto.replace(f"Número: +{sin_numero}", f"Canal: {NOMBRES[canal]}")


def _automatico(memory: Any, client: str) -> bool:
    """Manual y Aprendiz callan: la aprobación de Aprendiz solo sabe enviar por WhatsApp."""
    return (memory.get_client_agent_profile(client).get("response_mode") or "automatic") == "automatic"


def _abrir_ficha(crm: Any, evento: Dict[str, Any]) -> None:
    client, chat, canal = evento["client"], evento["chat"], evento["canal"]
    if not crm.get(client, chat):
        # Sin `phone`: el identificador de Meta no es un teléfono.
        crm.upsert(client, {"key": chat, "channel": canal, "source": f"{canal}_inbound"})
    crm.advance(client, chat, "replied")
    crm.save()


def procesar(evento: Dict[str, Any], *, abrir_memoria: Callable[[], Any], crm: Any,
             outbox: Any, conversar: Callable[..., Dict[str, Any]]) -> Dict[str, Any]:
    """`conversar` es `Zero.converse_result`, el agente de los negocios sin agente a medida.

    Atiende un evento de la cola. Todo desenlace deja rastro: respuesta, pausa o Atención."""
    hecho = {"matched": True, "manual_review": True, "client": evento["client"]}
    if not activo(evento["client"]):   # se apagó con el mensaje en cola
        return {**hecho, "motivo": "apagado"}
    try:
        return {**hecho, **_procesar(evento, abrir_memoria, crm, outbox, conversar)}
    except Exception:   # noqa: BLE001 — sin esto el cliente espera y nadie se entera
        _log.exception("%s: mensaje sin atender", evento["canal"])
        memory = abrir_memoria()
        _derivar(memory, evento, "Falla interna al responder")
        memory.save()
        return {**hecho, "motivo": "falla"}


def _derivar(memory: Any, evento: Dict[str, Any], motivo: str, detalle: str = "",
             *, urgente: bool = False) -> None:
    """A la lista de Atención y al WhatsApp/correo del dueño: el chat vive en la bandeja de Meta."""
    from .alerts import notify_owner
    client, nombre, texto = evento["client"], NOMBRES[evento["canal"]], evento["text"]
    pregunta = f"{nombre}: {'envió un archivo o foto' if texto.startswith('[') else texto}"
    memory.add_knowledge_gap(client, pregunta, motivo, contacto=f"Cliente de {nombre}",
                             lead_key=evento["chat"], tipo="pedido", sin_atender=True)
    aviso = notify_owner(privacidad.aviso(
        client, f"{client} · {nombre}: {motivo}.\nEscribió: {texto[:200]}\n" +
        (f"\n{detalle}\n\n" if detalle else "") +
        f"Respóndele desde la bandeja de {nombre} en Meta Business Suite."),
        kind="meta_mensajes_urgente" if urgente else f"meta_mensajes_{motivo[:40]}",
        throttle_minutes=0 if urgente else None)
    memory.log("meta_derivado", client=client, lead=evento["chat"], channel=evento["canal"],
               reason=motivo[:200], status=aviso.get("status"))


def _enviar(memory: Any, evento: Dict[str, Any], outbox: Any, texto: str) -> Dict[str, Any]:
    from .whatsapp_web import claim_event
    entrega = outbox.send({"channel": evento["canal"], "client_id": evento["client"],
                           "to": evento["persona"], "body": texto})
    for mid in entrega.get("ids") or []:
        claim_event(_marca_enviado(mid))   # su eco no es una respuesta del equipo
    if entrega["status"] == "sent":
        memory.add_turn(evento["client"], evento["chat"], "agent", texto)
    return entrega


def _procesar(evento: Dict[str, Any], abrir_memoria: Callable[[], Any], crm: Any,
              outbox: Any, conversar: Callable[..., Dict[str, Any]]) -> Dict[str, Any]:
    from .client_data import client_data
    from .losetas_agent import responder
    from .orchestrator import _HUMAN_REQUEST_RE, _UPSET_RE, _skip_repeated_agent_budget
    client, chat, canal, texto = evento["client"], evento["chat"], evento["canal"], evento["text"]
    memory = abrir_memoria()
    a_medida = client == "losetaschile"
    # PoolEdge deriva en silencio (WHATSAPP_SILENT_REVIEW_CLIENTS); en el resto el cliente se entera.
    callado = client_data(memory, client).rules()["silent_review"]

    if evento["eco"]:
        if _es_nuestro(evento):
            return {"motivo": "eco propio"}
        memory.set_whatsapp_handoff(client, chat, config.WHATSAPP_OWNER_PHONE_HANDOFF_REASON)
        memory.add_turn(client, chat, "agent", texto)
        memory.save()
        return {"motivo": "respondió el equipo"}

    _abrir_ficha(crm, evento)
    previos = memory.get_conversation(client, chat)
    memory.add_turn(client, chat, "lead", texto)
    if not _automatico(memory, client) or memory.get_whatsapp_handoff(client, chat) or texto == "[sticker]":
        memory.save()
        return {"motivo": "en manos del equipo"}
    persona = ("El contacto pidió atención humana" if _HUMAN_REQUEST_RE.search(texto) else
               "Cliente molesto: atender personalmente" if _UPSET_RE.search(texto) else
               "Envió un archivo que el agente no puede leer" if texto.startswith("[") else "")
    if persona:
        memory.set_whatsapp_handoff(client, chat, persona, ttl_hours=config.META_MENSAJES_PAUSA_HORAS)
        _derivar(memory, evento, persona, urgente=True)
        if not callado:
            _enviar(memory, evento, outbox, config.WHATSAPP_HUMAN_REQUEST_ACK_GENERICO)
        memory.save()
        return {"motivo": persona}
    if _pendiente(evento):   # ya hay algo posterior en este chat: se responde (o calla) en ese turno
        memory.save()
        return {"motivo": "hay un mensaje posterior"}
    # El agente de PoolEdge revisa su propio tope diario; aquí se cuenta la conversación.
    bloqueo = planes.admitir(memory, client, chat, controlar_tope=not a_medida)
    data = client_data(memory, client)
    memory.save()
    if bloqueo:
        res = {"reply": "", "review_reason": bloqueo}
    elif a_medida:
        res = responder(texto, previos, knowledge=data.knowledge(), pricing_raw=data.price_raw(), nombres=[])
    else:
        inicio, res = datetime.now(timezone.utc), {}
        try:
            # channel="whatsapp" a propósito: activa la revisión de montos inventados y el saludo.
            res = conversar(client, texto, lead=crm.get(client, chat), channel="whatsapp", history=previos)
        finally:
            if not res.get("reply"):
                planes.devolver_prepago(memory, client, chat, inicio)

    # Redactar tarda: se relee el estado para no pisar lo guardado mientras tanto ni al equipo.
    memory = abrir_memoria()
    if (not _automatico(memory, client) or memory.get_whatsapp_handoff(client, chat)
            or _pendiente(evento) or not activo(client)):
        return {"motivo": "cambió el chat durante la redacción"}
    if res.get("wait"):
        return {"motivo": "sin respuesta necesaria"}
    if a_medida and (res.get("quote") or res.get("paver_order")):
        res = _skip_repeated_agent_budget(memory, client, chat, res)
    if res.get("presupuesto") or (a_medida and (res.get("quote") or res.get("paver_order"))):
        # Como en WhatsApp: el presupuesto automático lo revisa una persona, nunca va directo.
        borrador = _presupuesto(res, canal, client_data(memory, client)) or "No se pudo armar el borrador."
        _derivar(memory, evento, "Presupuesto por revisar y enviar", borrador, urgente=True)
        crm.log(client, chat, "awaiting_human", borrador)
        crm.save()
    elif res.get("intent") == "handoff" or not (res.get("reply") or "").strip():
        _derivar(memory, evento, res.get("review_reason") or res.get("gap_reason") or
                 "El agente no pudo redactar una respuesta")
        if not callado:
            memory.set_whatsapp_handoff(client, chat, "Consulta derivada al equipo",
                                        ttl_hours=config.META_MENSAJES_PAUSA_HORAS)
            _enviar(memory, evento, outbox, config.WHATSAPP_HUMAN_REQUEST_ACK_GENERICO)
        memory.save()
        return {"motivo": "derivado"}
    if res.get("attention") or res.get("avisar_equipo"):
        _derivar(memory, evento, res.get("attention") or res["avisar_equipo"], urgente=True)

    numero = re.sub(r"\D", "", str(memory.get_client_agent_profile(client).get("whatsapp_number") or ""))
    reply = _material_por_whatsapp(res, numero) if a_medida else res["reply"].strip()
    if reply is None:
        _derivar(memory, evento, "Pidió el catálogo o los colores", urgente=True)
    if not reply:
        memory.save()
        return {"motivo": "derivado"}
    entrega = _enviar(memory, evento, outbox, reply)
    if entrega["status"] == "sent":
        planes.registrar_respuesta(memory, client)
    else:
        _derivar(memory, evento, f"No salió la respuesta ({entrega.get('error')})", urgente=True)
    crm.log(client, chat, "auto_reply" if entrega["status"] == "sent" else "auto_reply_failed", reply[:140])
    if res.get("intent") == "optout":
        crm.block(client, chat, reason="optout")
    crm.save()
    memory.save()
    return {"delivery": entrega, "reply": reply}
