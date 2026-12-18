import unittest
from unittest.mock import patch
from docdesk import rag

class GeminiPreview(unittest.TestCase):
    @patch.object(rag, "GEMINI", True)
    @patch.object(rag, "gemini")
    def test_blocks_non_demo_input_before_network(self, api):
        with self.assertRaises(ValueError):
            rag.embed(["unapproved content"], query=True)
        with self.assertRaises(ValueError):
            rag.embed(["unapproved manual"])
        with self.assertRaises(ValueError):
            rag.generate("unapproved content", [])
        api.assert_not_called()

    @patch.object(rag, "GEMINI", True)
    @patch.object(rag, "gemini")
    def test_uses_actual_passage_for_cited_answer(self, api):
        q = "How long does a CSV export link last?"
        p = next(p for p in rag.MANUAL if p["id"] == "D2")
        api.return_value = {"candidates": [{"content": {"parts": [{"text": '{"choice":"D2-2"}'}]}}]}
        self.assertEqual(rag.generate(q, [p])["source_id"], "D2")
        with self.assertRaises(ValueError):
            rag.generate(q, [dict(p, body="changed")])
        self.assertEqual(api.call_count, 1)
