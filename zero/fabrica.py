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
from .losetas_polls import _BARE_AREA, _PAVER_AREA, _PAVER_MODELS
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
_OTRA_FORMA = re.compile(r"\b(?:ovalad[ao]|circular|redond[ao]|irregular)\b|"
                         r"\b(?:en|de|tipo)\s+l\b(?=\s*(?:[^\w\s]|\d|$|(?:de|con|y|que|mide)\b))", re.I)
_ROMANA_NO_ES_FORMA = re.compile(
    r"\bno\s+(?:es\s+)?(?:una\s+)?romana|\b(?:plaza|calle|avenida|av|villa|pasaje|poblaci[oó]n)\.?\s+romana", re.I)
_SIMPLE = re.compile(r"\bsimple\b|\b(?:sin|no\s+tiene)\s+escal\w+", re.I)
_ESCALA = re.compile(r"\bescal(?:a|era|eras|inata|ones)\b", re.I)
_SI = re.compile(r"^\W*(?:s[ií]+|sip|claro|correcto|as[ií]\s+es)\b", re.I)
_PALABRA_MODELO = (r"(?:ballenas?|rectos?|rompeolas|nariz|laja(?:\s+espa[nñ]ola)?|ladrillo(?:\s+cruzado)?|"
                   r"sol(?:\s+r[uú]stico)?|adoqu[ií]n(?:es)?|gregoriano|flor\s+de\s+li[sz]|corrugados?|lisos?|"
                   r"deck|durmientes?|extensi[oó]n(?:es)?|corridas?)")
_NIEGA = (r"\b(?:no|sin|ni|tampoco|en\s+vez\s+de|en\s+lugar\s+de)\s+(?:(?:me|lo|la|los|las|se|van?|es|son|una?|el|de|del|"
          r"con|quiero|quer[ií]a|quisiera|necesito|busco|gustan?|interesan?|sirven?|uso|tipo|modelo|color)\s+)*")
# «no quiero el borde ballena», «sin extensión», «ballena no.»: lo rechazado no es el pedido.
_NEGADO = re.compile(_NIEGA + r"(?:(?:bordes?|pastel[oó]n(?:es)?|modelo|de|con|el|la)\s+)*" + _PALABRA_MODELO + r"\b|\b" +
                     _PALABRA_MODELO + r"\s+no\b(?=\s*(?:[.,;!]|$))", re.I)
_YA_TIENE = r"|\bya\s+(?:tengo|tiene|tenemos|compr[eé]|puse|instal[eé])\s+(?:(?:los?|el|mis?|unos)\s+)?"
_SIN_BORDE = re.compile(_NIEGA + r"bordes?\b" + _YA_TIENE + r"bordes?\b", re.I)
_SIN_PASTELON = re.compile(_NIEGA + r"pastel[oó]n(?:es)?\b" + _YA_TIENE + r"pastel[oó]n(?:es)?\b", re.I)
# La fórmula es para una piscina completa: un lado, unas piezas de reposición o varias piscinas, no.
_PARCIAL = re.compile(
    r"\b[1-3]\s+(?:de\s+los\s+)?(?:lados?|costados?|orillas?|extremos?)\b|\bun\s+(?:solo\s+)?(?:lado|costado)\b|"
    r"\b(?:solo|solamente|cambiar|reponer|reemplazar|faltan?|rompi\w*|quebr\w*|trizad\w*)\b[^.;]{0,25}?"
    r"\b(?:\d+|algunos|unos|un)\s+bordes?\b|"
    r"\bsolo\b[^.;]{0,20}\b(?:lados?|costados?|orillas?|largos?|anchos?|frente)\b", re.I)
_VARIAS_PISCINAS = re.compile(r"\b(?:[2-9]|\d{2,}|varias)\s+piscinas\b|\bpiscinas?\b[^.;]{0,40}\by\s+otra\b", re.I)
_LADO = re.compile(r"\b(?:largo|ancho)\b[^\d.;]{0,12}(\d{1,2}(?:[.,]\d{1,2})?)\b(?!\s*(?:x|×|por|cm)\b)|"
                   r"(?<![\d.,x×])\b(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:m(?:ts?|etros?)?\.?\s*)?(?:de\s+)?(?:largo|ancho)\b", re.I)
