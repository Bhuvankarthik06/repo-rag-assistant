import tempfile
import unittest
from unittest.mock import patch

from search import reciprocal_rank_fusion, search
from semantic import semantic_ranking


class RetrievalTests(unittest.TestCase):
    def test_fusion_rewards_agreement(self):
        self.assertEqual(reciprocal_rank_fusion([0, 1], [2, 1]), [1, 0, 2])
        self.assertEqual(reciprocal_rank_fusion([], [2, 0]), [2, 0])

    def test_default_hybrid_and_semantic(self):
        chunks = [dict(name=name, file_path="a.py", source="")
                  for name in ["login", "login_user", "other", "extra"]]
        with patch("search.semantic_ranking", return_value=[2, 1, 3, 0]):
            self.assertEqual(search(chunks, "login", 1, "semantic"), [chunks[2]])
            self.assertEqual(search(chunks, "login", 1), [chunks[1]])

    def test_real_long_chunk_and_changed_snapshot(self):
        query = "recover a forgotten password by email"
        filler = "resize image and crop photo " * 150
        first = dict(name="process", file_path="a.py", source=filler)
        second = dict(first, source=filler + (query + " ") * 30)
        with tempfile.TemporaryDirectory() as directory:
            def rank(chunks):
                return semantic_ranking(chunks, query, 2, directory)

            self.assertEqual(rank([first, second]), [1, 0])
            self.assertEqual(rank([first, second]), [1, 0])
            # Only the source changes. Stale embeddings would reverse this order.
            self.assertEqual(rank([second, first]), [0, 1])
            self.assertEqual(rank([first]), [0])
