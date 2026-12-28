"""Solo se comparte el fragmento revisado. No se guardan borradores ni el chat."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import re
import unicodedata

from . import config, saldo


def huella(cliente, mensaje):
    return hashlib.sha256(f"{cliente}\0{mensaje}".encode()).hexdigest()


def registrar_envio(memory, cliente, contacto, entrega):
    """Índice local de autoría. Los envíos manuales también dicen fromMe en WhatsApp."""
    if (cliente in config.WHATSAPP_ENGINE["con_respaldo"] or entrega.get("via") != "whatsapp_web"
            or not (entrega.get("partial") or entrega.get("status") == "sent")):
        return
    ids = entrega.get("partes") or [entrega.get("id")]
    if not any(ids):
        return
    indice = memory.clients.setdefault(cliente, {}).setdefault("envios_agente", {})
    for identificador in ids:
        if identificador:
            indice[huella(cliente, identificador)] = contacto
    while len(indice) > config.REPORTES["envios"]:
        del indice[next(iter(indice))]


_PRIVADO = re.compile(
    r"(?:https?://|www\.)\S+|(?<![\w.+%-])[\w.+%-]+@[^\s,;]+|\b(?:[\w-]+\.)+[a-z]{2,}\b\S*"
    r"|(?<!\w)(?:\+?\(?\d[\s().-]*){6,}\d"
    r"|\b(?:direcci[oó]n|domicilio|calle|avenida|av(?:da)?|pasaje|pje|camino|ruta|diagonal|"
    r"departamento|depto|dpto|parcela|esquina)\b[^\n;]*"
    r"|\b(?-i:(?:[A-ZÁÉÍÓÚÑ][a-záéíóúüñ]+[ \t]+){1,5})(?:#|n[º°.]?\s*)?\d{1,6}\b[^\n;]*",
    re.I,
)


def limpiar(texto, nombres):
    oculto = config.REPORTES["oculto"]
    texto = unicodedata.normalize("NFC", texto or "")
    texto = _PRIVADO.sub(oculto, texto)

    def sin_acentos(valor):
        return "".join(c for c in unicodedata.normalize("NFD", valor.casefold())
                       if not unicodedata.combining(c))

    partes = {sin_acentos(p) for nombre in nombres for p in re.findall(r"[^\W\d_]+", nombre or "")}
    if partes:
        texto = re.sub(r"[^\W\d_]+", lambda m: oculto if sin_acentos(m[0]) in partes else m[0], texto)
    return texto.strip()[:config.REPORTES["largo"]]


def fragmento(mensajes, mensaje, comentario, nombres):
    pregunta = ""
    for item in mensajes:
        if not item.get("fromMe"):
            pregunta = item.get("body") or ""
        elif item.get("id") == mensaje and item.get("body"):
            return {"pregunta": limpiar(pregunta, nombres),
                    "respuesta_mala": limpiar(item["body"], nombres),
                    "respuesta_esperada": limpiar(comentario, nombres)}
    return None


@contextmanager
def _db():
    # Reutiliza la transacción SQLite y su respaldo. No se escribe en state.json.
    with saldo._db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS reportes (
            cliente TEXT, id TEXT, fecha TEXT, pregunta TEXT, respuesta_mala TEXT,
            respuesta_esperada TEXT, resuelto INTEGER DEFAULT 0, PRIMARY KEY(cliente,id))""")
        yield con


def guardar(cliente, identificador, caso):
    with _db() as con:
        if con.execute("SELECT 1 FROM reportes WHERE cliente=? AND id=?", (cliente, identificador)).fetchone():
            raise ValueError("Esta respuesta ya fue reportada.")
        if con.execute("SELECT count(*) FROM reportes WHERE cliente=?", (cliente,)).fetchone()[0] >= config.REPORTES["cantidad"]:
            raise ValueError("Este negocio alcanzó el límite de reportes.")
        con.execute("INSERT INTO reportes VALUES (?,?,?,?,?,?,0)",
                    (cliente, identificador, datetime.now(timezone.utc).isoformat(),
                     caso["pregunta"], caso["respuesta_mala"], caso["respuesta_esperada"]))


def lista(cliente):
    with _db() as con:
        filas = con.execute("""SELECT id, fecha, pregunta, respuesta_mala, respuesta_esperada, resuelto
                               FROM reportes WHERE cliente=? ORDER BY resuelto, fecha DESC""", (cliente,))
        return [{"id": i, "fecha": f, "resuelto": bool(r),
                 "caso": {"pregunta": p, "respuesta_mala": m, "respuesta_esperada": e}}
                for i, f, p, m, e, r in filas]


def resolver(cliente, identificador):
    with _db() as con:
        return bool(con.execute("UPDATE reportes SET resuelto=1 WHERE cliente=? AND id=?",
                                (cliente, identificador)).rowcount)