_SIN_FORMA = re.compile(r"\bno\s+(?:es\s+)?(?:una\s+)?(?:piscina\s+)?(?:ovalad[ao]|circular|redond[ao]|irregular|"
                        r"(?:en|de|tipo)\s+l\b)", re.I)
_DURMIENTE = re.compile(r"\bdurmientes?\b", re.I)
_PAR = re.compile(r"(?<![\d.,])(\d{1,4}(?:[.,]\d{1,2})?)\s*(?:m(?:ts?|etros?)?\.?\s*)?(?:x|×|por)\s*"
                  r"(\d{1,4}(?:[.,]\d{1,2})?)(?:\s*(?:x|×|por)\s*\d+(?:[.,]\d+)?)?(?:\s*cm\b)?", re.I)
# Medidas de pieza que vende la fábrica, en cm: nunca son la piscina ni la superficie.
_PIEZA_CM = {(40, 40), (50, 50), (40, 50), (23, 40), (16, 40)}
_OTRO_LUGAR = re.compile(r"\b(?:patio|terraza|terreno|sitio|jard[ií]n|casa|quincho|parcela)\b", re.I)
_CUBRE = re.compile(r"\bpastel[oó]n(?:es)?\b|\bdeck\b|\bcubrir\b|\bsuperficie\b", re.I)
_PREGUNTA_AREA = re.compile(r"m²|\bm2\b|metros?\s+cuadrados?|superficie|cubrir", re.I)

# Cantidades de piezas en una respuesta: «36 bordes», «50 de los bordes», «Bordes: 50», «son 52 en total».
_PIEZA = (r"(?:contraesquinas?|esquinas?|bordes?|curv[ao]s?|extensi[oó]n(?:es)?|pastel[oó]n(?:es)?|piezas?|unidades|"
          r"losetas?|palmetas?|baldosas?|lozas?|cer[aá]micas?|ballenas?|rectos?|lajas?)")
_NO_CUENTA = r"(?!(?:cm|mm|m|mts?|metros?|kg|kilos?|d[ií]as?|horas?|modelos?|tipos?|colores|medidas|opciones)\b)"
_FIN = r"(?=\s*(?:en\s+total\b|[;!?)]|[.,](?!\d)|y\b|$))"
_PIEZAS = (
    re.compile(r"(?<![\d.,$])(\d{1,5})\s+(?:de\s+)?(?:(?:los|las|esos|esas)\s+)?(?:" + _NO_CUENTA + r"\w+\s+)?(" +
               _PIEZA + r")\b", re.I),
    re.compile(r"\b(?P<pieza>" + _PIEZA + r")(?:\s+\w+){0,3}\s*[:=]\s*(\d{1,5})" + _FIN, re.I),
)
_TOTAL = re.compile(r"\b(?:unos|unas|aprox\w*|son|ser[ií]an|necesitar?[ií]?a?|llevar?[ií]?a?|total(?:\s+de)?\s*:?)\s+(\d{1,4})" + _FIN, re.I)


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

def _sin_negados(t: str) -> str:
    return _NEGADO.sub(" ", t)


def _es_pieza(m: "re.Match[str]") -> bool:
    lados = sorted(float(v.replace(",", ".")) for v in m.groups())
    return tuple(lados) in _PIEZA_CM


