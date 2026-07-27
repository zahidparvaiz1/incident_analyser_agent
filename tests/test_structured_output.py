import unittest
from unittest.mock import Mock, patch

from graph import normalize_category, parse_is_valid, invoke_with_fallback


class StructuredOutputTests(unittest.TestCase):
    def test_normalize_category_from_json(self):
        self.assertEqual(normalize_category('{"category": "db"}'), "DB")

    def test_normalize_category_from_plain_text(self):
        self.assertEqual(normalize_category('App incident'), "App")

    def test_parse_is_valid_from_json(self):
        self.assertTrue(parse_is_valid('{"is_valid": true}'))

    def test_parse_is_valid_from_plain_text(self):
        self.assertFalse(parse_is_valid('false'))

    def test_invoke_with_fallback_returns_fallback_when_model_raises(self):
        with patch("graph.llm", new=Mock()) as mock_llm:
            mock_llm.invoke.side_effect = Exception("boom")
            result = invoke_with_fallback("prompt", "fallback")

        self.assertEqual(result, "fallback")

    def test_invoke_with_fallback_returns_model_output_when_available(self):
        with patch("graph.llm", new=Mock()) as mock_llm:
            mock_llm.invoke.return_value = type("Resp", (), {"content": "ok"})()
            result = invoke_with_fallback("prompt", "fallback")

        self.assertEqual(result, "ok")


if __name__ == "__main__":
    unittest.main()
