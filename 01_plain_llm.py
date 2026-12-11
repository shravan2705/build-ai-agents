"""Lesson 1: a plain model call. No tools, so the model can only guess.

    python 01_plain_llm.py          # offline
    python 01_plain_llm.py --live   # real Claude
"""
import argparse

from agentkit.llm import get_brain

p = argparse.ArgumentParser()
p.add_argument("--live", action="store_true", help="call the real Claude API")
args = p.parse_args()

brain = get_brain(args.live)
question = "Why is checkout failing in production right now?"
reply = brain.respond("You are an on-call SRE assistant.", [{"role": "user", "content": question}], tools=[])
print(f"User: {question}\n")
for block in reply["content"]:
    if block["type"] == "text":
        print(f"{brain.label}: {block['text']}")
print("\nLesson: without tools the model has no way to look at your systems.")
