#!/usr/bin/env python3
"""Completa el nombre de los contactos que quedaron sin él, con lo que ya dice su chat.

Usa solo dos fuentes, las dos escritas por el sistema: el campo «Cliente» del último
presupuesto enviado y el nombre guardado en los casos de Atención. Nunca reemplaza un
nombre existente ni cambia etapas, fechas o historial.

    python3 scripts/recuperar_nombres.py --client losetaschile            # solo cuenta
    python3 scripts/recuperar_nombres.py --client losetaschile --aplicar  # guarda

`--aplicar` reescribe el CRM completo: córrelo con el servidor detenido, o un mensaje que
entre en ese instante puede perderse.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

_CLIENTE = re.compile(r"\*Cliente\*[ \t]*\n[ \t]*([^\n]+)")


def _nombre(valor: Any) -> str:
    """El texto si parece nombre: con letras y sin ser un número ni un marcador."""
    texto = " ".join(str(valor or "").replace("*", "").split())[:80]
    letras = sum(c.isalpha() for c in texto)
    generico = texto.casefold() in {"cliente", "sin nombre", "por confirmar", "whatsapp"}
    return texto if letras >= 2 and not generico and not re.search(r"\d{4,}", texto) else ""


def encontrar(leads: List[Dict[str, Any]], datos: Dict[str, Any]) -> Dict[str, str]:
    """{clave del contacto: nombre} para quienes no tienen uno."""
    casos: Dict[str, str] = {}
    for caso in (datos.get("knowledge_gaps") or {}).values():
        for espera in caso.get("esperando") or []:
            nombre = _nombre(espera.get("contacto"))
            if espera.get("lead_key") and nombre:
                casos[espera["lead_key"]] = nombre
    hallados = {}
    for lead in leads:
        if (lead.get("name") or "").strip():
            continue
        presupuestos = [m.group(1) for turno in (datos.get("conversations") or {}).get(lead["key"]) or []
                        if turno.get("role") == "agent"
                        for m in _CLIENTE.finditer(str(turno.get("text") or ""))]
        nombre = (_nombre(presupuestos[-1]) if presupuestos else "") or casos.get(lead["key"], "")
        if nombre:
            hallados[lead["key"]] = nombre
    return hallados


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--client", required=True)
    p.add_argument("--aplicar", action="store_true", help="guarda los nombres en el CRM")
    a = p.parse_args()

    import api  # carga el .env y las rutas que usa el servidor
    memoria = api.make_memory(api.STATE_PATH)
    # El CRM se abre al final: se reescribe entero y lo cargado aquí es lo que queda.
    crm = api.make_crm(api.CRM_PATH)
    leads = crm.list(a.client)
    hallados = encontrar(leads, memoria.clients.get(a.client) or {})
    sin = sum(1 for lead in leads if not (lead.get("name") or "").strip())
    print(f"{len(leads)} contactos, {sin} sin nombre, {len(hallados)} se pueden completar.")
    if not a.aplicar:
        print("No se guardó nada. Usa --aplicar para guardar.")
        return 0
    for lead in leads:
        if lead["key"] in hallados:
            lead["name"] = hallados[lead["key"]]
    crm.save()
    print(f"Guardados {len(hallados)} nombres.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
