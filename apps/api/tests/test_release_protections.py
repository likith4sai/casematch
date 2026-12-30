"""Local browser protections; no network calls or model startup."""
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from apps.api import main

PAYLOAD = {"query": "fever cough", "fictional_only": True}

class ReleaseProtectionTests(unittest.TestCase):
    def test_same_origin_and_cli(self):
        with TestClient(main.app) as client:
            for headers in ({}, {"origin": "http://testserver", "sec-fetch-site": "same-origin"}):
                self.assertEqual(client.post("/api/search", json=PAYLOAD, headers=headers).status_code, 200)

    def test_cross_origin_rejected_before_search(self):
        with TestClient(main.app) as client, patch.object(main.engine, "search") as search:
            for headers in (
                {"origin": "https://example.org"},
                {"origin": "null"},
                {"origin": "http://testserver:9999"},
                {"sec-fetch-site": "cross-site"},
                {"sec-fetch-site": "same-site"},
            ):
                response = client.post("/api/search", json=PAYLOAD, headers=headers)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertNotIn("fever cough", response.text)
            search.assert_not_called()

    def test_private_mode_not_forwarded_by_header(self):
        with patch.object(main, "live_enabled", True):
            with TestClient(main.app, client=("198.51.100.1", 12345)) as client:
                response = client.get("/api/status", headers={"X-Forwarded-For": "127.0.0.1"})
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_html_and_api_security_headers(self):
        with TestClient(main.app) as client:
            for path in ("/", "/api/status", "/api/cases/missing"):
                response = client.get(path)
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
                self.assertIn("connect-src 'self'", response.headers["Content-Security-Policy"])
                self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(response.headers["Cache-Control"], "no-store")
