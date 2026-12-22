"""The agent team with a scripted FAKE model (no network, no keys, free and repeatable).

The fake model plays each agent: the Scout lists files, App-security reads a file and reports one
real finding plus one with a made-up quote. We check that:
- the graph runs every step, the verifier keeps the real finding and drops the made-up one,
- every AI call and tool call lands in the trace, tagged with the right agent,
- without consent, no AI is used at all.
"""
import time
import unittest
import uuid

from helpers import DEMO, DEMO_HOLES, demo_zip

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

import jobs
from agents import graph, llm, trace
from agents.tools import check_evidence, make_tools
from config import settings
from db import get_store

AI_CHAT = "supabase/functions/ai-chat/index.ts"


def submit(args):
    return AIMessage(content="", tool_calls=[{"name": "submit", "args": args, "id": uuid.uuid4().hex[:8]}],
                     usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120})


def use(tool, args):
    return AIMessage(content="", tool_calls=[{"name": tool, "args": args, "id": uuid.uuid4().hex[:8]}],
                     usage_metadata={"input_tokens": 80, "output_tokens": 10, "total_tokens": 90})


def script(messages):
    system, after_tool = messages[0].content, messages[-1].type == "tool"
    if "map this repository" in system:
        return submit({"summary": "A notes app on Supabase with an AI chat function.", "entry_points": [AI_CHAT],
                       "focus_app_security": [{"path": AI_CHAT, "reason": "AI endpoint"}]}) if after_tool \
            else use("list_files", {"folder": "supabase"})
    if "review server code paths" in system:
        if not after_tool:
            return use("read_file", {"path": AI_CHAT})
        return submit({"findings": [
            {"title": "Prompt text from the request goes straight to OpenAI", "severity": "high", "file": AI_CHAT,
             "line_start": 5, "line_end": 5, "evidence": "const { prompt } = await req.json();",
             "why": "Anyone can send any prompt at your cost.", "fix": "Check login and limit length."},
            {"title": "Made-up problem", "severity": "critical", "file": AI_CHAT, "line_start": 2, "line_end": 2,
             "evidence": "eval(userInput)", "why": "x", "fix": "y"}],
            "reviews": [], "notes": "Read the AI function."})
    if "prove each finding WRONG" in system:
        return submit({"verdicts": []})
    if "founder who does not code" in system:
        return submit({"headline": "Anyone can read other users' notes.", "actions": ["Turn on RLS for notes."],
                       "items": [{"id": "rls-off:notes", "plain": "Strangers could read every note."}]})
    return submit({"findings": [], "reviews": [], "notes": "Nothing new."})


class FakeModel(BaseChatModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=script(messages))])

    def bind_tools(self, tools, **kwargs):
        return self

    @property
    def _llm_type(self):
        return "fake"


def run(params):
    scan = jobs.create_scan("tester", "demo", "zip")
    jobs._live[scan["id"]] = scan
    upload = graph.DATA_DIR / f"{uuid.uuid4().hex}.zip"
    upload.write_bytes(demo_zip())
    report_id = graph.run_scan(scan, {"source": {"kind": "zip", "zip_path": str(upload), "label": "demo"},
                                      "mode": "fix", "name": "Demo", **params})
    jobs._live.pop(scan["id"], None)
    return scan["id"], get_store().find_one("reports", {"id": report_id})["result"]


