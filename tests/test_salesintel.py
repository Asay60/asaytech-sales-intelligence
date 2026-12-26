import copy
import csv
import contextlib
import io
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from salesintel import analyze, render_html, main

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "synthetic.json"

def fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_cli(self, *args, expected=0):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(list(map(str, args))), expected)

    def export(self, data):
        source = self.root / "input.json"
        source.write_text(json.dumps(data), encoding="utf-8")
        out = self.root / "out"
        self.run_cli("analyze", "--input", source, "--out", out)
        return out

    def tables(self, out):
        for name in ("leads.csv", "actions.csv"):
            with (out / name).open(encoding="utf-8", newline="") as stream:
                yield list(csv.DictReader(stream, strict=True))

    def test_csv_neutralizes_formulas_controls_and_quotes_utf8(self):
        data = fixture()
        names = ['=1+1', '  +1', '\t-5', '\ufeff\r\n@a', '\x1b＝2', 'İzmir, "Demo"\x7f']
        template = data["leads"][0]
        data["leads"] = [dict(template, id=f"org{i}", name=name) for i, name in enumerate(names)]
        out = self.export(data)
        for rows in self.tables(out):
            self.assertEqual([r["organization"] for r in rows],
                             ["'=1+1", "'  +1", "' -5", "'   @a", "' ＝2", 'İzmir, "Demo" '])
        for path in out.glob("*.csv"):
            raw = path.read_bytes()
            self.assertEqual(raw.count(b"\r\n"), len(names) + 1)
            self.assertIn('"İzmir, ""Demo"" "'.encode(), raw)

    def test_rank_hold_missing_and_citations(self):
        leads, queue = self.tables(self.export(fixture()))
        for rows in (leads, queue):
            self.assertEqual([r["lead_id"] for r in rows], ["l1", "l2", "l3"])
            self.assertEqual([r["source_ids"] for r in rows], ["s1", "s2", "s3"])
            self.assertIn("need (required): unknown", rows[1]["reason"])
            self.assertEqual(rows[1]["status"], "research")
            self.assertIn("need (required): no", rows[2]["reason"])
            self.assertEqual(rows[2]["status"], "not_fit")
            self.assertEqual((rows[2]["fit_points"], rows[2]["coverage_points"]), ("0", "60"))
            self.assertTrue(all(r["approval_required"] == "true" and
                                r["external_action"] == "not_performed" for r in rows))
        self.assertEqual(queue[2]["action_id"], "l3:hold")
        self.assertEqual(queue[1]["research_gaps"], "need")

    def test_stale_and_conflicting_sources_survive_export(self):
        data = fixture()
        data["sources"].append(dict(data["sources"][0], id="old", observed_on="2025-01-01"))
        data["leads"][0]["claims"].append({"criterion":"need","status":"no","sources":["s2"]})
        data["leads"][1]["claims"].append({"criterion":"need","status":"no","sources":["old"]})
        for rows in self.tables(self.export(data)):
            by_id = {r["lead_id"]: r for r in rows}
            for lead, state, refs in [("l1", "conflict", "s1 s2"), ("l2", "stale", "old s2")]:
                row = by_id[lead]
                self.assertIn(f"need (required): {state}", row["reason"])
                self.assertEqual(row["source_ids"], refs)
                self.assertEqual(row["status"], "research")
                self.assertEqual(row["coverage_points"], "40")

    def test_offline_demo_repeatable_and_no_overwrite(self):
        first, second = self.root / "first", self.root / "second"
        with patch("socket.socket", side_effect=AssertionError("network access")):
            self.run_cli("demo", "--out", first)
            self.run_cli("demo", "--out", second)
        names = ["battlecard.html", "report.json", "leads.csv", "actions.csv"]
        for lang in ("tr", "en"):
            folder = first / lang
            self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted(names))
            self.assertIn(f'lang="{lang}"', (folder / names[0]).read_text(encoding="utf-8"))
            report = json.loads((folder / "report.json").read_bytes())
            self.assertIs(report["synthetic"], True)
            self.assertIs(report["external_actions_performed"], False)
            for name in names:
                self.assertEqual((folder / name).read_bytes(), (second / lang / name).read_bytes())
        sentinel = first / "tr" / "actions.csv"
        sentinel.write_bytes(b"keep")
        self.run_cli("demo", "--out", first, expected=2)
        self.assertEqual(sentinel.read_bytes(), b"keep")

    def test_failed_demo_can_retry(self):
        out = self.root / "demo"
        with patch("salesintel.write_exports", side_effect=OSError("write failed")):
            self.run_cli("demo", "--out", out, expected=2)
        self.assertFalse(out.exists())
        self.run_cli("demo", "--out", out)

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
