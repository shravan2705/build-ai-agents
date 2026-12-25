import io
import json
import unittest
from contextlib import redirect_stdout

from agentkit.llm import ClaudeBrain, ScriptedBrain
from agentkit.loop import run_agent
from agentkit.tools import run_tool, tool_defs
from agentkit.world import World

READ_TOOLS = ["list_services", "get_metrics", "read_logs"]
ALL_TOOLS = READ_TOOLS + ["restart_service"]


def quiet(fn, *a, **kw):
    with redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


class LoopTest(unittest.TestCase):
    def test_finds_root_cause_with_read_only_tools(self):
        r = quiet(run_agent, "why is checkout failing?", ScriptedBrain(), READ_TOOLS)
        self.assertEqual(r["steps"], 3)
        self.assertIn("missing index", r["answer"])
        self.assertEqual(r["world"].restarts, [])

    def test_parallel_tool_results_go_back_in_one_message(self):
        r = quiet(run_agent, "why?", ScriptedBrain(), READ_TOOLS)
        user_turns = [m for m in r["messages"] if m["role"] == "user" and isinstance(m["content"], list)]
        self.assertEqual([len(m["content"]) for m in user_turns], [1, 2])  # list_services, then 2 x read_logs

    def test_risky_tool_is_blocked_without_approval(self):
        r = quiet(run_agent, "fix it", ScriptedBrain(), ALL_TOOLS, approve=lambda n, i: False)
        self.assertEqual(r["world"].restarts, [])
        self.assertIn("not done", r["answer"])

    def test_risky_tool_runs_when_approved(self):
        seen = []
        r = quiet(run_agent, "fix it", ScriptedBrain(), ALL_TOOLS, approve=lambda n, i: seen.append(n) or True)
        self.assertEqual(seen, ["restart_service"])
        self.assertEqual(r["world"].restarts, ["checkout-api"])

    def test_no_approver_means_no(self):
        r = quiet(run_agent, "fix it", ScriptedBrain(), ALL_TOOLS)
        self.assertEqual(r["world"].restarts, [])

    def test_max_steps_stops_a_runaway_agent(self):
        class Loopy:
            label = "loopy"
            def respond(self, s, m, t):
                return {"stop_reason": "tool_use", "content": [
                    {"type": "tool_use", "id": f"t{len(m)}", "name": "list_services", "input": {}}]}
        r = quiet(run_agent, "x", Loopy(), READ_TOOLS, max_steps=3)
        self.assertEqual(r["answer"], "[stopped: hit max_steps]")

    def test_bad_tool_input_becomes_is_error(self):
        with self.assertRaises(ValueError):
            run_tool(World(), "read_logs", {"name": "nope"})


class ClaudeRequestShapeTest(unittest.TestCase):
    """Checks the live request without calling the network (fake HTTP transport)."""

    def test_request_and_round_trip(self):
        try:
            import anthropic
        except ImportError:
            self.skipTest("anthropic not installed")
        try:
            import httpx2 as httpx     # anthropic 1.0 and later
        except ImportError:
            import httpx               # anthropic 0.x, the last to support Python 3.9
        sent = []

        def handler(request):
            sent.append(json.loads(request.content))
            sent.append(request.headers.get("anthropic-beta", ""))
            return httpx.Response(200, json={
                "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                "stop_reason": "tool_use", "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 5},
                "content": [{"type": "thinking", "thinking": "", "signature": "sig"},
                            {"type": "tool_use", "id": "toolu_1", "name": "list_services", "input": {}}]})

        client = anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        reply = ClaudeBrain(client=client).respond("sys", [{"role": "user", "content": "hi"}], tool_defs(READ_TOOLS))
        body = sent[0]
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertEqual(body["thinking"], {"type": "adaptive"})
        self.assertEqual(body["fallbacks"], "default")
        self.assertEqual(len(body["tools"]), 3)
        self.assertIn("server-side-fallback-2026-07-01", sent[1])
        self.assertEqual(reply["stop_reason"], "tool_use")
        self.assertEqual([b["type"] for b in reply["content"]], ["thinking", "tool_use"])
        self.assertEqual(reply["content"][0]["signature"], "sig")  # thinking block kept intact


if __name__ == "__main__":
    unittest.main()
