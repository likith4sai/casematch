"""Public hosted RAG contract: test doubles only, no tokens or model calls."""
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from fastapi.testclient import TestClient

from apps.api import hosted, public
from apps.api.rag import candidates, prompt_for
from apps.api.retrieval import RetrievalEngine, case_documents

DEMO = {"query": "Fever, productive cough and focal lower-lobe opacity",
        "fictional_only": True, "method": "bm25", "selector": "hosted", "remote_ok": True}
ENV = {"CASEMATCH_CF_ACCOUNT_ID": "0" * 32, "CASEMATCH_CF_AI_TOKEN": "test_" + "x" * 35}


class APIHostedTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(public.app)
        self.service = hosted.HostedComparison()

    def send(self, **changes):
        with patch.object(public, "hosted", self.service):
            return self.client.post("/api/compare", json={**DEMO, **changes})

    def test_actual_selector_contract_and_cache(self):
        with patch.dict("os.environ", ENV), patch.object(hosted, "cloudflare_select", return_value="A") as call:
            result = self.send().json()
            self.assertEqual(result["state"], "grounded")
            self.assertEqual(result["selector"], "hosted")
            self.assertEqual(result["model"], hosted.MODEL_LABEL)
            self.assertEqual(result["hosted_state"], "completed")
            self.assertFalse(result["cached"])
            for citation in result["citations"]:
                canonical = self.client.get("/api/cases/" + citation["case_id"]).json()["case"]
                self.assertIn(citation["text"], [p["text"] for p in canonical["evidence"]
                                                if p["id"] == citation["evidence_id"]])
                self.assertIsNone(citation["source"])
            messages = call.call_args.args[0]
            self.assertEqual([m["role"] for m in messages], ["system", "user"])
            self.assertNotIn("<|im_start|>", str(messages))
            payload = json.loads(messages[1]["content"])
            self.assertEqual(payload["hypothetical_description"], DEMO["query"])
            self.assertEqual(payload["allowed_outputs"], ["A", "NONE"])
            self.assertNotIn("A,C", messages[0]["content"])
            self.assertEqual(self.send().json()["cached"], True)
            call.assert_called_once()

    def test_limit_and_cooldown_use_rules_no_extra_request(self):
        with patch.dict("os.environ", ENV), patch.object(hosted, "cloudflare_select", side_effect=hosted.HostedError("quota_or_rate_limit")) as call:
            for _ in range(2):
                result = self.send().json()
                self.assertEqual(result["state"], "grounded")
                self.assertEqual(result["selector"], "rules")
                self.assertIsNone(result["model"])
                self.assertEqual(result["hosted_state"], "fallback")
                self.assertEqual(result["fallback_reason"], "quota_or_rate_limit")
                self.assertNotIn("Local Qwen", result["message"])
            call.assert_called_once()

    def test_diagnostic_fallback_is_sanitized_and_visible(self):
        for reason, label in (
            ("authorization", "provider authorization rejected"),
            ("provider_http_400", "provider returned HTTP 400"),
            ("tls_verification", "provider TLS certificate verification failed"),
            ("invalid_response", "provider response format invalid"),
            ("secret provider response", "provider unavailable"),
        ):
            self.service = hosted.HostedComparison()
            with patch.dict("os.environ", ENV), patch.object(hosted, "cloudflare_select", side_effect=hosted.HostedError(reason)):
                result = self.send().json()
                self.assertEqual(result["selector"], "rules")
                self.assertIn(label, result["message"])
                self.assertNotIn("secret provider response", result["message"])

    def test_unconfigured_fallback(self):
        with patch.dict("os.environ", {"CASEMATCH_CF_ACCOUNT_ID": "", "CASEMATCH_CF_AI_TOKEN": ""}), patch.object(hosted, "cloudflare_select") as call:
            result = self.send().json()
            self.assertEqual(result["selector"], "rules")
            self.assertEqual(result["fallback_reason"], "not_configured")
            call.assert_not_called()

    def test_invalid_ids_prose_and_explicit_none_never_fall_back(self):
        for answer in ("Z", "A,A", "A,Z", "Take some medicine.", "", "NONE"):
            with self.subTest(answer=answer):
                self.service = hosted.HostedComparison()
                with patch.dict("os.environ", ENV), patch.object(hosted, "cloudflare_select", return_value=answer) as call:
                    result = self.send().json()
                    self.assertEqual(result["state"], "abstained")
                    self.assertEqual(result["citations"], [])
                    self.assertEqual(result["selector"], "hosted")
                    self.assertEqual(result["hosted_state"], "completed")
                    self.assertNotIn(answer if answer == "Take some medicine." else "unrelated-prose", result["message"])
                    call.assert_called_once()

    def test_unsupported_abstains_before_inference(self):
        with patch.dict("os.environ", ENV), patch.object(hosted, "cloudflare_select") as call:
            result = self.send(query="Abdominal distension and vomiting").json()
            self.assertEqual(result["state"], "abstained")
            self.assertEqual(result["hosted_state"], "not_needed")
            self.assertIsNone(result["model"])
            self.assertEqual(result["citations"], [])
            call.assert_not_called()

    def test_remote_consent_allowlist_and_private_isolation(self):
        with patch.dict("os.environ", ENV), patch.object(hosted, "cloudflare_select") as call:
            for changed in ({"remote_ok": None}, {"remote_ok": False},
                            {"query": "arbitrary clinical description"}, {"fictional_only": False}):
                self.assertEqual(self.send(**changed).status_code, 422)
            self.assertEqual(self.send(selector="qwen").status_code, 422)
            self.assertEqual(self.client.post("/api/private/import", json={}).status_code, 404)
            self.assertEqual(self.client.post("/api/live/compare", json={}).status_code, 404)
            self.assertEqual(self.send(selector="rules", remote_ok=None).json()["selector"], "rules")
            # No live inference just for status.
            status = self.client.get("/api/status").json()
            self.assertEqual(status["generation"], "configured")
            self.assertEqual(status["generation_model"], hosted.MODEL_LABEL)
            self.assertNotIn(ENV["CASEMATCH_CF_AI_TOKEN"], json.dumps(status))
            call.assert_not_called()

    def test_private_main_rejects_hosted_even_with_credentials(self):
        from apps.api.main import app as local_app
        with patch.dict("os.environ", ENV), patch.object(hosted, "cloudflare_select") as call:
            with TestClient(local_app) as client:
                self.assertEqual(client.post("/api/compare", json=DEMO).status_code, 422)
            call.assert_not_called()

    def test_conflicting_case_passages_never_sent(self):
        engine = RetrievalEngine(case_documents(public.corpus))
        query = "Sudden breathlessness and sharp chest pain. No cough."
        with patch.dict("os.environ", ENV), patch.object(hosted, "cloudflare_select", return_value="NONE") as call:
            result = self.service.compare(query, "bm25", engine, public.corpus, public.review)
            call.assert_called_once()
            records = json.loads(call.call_args.args[0][1]["content"])["retrieved_observations"]
            self.assertTrue(all("dry cough" not in r["observation"] and "productive cough" not in r["observation"] for r in records))
            self.assertEqual(result["state"], "abstained")

    def test_adapter_refuses_noncanonical_text(self):
        engine = RetrievalEngine(case_documents(public.corpus))
        ranked, _, _ = engine.search(DEMO["query"], "bm25")
        prompt = prompt_for(DEMO["query"], candidates(DEMO["query"], ranked, public.corpus))
        prompt = prompt.replace("The invented adult describes fever", "The real patient describes fever")
        adapter = hosted.HostedSelector(DEMO["query"], public.corpus, lambda _: self.fail("Outbound call not allowed"))
        with self.assertRaises(hosted.HostedError):
            adapter.select(prompt, "")


