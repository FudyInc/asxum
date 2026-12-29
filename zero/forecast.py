"""Pronóstico de ventas de un negocio a partir de las etapas del CRM. Sin red ni escritura."""
from __future__ import annotations

from typing import Any, Dict

from .config import AVG_DEAL_VALUE_CLP, CRM_STAGES, FORECAST_RATES, project_pipeline


def from_counts(counts: Dict[str, int]) -> Dict[str, Any]:
    """`counts` = contactos por etapa (`crm.counts`)."""
    n = {stage: int(counts.get(stage) or 0) for stage in CRM_STAGES}
    projection = project_pipeline(n, FORECAST_RATES, AVG_DEAL_VALUE_CLP)
    rates = projection.pop("_rates_used")
    waiting = n["contacted"] + n["nurturing"]
    return {
        "inputs": {
            "total": sum(n.values()),
            "not_contacted": n["new"] + n["qualified"],
            "waiting": waiting,
            "replied": n["replied"],
            "meeting": n["meeting"],
            "won": n["won"],
            "lost": n["lost"] + n["disqualified"],
            "open": waiting + n["replied"] + n["meeting"],
        },
        "assumptions": {**rates, "avg_deal_value_clp": AVG_DEAL_VALUE_CLP},
        "projection": projection,
    }