def _medidas(textos: List[str]) -> Tuple[Optional[Tuple[Any, Any]], str]:
    """(lados, pregunta) del último mensaje con medidas, sin contar las de las piezas. Si ese
    mensaje trae dos medidas distintas no se elige ninguna: se pregunta."""
    for t in textos:
        pares = [m for m in _PAR.finditer(t) if not _es_pieza(m)]
        # «8 de largo y 4 de ancho», o la corrección de un solo lado: «no, el largo es 9».
        sueltos = [a or b for a, b in _LADO.findall(_PAR.sub(" ; ", t)) if float((a or b).replace(",", ".")) < 16]
        if not pares:
            if len(sueltos) == 2:
                return pool_dimensions([" x ".join(sueltos)])
            if sueltos:
                return None, ""
            continue
        if any(x not in g for x in sueltos for g in [pares[-1].groups()]):
            return None, "varias"
        if len({m.groups() for m in pares}) > 1:
            return None, "varias"
        m = pares[0]        # solo el par: lo demás del mensaje no puede hacerlo pasar por otra cosa
        unidad = re.match(r"\s*(?:cm|cent[ií]metros?|m(?:ts?|trs?|etros?)?|pies?|ft|pulgadas?)\b", t[m.end():], re.I)
        cm = " cm" if m.group().lower().endswith("cm") else unidad.group() if unidad else ""
        lados, pregunta = pool_dimensions([f"{m.group(1)} x {m.group(2)}{cm}"])
        if lados or pregunta:
            return lados, pregunta
    return None, ""


def _modelo_borde(textos: List[str]) -> Optional[str]:
    """El último modelo que nombró el cliente; None si nombra dos a la vez, si solo descarta o si
    no nombra ninguno."""
    for original in textos:
        t = _sin_negados(original)
        ballena = bool(_BALLENA.search(t))
        recto = bool(_RECTO.search(re.sub(r"\bballena\b[^,;.?!]*", " ", t, flags=re.I)) or _SOLO_RECTO.match(t))
        if ballena and (recto or re.search(r"\bo\s+(?:el\s+|borde\s+)*recto\b|\brecto\s+o\b", t, re.I)):
            return None
        if ballena:
            return "Borde ballena nariz 50x50" if _CON_NARIZ.search(t) else "Borde ballena 50x40"
        if recto:
            return "Borde recto con nariz 50x50"
        if any(re.search(r"ballena|recto|rompeolas", m.group(), re.I) for m in _NEGADO.finditer(original)):
            return None
    return None


def _forma(turnos: List[Dict[str, Any]], textos: List[str]) -> Tuple[Optional[str], str]:
    """(forma, motivo para una persona). (None, "") si todavía no se sabe."""
    for i in range(len(turnos) - 1, -1, -1):
        if turnos[i]["role"] != "lead":
            continue
        t = _SIN_FORMA.sub(" ", turnos[i]["text"])
        t, no_rectangular = re.subn(r"\bno\s+(?:es\s+)?rectangular\b", " ", t, flags=re.I)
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
        if no_rectangular:
            return None, ""
        previo = turnos[i - 1] if i else None
        if (previo and previo["role"] == "agent" and _SI.match(t) and
                re.search(r"\brectangular\s*\?", previo["text"], re.I) and
                not re.search(r"\bromana\b", previo["text"], re.I)):
            return "rectangular", ""
    return None, ""


def _bordes(turnos: List[Dict[str, Any]], textos: List[str]) -> Dict[str, Any]:
    if any(_PARCIAL.search(t) for t in textos):
        return {"motivo": "es un pedido parcial, no la piscina completa"}
    if any(_VARIAS_PISCINAS.search(t) for t in textos):
        return {"motivo": "son varias piscinas"}
    medidas, pregunta = _medidas([t for t in textos if re.search(r"\bpiscinas?\b", t, re.I) or
                                  not (_OTRO_LUGAR.search(t) or _CUBRE.search(t))])
    modelo = _modelo_borde(textos)
    forma, motivo = _forma(turnos, textos)
    if motivo and motivo != "romana":
        return {"motivo": motivo}
    falta = []
    if medidas is None:
        falta.append("cuál es el largo y ancho de la piscina, porque dio más de una medida" if pregunta == "varias"
                     else "si las medidas de la piscina están en metros" if pregunta
                     else "largo y ancho de la piscina en metros")
    if forma is None:
        falta.append("si la piscina romana tiene escala o solo un extremo redondeado" if motivo
                     else "si la piscina es rectangular, romana o riñón")
    if modelo is None:
        falta.append("modelo de borde (recto con nariz, ballena o ballena con nariz)")
    if falta:
        return {"falta": falta}
    extension = next((t for t in textos if _EXTENSION.search(t)), "")    # manda lo último que dijo
    pedida = _EXTENSION.search(_sin_negados(extension))
    m = next((m for m in map(_CORRIDAS.search, textos) if m), None) if pedida else None
    corridas = (_NUMERO.get(m.group(1).lower()) or int(m.group(1))) if m else 0
    calculo = calcular_bordes(modelo=modelo, forma=forma, largo_m=medidas[0], ancho_m=medidas[1],
                              corridas_extension=corridas)
    if calculo is None:
        return {"motivo": "esa combinación de forma, medidas y modelo la revisa el equipo"}
    nota = ""
    if pedida and not corridas:
        nota = " No incluye la extensión: falta saber cuántas corridas quiere."
    return {"lineas": [(linea["qty"], _NOMBRES[linea["id"]]) for linea in calculo["lineas"]], "nota": nota}


