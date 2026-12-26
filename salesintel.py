"""Deterministic, evidence-first B2B sales qualification and battle cards."""
from __future__ import annotations

import argparse
import csv
from datetime import date
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import sys
import unicodedata


def obj(value, fields, where):
    if not isinstance(value, dict) or set(value) != set(fields.split()):
        raise ValueError(f"{where}: expected fields {fields}")
    return value


def items(value, limit, where):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f"{where}: expected a list of at most {limit}")
    return value


def text(value, where, limit=400):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
        raise ValueError(f"{where}: expected nonempty text, maximum {limit} characters")
    return value


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", value):
        raise ValueError("IDs must be 1–48 lowercase letters, digits, underscore or hyphen")
    return value


def number(value, low, high, where):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{where}: expected integer {low}–{high}")
    return value


def flag(value, where):
    if type(value) is not bool:
        raise ValueError(f"{where}: expected boolean")
    return value


def day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Dates must use YYYY-MM-DD")
    return date.fromisoformat(value)


def keyed(data, fields, limit, where):
    result = {}
    for row in items(data, limit, where):
        row = obj(row, fields, where)
        key = ident(row["id"])
        if key in result:
            raise ValueError(f"{where}: duplicate ID {key}")
        result[key] = row
    return result


def validate_claim(claim, sources):
    status = claim["status"]
    if status not in ("yes", "no", "unknown"):
        raise ValueError("Claim status must be yes, no or unknown")
    refs = items(claim["sources"], 25, "claim sources")
    if status in ("yes", "no") and not refs:
        raise ValueError("Known claim requires at least one evidence source")
    if status == "unknown" and refs:
        raise ValueError("Unknown claim cannot cite asserted evidence")
    if any(ident(ref) not in sources for ref in refs):
        raise ValueError("Unknown evidence source")
    if len(set(refs)) != len(refs):
        raise ValueError("Duplicate claim source reference")


def resolve(claims, sources, as_of, max_age):
    yes, no, stale = set(), set(), set()
    for claim in claims:
        validate_claim(claim, sources)
        if claim["status"] == "unknown":
            continue
        for ref in claim["sources"]:
            if (as_of - day(sources[ref]["observed_on"])).days > max_age:
                stale.add(ref)
            else:
                (yes if claim["status"] == "yes" else no).add(ref)
    if yes and no:
        status = "conflict"
    elif yes:
        status = "yes"
    elif no:
        status = "no"
    elif stale:
        status = "stale"
    else:
        status = "unknown"
    return {"status": status, "evidence": sorted(yes | no | stale),
            "yes_evidence": sorted(yes), "no_evidence": sorted(no),
            "stale_evidence": sorted(stale)}


def compare(ours, theirs):
    a, b = ours["status"], theirs["status"]
    if a not in ("yes", "no") or b not in ("yes", "no"):
        return "unknown"
    if a == b:
        return "parity_confirmed"
    return "our_advantage" if a == "yes" else "competitor_advantage"


