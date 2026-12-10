import base64
import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from invoice_review.gemini import GeminiError, extract_synthetic_pdf

PDF = b"%PDF-1.4 synthetic stub"


class GeminiTests(unittest.TestCase):
    @patch.dict(os.environ, {"GEMINI_API_KEY": "local-test-placeholder"})
    @patch("invoice_review.gemini.urlopen")
    def test_request_and_shared_validation(self, open_url):
        fields = {
            "invoice_id": ["INV-003"], "issue_date": ["03.12.2026"],
            "currency": ["TRY"], "subtotal": ["800,00"], "tax": ["160,00"], "total": ["950,00"],
        }
        open_url.return_value = io.BytesIO(json.dumps({"candidates": [{
            "finishReason": "STOP", "content": {"parts": [{"text": json.dumps(fields)}]},
        }]}).encode())

        result = extract_synthetic_pdf(PDF)
        request = open_url.call_args.args[0]
        payload = json.loads(request.data)
        attachment = payload["contents"][0]["parts"][1]["inlineData"]
        self.assertEqual(base64.b64decode(attachment["data"]), PDF)
        self.assertEqual(attachment["mimeType"], "application/pdf")
        self.assertEqual(request.get_header("X-goog-api-key"), "local-test-placeholder")
        self.assertEqual(result.invoice_id, "INV-003")
        self.assertEqual(result.issues, ("total_mismatch",))

    @patch.dict(os.environ, {"GEMINI_API_KEY": ""})
    @patch("invoice_review.gemini.urlopen")
    def test_keyless_default_remains_available(self, open_url):
        with self.assertRaisesRegex(GeminiError, "GEMINI_API_KEY"):
            extract_synthetic_pdf(PDF)
        open_url.assert_not_called()

    @patch.dict(os.environ, {"GEMINI_API_KEY": "local-test-placeholder"})
    @patch("invoice_review.gemini.urlopen")
    def test_invalid_schema_does_not_produce_a_validation_result(self, open_url):
        open_url.return_value = io.BytesIO(b'{"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"{}"}]}}]}')
        with self.assertRaisesRegex(GeminiError, "invalid invoice schema"):
            extract_synthetic_pdf(PDF)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "local-test-placeholder"})
    @patch("invoice_review.gemini.urlopen")
    def test_http_error_does_not_include_provider_payload(self, open_url):
        open_url.side_effect = HTTPError("https://example.invalid", 429, "provider diagnostic", {}, None)
        with self.assertRaisesRegex(GeminiError, r"^Gemini returned HTTP 429\.$"):
            extract_synthetic_pdf(PDF)
