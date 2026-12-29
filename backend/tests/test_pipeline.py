"""Unit tests for deterministic invoice calculation and Gemini extraction."""

import csv
import io
import json
import os
import sys
import unittest
import urllib.error
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import calculator
import db
import gemini_extractor
import validators
from errors import BadRequestError, ConfigurationError, ExternalServiceError


class TestCalculatorAgainstSampleCSV(unittest.TestCase):
    """Verify calculator.py matches pharma_samples_summary.csv to the exact paisa."""

    def test_all_sample_invoices_match_csv(self):
        csv_path = PROJECT_ROOT / "sample_invoices" / "pharma_samples_summary.csv"
        by_file: dict[str, dict] = defaultdict(lambda: {"items": [], "grand_total": None})

        with csv_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                entry = by_file[row["file"]]
                entry["grand_total"] = row["invoice_grand_total_rs"]
                entry["items"].append(
                    {
                        "description": row["description"],
                        "hsn": row["hsn"],
                        "batch": row["batch"],
                        "expiry": row["expiry"],
                        "qty": row["qty"],
                        "list_price": row["list_price"],
                        "disc": row["disc_per_unit_rs"],
                        "tax_pct": row["tax_pct"],
                        "printed_line_amount": row["line_amount_rs"],
                        "_expected_taxable": Decimal(row["taxable_rs"].replace(",", "")),
                        "_expected_tax": Decimal(row["tax_rs"].replace(",", "")),
                        "_expected_amount": Decimal(row["line_amount_rs"].replace(",", "")),
                    }
                )

        self.assertEqual(len(by_file), 4)
        for file_name, data in by_file.items():
            result = calculator.calculate_invoice(
                {
                    "printed_grand_total": data["grand_total"],
                    "items": data["items"],
                }
            )
            self.assertEqual(result["calculation_source"], "line_items")
            self.assertEqual(result["source"], "gemini_extracted+function_calculated")
            self.assertTrue(result["matches_printed"], f"Mismatch in {file_name}: {result}")
            self.assertEqual(result["discrepancy"], 0.0, f"Non-zero diff in {file_name}")

            expected_grand = Decimal(data["grand_total"].replace(",", ""))
            self.assertEqual(Decimal(f"{result['amount']:.2f}"), expected_grand)

            for raw, calc in zip(data["items"], result["items"]):
                self.assertEqual(
                    Decimal(f"{calc['taxable']:.2f}"),
                    raw["_expected_taxable"],
                    f"Taxable mismatch in {file_name} / {raw['description']}",
                )
                self.assertEqual(
                    Decimal(f"{calc['tax']:.2f}"),
                    raw["_expected_tax"],
                    f"Tax mismatch in {file_name} / {raw['description']}",
                )
                self.assertEqual(
                    Decimal(f"{calc['amount']:.2f}"),
                    raw["_expected_amount"],
                    f"Amount mismatch in {file_name} / {raw['description']}",
                )
                self.assertTrue(calc["line_matches_printed"])

    def test_ignores_wrong_printed_totals_and_flags_discrepancy(self):
        result = calculator.calculate_invoice(
            {
                "printed_grand_total": 999.99,
                "items": [
                    {
                        "description": "Paracetamol 500mg",
                        "qty": 2,
                        "list_price": 20.0,
                        "disc": 0.0,
                        "tax_pct": 5.0,
                        "printed_line_amount": 100.0,  # intentionally wrong
                    }
                ],
            }
        )
        # Calculated amount must be 2 * 20 * 1.05 = 42.00, NOT 999.99 or 100.00
        self.assertEqual(result["amount"], 42.0)
        self.assertEqual(result["printed_grand_total"], 999.99)
        self.assertEqual(result["discrepancy"], -957.99)
        self.assertFalse(result["matches_printed"])
        self.assertEqual(result["items"][0]["amount"], 42.0)
        self.assertEqual(result["items"][0]["line_discrepancy"], -58.0)
        self.assertFalse(result["items"][0]["line_matches_printed"])

    def test_separate_cgst_and_sgst_pct(self):
        result = calculator.calculate_invoice(
            {
                "items": [
                    {
                        "description": "Test Med",
                        "qty": 10,
                        "list_price": 100,
                        "disc": 10,
                        "cgst_pct": 6,
                        "sgst_pct": 6,
                    }
                ]
            }
        )
        item = result["items"][0]
        self.assertEqual(item["tax_pct"], 12.0)
        self.assertEqual(item["taxable"], 900.0)
        self.assertEqual(item["tax"], 108.0)
        self.assertEqual(item["amount"], 1008.0)

    def test_discount_percent_roundtrip(self):
        first = calculator.calculate_invoice(
            {
                "items": [
                    {
                        "description": "Syrup",
                        "qty": 2,
                        "list_price": 100,
                        "disc": None,
                        "disc_pct": 10,
                        "tax_pct": 5,
                    }
                ]
            }
        )
        # 2 * 90 = 180 taxable, 9 tax, 189 total
        self.assertEqual(first["amount"], 189.0)

        # Round-trip through calculator again (simulating client -> POST /api/claims)
        second = calculator.calculate_invoice({"items": first["items"]})
        self.assertEqual(second["amount"], 189.0)

    def test_printed_total_fallback_when_no_line_items(self):
        result = calculator.calculate_invoice({"printed_grand_total": 40.0, "items": []})
        self.assertEqual(result["amount"], 40.0)
        self.assertEqual(result["calculation_source"], "printed_total")
        self.assertEqual(result["source"], "gemini_printed_total")
        self.assertEqual(result["discrepancy"], 0.0)

    def test_missing_qty_or_price_flagged_not_guessed(self):
        result = calculator.calculate_invoice(
            {
                "printed_grand_total": 999.0,  # must NOT silently override incomplete line items
                "items": [{"description": "Incomplete Item", "qty": 3, "list_price": None}],
            }
        )
        self.assertEqual(result["items"][0]["missing_fields"], ["list_price"])
        self.assertIsNone(result["items"][0]["list_price"])
        self.assertEqual(result["items"][0]["amount"], 0.0)
        self.assertEqual(result["amount"], 0.0)
        self.assertEqual(result["incomplete_item_count"], 1)
        self.assertEqual(result["source"], "incomplete_line_items")
        self.assertEqual(result["calculation_source"], "none")

        # Round-trip through validate_claim_payload: must stay flagged as incomplete,
        # NOT silently coerced to qty=0/list_price=0.
        validated, errors = validators.validate_claim_payload(
            {
                "hospital_id": "apollo",
                "period_from": "2026-12-01",
                "period_to": "2026-12-10",
                "invoices": [
                    {
                        "name": "incomplete.pdf",
                        "size": 100,
                        "amount": 999.0,
                        "items": result["items"],
                    }
                ],
            }
        )
        self.assertIsNone(validated)
        self.assertTrue(any("missing qty or list price" in e["message"] for e in errors))

    def test_decimal_running_totals_no_float_drift(self):
        cum, total = calculator.calculate_running_totals([0.1, 0.2, 0.3])
        self.assertEqual(cum, [0.1, 0.3, 0.6])
        self.assertEqual(total, 0.6)

    def test_item_claim_value_formula(self):
        # mrp=134.52 -> ptr = 134.52 / 1.14 / 1.18 = 100.00
        # discount_pct=10 -> pti = 90.00, diff = 10.00, qty=5 -> claim_value = 50.00
        res = calculator.calculate_item_claim_value(134.52, 10, 5)
        self.assertEqual(res["ptr"], 100.0)
        self.assertEqual(res["pti"], 90.0)
        self.assertEqual(res["diff"], 10.0)
        self.assertEqual(res["claim_value"], 50.0)

    def test_flat_discount_derives_disc_pct(self):
        # list_price=80, disc=5 -> disc_pct = 6.25%
        res = calculator.calculate_invoice(
            {"items": [{"description": "Cough Syrup", "qty": 1, "list_price": 80, "disc": 5, "tax_pct": 12}]}
        )
        self.assertEqual(res["items"][0]["disc_pct"], 6.25)

    def test_claim_total_uses_claim_value_when_adjustments_sent(self):
        payload = {
            "hospital_id": "apollo",
            "period_from": "2026-12-01",
            "period_to": "2026-12-10",
            "invoices": [
                {
                    "name": "inv1.pdf",
                    "size": 100,
                    "items": [
                        {
                            "description": "Paracetamol 500mg",
                            "qty": 5,
                            "list_price": 20.0,
                            "disc": 0.0,
                            "tax_pct": 5.0,
                        }
                    ],
                }
            ],
            "item_claim_adjustments": [
                {"description": "Paracetamol 500mg", "mrp": 134.52, "discount": 10}
            ],
        }
        validated, errors = validators.validate_claim_payload(payload)
        self.assertEqual(errors, [])
        assert validated is not None
        # Invoice amount is 5 * 20 * 1.05 = 105.00, but Total Claim Amount = Claim Value = 50.00
        self.assertEqual(validated["invoices"][0]["amount"], 105.0)
        self.assertEqual(validated["total_amount"], 50.0)


