import unittest

from chunker import chunk_python


class ChunkTests(unittest.TestCase):
    def test_decorators_and_scopes(self):
        source = """@register
class Café:
    @staticmethod
    @trace
    async def make():
        def inner(): pass
        return inner

@trace
def run(): pass
"""
        chunks = chunk_python("src/app.py", source)
        self.assertEqual(
            [(c["kind"], c["name"], c["start_line"], c["end_line"]) for c in chunks],
            [("class", "Café", 1, 7), ("method", "make", 3, 7),
             ("function", "inner", 6, 6), ("function", "run", 9, 10)],
        )
        for chunk in chunks:
            self.assertEqual(chunk["file_path"], "src/app.py")
            lines = source.splitlines()[chunk["start_line"] - 1:chunk["end_line"]]
            self.assertEqual(chunk["source"], "\n".join(lines))

    def test_partial_recovery(self):
        with self.assertLogs() as logs:
            chunks = chunk_python("broken.py", "def ok(): pass\n\ndef broken(\n")
        self.assertIn("broken.py", logs.output[0])
        self.assertEqual([c["name"] for c in chunks], ["ok"])
