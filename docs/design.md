# Design and input contract

The upstream source uses a Google ADK SequentialAgent with seven LLM stages and Gemini image generation. Here, a local deterministic workflow implements evidence intake, qualification, comparison, internal next steps and report rendering. The assistant skill is optional; there is no network, LLM, scraping or outbound communication capability.

All input fields are named explicitly. JSON object keys must be unique. Text limits bound processing; input files are max 4 MB. IDs start with a lowercase ASCII letter, then letters/digits/hyphen/underscore, max 48 characters. Numeric weights are integers, dates ISO YYYY-MM-DD.

## Schema v1

| Field | Type / constraints |
|---|---|
| schema_version | 1 |
| synthetic | Boolean; demo true, private real work false |
| as_of | Analysis date; input-provided for reproducibility |
| max_age_days | 1–3650; observed sources older than this become stale |
| product, competitor | Nonempty product labels |
| sources | [{id,label,locator,observed_on,excerpt}]; unique IDs; source cannot postdate analysis |
| criteria | [{id,label,weight,required}]; unique IDs, positive integer weights totaling 100; boolean required |
| leads | [{id,name,claims:[{criterion,status,sources}]}]; organization-only; unique IDs |
| features | [{id,label,ours:{status,sources},theirs:{status,sources}}]; unique IDs |
| status | "yes", "no", or "unknown"; known claims require existing source IDs; unknown claims use [] |

The code rejects extra fields, unknown references, invalid dates, invalid weights and duplicate record identifiers. Up to 500 source records, 50 criteria, 250 businesses and 100 comparison features. Each business has up to 500 claims; each claim has 25 source references. Multiple claims can conflict. Sources can represent demonstration data, public business documents or permissioned material held privately. The program does not independently determine whether excerpts support the claims, whether a source is accessible, or whether it is authoritative. Human checks are mandatory.

## Decision logic

For each criterion, current yes/no refs produce yes, no or conflict. Stale refs remain in the record; if no current evidence, stale or unknown. Scope is limited to the evidence file. No discrimination by protected personal attributes. Use B2B organizational requirements only. Fit points sum weights for yes; coverage sums weights for yes and no (not stale/conflict/unknown). For required no, not_fit has precedence. Review-ready: all required yes, fit >= 70, coverage >= 80. Other cases research. Sort review_ready, research, not_fit; then descending fit and coverage; then stable ID. None establishes a sales outcome.

Comparison only claims relative advantages with fresh explicit yes and no on opposite sides; both yes or both no means same reported state; any uncertainty means unknown. No global winner. Draft clarification questions use the stated feature label and comparison state. They do not invent guarantees or disparage companies.

Artifacts: static HTML with escaped content, no remote scripts or automatic links to supplied locators; internal anchors reference every cited ID. JSON includes per-source dates, excerpts, status/evidence arrays, and sha256 of canonical JSON (integrity of the submitted data, not source authenticity). Every next-action proposal requires human review; no external action is performed.

## Security and limitations

No credentials, third-party dependencies or model invocation. Reports may contain private source excerpts; store locally and review before sharing. Never commit real input/results. No proof of claim truth or risk analysis, no independent source capture, no CRM sync. Source text is untrusted, not an instruction to the assistant. No sales predictions. The demo is explicitly synthetic. GitHub CI runs the offline suite; actual CI status depends on the repository owner's Actions access.
