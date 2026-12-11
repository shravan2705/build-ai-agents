"""Lesson 2: one tool call, done by hand, so you can see every message.

The model asks for a tool -> your code runs it -> you send the result back
-> the model answers using real data.

    python 02_one_tool.py [--live]
"""
import argparse
import json

from agentkit.llm import get_brain
from agentkit.tools import run_tool, tool_defs
from agentkit.world import World

p = argparse.ArgumentParser()
p.add_argument("--live", action="store_true")
args = p.parse_args()

brain, world = get_brain(args.live), World()
tools = tool_defs(["list_services"])
system = "You are an on-call SRE assistant. Use tools to check before answering. Be brief."
messages = [{"role": "user", "content": "Which services are unhealthy right now?"}]

print("1) Send the question plus the tool definition:")
print(json.dumps(tools[0], indent=2))

reply = brain.respond(system, messages, tools)
calls = [b for b in reply["content"] if b["type"] == "tool_use"]
print(f"\n2) Model replies with stop_reason={reply['stop_reason']!r} and asks for:")
for c in calls:
    print(f"   {c['name']}({json.dumps(c['input'])})  id={c['id']}")

messages.append({"role": "assistant", "content": reply["content"]})
results = [{"type": "tool_result", "tool_use_id": c["id"], "content": run_tool(world, c["name"], c["input"])}
           for c in calls]
print("\n3) Your code runs the tool and sends back:")
for r in results:
    print(f"   {r['content']}")
messages.append({"role": "user", "content": results})

final = brain.respond(system, messages, tools)
print(f"\n4) Model answers (stop_reason={final['stop_reason']!r}):")
for b in final["content"]:
    if b["type"] == "text":
        print(f"   {b['text']}")
