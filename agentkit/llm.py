"""The "brain" of the agent: real Claude, or an offline stand-in.

Both expose the same call:

    brain.respond(system, messages, tools) -> {"stop_reason": ..., "content": [blocks]}

so every lesson runs the same code either way.

* ClaudeBrain  - calls the Claude API (needs credentials; costs a few cents).
* ScriptedBrain - offline, free, deterministic. It follows a fixed playbook but
  reads the real tool results, so the answers come from what the tools returned.
  Use it to learn the loop; switch to Claude with --live.
"""
from __future__ import annotations

import itertools
import json
from typing import Any, Dict, List

MODEL = "claude-opus-5-5"


class ClaudeBrain:
    label = "Claude"

    def __init__(self, model: str = MODEL, client=None):
        import anthropic  # only needed in live mode
        # Reads ANTHROPIC_API_KEY or an `ant auth login` profile.
        self.client = client or anthropic.Anthropic()
        self.model = model

    def respond(self, system: str, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> Dict[str, Any]:
        kwargs: Dict[str, Any] = dict(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=messages,
            thinking={"type": "adaptive"},
            # If a safety classifier declines, the API retries on a fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if tools:
            kwargs["tools"] = tools
        resp = self.client.beta.messages.create(**kwargs)
        if resp.stop_reason == "refusal":
            return {"stop_reason": "refusal",
                    "content": [{"type": "text", "text": "[the model declined this request]"}]}
        # Send every block back unchanged on the next turn (thinking blocks included).
        content = [b.model_dump(by_alias=True, exclude_none=True) for b in resp.content]
        return {"stop_reason": resp.stop_reason, "content": content}


class ScriptedBrain:
    """Offline stand-in that plays the part of the model for the incident scenario."""

    label = "Model (offline)"

    def __init__(self):
        self._ids = itertools.count(1)

    # -- helpers ---------------------------------------------------------------
    def _tool_use(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        return {"type": "tool_use", "id": f"toolu_offline_{next(self._ids):02d}", "name": name, "input": args}

    @staticmethod
    def _history(messages):
        """Return [(name, input, result_text, is_error)] for every tool call so far."""
        calls, results = {}, {}
        for m in messages:
            if not isinstance(m["content"], list):
                continue
            for b in m["content"]:
                if b.get("type") == "tool_use":
                    calls[b["id"]] = (b["name"], b["input"])
                elif b.get("type") == "tool_result":
                    results[b["tool_use_id"]] = (b["content"], b.get("is_error", False))
        return [(n, i, *results.get(tid, ("", False))) for tid, (n, i) in calls.items()]

    # -- the playbook ----------------------------------------------------------
    def respond(self, system, messages, tools):
        available = {t["name"] for t in tools}
        if not available:
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": (
                "I can't see your systems, so I can only guess. Checkout failures are often caused by "
                "a database that is overloaded, a bad deploy, or a failing payment provider. "
                "Check your error logs and recent deploys first.")}]}

        hist = self._history(messages)
        done = {(n, json.dumps(i, sort_keys=True)) for n, i, _, _ in hist}
        listed = [json.loads(r) for n, _, r, e in hist if n == "list_services" and not e]
        if not listed:
            return {"stop_reason": "tool_use", "content": [
                {"type": "text", "text": "First I'll see which services are unhealthy."},
                self._tool_use("list_services", {})]}

        degraded = [s["name"] for s in listed[-1] if s["status"] != "healthy"]
        logs = {i["name"]: json.loads(r) for n, i, r, e in hist if n == "read_logs" and not e}

        if "read_logs" in available:
            todo = [s for s in degraded if s not in logs]
            if todo:  # several tool calls in one turn = parallel tool use
                return {"stop_reason": "tool_use", "content": [
                    {"type": "text", "text": f"{len(degraded)} services are degraded: {', '.join(degraded)}. Reading their logs."},
                    *[self._tool_use("read_logs", {"name": s, "lines": 10}) for s in todo]]}

        pool_hit = [s for s, lines in logs.items() if any("db pool" in l for l in lines)]
        if "restart_service" in available and pool_hit:
            target = pool_hit[0]
            if ("restart_service", json.dumps({"name": target})) not in done:
                return {"stop_reason": "tool_use", "content": [
                    {"type": "text", "text": f"{target} has run out of database connections. A restart will drain the pool now."},
                    self._tool_use("restart_service", {"name": target})]}

        return {"stop_reason": "end_turn", "content": [{"type": "text", "text": self._report(degraded, logs, hist)}]}

    @staticmethod
    def _report(degraded, logs, hist):
        out = [f"Degraded services: {', '.join(degraded) or 'none'}."]
        for svc, lines in logs.items():
            evidence = [l for l in lines if "ERROR" in l or "missing index" in l or "20/20" in l]
            if evidence:
                out.append(f"{svc}: " + " | ".join(e.split(None, 2)[-1] for e in evidence[:2]))
        all_lines = " ".join(l for ls in logs.values() for l in ls)
        if "missing index" in all_lines:
            out.append("Root cause: a slow query on orders.status (missing index) holds DB connections, "
                       "the pool fills up, and checkout returns 503. Payments fails because it calls checkout.")
        for n, i, r, err in hist:
            if n == "restart_service":
                out.append(f"Restart of {i['name']}: " + ("not done. " + r if err else "done. " + json.loads(r)["warning"] + "."))
        if logs:
            out.append("Fix: add an index on orders(status). Until then, watch the pool.")
        else:
            out.append("Next step: read the logs of the degraded services to find the cause.")
        return "\n".join(out)


def get_brain(live: bool):
    return ClaudeBrain() if live else ScriptedBrain()
