"""Cuestionario del negocio: cómo quiere que atienda su agente.

El negocio elige opciones; `config.CUESTIONARIO_AGENTE` dice qué instrucción significa cada una.
Se guardan las respuestas (perfil["cuestionario"]) y el texto se arma al responder, sin modelo:
cambiar una frase en config les llega a todos, y las reglas que el equipo escribe a mano
(`tone`, `instructions`) quedan aparte y mandan sobre estas.

Los precios y el WhatsApp de aviso ya tenían su lugar en el perfil (`quote_mode`,
`derivacion_whatsapp_dueno`): se leen y se guardan ahí, para no tener el dato dos veces.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List

from .client_data import effective_quote_mode
from .config import (CUESTIONARIO_AGENTE, CUESTIONARIO_AVISO_DIGITOS_MIN, CUESTIONARIO_INSTRUCCION_PASAR,
                     CUESTIONARIO_PROMESA_PATTERN, ONBOARDING_ORDER_PATTERNS, WHATSAPP_DIGITOS_MAX)

_PREGUNTAS = {p["clave"]: p for p in CUESTIONARIO_AGENTE}
_ORDENES = tuple(re.compile(p) for p in ONBOARDING_ORDER_PATTERNS)
_NOMBRE = re.compile(r"[^\W\d_]+(?:[ '.-]+[^\W\d_]+)*\.?")
_EN_PERFIL = ("precios", "avisar")


class CuestionarioError(ValueError):
    """Motivo que se puede mostrar al negocio."""


def _plano(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).lower()


def _es_orden(texto: str) -> bool:
    return any(o.search(_plano(texto)) for o in _ORDENES)


def promete_traspaso(respuesta: Any) -> bool:
    """El agente afirmó que sigue una persona. Ofrecerlo como pregunta no es prometerlo."""
    frases = re.findall(r"[^.!?\n]+[.!?]?", _plano(respuesta if isinstance(respuesta, str) else ""))
    return any(re.search(CUESTIONARIO_PROMESA_PATTERN, f) for f in frases if not f.endswith("?"))


def _guardado(perfil: Any) -> Dict[str, Any]:
    datos = perfil.get("cuestionario") if isinstance(perfil, dict) else None
    return datos if isinstance(datos, dict) else {}


def _instruccion(datos: Dict[str, Any], clave: str) -> str:
    return next((o[3] for o in _PREGUNTAS[clave]["opciones"] if o[0] == datos.get(clave)), "")


def _elegidas(datos: Dict[str, Any], clave: str) -> List[str]:
    valores = datos.get(clave) if isinstance(datos.get(clave), list) else []
    return [o[3] for o in _PREGUNTAS[clave]["opciones"] if o[0] in valores]


def nombre(perfil: Any) -> str:
    valor = _guardado(perfil).get("nombre")
    return valor if isinstance(valor, str) else ""


def tono(perfil: Any) -> str:
    return _instruccion(_guardado(perfil), "estilo")


def instrucciones(perfil: Any) -> str:
    """Lo que el agente debe hacer según las respuestas; "" si el negocio no ha respondido."""
    datos = _guardado(perfil)
    partes = [_instruccion(datos, k) for k in ("trato", "emojis", "objetivo")]
    pedir, derivar = _elegidas(datos, "datos"), _elegidas(datos, "derivar")
    if pedir:
        partes.append("Antes de pasar a un cliente interesado a una persona, averigua " + ", ".join(pedir) +
                      ". Pide un dato a la vez, solo los que falten, y no insistas si no quiere darlos.")
    if derivar:
        partes.append("Si el mensaje trata de " + "; ".join(derivar) + ": no lo resuelvas, usa intent handoff.")
    if isinstance(datos.get("evitar"), str) and datos["evitar"]:
        partes.append(f"No hables de estos temas; si preguntan por ellos, usa intent handoff: «{datos['evitar']}».")
    texto = " ".join(p for p in partes if p)
    return f"{texto} {CUESTIONARIO_INSTRUCCION_PASAR}" if texto else ""


def respondido(perfil: Any) -> bool:
    return bool(_guardado(perfil))


def respuestas(client: str, perfil: Dict[str, Any], nombre_actual: str = "") -> Dict[str, Any]:
    """Lo respondido, o la opción de partida de cada pregunta."""
    datos = _guardado(perfil)
    salida: Dict[str, Any] = {}
    for clave, p in _PREGUNTAS.items():
        valor = datos.get(clave)
        if p["tipo"] == "opcion":
            salida[clave] = valor if valor in [o[0] for o in p["opciones"]] else p["default"]
        elif p["tipo"] == "varias":
            salida[clave] = [o[0] for o in p["opciones"] if isinstance(valor, list) and o[0] in valor]
        else:
            salida[clave] = valor if isinstance(valor, str) else ""
    salida["nombre"] = salida["nombre"] or nombre_actual
    salida["precios"] = "no" if effective_quote_mode(client, perfil) == "manual" else "si"
    salida["avisar"] = str(perfil.get("derivacion_whatsapp_dueno") or "")
    return salida


def preguntas() -> List[Dict[str, Any]]:
    """Las preguntas para la pantalla, sin las instrucciones internas."""
    return [{**{k: v for k, v in p.items() if k not in ("opciones", "default")},
             "opciones": [{"valor": o[0], "etiqueta": o[1], "detalle": o[2]} for o in p.get("opciones", ())]}
            for p in CUESTIONARIO_AGENTE]


def _texto(p: Dict[str, Any], valor: Any) -> str:
    if not isinstance(valor, str):
        raise CuestionarioError(f"Revisa la respuesta de «{p['texto']}».")
    limpio = " ".join(valor.split())
    if len(limpio) > p["max"]:
        raise CuestionarioError(f"«{p['texto']}» admite hasta {p['max']} caracteres.")
    return limpio


def _telefono(valor: Any, propio: str) -> str:
    digitos = "".join(c for c in str(valor or "") if c.isdigit())
    if not digitos:
        if str(valor or "").strip():
            raise CuestionarioError("El WhatsApp de aviso no es un número válido.")
        return ""
    digitos = digitos.lstrip("0")
    if len(digitos) == 9 and digitos[0] == "9":     # celular chileno sin código de país
        digitos = "56" + digitos
    if not CUESTIONARIO_AVISO_DIGITOS_MIN <= len(digitos) <= WHATSAPP_DIGITOS_MAX:
        raise CuestionarioError("El WhatsApp de aviso debe llevar el código de país, por ejemplo 56 9 1234 5678.")
    if digitos == propio:
        raise CuestionarioError("El WhatsApp de aviso no puede ser el mismo que atiende el agente.")
    return digitos


def aplicar(client: str, perfil: Dict[str, Any], entrada: Dict[str, Any]) -> Dict[str, Any]:
    """El perfil con las respuestas nuevas. CuestionarioError si algo no sirve; no cambia el original."""
    datos: Dict[str, Any] = {}
    for clave, p in _PREGUNTAS.items():
        if clave in _EN_PERFIL:
            continue
        valor = entrada.get(clave)
        if p["tipo"] == "texto":
            datos[clave] = _texto(p, valor or "")
        elif p["tipo"] == "varias":
            validos = [o[0] for o in p["opciones"]]
            if not isinstance(valor, list) or any(v not in validos for v in valor):
                raise CuestionarioError(f"Revisa la respuesta de «{p['texto']}».")
            datos[clave] = [v for v in validos if v in valor]
        elif valor not in [o[0] for o in p["opciones"]]:
            raise CuestionarioError(f"Falta responder «{p['texto']}».")
        else:
            datos[clave] = valor
    if datos["nombre"] and (not _NOMBRE.fullmatch(datos["nombre"]) or _es_orden(datos["nombre"])):
        raise CuestionarioError("El nombre del agente lleva solo letras y espacios.")
    if _es_orden(datos["evitar"]) or re.search(r"[«»<>{}\[\]]", datos["evitar"]):
        raise CuestionarioError("En los temas a evitar, escribe solo los temas. Por ejemplo: política, competencia.")
    precios = entrada.get("precios")
    if precios not in ("si", "no"):
        raise CuestionarioError("Falta responder si puede decir tus precios.")
    propio = "".join(c for c in str(perfil.get("whatsapp_number") or "") if c.isdigit())
    nuevo = {**perfil, "cuestionario": datos}
    # Solo si cambia de idea: «sí» no debe rebajar un modo automático que dejó el equipo.
    if (effective_quote_mode(client, perfil) == "manual") != (precios == "no"):
        if precios == "no":
            datos["modo_previo"] = effective_quote_mode(client, perfil)
        nuevo["quote_mode"] = "manual" if precios == "no" else _guardado(perfil).get("modo_previo") or "precios"
    elif precios == "no" and _guardado(perfil).get("modo_previo"):
        datos["modo_previo"] = _guardado(perfil)["modo_previo"]
    aviso = _telefono(entrada.get("avisar"), propio)
    nuevo.pop("derivacion_whatsapp_dueno", None)
    if aviso:
        nuevo["derivacion_whatsapp_dueno"] = aviso
    return nuevo