class TestGeminiExtractor(unittest.TestCase):
    """Verify Gemini extraction-only behavior and error handling."""

    def test_missing_api_key_raises_config_error(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            with self.assertRaises(ConfigurationError):
                gemini_extractor.extract_invoice_with_gemini("pdf", b"%PDF-1.4 test")

    def test_unsupported_extension_raises_bad_request(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=False):
            with self.assertRaises(BadRequestError):
                gemini_extractor.extract_invoice_with_gemini("xlsx", b"PK\x03\x04")

    def test_successful_extraction_normalizes_raw_fields_only(self):
        fake_extracted = {
            "invoice_number": "0002/25-26",
            "invoice_date": "12-Aug-25",
            "vendor_name": "My Company",
            "printed_grand_total": 42.0,
            "items": [
                {
                    "description": "Paracetamol 500mg",
                    "hsn": "3004",
                    "batch": "B1234",
                    "expiry": "12/26",
                    "qty": 2,
                    "list_price": 20.0,
                    "disc": 0,
                    "tax_pct": 5.0,
                    "printed_line_amount": 42.0,
                    "taxable": 99999.0,  # should be stripped/ignored
                    "tax": 99999.0,      # should be stripped/ignored
                }
            ],
        }
        fake_api_resp = {
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(fake_extracted)}]}}
            ]
        }

        class FakeResp:
            def read(self):
                return json.dumps(fake_api_resp).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        captured_req = {}

        def fake_urlopen(req, timeout=None):
            captured_req["url"] = req.full_url
            captured_req["headers"] = dict(req.header_items())
            captured_req["body"] = json.loads(req.data.decode("utf-8"))
            return FakeResp()

        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "fake-key", "GEMINI_MODEL": "gemini-3.5-flash-lite"}),
            patch("urllib.request.urlopen", side_effect=fake_urlopen),
        ):
            raw = gemini_extractor.extract_invoice_with_gemini("pdf", b"%PDF-1.4 fake")

        self.assertIn("models/gemini-3.5-flash-lite:generateContent", captured_req["url"])
        self.assertEqual(captured_req["headers"].get("X-goog-api-key"), "fake-key")
        self.assertEqual(captured_req["body"]["generationConfig"]["temperature"], 0)
        self.assertEqual(
            captured_req["body"]["generationConfig"]["responseMimeType"], "application/json"
        )
        # Stripped any AI-computed fields
        self.assertNotIn("taxable", raw["items"][0])
        self.assertNotIn("tax", raw["items"][0])
        # Deterministic function computes them
        calculated = calculator.calculate_invoice(raw)
        self.assertEqual(calculated["amount"], 42.0)
        self.assertEqual(calculated["items"][0]["taxable"], 40.0)
        self.assertEqual(calculated["items"][0]["tax"], 2.0)

    def test_http_error_raises_external_service_error(self):
        err_body = io.BytesIO(json.dumps({"error": {"message": "API key invalid"}}).encode("utf-8"))
        http_err = urllib.error.HTTPError("https://example.com", 400, "Bad Request", {}, err_body)
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "bad-key"}),
            patch("urllib.request.urlopen", side_effect=http_err) as mock_open,
        ):
            with self.assertRaises(ExternalServiceError) as ctx:
                gemini_extractor.extract_invoice_with_gemini("txt", b"Total: 10")
        self.assertIn("API key invalid", ctx.exception.message)
        self.assertEqual(mock_open.call_count, 1)  # non-retryable 400 fails immediately

    def test_retries_transient_503_then_succeeds(self):
        err_body = io.BytesIO(
            json.dumps({"error": {"message": "high demand"}}).encode("utf-8")
        )
        http_503 = urllib.error.HTTPError(
            "https://example.com", 503, "Service Unavailable", {}, err_body
        )
        fake_extracted = {"printed_grand_total": 42.0, "items": []}
        fake_api_resp = {
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(fake_extracted)}]}}
            ]
        }

        class FakeResp:
            def read(self):
                return json.dumps(fake_api_resp).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "fake-key"}),
            patch("time.sleep") as mock_sleep,
            patch("urllib.request.urlopen", side_effect=[http_503, FakeResp()]) as mock_open,
        ):
            raw = gemini_extractor.extract_invoice_with_gemini("txt", b"Total: 42")

        self.assertEqual(raw["printed_grand_total"], 42.0)
        self.assertEqual(mock_open.call_count, 2)
        mock_sleep.assert_called_once()