def analyze(data):
    """Validate supplied claims and return an auditable, stable report."""
    obj(data, "schema_version synthetic as_of max_age_days product competitor criteria features sources leads", "input")
    number(data["schema_version"], 1, 1, "schema_version")
    synthetic = flag(data["synthetic"], "synthetic")
    as_of = day(data["as_of"])
    max_age = number(data["max_age_days"], 1, 3650, "max_age_days")
    product = text(data["product"], "product")
    competitor = text(data["competitor"], "competitor")
    sources = keyed(data["sources"], "id label locator observed_on excerpt", 500, "sources")
    for src in sources.values():
        text(src["label"], "source label")
        text(src["locator"], "source locator", 800)
        text(src["excerpt"], "source excerpt", 1500)
        if day(src["observed_on"]) > as_of:
            raise ValueError("Source observation cannot postdate analysis")
    criteria = keyed(data["criteria"], "id label weight required", 50, "criteria")
    if not criteria:
        raise ValueError("At least one criterion required")
    for criterion in criteria.values():
        text(criterion["label"], "criterion label")
        number(criterion["weight"], 1, 100, "weight")
        flag(criterion["required"], "required")
    if sum(c["weight"] for c in criteria.values()) != 100:
        raise ValueError("Criterion weights must sum to 100")
    leads = keyed(data["leads"], "id name claims", 250, "leads")
    if not leads:
        raise ValueError("At least one organization required")
    lead_rows = []
    for lead in leads.values():
        text(lead["name"], "organization name")
        buckets = {k: [] for k in criteria}
        for claim in items(lead["claims"], 500, "lead claims"):
            obj(claim, "criterion status sources", "lead claim")
            key = ident(claim["criterion"])
            if key not in criteria:
                raise ValueError("Claim refers to an unknown criterion")
            validate_claim(claim, sources)
            buckets[key].append(claim)
        results = {k: resolve(buckets[k], sources, as_of, max_age) for k in criteria}
        fit = sum(criteria[k]["weight"] for k, v in results.items() if v["status"] == "yes")
        coverage = sum(criteria[k]["weight"] for k, v in results.items() if v["status"] in ("yes", "no"))
        required_fail = any(c["required"] and results[k]["status"] == "no" for k, c in criteria.items())
        required_pass = all(not c["required"] or results[k]["status"] == "yes" for k, c in criteria.items())
        priority = "not_fit" if required_fail else ("review_ready" if required_pass and fit >= 70 and coverage >= 80 else "research")
        gaps = [k for k, v in results.items() if v["status"] not in ("yes", "no")]
        lead_rows.append({"id":lead["id"], "name":lead["name"], "fit_points":fit,
                          "coverage_points":coverage, "priority":priority,
                          "criteria":results, "research_gaps":gaps,
                          "next_action":{"kind":{"review_ready":"review_discovery_plan","research":"verify_evidence","not_fit":"hold"}[priority],
                                         "approval_required":True,"external_action":"not_performed"}})
    rank = {"review_ready":0,"research":1,"not_fit":2}
    lead_rows.sort(key=lambda x:(rank[x["priority"]], -x["fit_points"], -x["coverage_points"], x["id"]))
    features = keyed(data["features"], "id label ours theirs", 100, "features")
    battlecard = {}
    for key, feature in features.items():
        text(feature["label"], "feature label")
        sides = {}
        for side in ("ours","theirs"):
            claim = obj(feature[side], "status sources", "feature claim")
            sides[side] = resolve([claim], sources, as_of, max_age)
        battlecard[key] = {"label":feature["label"], **sides, "comparison":compare(sides["ours"],sides["theirs"])}
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",",":")).encode("utf-8")).hexdigest()
    return {"schema_version":1,"synthetic":synthetic,"as_of":as_of.isoformat(),"max_age_days":max_age,
            "input_sha256":digest,"product":product,"competitor":competitor,"sources":sources,"criteria":criteria,
            "leads":lead_rows,"battlecard":{"features":battlecard},"external_actions_performed":False}


TR = {"yes":"Evet", "no":"Hayır", "unknown":"Bilinmiyor", "conflict":"Çelişkili", "stale":"Güncelliği geçmiş",
      "review_ready":"İnsan incelemesine hazır", "research":"Araştırma", "not_fit":"Uygun değil",
      "our_advantage":"Bizde var, rakipte açıkça yok", "competitor_advantage":"Rakipte var, bizde açıkça yok",
      "parity_confirmed":"Aynı bildirilen durum", "review_discovery_plan":"Keşif planını insan incelemesine sun",
      "verify_evidence":"Belirsiz ölçütleri doğrula", "hold":"Beklet"}
EN = {"yes":"Yes", "no":"No", "unknown":"Unknown", "conflict":"Conflicting", "stale":"Stale",
      "review_ready":"Ready for human review", "research":"Research", "not_fit":"Not a fit",
      "our_advantage":"Ours yes, competitor explicitly no", "competitor_advantage":"Competitor yes, ours explicitly no",
      "parity_confirmed":"Same reported state", "review_discovery_plan":"Review discovery plan",
      "verify_evidence":"Verify unresolved criteria", "hold":"Hold"}


