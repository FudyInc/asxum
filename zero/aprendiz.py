"""Revisión de WhatsApp. SQLite separa la reserva de envío de las copias de estado
que otros procesos guardan mientras se redacta. Nunca se mantiene una transacción en red."""
import os
import re
import sqlite3
import threading
import time
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import config, planes

estado_lock = threading.RLock()
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS propuestas (
 cliente TEXT, chat TEXT, id TEXT UNIQUE, estado TEXT, fecha TEXT, pregunta TEXT,
 propuesta TEXT, contacto TEXT, destino TEXT, cuenta TEXT, evento TEXT, web INTEGER,
 turno TEXT, error TEXT, oferta TEXT, PRIMARY KEY(cliente, chat));
CREATE TABLE IF NOT EXISTS ejemplos (
 id INTEGER PRIMARY KEY AUTOINCREMENT, cliente TEXT, pregunta TEXT, propuesta TEXT, correccion TEXT);
CREATE TABLE IF NOT EXISTS envios (
 id INTEGER PRIMARY KEY, cliente TEXT, igual INTEGER);
"""


class Conflicto(ValueError):
    pass


def ruta():
    return Path(os.getenv("ZERO_APRENDIZ_PATH") or
                Path(__file__).resolve().parents[1] / config.APRENDIZ_ARCHIVO)


@contextmanager
def _db():
    archivo = ruta()
    if not archivo.exists():
        archivo.touch(mode=0o600, exist_ok=True)
    con = sqlite3.connect(archivo, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(_ESQUEMA)
        with con:
            yield con
    finally:
        con.close()


def iniciar(cliente, chat):
    """Invalida la anterior antes de redactar, incluso si esta consulta termina derivada."""
    ident = uuid.uuid4().hex
    with _db() as db:
        db.execute("INSERT OR REPLACE INTO propuestas(cliente,chat,id,estado) VALUES(?,?,?,'redactando')",
                   (cliente, chat, ident))
    return ident


def cerrar(cliente):
    if ruta().exists():
        with _db() as db:
            db.execute("DELETE FROM propuestas WHERE cliente=? AND estado!='enviando'", (cliente,))


def admitir(memory, cliente, key):
    """Persiste la ventana del plan antes de la espera del modelo."""
    with estado_lock:
        memory.reload()
        motivo = planes.admitir(memory, cliente, key)
        if not motivo and memory.clients[cliente].get("uso_whatsapp"):
            memory.save()
        return motivo


def proponer(memory, cliente, ident, key, destino, cuenta, chat_id, evento, pregunta,
             respuesta, *, contar=True, oferta=""):
    with estado_lock:
        memory.reload()
        perfil = memory.get_client_agent_profile(cliente)
        if contar:
            planes.registrar_respuesta(memory, cliente)
        if oferta == "optout":
            memory.clear_pending_offer(cliente, key)
        with _db() as db:
            actual = db.execute("SELECT 1 FROM propuestas WHERE cliente=? AND id=? AND estado='redactando'",
                                (cliente, ident)).fetchone()
        if not actual or perfil.get("response_mode") != "aprendiz" or cliente == "losetaschile":
            memory.save()
            return False
        memory.add_turn(cliente, key, "lead", pregunta)
        turno = memory.get_conversation(cliente, key)[-1]["at"]
        memory.save()
        with _db() as db:
            return bool(db.execute("""
                UPDATE propuestas SET estado='pendiente', fecha=?, pregunta=?, propuesta=?, contacto=?,
                    destino=?, cuenta=?, evento=?, web=?, turno=?, oferta=?
                WHERE cliente=? AND id=? AND estado='redactando'""",
                (datetime.now(timezone.utc).isoformat(), pregunta, respuesta, key, destino,
                 cuenta or perfil.get("whatsapp_number"), evento, bool(chat_id), turno, oferta,
                 cliente, ident)).rowcount)


def _ejemplos(db, cliente):
    return [dict(e) for e in db.execute(
        "SELECT id,pregunta,propuesta,correccion FROM ejemplos WHERE cliente=? ORDER BY id DESC",
        (cliente,))]


def panel(cliente):
    with _db() as db:
        pendientes = db.execute("""
            SELECT id,chat,contacto,estado,fecha,pregunta,propuesta,error FROM propuestas
            WHERE cliente=? AND estado!='redactando' ORDER BY fecha""", (cliente,))
        n, iguales = db.execute("SELECT count(*),sum(igual) FROM envios WHERE cliente=?", (cliente,)).fetchone()
        return {"pendientes": [dict(p) for p in pendientes], "ejemplos": _ejemplos(db, cliente),
                "total": n, "sin_cambios": iguales or 0, "muestra": config.APRENDIZ_MUESTRA}


def borrar(cliente, ident):
    with _db() as db:
        db.execute("DELETE FROM ejemplos WHERE cliente=? AND id=?", (cliente, ident))


def descartar(cliente, ident):
    with _db() as db:
        if not db.execute("DELETE FROM propuestas WHERE cliente=? AND id=? AND estado='pendiente'",
                          (cliente, ident)).rowcount:
            raise Conflicto("La propuesta ya no está pendiente.")


_CORREO = re.compile(r"[^\s@]+@[^\s@]+")
_TELEFONO = re.compile(r"\+?\s*\(?(?:\d[\s()./-]*){6,}\d")
_DIRECCION = re.compile(
    r"\b(?:direcci[oó]n|domicilio|calle|avenida|av(?:da)?|pasaje|pje|camino|ruta|carretera|"
    r"departamento|depto|vivo en|despach(?:ar|o) a)\b[^\n]*|"
    r"\b(?:[A-ZÁÉÍÓÚÑ][\wáéíóúñ-]*[ ]+){1,5}(?:(?:#|n[°º.]?)\s*)?\d{1,6}\b[^\n]*", re.I)


def limpiar(texto):
    texto = unicodedata.normalize("NFKC", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Cf")
    texto = re.sub(r"https?://\S+", "[enlace]", texto, flags=re.I)
    if "@" in texto:
        texto = _CORREO.sub("[correo]", texto)
    texto = _TELEFONO.sub(" [teléfono]", texto)
    return _DIRECCION.sub("[dirección]", texto).strip()[:config.APRENDIZ_MAX_CAMPO]


def _palabras(texto):
    plano = unicodedata.normalize("NFD", texto.casefold())
    return set(re.findall(r"[a-z]{3,}", "".join(c for c in plano if not unicodedata.combining(c))))


def guiar(task):
    cliente = task.client_id
    if (not cliente or cliente == "losetaschile" or "whatsapp" not in task.constraints.channels
            or not ruta().exists()):
        return
    consulta = _palabras(limpiar(task.data["message"]))
    with _db() as db:
        ejemplos = _ejemplos(db, cliente)
    candidatos = []
    for e in ejemplos:
        palabras = _palabras(e["pregunta"])
        if consulta & palabras:
            candidatos.append((len(consulta & palabras) / len(consulta | palabras),
                               {k: e[k] for k in ("pregunta", "correccion")}))
    if candidatos:
        candidatos.sort(key=lambda par: par[0], reverse=True)
        task.data["ejemplos_aprendiz"] = [e for _, e in candidatos[:config.APRENDIZ_GUIAS]]
        task.instructions += config.APRENDIZ_INSTRUCCION


def _confirmar(p, texto):
    cliente = p["cliente"]
    igual = texto == p["propuesta"]
    with _db() as db:
        db.execute("DELETE FROM propuestas WHERE cliente=? AND id=?", (cliente, p["id"]))
        db.execute("INSERT INTO envios(cliente,igual) VALUES(?,?)", (cliente, igual))
        db.execute("""DELETE FROM envios WHERE cliente=? AND id NOT IN
                   (SELECT id FROM envios WHERE cliente=? ORDER BY id DESC LIMIT ?)""",
                   (cliente, cliente, config.APRENDIZ_MUESTRA))
        if not igual:
            db.execute("INSERT INTO ejemplos(cliente,pregunta,propuesta,correccion) VALUES(?,?,?,?)",
                       (cliente, limpiar(p["pregunta"]), limpiar(p["propuesta"]), limpiar(texto)))
            db.execute("""DELETE FROM ejemplos WHERE cliente=? AND id NOT IN
                       (SELECT id FROM ejemplos WHERE cliente=? ORDER BY id DESC LIMIT ?)""",
                       (cliente, cliente, config.APRENDIZ_MAX_EJEMPLOS))


def _verificar(memory, p):
    from .client_integrations import credentials, whatsapp_provider
    from .whatsapp_web import read_chat_messages
    cliente, chat, key = p["cliente"], p["chat"], p["contacto"]
    web = whatsapp_provider(cliente) == "web"
    if web != bool(p["web"]):
        raise Conflicto("Cambió la conexión de WhatsApp. Revisa el chat.")
    extra = {}
    if not web and credentials(cliente, "whatsapp").get("WHATSAPP_PHONE_ID") != p["cuenta"]:
        raise Conflicto("No se pudo verificar la cuenta de WhatsApp del negocio.")
    if web:
        evento = (p["evento"] or "").rsplit(":", 1)[-1]
        mensajes = read_chat_messages(cliente, p["cuenta"], chat, limit=1).get("messages")
        if not evento or not mensajes:
            raise Conflicto("No se pudo verificar el último mensaje del chat.")
        if mensajes[-1].get("fromMe") or mensajes[-1].get("id") != evento:
            raise Conflicto("El chat cambió. Revisa los mensajes antes de responder.")
        extra = {"expected_last_id": evento, "expires_at": time.time() + config.APRENDIZ_VERIFICACION_S}
    memory.reload()
    perfil = memory.get_client_agent_profile(cliente)
    if perfil.get("response_mode") != "aprendiz" or cliente == "losetaschile":
        raise Conflicto("El agente ya no está en modo Aprendiz.")
    if web and re.sub(r"\D", "", perfil.get("whatsapp_number") or "") != p["cuenta"]:
        raise Conflicto("Cambió el número del negocio.")
    historial = memory.get_conversation(cliente, key)
    if (memory.get_whatsapp_handoff(cliente, chat) or memory.get_whatsapp_handoff(cliente, key)
            or not historial or historial[-1]["role"] != "lead" or historial[-1]["at"] != p["turno"]):
        raise Conflicto("El equipo tomó el chat o llegó otro mensaje.")
    with _db() as db:
        if not db.execute("SELECT 1 FROM propuestas WHERE cliente=? AND id=? AND estado='enviando'",
                          (cliente, p["id"])).fetchone():
            raise Conflicto("La propuesta ya no está vigente.")
    return extra


def enviar(memory, cliente, ident, correccion, outbox):
    with _db() as db:
        if not db.execute("""UPDATE propuestas SET estado='enviando',error=NULL
                           WHERE cliente=? AND id=? AND estado='pendiente'""", (cliente, ident)).rowcount:
            raise Conflicto("La propuesta ya no está pendiente.")
        p = db.execute("SELECT * FROM propuestas WHERE cliente=? AND id=?", (cliente, ident)).fetchone()
    texto = p["propuesta"] if correccion is None else correccion.strip()
    try:
        if not texto.strip() or len(texto) > config.APRENDIZ_MAX_RESPUESTA:
            raise Conflicto(f"Escribe entre 1 y {config.APRENDIZ_MAX_RESPUESTA} caracteres.")
        extra = _verificar(memory, p)
        res = outbox.send({"channel": "whatsapp", "client_id": cliente, "to": p["destino"],
                           "whatsapp_from": p["cuenta"], "whatsapp_chat_id": p["chat"] if p["web"] else "",
                           "body": texto, **extra})
        if res.get("status") != "sent" or res.get("via") == "mock" or not res.get("id"):
            raise Conflicto(res.get("error") or "WhatsApp no confirmó el envío. Revisa el chat.")
    except Exception as exc:
        motivo = (str(exc) if isinstance(exc, Conflicto) else
                  "No se pudo verificar o enviar por WhatsApp. Revisa tu conexión.")
        with _db() as db:
            db.execute("UPDATE propuestas SET estado='pendiente',error=? WHERE cliente=? AND id=?",
                       (motivo, cliente, ident))
        raise Conflicto(motivo) from exc
    _confirmar(p, texto)
    with estado_lock:
        memory.reload()
        memory.add_turn(cliente, p["contacto"], "agent", texto)
        if p["oferta"] == "fulfill":
            memory.clear_pending_offer(cliente, p["contacto"])
        elif p["oferta"] == "info" and texto == p["propuesta"]:
            memory.set_pending_offer(cliente, p["contacto"], "info")
        memory.save()
