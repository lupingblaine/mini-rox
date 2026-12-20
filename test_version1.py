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
        self.path = Path(folder.name) / "crm_records.json"
        self.contact = json.loads(main.EXAMPLE.read_text())[0]
        self.response = Mock(status_code=200)
        self.response.json.return_value = {"candidates": [{"groundingMetadata": {
            "groundingChunks": [{"web": {"title": "Source", "uri": "https://example.com/story"}}],
            "groundingSupports": [{"segment": {"text": "A B2B software provider."},
                                   "groundingChunkIndices": [0]}]
        }}]}
        for mock in [patch("requests.post", return_value=self.response),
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
        result = main.build_graph(Model(), self.path, True, "example.com").invoke({"contact": self.contact})
        prompt = str(requests.post.call_args.kwargs["json"])
        for field in ("email", "notes", "name", "role"):
            self.assertNotIn(self.contact[field], prompt)
        self.assertEqual(result["rating"]["score"], 60)
        self.assertEqual(main.load_records(self.path)[0]["sources"], result["sources"])
        self.assertIn("draft", result)

    def test_missing_sources_and_quota(self):
        graph = main.build_graph(Model(), self.path, True)
        for status in (200, 429):
            self.response.status_code = status
            self.response.json.return_value = {}
            with self.assertRaises(services.ServiceError):
                graph.invoke({"contact": self.contact})
            self.assertFalse(self.path.exists())

    def test_website(self):
        html = b"""<html><title>Example</title><nav>Unrelated</nav><script>ignore</script>
        <main>We build workflow automation software for sales organizations across North America.
        Our product connects your internal tools.</main>
        <a href="/company">About</a><a href="https://outside.test/about">Other</a></html>"""
        with patch.object(website, "get_html", return_value=(html, None)) as fetch:
            app = main.build_graph(Model(), self.path, domain="example.com", use_website=True)
            result = app.invoke({"contact": self.contact})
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
        with patch.object(main, "ROOT", self.path.parent), patch.object(services, "make_model", return_value=Model()):
            app = AppTest.from_file("app.py", default_timeout=10).run()
            app.button[0].click().run()
            self.assertEqual(app.metric[0].value, "70 / 100")
            app.selectbox[0].set_value(1).run()
            app.button[0].click().run()
            self.assertEqual(app.metric[0].value, "0 / 100")
            app.sidebar.radio[0].set_value("Live analysis").run()
            app.radio[0].set_value("Google Search").run()
            for field, value in zip(app.text_input, ["Test", "Jordan", "Director", "a@example.com", "example.com"]):
                field.set_value(value)
            app.button[0].click().run()
            self.assertFalse(app.error or app.exception)
            self.assertEqual(app.metric[0].value, "60 / 100")
            self.assertEqual(len(app.dataframe[0].value), 6)
            records = main.load_records(self.path)
            records[0]["rating"] = {"score": 60, "reason": "Old score"}
            self.path.write_text(json.dumps(records))
            app.sidebar.radio[1].set_value("CRM records").run()
            self.assertFalse(app.error or app.exception)
            self.assertIn("Historical score", " ".join(c.value for c in app.caption))


if __name__ == "__main__":
    unittest.main()
