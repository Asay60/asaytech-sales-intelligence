# ASAYTECH Sales Intelligence

Offline, evidence-first B2B lead qualification and competitive sales battle cards. A reusable local Python workflow and an optional assistant skill, not an autonomous lead scraper or a substitute for CRM.

**v0.2.0 | Python 3.11+ | no dependencies, credentials, or paid APIs**

[Turkish documentation](README.tr.md) · [Synthetic example battle card](examples/demo-report.html) · [Design & input contract](docs/design.md)

## Quick start

```bash
python -X utf8 -m unittest discover -s tests -v
python -X utf8 salesintel.py demo --out demo
python -X utf8 salesintel.py analyze --input examples/synthetic.json --out demo-en --lang en
python -X utf8 salesintel.py analyze --input examples/synthetic.json --out demo-tr --lang tr
```

Run just the `demo` command for both languages. Open `demo/en/battlecard.html` or `demo/tr/battlecard.html` offline and follow bracketed IDs to the sources. The two `analyze` examples generate individual bundles. Always choose a new output directory.

- Start with `leads.csv` for ranked fit, coverage and criterion states. Match `lead_id` to `leads[].id` in `report.json`. Space-separated `source_ids` include historical citations. Check each criterion's yes, no and stale references in JSON before acting.
- Use `actions.csv` for one internal draft per lead, including holds. The action ID combines lead ID and next step. Research gaps list unresolved criteria. A hold takes precedence over gaps. Human approval is required for every external action.
- JSON and CSV use the same keys and values in both folders. Supplied labels and excerpts stay in their original language. Import the quoted UTF-8 CSVs as text. Control characters become spaces and formula-like prefixes get a leading apostrophe. JSON retains original text and the canonical input hash.

## What you get

| Stage | Function |
|---|---|
| Evidence intake | Validate dated source IDs, cited claims, structured criteria; reject future dates, missing evidence and duplicate identifiers. |
| Qualification | Rank organizations by explicit weighted business criteria; disclose fit separately from evidence coverage. |
| Comparison | Compare cited product/competitor feature assertions. Unknown, stale, contradictory evidence are not treated as competitor weaknesses. |
| Internal next steps | Identify missing evidence and propose discovery-review tasks. No outgoing communication. |
| Artifacts | Escape all submitted text in print-friendly static HTML; emit machine-readable JSON and input hash. |

For each prospect, criterion status is determined from fresh yes/no evidence. No evidence means unknown; all expired evidence means stale; fresh opposing claims mean conflict. Historical source IDs remain visible. Weights must total 100. Fit points sum weights of yes criteria; coverage sums yes and no only. A required criterion with explicit fresh no puts the lead on hold as not_fit. Review-ready requires every required criterion to be yes, at least 70 fit points and 80 coverage points. Other leads require evidence research. These are rules for work prioritization, not measured win probabilities, revenue, guarantees or an automatic outreach decision.

The sample uses three fictional businesses and reserved .example source locators. Atlas has 100 fit/coverage and is review-ready; Birch has 40/40 and needs research; Cedar explicitly fails a required need and is not a fit. The competitor has a reported phone-support advantage, our product a reported CSV advantage, and audit log comparison is unresolved. Neither an overall competitor winner nor an arbitrary feature score is fabricated.

## Use with a model

Load the [assistant skill](skills/asaytech-sales-intelligence/SKILL.md) in a compatible assistant such as Hermes or Codex. A model can collect and audit legitimate evidence and explain the deterministic report. The engine itself makes no LLM calls and was tested offline; integration with any specific assistant runtime is not yet tested. Costs for optional external tools must be approved separately.

## Scope and provenance

An independent implementation inspired by Shubham Saboo and contributors' [AI Sales Intelligence Agent Team at the pinned upstream commit](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/4e7cb56c5d241f000c744a4cbb7246666c8b5f09/advanced_ai_agents/multi_agent_apps/agent_teams/ai_sales_intelligence_agent_team). That Google ADK/Gemini project orchestrates web research, analysis, SWOT, objection responses, HTML and AI-generated chart artifacts. ASAYTECH instead implements an offline evidence/qualification workflow, reproducible score semantics, explicit source freshness, balanced evidence-only comparison and deterministic HTML. No proprietary customer data, remote APIs, generated images, or upstream code is relabeled. See [NOTICE](NOTICE) and [LICENSE](LICENSE) (Apache-2.0).

Source excerpts are applicant-provided observations, not independently confirmed truths; a reviewer must check actual source pages and verify that claims are supported, current and lawful to use. Do not submit personal or private customer details to a public repository. No CRM/automatic scraping, contact, procurement or sending is implemented. Outputs are internal by default.
