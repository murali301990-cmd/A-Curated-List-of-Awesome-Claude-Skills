"""Tests for the KiCad plugin's non-UI modules (run outside KiCad)."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

from tests.helpers import BUCK, has_module
from kicad_plugin import autorouter, settings as settings_mod, tool_registry
from kicad_plugin.llm_client import FALLBACK_BETA, LLMClient, LocalTool
from kicad_plugin.server_manager import ServerManager
from kicad_plugin.settings import Settings


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def list_tools(self):
        return [
            {"name": "get_board_summary", "description": "summary",
             "inputSchema": {"type": "object", "properties": {}, "title": "x"}},
            {"name": "export_gerbers", "description": "gerbers",
             "inputSchema": {"type": "object", "properties": {"layers": {"type": "string"}}}},
        ]

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return json.dumps({"tool": name}), False


# ---- fake Anthropic SDK --------------------------------------------------------------

def _text(t):
    return NS(type="text", text=t)


def _tool_use(i, name, inp):
    return NS(type="tool_use", id=i, name=name, input=inp)


class FakeAnthropic:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        create = self._create
        self.messages = NS(create=lambda **kw: create("stable", kw))
        self.beta = NS(messages=NS(create=lambda **kw: create("beta", kw)))

    def _create(self, surface, kw):
        # Snapshot the messages: the client mutates the same list afterwards.
        self.requests.append((surface, {**kw, "messages": list(kw["messages"])}))
        return self.responses.pop(0)


class FakeOpenAI:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kw):
        self.requests.append({**kw, "messages": list(kw["messages"])})
        return self.responses.pop(0)


class ToolRegistryTests(unittest.TestCase):
    def test_conversion(self):
        tools = FakeExecutor().list_tools()
        a = tool_registry.to_anthropic(tools)
        self.assertEqual(a[0]["input_schema"], {"type": "object", "properties": {}})
        o = tool_registry.to_openai(tools)
        self.assertEqual(o[1]["function"]["parameters"]["properties"]["layers"]["type"], "string")

    def test_categories(self):
        self.assertTrue(tool_registry.needs_confirmation("export_gerbers"))
        self.assertFalse(tool_registry.needs_confirmation("run_drc"))
        self.assertEqual(tool_registry.category_of("buck_converter"), "calculators")
        self.assertEqual(tool_registry.category_of("mystery"), "other")


class SettingsTests(unittest.TestCase):
    def test_roundtrip_and_unknown_keys(self):
        path = Path(tempfile.mkdtemp()) / "s.json"
        settings_mod.save(Settings(model="m", max_iterations=3), path)
        data = json.loads(path.read_text())
        data["obsolete"] = 1
        path.write_text(json.dumps(data))
        s = settings_mod.load(path)
        self.assertEqual((s.model, s.max_iterations), ("m", 3))

    def test_validate(self):
        self.assertTrue(Settings(provider="other").validate())
        self.assertEqual(Settings().validate(), [])


class AnthropicLoopTests(unittest.TestCase):
    def _client(self, responses, **settings):
        sdk = FakeAnthropic(responses)
        ex = FakeExecutor()
        return LLMClient(Settings(**settings), ex, sdk_client=sdk), sdk, ex

    def test_tool_round_trip(self):
        client, sdk, ex = self._client([
            NS(stop_reason="tool_use", content=[_text("Checking."), _tool_use("t1", "get_board_summary", {})]),
            NS(stop_reason="end_turn", content=[_text("2-layer board.")]),
        ])
        events = []
        res = client.send("summarise", on_event=lambda k, d: events.append(k))
        self.assertEqual(res.text, "2-layer board.")
        self.assertEqual(res.iterations, 2)
        self.assertEqual(ex.calls, [("get_board_summary", {})])
        # Default model uses the beta surface with server-side fallbacks.
        surface, kw = sdk.requests[0]
        self.assertEqual(surface, "beta")
        self.assertEqual(kw["betas"], [FALLBACK_BETA])
        self.assertEqual(kw["fallbacks"], "default")
        self.assertEqual(kw["output_config"], {"effort": "high"})
        # Second request carries assistant turn + tool_result in one user message.
        second = sdk.requests[1][1]["messages"]
        self.assertEqual(second[-1]["content"][0]["tool_use_id"], "t1")
        self.assertIn("tool_call", events)
        self.assertEqual(events[-1], "done")

    def test_other_model_uses_stable_surface(self):
        client, sdk, _ = self._client([NS(stop_reason="end_turn", content=[_text("hi")])],
                                      model="claude-haiku-5-5")
        client.send("hi")
        self.assertEqual(sdk.requests[0][0], "stable")
        self.assertNotIn("fallbacks", sdk.requests[0][1])

    def test_confirmation_declined(self):
        client, sdk, ex = self._client([
            NS(stop_reason="tool_use", content=[_tool_use("t1", "export_gerbers", {})]),
            NS(stop_reason="end_turn", content=[_text("ok")]),
        ])
        client.send("export", confirm=lambda n, a: False)
        self.assertEqual(ex.calls, [])
        result = sdk.requests[1][1]["messages"][-1]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertIn("declined", result["content"])

    def test_tool_exception_reported_not_raised(self):
        boom = LocalTool("autoroute_board", "route", {"type": "object", "properties": {}},
                         handler=lambda a: (_ for _ in ()).throw(RuntimeError("no jar")))
        sdk = FakeAnthropic([
            NS(stop_reason="tool_use", content=[_tool_use("t1", "autoroute_board", {})]),
            NS(stop_reason="end_turn", content=[_text("sorry")]),
        ])
        client = LLMClient(Settings(confirm_writes=False), FakeExecutor(), [boom], sdk_client=sdk)
        client.send("route it")
        result = sdk.requests[1][1]["messages"][-1]["content"][0]
        self.assertIn("RuntimeError: no jar", result["content"])

    def test_iteration_limit_and_refusal(self):
        loop = [NS(stop_reason="tool_use", content=[_tool_use(f"t{i}", "get_board_summary", {})])
                for i in range(2)]
        client, _, _ = self._client(loop, max_iterations=2)
        self.assertEqual(client.send("x").stop_reason, "max_iterations")
        client, _, _ = self._client([NS(stop_reason="refusal", content=[])])
        self.assertIn("declined", client.send("x").text)


class OpenAILoopTests(unittest.TestCase):
    def test_tool_round_trip(self):
        call = NS(id="c1", function=NS(name="get_board_summary", arguments="{}"))
        sdk = FakeOpenAI([
            NS(choices=[NS(finish_reason="tool_calls", message=NS(content=None, tool_calls=[call]))]),
            NS(choices=[NS(finish_reason="stop", message=NS(content="done", tool_calls=None))]),
        ])
        ex = FakeExecutor()
        client = LLMClient(Settings(provider="openai", model="gpt-4o"), ex, sdk_client=sdk)
        self.assertEqual(client.send("go").text, "done")
        msgs = sdk.requests[1]["messages"]
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[-1], {"role": "tool", "tool_call_id": "c1", "content": '{"tool": "get_board_summary"}'})


class PluginImportTests(unittest.TestCase):
    def test_not_registered_outside_kicad(self):
        import kicad_plugin
        self.assertFalse(kicad_plugin.running_inside_kicad())
        self.assertFalse(hasattr(kicad_plugin, "KiCadAIPlugin"))


class AutorouterTests(unittest.TestCase):
    def test_command(self):
        cmd = autorouter.build_command("java", "fr.jar", "a.dsn", "a.ses", passes=5, threads=4)
        self.assertEqual(cmd, ["java", "-jar", "fr.jar", "-de", "a.dsn", "-do", "a.ses", "-mp", "5", "-mt", "4"])

    def test_missing_jar(self):
        # Raises either "pcbnew not importable" or "jar not found", depending on the machine.
        with self.assertRaises(autorouter.AutorouteError):
            autorouter.autoroute("missing.jar")


@unittest.skipUnless(has_module("mcp"), "mcp package not installed")
class ServerManagerIntegrationTests(unittest.TestCase):
    """Spawns the real kcaa server over stdio."""

    def test_end_to_end(self):
        with ServerManager(project_dir=str(BUCK), timeout=60) as sm:
            self.assertEqual(sm.server_info["serverInfo"]["name"], "kcaa")
            names = {t["name"] for t in sm.list_tools()}
            self.assertTrue({"list_components", "run_drc", "buck_converter"} <= names)

            text, err = sm.call_tool("generate_bom")
            self.assertFalse(err)
            self.assertIn("22uF", text)

            text, err = sm.call_tool("get_component", {"reference": "NOPE"})
            self.assertTrue(err)
            self.assertIn("not found", text)
        self.assertFalse(sm.running)


if __name__ == "__main__":
    unittest.main()
