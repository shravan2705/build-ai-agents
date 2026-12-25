# build-ai-agents — from one API call to a safe agent, in 4 lessons

[![ci](https://github.com/shravan2705/build-ai-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/shravan2705/build-ai-agents/actions/workflows/ci.yml)

Build an AI agent step by step with the Claude API and **no framework**, so you understand
what LangChain, CrewAI and friends do for you.

The scenario: **checkout is failing in production.** The agent investigates a pretend system
(services, metrics, logs), finds the root cause, and asks a human before it restarts anything.

| Lesson | File | What you learn |
|---|---|---|
| 1 | `01_plain_llm.py` | A plain model call can only guess: it can't see your systems |
| 2 | `02_one_tool.py` | One tool call by hand: `tool_use` → run it → `tool_result` → answer |
| 3 | `03_agent_loop.py` | The agent loop: repeat until `stop_reason` isn't `tool_use`, with parallel tool calls |
| 4 | `04_human_approval.py` | Guardrails: risky tools pause for a human yes/no |

<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/flow-dark-narrow.svg">
  <source media="(max-width: 600px)" srcset="docs/flow-light-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/flow-dark.svg">
  <img src="docs/flow-light.svg" width="100%" alt="A task goes to the model, which asks for a tool. Your code checks whether the tool is risky and asks a human if so, then runs it and returns the result. The loop repeats until the model answers.">
</picture>

## Run it

Every lesson runs **offline, free, with no API key**, using a scripted stand-in for the model
that reads the real tool results. Add `--live` to use real Claude.

```bash
git clone https://github.com/shravan2705/build-ai-agents
cd build-ai-agents
python3 03_agent_loop.py                 # offline, Python 3.9+, nothing to install
python3 -m unittest discover -s tests    # 8 tests

pip install -r requirements.txt          # for --live
ant auth login                           # or: export ANTHROPIC_API_KEY=...  (ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)
python3 03_agent_loop.py --live
```

Real output of `python3 03_agent_loop.py` (offline):

```text
User: Why is checkout failing? Find the root cause.

[step 1] stop_reason=tool_use
  Model (offline): First I'll see which services are unhealthy.
  -> tool call  list_services({})
  <- result     list_services: [{"name": "checkout-api", "status": "degraded"}, {"name": "payments", "status": "degraded"}, {"name": "search"...

[step 2] stop_reason=tool_use
  Model (offline): 2 services are degraded: checkout-api, payments. Reading their logs.
  -> tool call  read_logs({"name": "checkout-api", "lines": 10})
  -> tool call  read_logs({"name": "payments", "lines": 10})
  <- result     read_logs: ["10:04:40 WARN  db pool: 18/20 connections in use", "10:05:12 WARN  db pool: 20/20 connections in use, reques...
  <- result     read_logs: ["10:05:20 WARN  upstream checkout-api slow (3.8s)", "10:05:41 ERROR charge confirm failed: upstream checkout-...

[step 3] stop_reason=end_turn
  Model (offline): Degraded services: checkout-api, payments.
      checkout-api: db pool: 20/20 connections in use, requests waiting | POST /orders 503 timeout acquiring db connection after 5000ms
      payments: charge confirm failed: upstream checkout-api returned 503
      Root cause: a slow query on orders.status (missing index) holds DB connections, the pool fills up, and checkout returns 503. Payments fails because it calls checkout.
      Fix: add an index on orders(status). Until then, watch the pool.

Finished in 3 model calls.
```

And lesson 4 with the operator saying no (`python3 04_human_approval.py --approve no`):

```text
  !! APPROVAL NEEDED: restart_service({"name": "checkout-api"})
  !! operator says: no
  <- result     restart_service: The human operator declined this action. Do not retry it.
...
Services actually restarted: none
```

## The whole idea in 20 lines

A simplified version of `agentkit/loop.py`:

```python
messages = [{"role": "user", "content": task}]
while True:
    reply = brain.respond(SYSTEM, messages, tools)       # ask the model
    messages.append({"role": "assistant", "content": reply["content"]})
    if reply["stop_reason"] != "tool_use":
        break                                            # model is done

    results = []
    for call in tool_calls(reply):                       # may be several at once
        if is_risky(call["name"]) and not approve(call):
            text, err = "The human operator declined this action.", True
        else:
            text, err = run_tool(call["name"], call["input"]), False
        results.append({"type": "tool_result", "tool_use_id": call["id"],
                        "content": text, "is_error": err})
    messages.append({"role": "user", "content": results})   # all results in ONE message
```

## Rules this repo follows (and why)

- **The model only asks; your code decides.** Tools run in your process, so you control what's allowed.
- **Risky tools need a human.** `restart_service` is marked `risky`. With no approver, the answer is no.
- **Errors go back to the model** as `is_error: true`, so it can recover instead of crashing.
- **A step limit** (`max_steps`) stops a runaway loop.
- **Send the model's blocks back unchanged**, thinking blocks included. The live brain does this for you.
- **Live mode** uses `claude-opus-5-5` with adaptive thinking, and opts into the API's server-side refusal fallback.

## Security view

How this project maps to the [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/), including what it does **not** cover.

| Risk | Control in this repo | Proof | Not covered |
|---|---|---|---|
| **ASI02 Tool Misuse** | Risky tools wait for a human yes; with no approver the answer is no | `test_risky_tool_is_blocked_without_approval`, `test_no_approver_means_no` | Harmful use of the read-only tools |
| **ASI08 Cascading Failures** | A step limit stops a runaway loop | `test_max_steps_stops_a_runaway_agent` | Cost limits per run |

## Files

```
agentkit/world.py   pretend production system (in memory, safe to "restart")
agentkit/tools.py   tool schemas the model sees + the code that runs them
agentkit/llm.py     ClaudeBrain (real API) and ScriptedBrain (offline stand-in)
agentkit/loop.py    the agent loop with approvals and a step limit
tests/              8 tests: the loop, approvals, step limit, and the live request shape (no network)
```

## Where to go next

- Hand the tools to an **MCP server** instead of hard-coding them: see [mcp-server-starter](https://github.com/shravan2705/mcp-server-starter).
- Give the agent **knowledge** with retrieval: see [rag-from-scratch](https://github.com/shravan2705/rag-from-scratch).
- Give it **memory** across sessions: see [memory-agent](https://github.com/shravan2705/memory-agent).
- Don't want to host the loop yourself? Claude Managed Agents runs the loop and a sandbox for you.

MIT licensed.
