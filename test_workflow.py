import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from streamlit.testing.v1 import AppTest
import main
import scoring
import services
import website
import storage
import mcp_client


class Model:
    def with_structured_output(self, schema, strict):
        self.schema = schema
        return self

    def invoke(self, messages):
        state = json.loads(messages[1][1])
        if self.schema is main.CompanyFacts:
            assert set(state) == {"company", "sources"}
            return dict(industry="B2B technology", company_size="Unknown", funding_stage="Unknown")
        if self.schema is main.ContactFacts:
            assert set(state) == {"role", "notes"}
            return dict(buying_power="High", pain_points=["Manual entry"], tech_stack=[])
        if self.schema is main.Research:
            assert state["sources"][0]["text"] == "A B2B software provider."
            return dict(industry="B2B technology", company_size="Unknown", funding_stage="Unknown",
                        buying_power="High", pain_points=["Manual entry"], tech_stack=[])
        if self.schema is scoring.Criteria:
            assert "contact" not in state
            return dict(company_size=True, funding_stage=False, industry=True, buying_power=True,
                        seniority=False, automation=True)
        return dict(subject="CRM", body="Hello", next_steps="Review")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "crm_records.json"
        self.calls = []

        def local_tool(name, **kw):
            self.calls.append(name)
            return {"google_search": services.search_company, "research_website": website.research_site,
                    "score_lead": scoring.calculate, "tavily_search": services.tavily_search}[name](**kw)
        for mock in [patch.object(mcp_client, "call", local_tool),
                     patch.object(services, "make_model", return_value=Model()),
                     patch.object(services, "ROOT", self.root), patch.object(main, "ROOT", self.root)]:
            mock.start()
            self.addCleanup(mock.stop)
        self.contact = json.loads(main.EXAMPLE.read_text())[0]
        self.response = Mock(status_code=200)
        self.response.json.return_value = {"candidates": [{"groundingMetadata": {
            "groundingChunks": [{"web": {"title": "Source", "uri": "https://example.com/story"}}],
            "groundingSupports": [{"segment": {"text": "A B2B software provider."},
                                   "groundingChunkIndices": [0]}]
        }}]}
        for mock in [patch("requests.post", return_value=self.response),
                     patch("requests.request", return_value=self.response),
                     patch.object(services, "setting", return_value="test")]:
            mock.start()
            self.addCleanup(mock.stop)

    def test_every_sum(self):
        for flags in itertools.product([False, True], repeat=6):
            rating = scoring.calculate(dict(zip(scoring.RULES, flags)), {"pain_points": ["Manual entry"]})
            expected = sum(w for w, on in zip([20, 10, 20, 20, 10, 20], flags) if on)
            self.assertEqual(expected, rating["score"])
            self.assertEqual(expected, sum(row["points"] for row in rating["breakdown"]))

    def test_search_boundary_and_privacy(self):
        import requests
        with storage.workspace() as w:
            run = w.start(self.contact, "gemini", "google", "example.com")
            result = w.snapshot(run).values
            self.assertFalse(w.records("live"))
        with storage.workspace() as w:
            w.review(run, True)
            self.assertEqual(json.loads(w.records("live")[0]["data"])["sources"], result["sources"])
            self.assertEqual(self.calls, ["google_search", "score_lead"])
            with self.assertRaises(services.ServiceError):
                w.review(run, True)
        prompt = str(requests.post.call_args.kwargs["json"])
        for field in ("email", "notes", "name", "role"):
            self.assertNotIn(self.contact[field], prompt)
        self.assertEqual(result["rating"]["score"], 60)
        self.assertIn("draft", result)

    def test_missing_sources_and_quota(self):
        for status in (200, 429):
            self.response.status_code = status
            self.response.json.return_value = {}
            with self.assertRaises(services.ServiceError):
                with storage.workspace() as w:
                    w.start(self.contact, "gemini", "google")
            self.assertFalse(self.path.exists())

    def test_website(self):
        html = b"""<html><title>Example</title><nav>Unrelated</nav><script>ignore</script>
        <main>We build workflow automation software for sales organizations across North America.
        Our product connects your internal tools.</main>
        <a href="/company">About</a><a href="https://outside.test/about">Other</a></html>"""
        with patch.object(website, "get_html", return_value=(html, None)) as fetch:
            with storage.workspace() as w:
                result = w.snapshot(w.start(self.contact, "gemini", "website", "example.com")).values
            self.assertEqual(result["source_type"], "website")
            self.assertEqual(fetch.call_count, 2)
            self.assertNotIn("Unrelated", result["sources"][0]["text"])
            self.assertEqual(result["profile"]["company_size"], "Unknown")
            self.assertEqual(result["rating"]["score"], 60)
            import requests
            requests.post.assert_not_called()

    def test_public_domains(self):
        for domain in ["", "localhost", "127.0.0.1", "user@host.test", "a.test:8080", "file:///etc"]:
            with self.assertRaises(services.ServiceError):
                website.site_host(domain)
        with patch.object(website, "get_html", return_value=(None, "https://outside.test")):
            with self.assertRaises(services.ServiceError):
                website.research_site("example.com")
        with patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("192.168.1.1", 443))]):
            with self.assertRaises(services.ServiceError):
                website.research_site("example.com")

    def test_ui(self):
        app = AppTest.from_file("app.py", default_timeout=15).run()
        app.button[0].click().run()
        self.assertEqual(app.metric[0].value, "70 / 100")
        next(b for b in app.button if b.label == "Reject").click().run()
        self.assertFalse(app.error or app.exception)
        with storage.workspace() as w:
            self.assertFalse(w.records("demo"))
        app.selectbox[0].set_value(1).run()
        app.button[0].click().run()
        self.assertEqual(app.metric[0].value, "0 / 100")
        app.sidebar.radio[0].set_value("Live analysis").run()
        app.selectbox[1].set_value("Google Search").run()
        for field, value in zip(app.text_input, ["Test", "example.com", "Jordan", "Director", "a@example.com"]):
            field.set_value(value)
        app.button[0].click().run()
        self.assertFalse(app.error or app.exception)
        self.assertEqual(app.metric[0].value, "60 / 100")
        self.assertEqual(len(app.dataframe[0].value), 6)
        next(b for b in app.button if b.label == "Approve & save").click().run()
        self.assertTrue(app.success)
        app.sidebar.radio[1].set_value("CRM records").run()
        self.assertIn("Approved contacts · 1", app.subheader[0].value)
        self.assertFalse(app.exception or app.error)

    def test_tavily_and_sync(self):
        import requests
        self.response.json.return_value = {"results": [{"url": "https://example.org", "content": "A B2B software provider."}]}
        with storage.workspace() as w:
            run = w.start(dict(self.contact, email="lead@demo.test"), "gemini", "tavily")
            self.assertNotIn("lead@", str(requests.request.call_args))
            with self.assertRaises(services.ServiceError):
                w.sync(run)
            w.review(run, True)
            with patch("requests.request", return_value=Mock(status_code=403)):
                with self.assertRaises(services.ServiceError):
                    w.sync(run)
            self.assertIsNone(w.records("live")[0]["remote_id"])
            good = Mock(status_code=201)
            good.json.return_value = {"id": "42"}
            with patch("requests.request", side_effect=[Mock(status_code=404), good]) as send:
                self.assertEqual(w.sync(run), "42")
                self.assertEqual([c.args[0] for c in send.call_args_list], ["PATCH", "POST"])
                self.assertNotIn("notes", send.call_args.kwargs["json"]["properties"])
                with self.assertRaises(services.ServiceError):
                    w.sync(run)

    def test_auto(self):
        model = Mock()
        model.with_structured_output = Model().with_structured_output
        model.bind_tools.return_value.invoke.return_value.tool_calls = [
            {"name": "research_website", "args": {"domain": "wrong.test"}}]
        with patch.object(services, "make_model", return_value=model), storage.workspace() as w:
            with patch.object(website, "get_html", return_value=(b"<main>" + b"example " * 30 + b"</main>", None)) as fetch:
                run = w.start(self.contact, "gemini", "auto", "example.com")
                fetch.assert_called_once_with("example.com", "/")
                self.assertEqual(w.snapshot(run).values["tools"], ["research_website", "score_lead"])


class MCPIntegration(unittest.TestCase):
    def test_stdio_and_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertTrue({"research_website", "score_lead", "crm_summary"} <= mcp_client.call().keys())
            with storage.workspace(root) as w:
                for _ in range(2):
                    run = w.start(json.loads(main.EXAMPLE.read_text())[0])
                    self.assertTrue(w.snapshot(run).interrupts)
                    w.review(run, True)
                self.assertEqual(len(w.records("demo")), 1)
                with self.assertRaises(services.ServiceError):
                    w.sync(run)
            self.assertEqual(mcp_client.call("crm_summary", root=root, mode="demo")["approved"], 1)


if __name__ == "__main__":
    unittest.main()
