"""Permiso de soporte por negocio. SQLite local evita que una copia antigua
del estado vuelva a habilitar un permiso revocado por otro proceso."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import os
import re
import sqlite3
import time

from . import config
from .crm import CRM


# Direcciones evidentes en un texto que se guarda o se comparte. «Los Aromos 1234» sí; «Para
# 20 m² son 120 pastelones» no: borrar las cantidades dejaría el ejemplo sin sentido.
_NO_ES_CALLE = (r"(?!(?:Para|Son|Ser[ií]an?|Necesit\w+|Tenemos|Tengo|Quiero|Hay|De|Desde|Hasta|Por|En|Con|Hola|Cada|"
                r"Unos|Unas|Como|Total|Lleva\w*|Mide\w*|Cuesta\w*|Vale\w*|Sale\w*|Pesa\w*|A|Y|El|La|Los|Las|Somos|"
                r"Bordes?|Pastel[oó]n(?:es)?|Esquinas?|Durmientes?)\s+(?:#|n[º°.]?\s*)?\d)")
DIRECCION = re.compile(
    r"\b(?i:direcci[oó]n|domicilio|calle|avenida|av(?:da)?|pasaje|pje|camino|carretera|diagonal|departamento|"
    r"depto|dpto|parcela|vivo\s+en|despach(?:ar|o)\s+a)\b[^\n;]*"
    r"|\b" + _NO_ES_CALLE + r"(?:[A-ZÁÉÍÓÚÑ][\wáéíóúüñ-]*[ \t]+){1,5}(?:#|[nN][º°.]?\s*)?\d{1,6}\b"
    r"(?!\s*(?:[x×%]|(?i:m2|m²|mts?|m|metros?|cm|kg|kilos?|piezas?|unidades|pastel\w+|bordes?|esquinas?|losetas?|d[ií]as?|"
    r"horas?|cuotas?)\b)|[.,]\d)[^\n;.]*"
    # «los aromos 1234, maipu»: en WhatsApp casi nadie usa mayúsculas.
    r"|(?i:\b(?:los|las|el|la|san|santa|santo|do[nñ]a?|general|gral|villa)\s+(?:[^\W\d_]+\s+){1,3}"
    r"(?<!\bson\s)(?<!\bunos\s)(?<!\bunas\s)(?<!\bes\s)(?<!\bde\s)(?<!\ba\s)(?<!\bcuesta\s)(?<!\bvale\s)"
    r"(?:#|n[º°.]?\s*)?\d{3,5}\b(?!\s*(?:[x×%]|(?:m2|m²|mts?|m|metros?|cm|kg|kilos?|piezas?|unidades|pastel\w+|bordes?|"
    r"esquinas?|losetas?|d[ií]as?|horas?|cuotas?|pesos)\b)|[.,]\d)[^\n;.]*)")


def propio(client):
    return client in config.PRIVACIDAD_PROPIOS


def _fecha(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else None


@contextmanager
def _db(state_path):
    path = Path(state_path).with_name("privacidad.sqlite3")
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS permisos (client TEXT PRIMARY KEY, vence REAL)")
        db.execute("""CREATE TABLE IF NOT EXISTS registro (
            id INTEGER PRIMARY KEY, client TEXT, quien TEXT, accion TEXT, fecha REAL, cuenta TEXT)""")
        yield db


def _anotar(db, client, quien, accion, ahora, cuenta=None):
    if accion == "revisión":
        ultima = db.execute("SELECT quien,accion,fecha FROM registro WHERE client=? ORDER BY id DESC LIMIT 1",
                            (client,)).fetchone()
        if (ultima and ultima[:2] == (quien, accion)
                and 0 <= ahora - ultima[2] < config.PRIVACIDAD_AGRUPAR_MINUTOS * 60):
            return
    db.execute("INSERT INTO registro(client,quien,accion,fecha,cuenta) VALUES(?,?,?,?,?)",
               (client, quien, accion, ahora, cuenta))
    db.execute("""DELETE FROM registro WHERE client=? AND id IN
        (SELECT id FROM registro WHERE client=? ORDER BY id DESC LIMIT -1 OFFSET ?)""",
               (client, client, config.PRIVACIDAD_REGISTROS))


@contextmanager
def alta(state_path, client, quien, usuario, existente):
    with _db(state_path) as db:
        _anotar(db, client, quien, "cambio de contraseña" if existente else "creación de acceso",
                time.time(), usuario)
        yield  # si falla el alta en users.json, se revierte también el registro


def cambiar(state_path, client, quien, permitir):
    with _db(state_path) as db:
        ahora = time.time()
        vence = ahora + config.PRIVACIDAD_DIAS * 86400 if permitir else 0
        db.execute("INSERT OR REPLACE INTO permisos VALUES(?,?)", (client, vence))
        _anotar(db, client, quien, "permiso otorgado" if permitir else "permiso retirado", ahora)


def consultar(state_path, client, *, revisar=None, historial=False):
    """Verificar y registrar en la misma transacción. Solo el negocio pide el historial."""
    with _db(state_path) as db:
        fila = db.execute("SELECT vence FROM permisos WHERE client=?", (client,)).fetchone()
        ahora = time.time()
        vence = fila[0] if fila and fila[0] > ahora else None
        if vence and revisar:
            _anotar(db, client, revisar, "revisión", ahora)
        resultado = {"activo": bool(vence), "vence": _fecha(vence), "dias": config.PRIVACIDAD_DIAS,
                     "hasta": _fecha(ahora + config.PRIVACIDAD_DIAS * 86400)}
        if historial:
            resultado["registro"] = [
                dict(quien=q, accion=a, fecha=_fecha(f), cuenta=u)
                for q, a, f, u in db.execute(
                    "SELECT quien,accion,fecha,cuenta FROM registro WHERE client=? ORDER BY id DESC", (client,))]
        return resultado


def prospecto(rec, memory):
    """Los contactos entrantes siguen siendo privados aunque otra importación cambie source."""
    client = rec["client_id"]
    if propio(client):
        return rec
    origen = rec.get("lead_origin") if isinstance(rec.get("lead_origin"), dict) else {}
    fuentes = [rec.get("source"), origen.get("platform"), origen.get("source")]
    fuentes.extend(h.get("detail") for h in rec.get("history") or [] if isinstance(h, dict) and h.get("event") == "created")
    if any("whatsapp" in str(f).lower() or f == "chat" for f in fuentes):
        return None
    if (memory.get_conversation(client, rec["key"], limit=1)
            and not any(f in config.PRIVACIDAD_PROSPECCION for f in fuentes)):
        return None
    # Lista explícita: nunca copiar nuevas notas automáticas ni texto de historial.
    datos = {k: rec[k] for k in (
        "client_id", "key", "name", "company", "email", "phone", "domain", "role", "stage",
        "score", "channel", "source", "created", "updated", "segment", "income_range", "income_ok",
        "activity_category", "icp_reasons", "activity", "outreach", "tags", "lead_origin") if k in rec}
    datos["history"] = []
    return datos


def para_exportar(crm, memory):
    return [p for rec in crm.all_leads() if (p := prospecto(rec, memory))]


def vista(crm, memory, client):
    """Copia de lectura antes de buscar, paginar o contar. Nunca guardar esta copia."""
    filtrado = CRM()
    for rec in crm.list(client):
        visible = prospecto(rec, memory)
        if visible:
            filtrado.leads[filtrado._rid(client, rec["key"])] = visible
    return filtrado


class Funciones:
    """Limitar tanto el contexto del sandbox como la resolución de destinatarios.
    Las acciones válidas se persisten en el CRM original."""
    def __init__(self, crm, memory, client):
        self.crm = crm
        self.visibles = vista(crm, memory, client)

    def list(self, *args, **kwargs):
        return self.visibles.list(*args, **kwargs)

    def find_by_contact(self, *args, **kwargs):
        return self.visibles.find_by_contact(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self.crm, name)


def aviso(client, texto, problema=""):
    # Un aviso persistente fuera del panel sobreviviría a la revocación.
    if propio(client):
        return texto
    return config.PRIVACIDAD_AVISO.format(empresa=client, problema=problema).strip()


def bitacora(action, fields):
    client = fields.get("client") or fields.get("client_id")
    if propio(client) or (not client and action != "inbound_unmatched"):
        return fields
    return {k: v for k, v in fields.items()
            if (k == "reason" and isinstance(v, str) and v in config.PRIVACIDAD_MOTIVOS_SEGUROS)
            or k in {"ts", "client", "client_id", "status", "kind", "channel", "mode", "stage", "accion", "claves"}
            or (k not in {"lead", "phone", "chat", "contact", "sender"} and type(v) in (bool, int, float))}


def destino(client, receptor, mensaje):
    """El grupo o dueño del negocio recibe el detalle, salvo un destino de ASXUM."""
    if receptor.endswith("@g.us"):
        agencia = any(receptor == os.getenv(f"{c.upper()}_REVIEW_GROUP_ID", "").strip()
                      for c in config.PRIVACIDAD_PROPIOS)
    else:
        agencia = receptor == re.sub(r"\D", "", os.getenv("OWNER_WHATSAPP_TO", ""))
    return aviso(client, mensaje) if agencia else mensaje
