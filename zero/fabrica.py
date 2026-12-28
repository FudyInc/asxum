"""Plantilla de fábrica: datos de producto y fórmulas para quien vende lo de una misma fábrica.

Un negocio con plantilla hereda QUÉ es cada producto y CÓMO se calcula cuántas piezas lleva.
No hereda nada de cómo atiende otro negocio: precios, banco, horarios, despacho, tono y reglas
son de cada uno (config.PLANTILLAS_FABRICA lo explica).

El modelo no calcula: el código lee del chat producto, medidas y forma, aplica las mismas
fórmulas que usa PoolEdge (`losetas_calculo`, `paver_pieces`) y le entrega el resultado. Si
falta un dato, le dice cuál; si el caso no tiene fórmula, que pase a una persona.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from . import config
from .customer_text import normalize
from .losetas_budget import paver_pieces
from .losetas_calculo import calcular_bordes
from .losetas_polls import _PAVER_AREA, _PAVER_MODELS
from .pool_border import normalize_pool_border_terms, pool_dimensions
from .whatsapp_context import select_knowledge

_NOMBRES = {
    "borde-recto-nariz-50x50": "bordes rectos con nariz 50x50",
    "borde-ballena-50x40": "bordes ballena 50x40",
    "borde-ballena-nariz-50x50": "bordes ballena con nariz 50x50",
    "esquina-piscina-50x50": "esquinas 50x50",
    "esquina-borde-ballena-50x40": "esquinas de borde ballena 50x40",
    "esquina-ballena-nariz-50x50": "esquinas de borde ballena con nariz 50x50",
    config.LOSETASCHILE_PRICE_ID_CURVA: "bordes ballena curvos 23x40",
    config.LOSETASCHILE_PRICE_ID_CONTRAESQUINA: "contraesquinas de borde ballena",
    config.LOSETASCHILE_PRICE_ID_EXTENSION: "extensiones 50x50",
}
_BALLENA = re.compile(r"\bballena\b", re.I)
_CON_NARIZ = re.compile(r"(?<!sin )\bnariz\b|\b50\s*[x×]\s*50\b", re.I)
_RECTO = re.compile(r"\bbordes?\s+(?:el\s+)?rectos?\b|\brompeolas\b|\bel\s+recto\b|\bnariz\b", re.I)
_SOLO_RECTO = re.compile(r"^\W*(?:el\s+)?recto\W*$", re.I)
_BORDE = re.compile(r"\bbordes?\b|\bballena\b|\brompeolas\b|\bpiscinas?\b", re.I)
_PASTELON = re.compile(r"\bpastel[oó]n(?:es)?\b|\bdeck\b|\bpatio\b", re.I)
_EXTENSION = re.compile(r"\bextensi[oó]n(?:es)?\b|\bcorridas?\b", re.I)
_CORRIDAS = re.compile(r"\b([1-3]|una|dos|tres)\s+corridas?\b", re.I)
_NUMERO = {"una": 1, "dos": 2, "tres": 3}
_OTRA_FORMA = re.compile(r"\b(?:ovalad[ao]|circular|redond[ao]|irregular|(?:en|de|tipo)\s+l)\b", re.I)
_ROMANA_NO_ES_FORMA = re.compile(
    r"\bno\s+(?:es\s+)?(?:una\s+)?romana|\b(?:plaza|calle|avenida|av|villa|pasaje|poblaci[oó]n)\.?\s+romana", re.I)
_SIMPLE = re.compile(r"\bsimple\b|\b(?:sin|no\s+tiene)\s+escal\w+", re.I)
_ESCALA = re.compile(r"\bescal(?:a|era|eras|inata|ones)\b", re.I)
_SI = re.compile(r"^\W*(?:s[ií]+|sip|claro|correcto|as[ií]\s+es)\b", re.I)
# Cantidades de piezas en una respuesta: «36 bordes», «4 esquinas», «180 pastelones».
_PIEZAS = re.compile(r"(?<![\d.,x×])(\d{1,5})\s+(?:\w+\s+){0,1}?(?:bordes?|esquinas?|contraesquinas?|curv[ao]s?|"
                     r"extensi[oó]n(?:es)?|pastelones|pastel[oó]n|piezas?|unidades|losetas?|palmetas?)\b", re.I)


def plantilla(memory: Any, client_id: str) -> str:
    """Id de la plantilla del negocio, o "" si no tiene (o si la guardada ya no existe)."""
    valor = (memory.clients.get(client_id) or {}).get("plantilla_fabrica") if client_id else None
    return valor if isinstance(valor, str) and valor in config.PLANTILLAS_FABRICA else ""


def asignar(memory: Any, client_id: str, nombre: str) -> None:
    """ValueError si la plantilla no existe. "" la quita. PoolEdge ya tiene lo suyo en código."""
    if nombre and nombre not in config.PLANTILLAS_FABRICA:
        raise ValueError("Esa plantilla no existe.")
    if client_id in config.ONBOARDING_LOCKED_CLIENTS:
        raise ValueError("Este negocio tiene sus propios datos de fábrica.")
    datos = memory.clients.setdefault(client_id, {})
    if nombre:
        datos["plantilla_fabrica"] = nombre
    else:
        datos.pop("plantilla_fabrica", None)


def opciones() -> List[Dict[str, str]]:
    return [{"id": k, "nombre": v["nombre"]} for k, v in config.PLANTILLAS_FABRICA.items()]


# --- leer el pedido del chat --------------------------------------------------------

def _modelo_borde(textos: List[str]) -> Optional[str]:
    """El último modelo que nombró el cliente; None si nombra dos a la vez o ninguno."""
    for t in textos:
        ballena = bool(_BALLENA.search(t))
        recto = bool(_RECTO.search(re.sub(r"\bballena\b[^,;.?!]*", " ", t, flags=re.I)) or _SOLO_RECTO.match(t))
        if ballena and recto:
            return None
        if ballena:
            return "Borde ballena nariz 50x50" if _CON_NARIZ.search(t) else "Borde ballena 50x40"
        if recto:
            return "Borde recto con nariz 50x50"
    return None


def _forma(turnos: List[Dict[str, Any]], textos: List[str]) -> Tuple[Optional[str], str]:
    """(forma, motivo para una persona). (None, "") si todavía no se sabe."""
    for i in range(len(turnos) - 1, -1, -1):
        if turnos[i]["role"] != "lead":
            continue
        t = turnos[i]["text"]
        if re.search(r"\bno\s+(?:es\s+)?rectangular\b", t, re.I):
            return None, ""
        if _OTRA_FORMA.search(t):
            return None, "la forma de la piscina hay que verla en una foto"
        if re.search(r"\bri[ñn][oó]n\b", t, re.I):
            return "riñon", ""
        if re.search(r"\bromanas?\b", t, re.I) and not _ROMANA_NO_ES_FORMA.search(t):
            if any(_SIMPLE.search(x) for x in textos):
                return "romana simple", ""
            return ("romana", "") if any(_ESCALA.search(x) for x in textos) else (None, "romana")
        if re.search(r"\brectangular(?:es)?\b|\brect[aá]ngulo\b", t, re.I):
            return "rectangular", ""
        previo = turnos[i - 1] if i else None
        if (previo and previo["role"] == "agent" and _SI.match(t) and
                re.search(r"\brectangular\s*\?", previo["text"], re.I) and
                not re.search(r"\bromana\b", previo["text"], re.I)):
            return "rectangular", ""
    return None, ""


def _bordes(turnos: List[Dict[str, Any]], textos: List[str]) -> Dict[str, Any]:
    medidas, pregunta = pool_dimensions(textos)
    modelo = _modelo_borde(textos)
    forma, motivo = _forma(turnos, textos)
    if motivo and motivo != "romana":
        return {"motivo": motivo}
    falta = []
    if medidas is None:
        falta.append("si las medidas de la piscina están en metros" if pregunta
                     else "largo y ancho de la piscina en metros")
    if forma is None:
        falta.append("si la piscina romana tiene escala o solo un extremo redondeado" if motivo
                     else "si la piscina es rectangular, romana o riñón")
    if modelo is None:
        falta.append("modelo de borde (recto con nariz, ballena o ballena con nariz)")
    if falta:
        return {"falta": falta}
    corridas = next((_NUMERO.get(m.group(1).lower()) or int(m.group(1))
                     for m in map(_CORRIDAS.search, textos) if m), 0)
    calculo = calcular_bordes(modelo=modelo, forma=forma, largo_m=medidas[0], ancho_m=medidas[1],
                              corridas_extension=corridas)
    if calculo is None:
        return {"motivo": "esa combinación de forma, medidas y modelo la revisa el equipo"}
    nota = ""
    if not corridas and any(_EXTENSION.search(t) for t in textos):
        nota = " No incluye la extensión: falta saber cuántas corridas quiere."
    return {"lineas": [(linea["qty"], _NOMBRES[linea["id"]]) for linea in calculo["lineas"]], "nota": nota}


def _pastelones(textos: List[str]) -> Dict[str, Any]:
    ids = {**config.LOSETASCHILE_PAVER_PRICE_IDS, "40x40": config.LOSETASCHILE_PAVER_PRICE_ID,
           "50x50": config.LOSETASCHILE_PRICE_ID_PASTELON_50}
    modelo = next((nombre for t in textos for nombre, patron in _PAVER_MODELS if patron.search(t)), None)
    area = next((m.group(1) for m in map(_PAVER_AREA.search, textos) if m), None)
    if area is None:
        lados, _ = pool_dimensions([t for t in textos if not re.search(r"\bpiscinas?\b", t, re.I)])
        area = lados[0] * lados[1] if lados else None
    falta = []
    if area is None:
        falta.append("cuántos m² quiere cubrir")
    if modelo is None:
        falta.append("modelo de pastelón")
    if falta:
        return {"falta": falta}
    price_id = ids.get(modelo, "")
    if price_id == "pastelon-liso-50x50":       # misma medida que el corrugado
        price_id = config.LOSETASCHILE_PRICE_ID_PASTELON_50
    piezas = paver_pieces(area, price_id)
    if not piezas:
        return {"motivo": "ese pastelón o superficie lo revisa el equipo"}
    return {"lineas": [(piezas, f"pastelones {modelo.replace('×', 'x')}")], "nota": ""}


def calcular(message: str, history: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """{"lineas": [(cantidad, nombre)], "nota"} · {"falta": [...]} · {"motivo": str} · {} si
    el chat no habla de un pedido de esta fábrica."""
    turnos = [{"role": t.get("role"), "text": normalize(normalize_pool_border_terms(str(t.get("text") or "")))}
              for t in [*(history or [])[-config.FABRICA_TURNOS:], {"role": "lead", "text": message}]]
    textos = [t["text"] for t in reversed(turnos) if t["role"] == "lead"]    # el último primero
    for t in textos:                    # manda el último producto del que habló
        borde, pastelon = bool(_BORDE.search(t)), bool(_PASTELON.search(t) or _PAVER_AREA.search(t))
        if pastelon and not re.search(r"\bbordes?\b", t, re.I):
            return _pastelones(textos)
        if borde:
            return _bordes(turnos, textos)
    return {}


def cantidades_ajenas(respuesta: str, calculo: Dict[str, Any], message: str,
                      history: Optional[List[Dict[str, Any]]]) -> List[str]:
    """Cantidades de piezas que la respuesta afirma y nadie calculó. Valen las del sistema,
    el rendimiento por m² de la fábrica y las que escribió el cliente."""
    dichas: Set[str] = set(re.findall(r"\d+", " ".join(
        [message or "", *(str(t.get("text") or "") for t in (history or [])[-config.FABRICA_TURNOS:]
                          if t.get("role") == "lead")])))
    validas = dichas | {str(q) for q, _ in calculo.get("lineas", [])} | {"1"}
    if re.search(r"m²|m2|metro cuadrado", respuesta or "", re.I):
        validas |= {str(n) for n in config.LOSETASCHILE_PAVER_PIECES_PER_M2.values()}
    return [n for n in _PIEZAS.findall(respuesta or "") if n not in validas]


def contexto(memory: Any, client_id: str, message: str,
             history: Optional[List[Dict[str, Any]]]) -> Optional[Dict[str, Any]]:
    """Lo que el agente recibe de la plantilla: {"ficha", "instrucciones", "calculo"}; None sin ella."""
    nombre = plantilla(memory, client_id)
    if not nombre:
        return None
    calculo = calcular(message, history)
    texto = config.FABRICA_INSTRUCCION
    if calculo.get("lineas"):
        texto += config.FABRICA_CON_CALCULO.format(
            detalle=", ".join(f"{q} {n}" for q, n in calculo["lineas"]), nota=calculo["nota"])
    elif calculo.get("falta"):
        texto += config.FABRICA_FALTA.format(falta="; ".join(calculo["falta"]))
    elif calculo.get("motivo"):
        texto += config.FABRICA_A_PERSONA.format(motivo=calculo["motivo"])
    return {"ficha": select_knowledge(config.PLANTILLAS_FABRICA[nombre]["ficha"], message,
                                      max_chars=config.FABRICA_FICHA_MAX_CHARS),
            "instrucciones": texto, "calculo": calculo}
