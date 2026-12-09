import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services import file_parser
from services import orchestrator as tools


class TestFileParserAndReports(unittest.TestCase):
    def test_redact_secrets_patterns(self):
        sample = (
            'password=superSecret123\n'
            'passwd = "quotedPassword!"\n'
            "secret='singleSecret'\n"
            'community=public_snmp\n'
            'api_key=sk-abc123456789\n'
            'api-key: my-key-xyz\n'
            '{"token": "tok_999888", "max_tokens": 4096}\n'
            'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\n'
            '-----BEGIN RSA PRIVATE KEY-----\n'
            'MIIEowIBAAKCAQEAtestkeydata\n'
            '-----END RSA PRIVATE KEY-----\n'
        )
        res = file_parser.extract_file_content("router.rsc", sample.encode("utf-8"))
        out = res["text"]

        self.assertNotIn("superSecret123", out)
        self.assertNotIn("quotedPassword!", out)
        self.assertNotIn("singleSecret", out)
        self.assertNotIn("public_snmp", out)
        self.assertNotIn("sk-abc123456789", out)
        self.assertNotIn("my-key-xyz", out)
        self.assertNotIn("tok_999888", out)
        self.assertNotIn("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9", out)
        self.assertNotIn("MIIEowIBAAKCAQEAtestkeydata", out)
        self.assertIn("[REDACTED]", out)
        self.assertIn("[REDACTED:PRIVATE_KEY]", out)
        self.assertIn('"max_tokens": 4096', out)

    def test_redact_secrets_noc_env_url_and_raw_tokens(self):
        sample = (
            "/interface wireguard peers add private-key=wgPrivKey123== preshared-key=wgPsk456==\n"
            "/interface wireless security-profiles set [find] wpa2-pre-shared-key=WifiRahasia99\n"
            '/snmp community add name=noc_snmp_ro addresses=10.0.0.0/8\n'
            "enable secret 5 $1$mERr$hx5rVt7rPNoS4wqbXKX7m0\n"
            "username netadmin password 7 0822455D0A16\n"
            "snmp-server community corpSecretRO RO\n"
            "key-string 7 121A0C041104\n"
            'encrypted-password "$6$saltsalt$hashedpass"\n'
            "DB_PASSWORD=pgPassUnquoted1\n"
            "SECRET_KEY=djangoSecretKey99\n"
            "DASHSCOPE_API_KEY=dsKeyAbc987654\n"
            "https://nocuser:PassUrl99@10.10.1.1/api\n"
            "token mentah sk-live1234567890abcd AKIAIOSFODNN7EXAMPLE ghp_1234567890abcdefABCD\n"
            '{"max_tokens": 4096}\n'
        )
        out = file_parser.redact_secrets(sample)
        leaked_values = [
            "wgPrivKey123==",
            "wgPsk456==",
            "WifiRahasia99",
            "noc_snmp_ro",
            "$1$mERr$hx5rVt7rPNoS4wqbXKX7m0",
            "0822455D0A16",
            "corpSecretRO",
            "121A0C041104",
            "$6$saltsalt$hashedpass",
            "pgPassUnquoted1",
            "djangoSecretKey99",
            "dsKeyAbc987654",
            "PassUrl99",
            "sk-live1234567890abcd",
            "AKIAIOSFODNN7EXAMPLE",
            "ghp_1234567890abcdefABCD",
        ]
        for secret in leaked_values:
            self.assertNotIn(secret, out, msg=f"Secret leaked: {secret}")
        self.assertIn('"max_tokens": 4096', out)
        self.assertIn("https://nocuser:[REDACTED]@10.10.1.1/api", out)

    def test_reject_env_files(self):
        for name in (".env", ".env.local", "prod.env"):
            with self.assertRaises(file_parser.FileParseError):
                file_parser.extract_file_content(name, b"API_KEY=12345")

    def test_simpan_laporan_md_absolute_path_and_no_doc_body(self):
        orig_cwd = os.getcwd()
        created_path: Path | None = None
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                rel_name = tools.simpan_laporan_md(
                    kasus="Diagnosa BGP flap",
                    juri_aktif="Mock Jury",
                    prob_model={"ModelA": 1.0},
                    prob_risiko={"rendah": 1.0},
                    skor_sepakat=0.9,
                    confidence=0.85,
                    jawaban_final="Solusi singkat.",
                    attachment_names=["bgp.log", "router.rsc"],
                )
                created_path = BACKEND_DIR / rel_name
                self.assertTrue(created_path.exists())
                content = created_path.read_text(encoding="utf-8")
                self.assertIn("# Kasus: Diagnosa BGP flap", content)
                self.assertIn("bgp.log, router.rsc", content)
            finally:
                os.chdir(orig_cwd)
                if created_path and created_path.exists():
                    created_path.unlink()


if __name__ == "__main__":
    unittest.main()
