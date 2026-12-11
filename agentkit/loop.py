"""The agent loop: ask the model, run the tools it asks for, repeat until it stops."""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional

from .tools import is_risky, run_tool, tool_defs
from .world import World

SYSTEM = ("You are an on-call SRE assistant. Investigate with the tools before you answer. "
          "Base every claim on tool output. Be brief.")


def _show(block: Dict[str, Any], label: str) -> None:
    if block["type"] == "text" and block["text"].strip():
        print(f"  {label}: " + block["text"].replace("\n", "\n      "))
    elif block["type"] == "tool_use":
        print(f"  -> tool call  {block['name']}({json.dumps(block['input'])})")


def run_agent(task: str, brain, tool_names: List[str], world: Optional[World] = None,
              approve: Optional[Callable[[str, Dict[str, Any]], bool]] = None,
              max_steps: int = 8) -> Dict[str, Any]:
    world = world or World()
    tools = tool_defs(tool_names)
    messages: List[Dict[str, Any]] = [{"role": "user", "content": task}]
    print(f"\nUser: {task}")

    for step in range(1, max_steps + 1):
        reply = brain.respond(SYSTEM, messages, tools)
        print(f"\n[step {step}] stop_reason={reply['stop_reason']}")
        for b in reply["content"]:
            _show(b, brain.label)
        messages.append({"role": "assistant", "content": reply["content"]})
        if reply["stop_reason"] != "tool_use":
            final = "\n".join(b["text"] for b in reply["content"] if b["type"] == "text")
            return {"answer": final, "steps": step, "messages": messages, "world": world}

        results = []
        for b in (b for b in reply["content"] if b["type"] == "tool_use"):
            if is_risky(b["name"]) and not (approve and approve(b["name"], b["input"])):
                text, err = "The human operator declined this action. Do not retry it.", True
            else:
                try:
                    text, err = run_tool(world, b["name"], b["input"]), False
                except (KeyError, ValueError) as exc:
                    text, err = f"Error: {exc}", True
            print(f"  <- result     {b['name']}: {text[:110]}{'...' if len(text) > 110 else ''}")
            results.append({"type": "tool_result", "tool_use_id": b["id"], "content": text, "is_error": err})
        # All results for one turn go back in ONE user message.
        messages.append({"role": "user", "content": results})

    return {"answer": "[stopped: hit max_steps]", "steps": max_steps, "messages": messages, "world": world}
