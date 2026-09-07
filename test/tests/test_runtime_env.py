from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import runtime_env  # noqa: E402


class RuntimeEnvTests(unittest.TestCase):
    def test_load_backend_env_reads_utf8_sig_env_files(self):
        original_key = os.environ.pop("DEEPSEEK_API_KEY", None)
        original_base = os.environ.pop("DEEPSEEK_API_BASE", None)
        original_model = os.environ.pop("DEEPSEEK_MODEL", None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                env_dir = Path(tmp)
                (env_dir / ".env").write_text(
                    "\ufeffDEEPSEEK_API_KEY=test-key\n"
                    "DEEPSEEK_API_BASE=https://api.deepseek.test/v1\n"
                    "DEEPSEEK_MODEL=test-model\n",
                    encoding="utf-8",
                )
                fake_file = env_dir / "runtime_env.py"
                fake_file.write_text("", encoding="utf-8")
                with patch.object(runtime_env, "__file__", str(fake_file)):
                    runtime_env.load_backend_env()
            self.assertEqual("test-key", os.getenv("DEEPSEEK_API_KEY"))
            self.assertEqual("https://api.deepseek.test/v1", os.getenv("DEEPSEEK_API_BASE"))
            self.assertEqual("test-model", os.getenv("DEEPSEEK_MODEL"))
        finally:
            if original_key is not None:
                os.environ["DEEPSEEK_API_KEY"] = original_key
            if original_base is not None:
                os.environ["DEEPSEEK_API_BASE"] = original_base
            if original_model is not None:
                os.environ["DEEPSEEK_MODEL"] = original_model


if __name__ == "__main__":
    unittest.main()
