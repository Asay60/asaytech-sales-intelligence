import copy
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from salesintel import analyze, render_html, main

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "synthetic.json"

def fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))

class SalesTests(unittest.TestCase):
    def test_rank_and_coverage(self):
        report = analyze(fixture())
        self.assertEqual([p["id"] for p in report["leads"]], ["l1", "l2", "l3"])
        self.assertEqual(report["leads"][0]["priority"], "review_ready")
        self.assertEqual(report["leads"][0]["fit_points"], 100)
        self.assertEqual(report["leads"][1]["priority"], "research")
        self.assertEqual(report["leads"][1]["coverage_points"], 40)
        self.assertEqual(report["leads"][2]["priority"], "not_fit")
    def test_unknown_is_not_no(self):
        row = analyze(fixture())["leads"][1]
        self.assertEqual(row["criteria"]["need"]["status"], "unknown")
        self.assertEqual(row["criteria"]["need"]["evidence"], [])
    def test_conflicting_evidence(self):
        data = fixture()
        data["leads"][0]["claims"].append({"criterion":"need","status":"no","sources":["s2"]})
        row = next(x for x in analyze(data)["leads"] if x["id"] == "l1")
        self.assertEqual(row["criteria"]["need"]["status"], "conflict")
        self.assertEqual(row["priority"], "research")
        self.assertEqual(row["criteria"]["need"]["evidence"], ["s1", "s2"])
    def test_stale_evidence(self):
        data = fixture()
        data["sources"][0]["observed_on"] = "2025-01-01"
        row = next(x for x in analyze(data)["leads"] if x["id"] == "l1")
        self.assertEqual(row["criteria"]["need"]["status"], "stale")
        self.assertEqual(row["priority"], "research")
    def test_explicit_no_on_required_disqualifies(self):
        row = analyze(fixture())["leads"][-1]
        self.assertEqual(row["criteria"]["need"]["status"], "no")
        self.assertEqual(row["priority"], "not_fit")
    def test_battlecard_balanced_and_unknown(self):
        card = analyze(fixture())["battlecard"]
        self.assertEqual(card["features"]["integration"]["comparison"], "our_advantage")
        self.assertEqual(card["features"]["support"]["comparison"], "competitor_advantage")
        self.assertEqual(card["features"]["audit"]["comparison"], "unknown")
        self.assertNotIn("overall_winner", card)
    def test_approval_required(self):
        for row in analyze(fixture())["leads"]:
            self.assertEqual(row["next_action"]["external_action"], "not_performed")
            self.assertIs(row["next_action"]["approval_required"], True)
    def test_citations_and_hash_deterministic(self):
        report = analyze(fixture())
        self.assertEqual(report, analyze(fixture()))
        self.assertEqual(len(report["input_sha256"]), 64)
        self.assertIn("s1", report["sources"])
    def test_invalid_reference_rejected(self):
        data = fixture()
        data["leads"][0]["claims"][0]["sources"] = ["bogus"]
        with self.assertRaises(ValueError):
            analyze(data)
    def test_invalid_future_and_weight(self):
        data = fixture()
        data["sources"][0]["observed_on"] = "2099-01-01"
        with self.assertRaises(ValueError):
            analyze(data)
        data = fixture()
        data["criteria"][0]["weight"] = -1
        with self.assertRaises(ValueError):
            analyze(data)
    def test_duplicate_lead_rejected(self):
        data = fixture()
        data["leads"].append(copy.deepcopy(data["leads"][0]))
        with self.assertRaises(ValueError):
            analyze(data)
    def test_html_escapes_input_and_translates(self):
        data = fixture()
        data["leads"][0]["name"] = "<script>alert(1)</script>"
        report = analyze(data)
        html = render_html(report, "tr")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("Kanıt", html)
        self.assertIn("Evidence", render_html(report, "en"))
    def test_cli_offline_roundtrip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["analyze", "--input", str(FIXTURE), "--out", str(out), "--lang", "tr"]), 0)
            self.assertTrue((out / "battlecard.html").is_file())
            self.assertEqual(json.loads((out / "report.json").read_text(encoding="utf-8"))["leads"][0]["id"], "l1")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["analyze", "--input", str(FIXTURE), "--out", str(out)]), 2)
    def test_cli_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            out = Path(tmp) / "report"
            body = FIXTURE.read_text(encoding="utf-8-sig").replace('"synthetic": true', '"synthetic": true, "synthetic": false')
            bad.write_text(body, encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["analyze", "--input", str(bad), "--out", str(out)]), 2)
            self.assertFalse(out.exists())

    def test_stale_competitor_not_advantage(self):
        data = fixture()
        data["sources"][-1]["observed_on"] = "2025-01-01"
        card = analyze(data)["battlecard"]["features"]
        self.assertEqual(card["integration"]["comparison"], "unknown")
        self.assertEqual(card["support"]["theirs"]["status"], "stale")

    def test_bad_claim_without_evidence_rejected(self):
        data = fixture()
        data["leads"][0]["claims"][0]["sources"] = []
        with self.assertRaises(ValueError):
            analyze(data)

    def test_weights_and_required_type(self):
        data = fixture()
        data["criteria"][0]["weight"] = 59
        with self.assertRaises(ValueError):
            analyze(data)
        data = fixture()
        data["criteria"][0]["required"] = "true"
        with self.assertRaises(ValueError):
            analyze(data)

    def test_demo_marked(self):
        self.assertTrue(analyze(fixture())["synthetic"])
        self.assertIn("SENTETİK", render_html(analyze(fixture()), "tr"))

if __name__ == "__main__":
    unittest.main()
