"""Lesson 3: the agent loop. Same idea as lesson 2, in a `while` loop,
so the model can take as many steps as it needs (including several tools at once).

    python 03_agent_loop.py [--live]
"""
import argparse

from agentkit.llm import get_brain
from agentkit.loop import run_agent

p = argparse.ArgumentParser()
p.add_argument("--live", action="store_true")
args = p.parse_args()

result = run_agent("Why is checkout failing? Find the root cause.", get_brain(args.live),
                   ["list_services", "get_metrics", "read_logs"])
print(f"\nFinished in {result['steps']} model calls.")