def render_html(report, lang="en"):
    if lang not in ("en","tr"):
        raise ValueError("Language must be en or tr")
    tr = lang == "tr"
    d = TR if tr else EN
    esc = lambda v: html.escape(str(v), quote=True)
    local = lambda a,b: a if tr else b
    title = local("ASAYTECH Satış İstihbaratı","ASAYTECH Sales Intelligence")
    warning = local("SENTETİK DEMO — GERÇEK MÜŞTERİ VERİSİ DEĞİLDİR","SYNTHETIC DEMO — NOT REAL CUSTOMER DATA") if report["synthetic"] else local("ÖZEL RAPOR — PAYLAŞMADAN İNCELE","PRIVATE REPORT — REVIEW BEFORE SHARING")
    def citation(state):
        return " ".join(f'<a href="#src-{esc(ref)}">[{esc(ref)}]</a>' for ref in state["evidence"]) or "—"
    def state_cell(state):
        return f'{esc(d[state["status"]])} {citation(state)}'
    head = f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{font:16px/1.55 system-ui,sans-serif;background:#081b23;color:#e3f4f4;max-width:1080px;margin:auto;padding:24px}}h1,h2{{color:#65ded0}}section{{background:#102b35;padding:22px;margin:18px 0;border-radius:12px}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:8px;border-bottom:1px solid #3b5962;vertical-align:top}}a{{color:#81e4fb}}small{{color:#b4cad0}}.warning{{color:#ffe7a1;border:1px solid #a87c2b;padding:10px}}code{{overflow-wrap:anywhere}}@media(max-width:600px){{th,td{{overflow-wrap:anywhere;padding:4px}}}}@media print{{body,section{{background:white;color:black}}h1,h2,a,.warning,small{{color:#174349}}}}</style></head><body>
<header><h1>{title}</h1><p>{esc(report["as_of"])} • {esc(report["product"])} / {esc(report["competitor"])}</p><p class="warning">{warning}</p></header>"""
    parts = [head, f'<section><h2>{local("Kuruluş öncelikleri","Organization priorities")}</h2><p>{local("Puanlar olasılık değil, kanıtlanmış ölçüt ağırlıklarıdır; bilinmeyenler sıfır puan ve sıfır kapsam alır.","Points are not probabilities. They are evidenced criterion weights; unknowns receive zero fit and zero coverage.")}</p>']
    parts.append(f'<table><thead><tr><th>{local("Kuruluş","Organization")}</th><th>{local("Uyum / kapsam","Fit / coverage")}</th><th>{local("Durum ve iç sonraki adım","Status and internal next step")}</th></tr></thead><tbody>')
    for row in report["leads"]:
        parts.append(f'<tr><td>{esc(row["name"])}</td><td>{row["fit_points"]} / {row["coverage_points"]}</td><td>{esc(d[row["priority"]])}<br>{esc(d[row["next_action"]["kind"]])}</td></tr>')
    parts.append('</tbody></table>')
    for row in report["leads"]:
        parts.append(f'<h3>{esc(row["name"])}</h3><ul>')
        for key, state in row["criteria"].items():
            parts.append(f'<li>{esc(report["criteria"][key]["label"])}: {state_cell(state)}'
                         f'{local(" (eski kaynaklar: "," (stale refs: ") + esc(", ".join(state["stale_evidence"])) + ")" if state["stale_evidence"] else ""}</li>')
        parts.append('</ul>')
    parts.append('</section>')
    parts.append(f'<section><h2>{local("Rakip karşılaştırma kartı","Competitive battle card")}</h2><p>{local("Yalnızca sunulan kaynaklara dayalı. Genel kazanan veya performans puanı çıkarılmaz.","Based only on supplied evidence. No overall winner or performance score is inferred.")}</p>')
    parts.append(f'<table><thead><tr><th>{local("Yetenek","Capability")}</th><th>{esc(report["product"])}</th><th>{esc(report["competitor"])}</th><th>{local("Karşılaştırma","Comparison")}</th></tr></thead><tbody>')
    for feature in report["battlecard"]["features"].values():
        parts.append(f'<tr><td>{esc(feature["label"])}</td><td>{state_cell(feature["ours"])}</td><td>{state_cell(feature["theirs"])}</td><td>{esc(d[feature["comparison"]])}</td></tr>')
    parts.append('</tbody></table>')
    parts.append(f'<h3>{local("Keşif ve itiraz soruları (taslak)","Discovery & objection prompts (draft)")}</h3><ul>')
    for feature in report["battlecard"]["features"].values():
        label = esc(feature["label"])
        if feature["comparison"] == "our_advantage":
            prompt = local(f"{label}: Bu özellik iş akışınızda gerekli mi? İki tarafın güncel dokümanını doğrulayalım.",f"{label}: Does the workflow require this capability? Verify both current specifications.")
        elif feature["comparison"] == "competitor_advantage":
            prompt = local(f"{label}: Bu gereksinimde rakibin bildirilen avantajını kabul edin; alternatifleri inceleyin.",f"{label}: Acknowledge the competitor's reported advantage and review alternatives.")
        else:
            prompt = local(f"{label}: Güncel işlev ve koşullar için doğrulama isteyin.",f"{label}: Ask for confirmation of current capabilities and terms.")
        parts.append(f"<li>{prompt}</li>")
    parts.append(f'</ul><p class="warning">{local("Hiçbir teklif, e-posta veya iletişim gönderilmedi. Dış işlemden önce insan onayı gerekir.","No proposal, email or outreach sent. External action requires human approval.")}</p></section>')
    parts.append(f'<section><h2>{local("Kanıt kaynakları","Evidence sources")}</h2><p>{local("Kaynaklar girdi olarak sunulmuştur; sistem içeriğini web üzerinden doğrulamaz.","Sources are submitted with the input; their contents are not independently verified online.")}</p><ol>')
    for key, source in report["sources"].items():
        parts.append(f'<li id="src-{esc(key)}"><strong>[{esc(key)}] {esc(source["label"])}</strong> — {esc(source["observed_on"])}<br><code>{esc(source["locator"])}</code><blockquote>{esc(source["excerpt"])}</blockquote></li>')
    parts.append(f'</ol><small>SHA-256: <code>{esc(report["input_sha256"])}</code></small></section></body></html>')
    return "\n".join(parts)


def csv_cell(value):
    # Keep one physical line per record, including for invisible format controls.
    cleaned = "".join(" " if unicodedata.category(ch) in {"Cc", "Cf", "Zl", "Zp"} else ch
                      for ch in str(value))
    if unicodedata.normalize("NFKC", cleaned).lstrip().startswith(("=", "+", "-", "@")):
        return "'" + cleaned
    return cleaned


def write_exports(report, directory):
    fields = ["rank", "lead_id", "organization", "fit_points", "coverage_points",
              "status", "reason", "source_ids", "next_step", "approval_required", "external_action"]
    with (directory / "leads.csv").open("x", encoding="utf-8", newline="") as leads, \
         (directory / "actions.csv").open("x", encoding="utf-8", newline="") as actions:
        overview = csv.writer(leads, quoting=csv.QUOTE_ALL)
        queue = csv.writer(actions, quoting=csv.QUOTE_ALL)
        overview.writerow(fields)
        queue.writerow(["action_id", "research_gaps", *fields])
        for rank, lead in enumerate(report["leads"], 1):
            action = lead["next_action"]
            reasons = []
            refs = set()
            for key, state in lead["criteria"].items():
                required = " (required)" if report["criteria"][key]["required"] else ""
                reasons.append(f"{key}{required}: {state['status']}")
                refs.update(state["evidence"])
            row = [rank, lead["id"], lead["name"], lead["fit_points"], lead["coverage_points"],
                   lead["priority"], "; ".join(reasons), " ".join(sorted(refs)), action["kind"],
                   str(action["approval_required"]).lower(), action["external_action"]]
            overview.writerow(map(csv_cell, row))
            action_id = f"{lead['id']}:{action['kind']}"
            queue.writerow(map(csv_cell, [action_id, " ".join(lead["research_gaps"]), *row]))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def write_bundle(report, directory, lang):
    (directory / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (directory / "battlecard.html").write_text(render_html(report, lang) + "\n", encoding="utf-8")
    write_exports(report, directory)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evidence-first offline B2B sales intelligence")
    sub = parser.add_subparsers(dest="command", required=True)
    demo_parser = sub.add_parser("demo", help="Generate English and Turkish synthetic reports")
    demo_parser.add_argument("--out", required=True, type=Path)
    analyze_parser = sub.add_parser("analyze", help="Generate a local JSON, HTML and CSV bundle")
    analyze_parser.add_argument("--input", required=True, type=Path)
    analyze_parser.add_argument("--out", required=True, type=Path)
    analyze_parser.add_argument("--lang", choices=("en","tr"), default="en")
    args = parser.parse_args(argv)
    demo = args.command == "demo"
    source = Path(__file__).resolve().parent / "examples" / "synthetic.json" if demo else args.input
    try:
        if source.stat().st_size > 4_000_000:
            raise ValueError("Input file exceeds 4 MB")
        data = json.loads(source.read_text(encoding="utf-8-sig"),
                          object_pairs_hook=unique_object, parse_constant=lambda x: (_ for _ in ()).throw(ValueError("Non-finite number")))
        result = analyze(data)
        if demo and not result["synthetic"]:
            raise ValueError("Demo requires a synthetic fixture")
        args.out.mkdir(parents=True, exist_ok=False)
        try:
            if demo:
                for lang in ("tr", "en"):
                    directory = args.out / lang
                    directory.mkdir()
                    write_bundle(result, directory, lang)
            else:
                write_bundle(result, args.out, args.lang)
        except Exception:
            shutil.rmtree(args.out)
            raise
        print(f"Generated local report for {len(result['leads'])} organizations; no external action.")
        return 0
    except (ValueError, TypeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