class TransportTests(unittest.TestCase):
    class Response(io.BytesIO):
        status = 200

    def test_pinned_https_endpoint_and_bounded_payload(self):
        messages = [{"role": "system", "content": "Select IDs only"}, {"role": "user", "content": "Fictional evidence"}]
        response = self.Response(json.dumps({"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":" A,C\n"}}]}).encode())
        with patch.dict("os.environ", ENV), patch.object(hosted, "build_opener") as opener:
            opener.return_value.open.return_value = response
            self.assertEqual(hosted.cloudflare_select(messages), "A,C")
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, "https://api.cloudflare.com/client/v4/accounts/" + ENV["CASEMATCH_CF_ACCOUNT_ID"] + "/ai/v1/chat/completions")
            self.assertEqual(req.method, "POST")
            self.assertEqual(json.loads(req.data)["max_tokens"], hosted.MAX_TOKENS)
            self.assertEqual(json.loads(req.data)["model"], hosted.MODEL)
            self.assertFalse(json.loads(req.data)["stream"])
            self.assertEqual(req.get_header("Authorization"), "Bearer " + ENV["CASEMATCH_CF_AI_TOKEN"])
            self.assertIsInstance(opener.call_args.args[0], hosted.NoRedirect)
            opener.return_value.open.assert_called_once()

    def test_transport_429_and_401_sanitize(self):
        for code, reason in ((429, "quota_or_rate_limit"), (401, "authorization"), (400, "provider_http_400")):
            with self.subTest(code=code), patch.dict("os.environ", ENV), patch.object(hosted, "build_opener") as opener:
                opener.return_value.open.side_effect = HTTPError("https://example.invalid", code, "secret", {}, io.BytesIO(b"secret"))
                with self.assertRaises(hosted.HostedError) as exc:
                    hosted.cloudflare_select([])
                self.assertEqual(str(exc.exception), reason)
                opener.return_value.open.assert_called_once()

    def test_bounded_response_and_invalid_envelope(self):
        for body in (b"x" * (hosted.MAX_RESPONSE + 1), b'{"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":3}}]}', b'{"choices":[{"finish_reason":"length","message":{"role":"assistant","content":"A"}}]}', b'{"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"A","tool_calls":[{"id":"X"}]}}]}', b'{"success":false,"result":{"response":"A"}}'):
            with self.subTest(body=body[:30]), patch.dict("os.environ", ENV), patch.object(hosted, "build_opener") as opener:
                opener.return_value.open.return_value = self.Response(body)
                with self.assertRaises(hosted.HostedError) as exc:
                    hosted.cloudflare_select([])
                self.assertEqual(str(exc.exception), "invalid_response")