def _modelo_pastelon(textos: List[str]) -> Optional[str]:
    """El último que nombró; None si nombra varios o solo descarta."""
    for original in textos:
        t = _sin_negados(original)
        nombres = [n for n, patron in _PAVER_MODELS if patron.search(t)]
        propios = [n for n in nombres if n not in ("40x40", "50x50")] or nombres
        if "Sol rústico" in propios and "Sol" in propios:
            propios.remove("Sol")
        if propios:
            return propios[0] if len(propios) == 1 else None
        if any(p.search(m.group()) for m in _NEGADO.finditer(original) for _, p in _PAVER_MODELS):
            return None
    return None


def _superficie(turnos: List[Dict[str, Any]]) -> Any:
    """Los m² a cubrir. Un «8x4» dicho hablando de la piscina es la piscina, no una superficie."""
    de_piscina = any(re.search(r"\bpiscinas?\b|\bbordes?\b", t["text"], re.I) for t in turnos)
    for i in range(len(turnos) - 1, -1, -1):
        t = turnos[i]["text"]
        if turnos[i]["role"] != "lead":
            continue
        areas = {m.group(1) for m in _PAVER_AREA.finditer(t)
                 if not re.search(r"\bpiscina\b[^,;.]{0,25}$", t[:m.start()], re.I)}
        if areas:
            return areas.pop() if len(areas) == 1 else None
        previo = turnos[i - 1]["text"] if i and turnos[i - 1]["role"] == "agent" else ""
        preguntada = "?" in previo and _PREGUNTA_AREA.search(previo)
        solo = _BARE_AREA.fullmatch(t.strip())
        if preguntada and solo:
            return solo.group(1)
        if re.search(r"\bpiscinas?\b|\balrededor\b", t, re.I):
            continue
        if not de_piscina or preguntada or _OTRO_LUGAR.search(t) or _CUBRE.search(t):
            lados, pregunta = _medidas([t])
            if lados or pregunta:
                return lados[0] * lados[1] if lados else None
    return None


def _pastelones(turnos: List[Dict[str, Any]], textos: List[str]) -> Dict[str, Any]:
    ids = {**config.LOSETASCHILE_PAVER_PRICE_IDS, "40x40": config.LOSETASCHILE_PAVER_PRICE_ID,
           "50x50": config.LOSETASCHILE_PRICE_ID_PASTELON_50}
    modelo, area = _modelo_pastelon(textos), _superficie(turnos)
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
    vistos: Dict[str, Dict[str, Any]] = {}
    descartados: Set[str] = set()
    for t in textos:                    # manda el último producto del que habló
        limpio = _SIN_PASTELON.sub(" ", _SIN_BORDE.sub(" ", _sin_negados(t)))
        nombra_borde = bool(re.search(r"\bbordes?\b", limpio, re.I) or _BALLENA.search(limpio))
        pastelon = bool(_PASTELON.search(limpio) or _PAVER_AREA.search(limpio) and not nombra_borde)
        borde = nombra_borde or bool(_BORDE.search(t) and not _SIN_BORDE.search(t) and not pastelon)
        primero = not vistos
        if primero and _DURMIENTE.search(limpio):
            return {"motivo": "los durmientes no tienen rendimiento por m²"}
        if borde and "bordes" not in vistos and "bordes" not in descartados:
            vistos["bordes"] = {**_bordes(turnos, textos), "ultimo": primero}
        if pastelon and "pastelones" not in vistos and "pastelones" not in descartados:
            vistos["pastelones"] = {**_pastelones(turnos, textos), "ultimo": primero}
        for patron, producto in ((_SIN_BORDE, "bordes"), (_SIN_PASTELON, "pastelones")):
            m = patron.search(t)        # «no quiero bordes ballena» descarta el modelo, no el producto
            if m and not re.match(r"\s+(?:de\s+|con\s+)?" + _PALABRA_MODELO, t[m.end():], re.I):
                descartados.add(producto)
    # Del producto anterior solo se conserva lo ya calculado: lo que le falte no se pregunta ahora.
    todo: Dict[str, Any] = {}
    for r in vistos.values():
        if r.get("lineas"):
            todo["lineas"] = [*todo.get("lineas", []), *r["lineas"]]
            todo["nota"] = todo.get("nota", "") + r["nota"]
        elif r["ultimo"] and r.get("falta"):
            todo["falta"] = [*todo.get("falta", []), *r["falta"]]
        elif r["ultimo"] and r.get("motivo"):
            todo["motivo"] = r["motivo"]
    return todo


