"""Validated local catalogue of data agents; Google remains the access authority."""
import json
import re
from pathlib import Path


def load_catalog(path=None):
    source = Path(path) if path else Path(__file__).with_name("agents.json")
    items = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(items, list) or not items:
        raise ValueError("El catálogo de agentes está vacío o no es una lista")
    catalog = {}
    resources = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Entrada de agente no válida")
        agent_id = item.get("id")
        resource = item.get("resource")
        if not isinstance(agent_id, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{1,39}", agent_id):
            raise ValueError("Identificador de agente no válido")
        if agent_id in catalog:
            raise ValueError("Identificador de agente duplicado")
        if not isinstance(resource, str) or not re.fullmatch(
                r"projects/aad-analitica-oee/locations/eu/dataAgents/[A-Za-z0-9_-]+", resource):
            raise ValueError("Recurso de agente no válido")
        if resource in resources:
            raise ValueError("Recurso de agente duplicado")
        resources.add(resource)
        examples = item.get("examples", [])
        if not isinstance(examples, list):
            raise ValueError("Los ejemplos del agente deben ser una lista")
        catalog[agent_id] = {
            "id": agent_id,
            "name": str(item.get("name") or agent_id)[:80],
            "resource": resource,
            "description": str(item.get("description") or "")[:250],
            "examples": [str(x)[:160] for x in examples[:6]],
        }
    return catalog


CATALOG = load_catalog()


def published_metadata(agent):
    """Keep only routing hints from the published agent, never staging or SQL."""
    context = (agent.get("dataAnalyticsAgent") or {}).get("publishedContext") or {}
    examples = [str(item.get("naturalLanguageQuestion") or "").strip()[:160]
                for item in context.get("exampleQueries", []) if isinstance(item, dict)]
    description = str(agent.get("description") or "").strip()[:250]
    return {"description": description, "examples": [x for x in examples if x][:6]}


def routing_catalog(metadata=None):
    """Stable aliases and resource IDs with live published hints when available."""
    metadata = metadata or {}
    return {key: {**item,
                  "description": metadata.get(key, {}).get("description") or item["description"],
                  "examples": metadata.get(key, {}).get("examples") or item["examples"]}
            for key, item in CATALOG.items()}
