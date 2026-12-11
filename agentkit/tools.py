"""Tool definitions (what Claude sees) and the code that runs them."""
from __future__ import annotations

import json
from typing import Any, Dict, List

from .world import World

_SERVICE = {"type": "string", "description": "Service name, as returned by list_services"}

TOOL_SPECS: Dict[str, Dict[str, Any]] = {
    "list_services": {
        "description": "List every service and its health status (healthy / degraded / down).",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        "risky": False,
    },
    "get_metrics": {
        "description": "Get error rate and p95 latency for one service.",
        "input_schema": {"type": "object", "properties": {"name": _SERVICE},
                         "required": ["name"], "additionalProperties": False},
        "risky": False,
    },
    "read_logs": {
        "description": "Read the most recent log lines of one service.",
        "input_schema": {"type": "object",
                         "properties": {"name": _SERVICE,
                                        "lines": {"type": "integer", "minimum": 1, "maximum": 50}},
                         "required": ["name"], "additionalProperties": False},
        "risky": False,
    },
    "restart_service": {
        "description": "Restart a service. Changes production: a human must approve it.",
        "input_schema": {"type": "object", "properties": {"name": _SERVICE},
                         "required": ["name"], "additionalProperties": False},
        "risky": True,
    },
}


def tool_defs(names: List[str]) -> List[Dict[str, Any]]:
    """The list you send in the API's `tools` field."""
    return [{"name": n, "description": TOOL_SPECS[n]["description"],
             "input_schema": TOOL_SPECS[n]["input_schema"]} for n in names]


def is_risky(name: str) -> bool:
    return TOOL_SPECS[name]["risky"]


def run_tool(world: World, name: str, args: Dict[str, Any]) -> str:
    """Run one tool. Raises KeyError/ValueError on bad input; the loop turns that into is_error."""
    if name not in TOOL_SPECS:
        raise ValueError(f"unknown tool {name}")
    if name != "list_services" and args.get("name") not in world.services:
        raise ValueError(f"no service named {args.get('name')!r}")
    if name == "list_services":
        out = world.list_services()
    elif name == "get_metrics":
        out = world.get_metrics(args["name"])
    elif name == "read_logs":
        out = world.read_logs(args["name"], int(args.get("lines", 10)))
    else:
        out = world.restart_service(args["name"])
    return json.dumps(out)