class TestValidatorsServerSideRecalc(unittest.TestCase):
    """Ensure validate_claim_payload never trusts client-calculated amounts."""

    def test_recalculates_claim_from_raw_items(self):
        payload = {
            "hospital_id": "apollo",
            "period_from": "2026-12-01",
            "period_to": "2026-12-10",
            "invoices": [
                {
                    "name": "inv1.pdf",
                    "size": 123,
                    "amount": 999999.0,  # tampered client total
                    "items": [
                        {
                            "description": "Paracetamol 500mg",
                            "qty": 2,
                            "list_price": 20.0,
                            "disc": 0.0,
                            "tax_pct": 5.0,
                            "taxable": 999.0,  # tampered
                            "tax": 999.0,      # tampered
                            "amount": 999.0,   # tampered
                        }
                    ],
                },
                {
                    "name": "inv2.pdf",
                    "size": 456,
                    "amount": 100.0,  # non-itemized invoice
                    "items": [],
                },
            ],
        }
        validated, errors = validators.validate_claim_payload(payload)
        self.assertEqual(errors, [])
        assert validated is not None
        self.assertEqual(validated["invoices"][0]["amount"], 42.0)
        self.assertEqual(validated["invoices"][0]["items"][0]["taxable"], 40.0)
        self.assertEqual(validated["invoices"][0]["items"][0]["tax"], 2.0)
        self.assertEqual(validated["invoices"][0]["cumulative_sum"], 42.0)
        self.assertEqual(validated["invoices"][1]["amount"], 100.0)
        self.assertEqual(validated["invoices"][1]["cumulative_sum"], 142.0)
        self.assertEqual(validated["total_amount"], 142.0)