def _numeros(texto: str) -> str:
    """Números en cifras, sin separador de miles y sin las medidas «8x4» o «50x50»."""
    t = re.sub(r"(?<![\d.,$])(\d{1,2})\.(\d{3})(?![\d.,]*\d)", r"\1\2", normalize(texto or ""))
    return _PAR.sub(" , ", t)


def cantidades_ajenas(respuesta: str, calculo: Dict[str, Any], message: str,
                      history: Optional[List[Dict[str, Any]]]) -> List[str]:
    """Cantidades de piezas que la respuesta afirma y nadie calculó. Valen las del sistema (y su
    suma), los rendimientos de la fábrica y las que escribió el cliente, salvo en una medida."""
    dichas: Set[str] = set(re.findall(r"\d+", _numeros(" ; ".join(
        [message or "", *(str(t.get("text") or "") for t in (history or [])[-config.FABRICA_TURNOS:]
                          if t.get("role") == "lead")]))))
    lineas = calculo.get("lineas", [])
    validas = dichas | {str(q) for q, _ in lineas} | {str(sum(q for q, _ in lineas)), "1"}
    t = _numeros(respuesta)
    por_metro = re.search(r"m²|\bm2\b|\b(?:por|cada|1|un)\s+metros?\b", t, re.I)
    ajenas = []
    for patron in _PIEZAS:
        for m in patron.finditer(t):
            n = next(g for g in m.groups() if g and g.isdigit())
            pieza = next(g for g in m.groups() if g and not g.isdigit()).lower()
            fabrica = set()
            if por_metro:
                fabrica = ({str(config.FABRICA_BORDES_POR_METRO)} if pieza.startswith("borde") else
                           {str(x) for x in config.LOSETASCHILE_PAVER_PIECES_PER_M2.values()})
            elif pieza.startswith("esquina") and not lineas:
                fabrica = {str(config.FABRICA_ESQUINAS_RECTANGULAR)}
            if n not in validas | fabrica:
                ajenas.append(n)
    if calculo:
        ajenas += [n for frase in re.split(r"[.;!?\n]\s", t)
                   if not re.search(r"\b(?:colores|modelos?|tipos?|medidas|d[ií]as?|horas?|a[nñ]os)\b", frase, re.I)
                   for n in _TOTAL.findall(frase) if n not in validas]
    return list(dict.fromkeys(ajenas))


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
    if calculo.get("falta"):
        texto += config.FABRICA_FALTA.format(falta="; ".join(calculo["falta"]))
    if calculo.get("motivo"):
        texto += config.FABRICA_A_PERSONA.format(motivo=calculo["motivo"])
    return {"ficha": select_knowledge(config.PLANTILLAS_FABRICA[nombre]["ficha"], message,
                                      max_chars=config.FABRICA_FICHA_MAX_CHARS),
            "instrucciones": texto, "calculo": calculo}
