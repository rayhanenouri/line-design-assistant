"""The platform functions the assistant may call, their JSON schemas and a validating executor.

Read tools run immediately. Write tools are only *proposed*: the engineer confirms before execution.
"""

from __future__ import annotations

from .model import Line, Station

LIMITS = {
    "cycle_time_s": (1, 3600),
    "operators": (1, 6),
    "demand_per_day": (1, 5000),
    "shift_hours": (1, 24),
}

_name = {"type": "string", "description": "Nom exact du poste, ex. 'Câblage'"}

TOOLS: list[dict] = [
    {
        "name": "get_line_status",
        "description": (
            "Lire l'état de la ligne : postes, temps de cycle, takt, goulot, capacité, "
            "efficacité d'équilibrage, opérateurs."
        ),
        "parameters": {"type": "object", "properties": {}},
        "write": False,
    },
    {
        "name": "run_simulation",
        "description": "Simuler la production journalière avec variabilité des temps de cycle.",
        "parameters": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "Nombre de jours simulés (1-60)"},
                "variability_pct": {"type": "integer", "description": "Variabilité en % (0-50)"},
            },
        },
        "write": False,
    },
    {
        "name": "update_station",
        "description": "Modifier le temps de cycle (s) et/ou le nombre d'opérateurs d'un poste.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": _name,
                "cycle_time_s": {"type": "number", "description": "Temps de cycle en secondes"},
                "operators": {"type": "integer", "description": "Nombre d'opérateurs"},
            },
            "required": ["name"],
        },
        "write": True,
    },
    {
        "name": "add_station",
        "description": "Ajouter un poste à la ligne (à la fin, ou après un poste existant).",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "operation": {"type": "string"},
                "cycle_time_s": {"type": "number"},
                "operators": {"type": "integer"},
                "after": {"type": "string", "description": "Insérer après ce poste (optionnel)"},
            },
            "required": ["name", "cycle_time_s"],
        },
        "write": True,
    },
    {
        "name": "remove_station",
        "description": "Supprimer un poste de la ligne.",
        "parameters": {
            "type": "object",
            "properties": {"name": _name},
            "required": ["name"],
        },
        "write": True,
    },
    {
        "name": "set_demand",
        "description": "Changer la demande journalière (unités/jour) et/ou les heures productives par jour.",
        "parameters": {
            "type": "object",
            "properties": {
                "demand_per_day": {"type": "integer"},
                "shift_hours": {"type": "number"},
            },
        },
        "write": True,
    },
]

BY_NAME = {t["name"]: t for t in TOOLS}


class ToolError(ValueError):
    """Raised when a call is invalid; the message is shown to the engineer as is."""


def _check_range(field: str, value) -> None:
    lo, hi = LIMITS[field]
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not lo <= value <= hi:
        raise ToolError(f"{field} = {value!r} hors limites ({lo} à {hi}).")


def validate(line: Line, tool: str, args: dict) -> None:
    """Reject unknown tools, unknown stations and out-of-range values before anything runs."""
    if tool not in BY_NAME:
        raise ToolError(f"Fonction inconnue : {tool}.")
    args = args or {}
    allowed = set(BY_NAME[tool]["parameters"].get("properties", {}))
    extra = set(args) - allowed
    if extra:
        raise ToolError(f"Paramètres inconnus pour {tool} : {', '.join(sorted(extra))}.")
    for req in BY_NAME[tool]["parameters"].get("required", []):
        if args.get(req) in (None, ""):
            raise ToolError(f"Paramètre manquant pour {tool} : {req}.")
    for field in ("cycle_time_s", "operators", "demand_per_day", "shift_hours"):
        if field in args and args[field] is not None:
            _check_range(field, args[field])
    if tool == "run_simulation":
        if not 1 <= int(args.get("days", 20)) <= 60:
            raise ToolError("days doit être entre 1 et 60.")
        if not 0 <= int(args.get("variability_pct", 10)) <= 50:
            raise ToolError("variability_pct doit être entre 0 et 50.")
    if tool in ("update_station", "remove_station") and line.find(args["name"]) is None:
        raise ToolError(f"Poste introuvable : {args['name']}.")
    if tool == "update_station" and args.get("cycle_time_s") is None and args.get("operators") is None:
        raise ToolError("update_station : rien à modifier.")
    if tool == "add_station":
        if line.find(args["name"]) is not None:
            raise ToolError(f"Le poste {args['name']} existe déjà.")
        if args.get("after") and line.find(args["after"]) is None:
            raise ToolError(f"Poste introuvable : {args['after']}.")
    if tool == "remove_station" and len(line.stations) <= 1:
        raise ToolError("Impossible de supprimer le dernier poste.")
    if tool == "set_demand" and args.get("demand_per_day") is None and args.get("shift_hours") is None:
        raise ToolError("set_demand : rien à modifier.")


def _station(line: Line, name: str) -> Station:
    st = line.find(name)
    if st is None:
        raise ToolError(f"Poste introuvable : {name}.")
    return st


def is_write(tool: str) -> bool:
    return BY_NAME[tool]["write"]


def execute(line: Line, tool: str, args: dict) -> dict:
    """Validate, then run. Mutates `line` for write tools and returns a JSON-able result."""
    args = {k: v for k, v in (args or {}).items() if v is not None}
    validate(line, tool, args)
    if tool == "get_line_status":
        return line.to_dict()
    if tool == "run_simulation":
        return line.simulate(
            days=int(args.get("days", 20)), variability=int(args.get("variability_pct", 10)) / 100
        )
    before = line.kpis()
    if tool == "update_station":
        s = _station(line, args["name"])
        if "cycle_time_s" in args:
            s.cycle_time_s = float(args["cycle_time_s"])
        if "operators" in args:
            s.operators = int(args["operators"])
    elif tool == "add_station":
        st = Station(
            args["name"], args.get("operation") or args["name"], float(args["cycle_time_s"]),
            int(args.get("operators", 1)),
        )
        if args.get("after"):
            idx = line.stations.index(_station(line, args["after"])) + 1
            line.stations.insert(idx, st)
        else:
            line.stations.append(st)
    elif tool == "remove_station":
        line.stations.remove(_station(line, args["name"]))
    elif tool == "set_demand":
        if "demand_per_day" in args:
            line.demand_per_day = int(args["demand_per_day"])
        if "shift_hours" in args:
            line.shift_hours = float(args["shift_hours"])
    return {"before": before, "after": line.kpis()}


def preview(line: Line, steps: list[dict]) -> dict:
    """Dry-run a list of write steps on a copy: the engineer sees the KPI impact before confirming."""
    trial = line.clone()
    before = trial.kpis()
    for st in steps:
        execute(trial, st["tool"], st.get("args", {}))
    return {"before": before, "after": trial.kpis()}


def openai_tools() -> list[dict]:
    """Schemas in the OpenAI-compatible format used by the Groq API."""
    return [
        {
            "type": "function",
            "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]},
        }
        for t in TOOLS
    ]
