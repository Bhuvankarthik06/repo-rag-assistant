import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from search import main, search, tokenize


CHUNK = dict(name="handle_login", parent_name="AccountService",
             file_path="src/auth.py", source="verifyPassword()",
             start_line=4, end_line=9, commit_hash="a" * 40)


class SearchTests(unittest.TestCase):
    def test_identifier_words_and_full_names(self):
        self.assertEqual(tokenize("handle_login loginUser HTTPServer"),
                         ["handle_login", "handle", "login", "loginuser",
                          "login", "user", "httpserver", "http", "server"])

    def test_all_fields_single_chunk(self):
        for query in ["LOGIN", "handle_login", "account", "auth", "password"]:
            with self.subTest(query=query):
                self.assertEqual(search([CHUNK], query, mode="keyword"), [CHUNK])

    def test_ranking_and_limit(self):
        other = dict(CHUNK, name="logout", parent_name=None)
        query = "login password"
        self.assertEqual(search([other, CHUNK], query, mode="keyword"), [CHUNK, other])
        self.assertEqual(search([other, CHUNK], query, 1, "keyword"), [CHUNK])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "chunks.json"

    def test_cli(self):
        self.path.write_text(json.dumps([CHUNK]), encoding="utf-8")
        for query, expected in [
            ("where is login handled", "1. handle_login  src/auth.py:4-9  " + "a" * 40),
            ("missing", "No matches found."),
        ]:
            with redirect_stdout(io.StringIO()) as output:
                main([query, "--chunks", str(self.path), "--top", "5", "--mode", "keyword"])
            self.assertEqual(output.getvalue().strip(), expected)

    def test_input_errors(self):
        for data, query, message in [
            (None, "login", "not found"),
            ("", "login", "empty"),
            ("[]", "login", "empty"),
            (json.dumps([CHUNK]), "  ", "search word"),
        ]:
            with self.subTest(data=data):
                if data is not None:
                    self.path.write_text(data, encoding="utf-8")
                with redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit):
                    main([query, "--chunks", str(self.path)])
                self.assertIn(message, error.getvalue())
