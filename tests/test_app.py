import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app import load_repository, repository_url, source_url

REPO = "https://github.com/org/demo"
CHUNK = dict(file_path="src/one #1.py", start_line=6, end_line=7,
             source="def run():\n    start()", commit_hash="a" * 40, name="run")


def load(app, url):
    app.text_input[0].input(url)
    app.button[0].click().run()
    return app


class AppTests(unittest.TestCase):
    def test_repository_url(self):
        self.assertEqual(repository_url(REPO + ".git/"), REPO)
        for bad in ["http://github.com/org/demo", REPO + "/tree/main",
                    "https://github.com@other.org/a/b", REPO + "?q=test",
                    "https://github.com/org/..", "file:///tmp/repo"]:
            with self.assertRaises(ValueError):
                repository_url(bad)

    @patch("app.scan_repo")
    def test_private_temp_files(self, scan):
        def write(url, path, public_only):
            self.assertTrue(public_only)
            path.write_text(json.dumps([CHUNK]), encoding="utf-8")
        scan.side_effect = write
        self.assertEqual(load_repository(REPO), [CHUNK])
        load_repository(REPO)
        paths = [call.args[1] for call in scan.call_args_list]
        self.assertNotEqual(*paths)
        self.assertFalse(any(path.exists() for path in paths))

    def test_chat_and_switch(self):
        def scan(url, path, **kwargs):
            path.write_text(json.dumps([dict(CHUNK, name=url)]), encoding="utf-8")

        claim = dict(text="Calls start.", id="C1", quote="start()")
        with patch("scan_repo.scan_repo", side_effect=scan), \
                patch("ask.search", return_value=[CHUNK]) as search, \
                patch("ask.chat", return_value={"claims": [claim]}):
            first = load(AppTest.from_file("app.py").run(), REPO)
            self.assertFalse(first.exception)
            first.chat_input[0].set_value("What runs?").run()
            self.assertFalse(first.exception)
            self.assertEqual(first.code[0].value, CHUNK["source"])
            url = REPO + "/blob/" + "a" * 40 + "/src/one%20%231.py#L6-L7"
            self.assertEqual(source_url(REPO, CHUNK), url)
            self.assertEqual(first.get("link_button")[0].proto.url, url)
            first.chat_input[0].set_value("Next?").run()
            search.assert_called_with(first.session_state["chunks"], "Next?", top=5, mode="hybrid")
            second = load(AppTest.from_file("app.py").run(), REPO + "2")
            self.assertNotEqual(first.session_state["chunks"], second.session_state["chunks"])
            self.assertEqual(len(first.session_state["history"]), 2)
            load(first, REPO + "2")
            self.assertEqual(first.session_state["history"], [])
            self.assertFalse(first.chat_message)

    def test_reload_and_revision_change(self):
        revision = dict(CHUNK)

        def scan(url, path, **kwargs):
            path.write_text(json.dumps([revision]), encoding="utf-8")

        with patch("scan_repo.scan_repo", side_effect=scan), \
                patch("ask.ask", return_value=([], [CHUNK], {"C1"})):
            app = load(AppTest.from_file("app.py").run(), REPO)
            app.chat_input[0].set_value("Question").run()
            load(app, REPO)
            self.assertEqual(len(app.session_state["history"]), 1)
            load(app, "invalid")
            self.assertEqual(app.session_state["repo"], REPO)
            self.assertEqual(len(app.session_state["history"]), 1)
            revision["commit_hash"] = "b" * 40
            load(app, REPO)
            self.assertEqual(app.session_state["history"], [])
            self.assertFalse(app.exception)

    def test_bad_url(self):
        app = load(AppTest.from_file("app.py").run(), "invalid")
        self.assertIn("public repository", app.error[0].value)
        self.assertFalse(app.chat_input)