class AgentTeam(unittest.TestCase):
    def setUp(self):
        llm.MODEL_FACTORY = lambda cfg: FakeModel()
        object.__setattr__(settings, "groq_api_key", "gsk_fake_for_tests")

    def tearDown(self):
        llm.MODEL_FACTORY = None
        object.__setattr__(settings, "groq_api_key", "")

    def test_full_team_with_fake_model(self):
        scan_id, result = run({"consent": True})
        ids = {f["id"] for f in result["findings"]}
        self.assertTrue(DEMO_HOLES <= ids, DEMO_HOLES - ids)
        self.assertIn(f"ai:app_security:{AI_CHAT}:5", ids)
        dropped = {f["title"]: f["reason"] for f in result["dropped"]}
        self.assertIn("quoted code was not found", dropped["Made-up problem"])
        self.assertEqual(result["headline"].split(" (")[0], "Anyone can read other users' notes.")
        self.assertTrue(all(a["status"] == "done" for a in result["agents"]), result["agents"])
        self.assertTrue(result["ai"]["used"] and result["ai"]["calls"] >= 8)
        events = trace.read_events(scan_id)
        tools = [e for e in events if e["kind"] == "tool"]
        self.assertTrue(any(e["agent"] == "app_security" and e["tool"] == "read_file" for e in tools))
        self.assertTrue(any(e["agent"] == "scout" and e["tool"] == "list_files" for e in tools))
        self.assertTrue({"scout", "secrets", "verifier", "writer"} <= {e["agent"] for e in events if e["kind"] == "llm"})
        self.assertTrue(all(e["status"] != "running" for e in events), "every event is closed")

    def test_no_consent_means_no_ai(self):
        scan_id, result = run({"consent": False})
        self.assertFalse(result["ai"]["used"])
        self.assertEqual(result["ai"]["calls"], 0)
        self.assertIn("did not allow AI", result["ai_note"])
        self.assertEqual({f["id"] for f in result["findings"]}, DEMO_HOLES)

    def test_rejected_key_keeps_every_rule_finding(self):
        class Rejected(Exception):
            status_code = 401

        class BrokenModel(FakeModel):
            def _generate(self, messages, stop=None, run_manager=None, **kwargs):
                raise Rejected("Invalid API Key")

        llm.MODEL_FACTORY = lambda cfg: BrokenModel()
        _, result = run({"consent": True})
        self.assertEqual({f["id"] for f in result["findings"]}, DEMO_HOLES)
        self.assertFalse(result["ai"]["used"])
        self.assertIn("key was rejected", result["ai_note"])
        self.assertEqual(result["ai"]["calls"], 1, "after a rejected key, no agent tries again")
        self.assertTrue(all(a["status"] == "done" for a in result["agents"]), result["agents"])

    def test_provider_that_may_train_needs_second_consent(self):
        _, result = run({"consent": True, "ai": {"key": "AIzaFAKE", "provider": "gemini", "model": "gemini-x"}})
        self.assertFalse(result["ai"]["used"])
        self.assertIn("may train", result["ai_note"])


class Tools(unittest.TestCase):
    def test_tools_are_locked_to_the_project_and_mask_secrets(self):
        tools = {t.name: t for t in make_tools(DEMO)}
        with self.assertRaisesRegex(Exception, "outside the project"):
            tools["read_file"].invoke({"path": "../../backend/.env"})
        text = tools["read_file"].invoke({"path": "src/supabaseClient.js"})
        self.assertNotIn("FAKEdemoKEY", text)
        self.assertIn("…[masked]", text)
        self.assertIn("supabase/migrations/001_init.sql", tools["list_files"].invoke({"pattern": "*.sql"}))
        self.assertIn("001_init.sql", tools["search"].invoke({"pattern": "row level security"}))

    def test_evidence_check(self):
        ok, line = check_evidence(DEMO, {"file": AI_CHAT, "line_start": 1, "evidence": "const { prompt } = await req.json();"})
        self.assertEqual((ok, line), (True, 5))
        self.assertFalse(check_evidence(DEMO, {"file": AI_CHAT, "evidence": "eval(userInput)"})[0])
        self.assertFalse(check_evidence(DEMO, {"file": "../../secret", "evidence": "x"})[0])


class Budget(unittest.TestCase):
    def test_budget_stops_runaway_agents(self):
        b = llm.Budget(max_calls=2)
        b.take(); b.take()
        with self.assertRaises(llm.BudgetExceeded):
            b.take()


if __name__ == "__main__":
    unittest.main(verbosity=2)
