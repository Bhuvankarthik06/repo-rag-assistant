import json
from unittest.mock import patch
import subprocess
import tempfile
import unittest
from pathlib import Path

from scan_repo import python_files, scan_repo


class ScannerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, data=b""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def test_clone_and_list_sorted_paths(self):
        self.write("z.py")
        self.write("src/a.py", b"def hello(): pass")
        self.write("notes.txt")
        self.commit_files()
        output = self.root / "chunks.json"
        self.assertEqual(scan_repo(self.root.as_uri(), output), ["src/a.py", "z.py"])
        self.assertEqual(json.loads(output.read_text())[0]["file_path"], "src/a.py")

    def commit_files(self):
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=Test", "-c", "user.email=test@example.org",
                      "commit", "-qm", "fixture"]):
            subprocess.run(["git", *args], cwd=self.root, check=True)

    def test_latin1_chunks_and_commit_hash(self):
        self.write("latin.py", "# coding: latin-1\nclass Café:\n    def read(self): return 'olé'\n".encode("latin-1"))
        self.commit_files()
        expected = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.root, text=True
        ).strip()
        output = self.root / "chunks.json"
        scan_repo(self.root.as_uri(), output)
        cls, method = json.loads(output.read_text(encoding="utf-8"))
        for chunk in (cls, method):
            self.assertEqual(chunk["commit_hash"], expected)
        self.assertIsNone(cls["parent_name"])
        self.assertEqual(method["parent_name"], "Café")
        self.assertEqual(method["source"], "    def read(self): return 'olé'")

    def test_skip_environments(self):
        for folder in (".venv", "src/venv", "env", ".tox", "custom"):
            self.write(f"{folder}/lib/module.py")
        self.write("custom/pyvenv.cfg")
        self.assertEqual(python_files(self.root), [])

    def test_binary_and_source_encodings(self):
        self.write("binary.py", b"a" * 70000 + b"\x00")
        self.write("bad.py", b"\xff\xfe")
        self.write("good.py", b"# coding: latin-1\n# caf\xe9")
        self.assertEqual(python_files(self.root), ["good.py"])

    def test_skip_links(self):
        self.write("real.py")
        (self.root / "link.py").symlink_to("real.py")
        self.assertEqual(python_files(self.root), ["real.py"])

    def test_unreadable_file(self):
        self.write("a.py")
        self.write("b.py")
        import tokenize
        original = tokenize.open

        def read(path):
            if path.name == "a.py":
                raise PermissionError("denied")
            return original(path)

        with patch("scan_repo.tokenize.open", read), self.assertLogs() as logs:
            self.assertEqual(python_files(self.root), ["b.py"])
        self.assertIn("a.py", logs.output[0])

    def test_timeout(self):
        with patch("scan_repo.subprocess.run") as run:
            run.side_effect = subprocess.TimeoutExpired("git", 3)
            with self.assertRaises(subprocess.TimeoutExpired):
                scan_repo("https://example.org/repo", timeout=3)
            self.assertEqual(run.call_args.kwargs["timeout"], 3)
            self.assertFalse(Path(run.call_args.args[0][-1]).parent.exists())
