"""Unit checks for structured references, separate from actual model evaluation."""
import io
import json
import unittest
from unittest.mock import patch

from app.rag import generate


class GenerationContractTests(unittest.TestCase):
    evidence = [{"id": "allowed-one", "text": "Test evidence"}]

    def call_with_answer(self, source_ids):
        answer = {"recommendation": "Take a short break for 5 minutes.", "why_this_may_help": "Test explanation", "source_ids": source_ids}
        response = io.BytesIO(json.dumps({"message": {"content": json.dumps(answer)}}).encode())
        with patch.dict("os.environ", {"AI_PROVIDER": "ollama", "OLLAMA_MODEL": "test-model"}), patch("app.rag.urllib.request.urlopen", return_value=response) as request:
            result = generate({}, self.evidence, 5)
            payload = json.loads(request.call_args.args[0].data)
        return result, payload

    def test_schema_constrains_ids_to_retrieved_evidence(self):
        result, payload = self.call_with_answer(["allowed-one"])
        ids = payload["format"]["properties"]["source_ids"]
        self.assertEqual(ids["items"]["enum"], ["allowed-one"])
        self.assertEqual(ids["minItems"], 1)
        self.assertEqual(ids["maxItems"], 1)
        self.assertEqual(result["source_ids"], ["allowed-one"])

    def test_unknown_id_is_rejected_after_generation(self):
        with self.assertRaisesRegex(ValueError, "Invalid evidence references"):
            self.call_with_answer(["invented-id"])

    def test_empty_citations_are_rejected_after_generation(self):
        with self.assertRaisesRegex(ValueError, "Invalid evidence references"):
            self.call_with_answer([])

    def test_truncation_is_reported_as_model_failure(self):
        response = io.BytesIO(json.dumps({"done_reason": "length", "message": {"content": "incomplete"}}).encode())
        with patch.dict("os.environ", {"AI_PROVIDER": "ollama"}), patch("app.rag.urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "output token limit"):
                generate({}, self.evidence, 5)

    def test_placeholder_is_rejected_even_with_valid_citations(self):
        answer = {"recommendation": "string", "why_this_may_help": "string", "source_ids": ["allowed-one"]}
        response = io.BytesIO(json.dumps({"message": {"content": json.dumps(answer)}}).encode())
        with patch.dict("os.environ", {"AI_PROVIDER": "ollama"}), patch("app.rag.urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(ValueError, "placeholder"):
                generate({}, self.evidence, 5)

    def test_missing_duration_is_rejected(self):
        answer = {"recommendation": "Take a short break.", "why_this_may_help": "Test explanation", "source_ids": ["allowed-one"]}
        response = io.BytesIO(json.dumps({"message": {"content": json.dumps(answer)}}).encode())
        with patch.dict("os.environ", {"AI_PROVIDER": "ollama"}), patch("app.rag.urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(ValueError, "duration"):
                generate({}, self.evidence, 5)

    def test_unsourced_breath_count_is_rejected(self):
        answer = {"recommendation": "For 5 minutes, inhale for 4 seconds and exhale for 6 seconds.", "why_this_may_help": "Test explanation", "source_ids": ["allowed-one"]}
        response = io.BytesIO(json.dumps({"message": {"content": json.dumps(answer)}}).encode())
        with patch.dict("os.environ", {"AI_PROVIDER": "ollama"}), patch("app.rag.urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(ValueError, "unsupported wellness details"):
                generate({}, self.evidence, 5)


if __name__ == "__main__":
    unittest.main()
