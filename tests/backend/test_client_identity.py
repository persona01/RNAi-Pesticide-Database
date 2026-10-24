from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, jsonify, request


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.client_identity import client_ip  # noqa: E402


def build_app():
    app = Flask(__name__)

    @app.get("/ip")
    def ip():
        return jsonify({"ip": client_ip(request)})

    return app


class ClientIdentityTests(unittest.TestCase):
    def setUp(self):
        self.client = build_app().test_client()

    def test_client_supplied_forwarded_entry_is_ignored(self):
        # A client that sends its own X-Forwarded-For must not choose its identity.
        response = self.client.get(
            "/ip", headers={"X-Forwarded-For": "1.2.3.4, 203.0.113.9"}
        )
        self.assertEqual(response.json["ip"], "203.0.113.9")

    def test_two_trusted_hops_take_the_oldest_trusted_entry(self):
        with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "2"}):
            response = self.client.get(
                "/ip",
                headers={"X-Forwarded-For": "1.2.3.4, 203.0.113.9, 127.0.0.1"},
            )
        self.assertEqual(response.json["ip"], "203.0.113.9")

    def test_invalid_hop_count_falls_back_to_one(self):
        with patch.dict(os.environ, {"TRUSTED_PROXY_HOPS": "not-a-number"}):
            response = self.client.get(
                "/ip", headers={"X-Forwarded-For": "1.2.3.4, 203.0.113.9"}
            )
        self.assertEqual(response.json["ip"], "203.0.113.9")

    def test_real_ip_header_used_without_forwarded_for(self):
        response = self.client.get("/ip", headers={"X-Real-IP": "198.51.100.7"})
        self.assertEqual(response.json["ip"], "198.51.100.7")

    def test_remote_address_is_the_last_resort(self):
        response = self.client.get("/ip")
        self.assertEqual(response.json["ip"], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
