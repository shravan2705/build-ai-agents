"""Lesson 4: guardrails. The agent may now restart services, but every risky
tool call stops and waits for a human.

    python 04_human_approval.py               # asks you y/n
    python 04_human_approval.py --approve no  # always decline (for demos/CI)
    python 04_human_approval.py --approve yes --live
"""
import argparse
import json

from agentkit.llm import get_brain
from agentkit.loop import run_agent

p = argparse.ArgumentParser()
p.add_argument("--live", action="store_true")
p.add_argument("--approve", choices=["ask", "yes", "no"], default="ask")
args = p.parse_args()


def approve(name, tool_input):
    print(f"\n  !! APPROVAL NEEDED: {name}({json.dumps(tool_input)})")
    if args.approve != "ask":
        print(f"  !! operator says: {args.approve}")
        return args.approve == "yes"
    return input("  !! allow it? [y/N] ").strip().lower() == "y"


result = run_agent("Checkout is failing. Investigate and fix it if you can.", get_brain(args.live),
                   ["list_services", "get_metrics", "read_logs", "restart_service"], approve=approve)
print(f"\nServices actually restarted: {result['world'].restarts or 'none'}")