class TestMssqlConnectionBuilder(unittest.TestCase):
    """Verify MSSQL connection string normalization across formats."""

    def test_empty_raises_configuration_error(self):
        with self.assertRaises(ConfigurationError):
            db.build_odbc_connection_string("")

    def test_adonet_normalizes_to_odbc_driver_18(self):
        raw = "Server=db.local,1433;Database=Claims;User Id=sa;Password=secret;TrustServerCertificate=True;"
        out = db.build_odbc_connection_string(raw, driver_override="ODBC Driver 18 for SQL Server")
        self.assertIn("DRIVER={ODBC Driver 18 for SQL Server}", out)
        self.assertIn("SERVER=db.local,1433", out)
        self.assertIn("DATABASE=Claims", out)
        self.assertIn("UID=sa", out)
        self.assertIn("PWD=secret", out)
        self.assertIn("TrustServerCertificate=yes", out)

    def test_uri_normalizes_to_odbc(self):
        raw = "mssql+pyodbc://sa:p%40ss@localhost:1433/HospitalDB?Encrypt=False&TrustServerCertificate=True"
        out = db.build_odbc_connection_string(raw, driver_override="ODBC Driver 18 for SQL Server")
        self.assertIn("SERVER=localhost,1433", out)
        self.assertIn("DATABASE=HospitalDB", out)
        self.assertIn("UID=sa", out)
        self.assertIn("PWD=p@ss", out)
        self.assertIn("Encrypt=no", out)
        self.assertIn("TrustServerCertificate=yes", out)

    def test_odbc_passthrough(self):
        raw = "Driver={ODBC Driver 17 for SQL Server};Server=.;Database=Claims;Trusted_Connection=yes;"
        out = db.build_odbc_connection_string(raw)
        self.assertIn("DRIVER={ODBC Driver 17 for SQL Server}", out)
        self.assertIn("Trusted_Connection=yes", out)


if __name__ == "__main__":
    unittest.main()
