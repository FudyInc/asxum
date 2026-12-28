"""Qué agente corrió, con qué motor, cuánto tardó y cómo le fue.

`Zero.dispatch` ya dejaba constancia de agente/estado/notas, pero no de tiempo ni de
motor — así que no había forma de responder preguntas básicas sin adivinar: ¿está
haciendo algo el sistema ahora mismo?, ¿por qué esa respuesta demoró?, ¿está entrando el
respaldo pagado sin que nadie lo pida?

Deliberadamente chico:

- **Anillo acotado.** Se guardan los últimos `MAX_EVENTOS` y nada más. Un registro que
  crece sin límite se convierte en un archivo de cientos de MB que nadie mira y que
  algún día llena el disco de la máquina que corre producción.
- **Sin texto de mensajes.** Se guarda el TAMAÑO de la entrada y la salida, nunca su
  contenido: acá pasan mensajes de leads reales, y un log con datos personales es un
  problema legal esperando, no una métrica.
- **Nunca rompe lo que mide.** Cualquier fallo al registrar se traga: la telemetría es
  secundaria frente a responderle a un lead.
- **Caracteres, no tokens.** Contar tokens de verdad exige el tokenizador del modelo;
  para "esta llamada fue 10x más grande que aquella" los caracteres alcanzan, y no
  mienten sobre su precisión (~4 caracteres por token en español, como referencia).
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

MAX_EVENTOS = 200

_lock = threading.Lock()
_eventos: List[Dict[str, Any]] = []
# Qué versión del archivo está en memoria: (ruta, fecha de modificación). El servidor y la
# prueba nocturna escriben el mismo archivo: si cambió, se relee, o uno borraría lo que
# anotó el otro. En los tests, `reset` la deja al día para no traer eventos de la máquina.
_version: Optional[tuple] = None

_prueba: contextvars.ContextVar = contextvars.ContextVar("telemetria_prueba", default=False)

# Causa de un error, en códigos. Nunca se guarda el texto del fallo: puede citar un mensaje.
_MOTIVOS = (
    ("saldo", ("credit balance",)),
    ("limite", (r"\b429\b", "too many requests", "rate limit")),
    ("conexion", ("unreachable", "connection", "refused", "timed out", "timeout",
                  "overloaded", r"error(?: code:)? 5\d\d\b")),
    ("respuesta", ("json", "respuesta")),
)


@contextlib.contextmanager
def en_prueba():
    """Lo que corra dentro queda marcado como prueba, no como atención a un cliente."""
    token = _prueba.set(True)
    try:
        yield
    finally:
        _prueba.reset(token)


def motivo_de(notas: Any) -> str:
    """Código de la causa de un error a partir de sus notas; "otro" si no se reconoce."""
    texto = str(notas or "").lower()
    return next((codigo for codigo, marcas in _MOTIVOS if any(re.search(m, texto) for m in marcas)), "otro")


def _ruta() -> Path:
    return Path(os.environ.get("AGENT_TELEMETRY_PATH") or "agent_activity.json")


def _version_en_disco() -> Optional[tuple]:
    try:
        ruta = _ruta()
        return str(ruta), ruta.stat().st_mtime_ns if ruta.exists() else 0
    except OSError:
        return None


def _cargar() -> None:
    """Relee lo guardado solo si el archivo cambió. Uno corrupto se ignora (esto es
    telemetría: perderla no puede romper el arranque del backend)."""
    global _version
    actual = _version_en_disco()
    if actual is None or actual == _version:
        return
    otra_ruta = _version is not None and _version[0] != actual[0]
    _version = actual
    if otra_ruta:
        return   # solo ocurre en los tests: no mezclar con otro archivo
    try:
        datos = json.loads(_ruta().read_text(encoding="utf-8"))
        if isinstance(datos, list):
            _eventos[:] = datos[-MAX_EVENTOS:]
    except Exception:   # noqa: BLE001
        pass


def _guardar() -> None:
    """Reemplaza el archivo de una vez: el otro proceso nunca lo lee a medio escribir."""
    ruta = _ruta()
    if ruta.exists() and not ruta.is_file():
        return   # /dev/null en los tests
    temporal = ruta.with_name(f"{ruta.name}.{os.getpid()}.tmp")
    try:
        temporal.write_text(json.dumps(_eventos, ensure_ascii=False), encoding="utf-8")
        os.replace(temporal, ruta)
    finally:
        temporal.unlink(missing_ok=True)


def registrar(agent: str, *, status: str, ms: float, engine: str = "",
              client_id: str = "", task_id: str = "",
              in_chars: int = 0, out_chars: int = 0,
              motivo: str = "", persistir: bool = True) -> Dict[str, Any]:
    """Anota una corrida de agente y devuelve el evento. Nunca levanta."""
    global _version
    evento = {
        "ts": time.time(),
        "agent": agent,
        "status": status,
        "ms": round(float(ms), 1),
        "engine": engine,
        "client_id": client_id,
        "task_id": task_id,
        "in_chars": int(in_chars),
        "out_chars": int(out_chars),
    }
    if motivo:
        evento["motivo"] = motivo
    if _prueba.get():
        evento["prueba"] = True
    try:
        with _lock:
            _cargar()
            _eventos.append(evento)
            del _eventos[:-MAX_EVENTOS]     # el anillo: solo los últimos
            if persistir:
                try:
                    _guardar()
                    _version = _version_en_disco()
                except Exception:   # noqa: BLE001 — disco lleno / permisos
                    pass
    except Exception:   # noqa: BLE001
        pass
    return evento


def eventos(limit: int = 50, agent: Optional[str] = None,
            pruebas: bool = True) -> List[Dict[str, Any]]:
    """Los más recientes primero. `pruebas=False` deja solo la operación."""
    with _lock:
        _cargar()
        datos = list(_eventos)
    if agent:
        datos = [e for e in datos if e.get("agent") == agent]
    if not pruebas:
        datos = [e for e in datos if not e.get("prueba")]
    return list(reversed(datos))[:max(0, limit)]


def resumen() -> Dict[str, Any]:
    """Una línea por agente: cuántas corridas, cuántos errores, mediana de duración.

    Mediana y no promedio: una sola corrida lenta (el modelo cargándose en VRAM) mueve
    el promedio lo suficiente como para hacerlo inútil. Las pruebas no cuentan.
    """
    with _lock:
        _cargar()
        datos = [e for e in _eventos if not e.get("prueba")]

    por_agente: Dict[str, Dict[str, Any]] = {}
    for e in datos:
        fila = por_agente.setdefault(e.get("agent") or "?", {
            "agent": e.get("agent") or "?", "corridas": 0, "errores": 0,
            "engines": set(), "ultimo": 0.0, "_ms": [],
        })
        fila["corridas"] += 1
        fila["errores"] += 1 if e.get("status") == "error" else 0
        fila["ultimo"] = max(fila["ultimo"], float(e.get("ts") or 0))
        fila["_ms"].append(float(e.get("ms") or 0))
        if e.get("engine"):
            fila["engines"].add(e["engine"])

    salida = []
    for fila in por_agente.values():
        ms = sorted(fila.pop("_ms"))
        fila["ms_mediana"] = round(ms[len(ms) // 2], 1) if ms else 0.0
        fila["ms_max"] = round(ms[-1], 1) if ms else 0.0
        fila["engines"] = sorted(fila["engines"])
        salida.append(fila)
    salida.sort(key=lambda f: f["ultimo"], reverse=True)
    return {"agentes": salida, "eventos": len(datos), "max_eventos": MAX_EVENTOS}


def reset() -> None:
    """Limpia el registro y corta la relectura del disco. Para los tests; en producción
    no se usa. Sin poner `_version` al día, el siguiente registro volvería a traerse los
    eventos del archivo real y el test mediría la máquina, no su propio caso."""
    global _version
    with _lock:
        _eventos.clear()
        _version = _version_en_disco()
