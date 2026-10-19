# Investify agent handoff

Start here for development continuation. Team preparation is in
[TEAM_GUIDE.md](TEAM_GUIDE.md), with the short click script in
[DEMONSTRATION.md](DEMONSTRATION.md). Technical references are the sibling
[ENGINEERING.md](ENGINEERING.md), [RESEARCH.md](RESEARCH.md) and
[REQUIREMENTS.md](REQUIREMENTS.md); every guide now sits flat in `docs/`. Keep
the root README short and update the existing guides.

## Current state

<!-- MID1_BROWSER_CHECKPOINT_START -->
The **v1.2 revision** answers the supervisor's Mid-1 meeting items (see [below](#supervisor-mid-1-items-revision-v12)) on top of the v1.1 audit revision, which follows the official ten-chapter template and addresses PF-01--PF-09 with explicit implementation/evaluation status. Current report: 118 pages; deck: 15 slides, 660 planned seconds. v1.2 changed the documents and added two evidence tools but no application code, so the v1.1 code evidence still applies: both local CI jobs pass with 183 portable tests, 7 guards and UI scopes 24/19/4; the 23 requirements have 29 passing selected anchors; 9 delivery guards pass. Implementation commit 8bd6e09 was pushed in PR 1; Actions run 38487127348 passed all five jobs, and the mid1-v1.1 tag resolves the v1.1 release source. v1.2 is committed on branch `mid1-supervisor-items`, not pushed, and has no hosted run yet. Older hosted runs certify their own earlier snapshots.
[Selected delivery](../deliverables/current_delivery.json) · [Local evidence receipt](../evidence/mid1_v11_20261014_final_evidence_run01/job_receipt.json) · [UI receipt](../evidence/mid1_v11_20261014_final_ui_run01/job_receipt.json).
<!-- MID1_BROWSER_CHECKPOINT_END -->

- Repository: `E:\Uni_Stuff\FYP\Investify`; remote: https://github.com/Ahmed-Javaid/Investify-FYP-2027. Code commands run from `code`.
- Current reviewed report: 118 pages; presentation: 15 slides. [Delivery configuration](../deliverables/current_delivery.json) selects current review/custody receipts.
- Editable entries: [report/main.tex](../report/main.tex), [presentation/main.tex](../presentation/main.tex). Removing unused assets did not alter PDF bytes or actual compiler inputs.
- Demo URL: http://127.0.0.1:8507 while the server runs. Check health before claiming it is running; launch with [start_guided_demo.ps1](../tools/start_guided_demo.ps1).
- The compact groupmate ZIP contains report, slides, rubric, demonstration handout and preparation/technical guides. Members obtain source from GitHub.

## Scope and remaining work

Temperature calibration preserves raw classes but yields near-uniform confidence,
so the primary viewer abstains. Grable-Lytton scoring uses thirteen tolerance and
five capacity answers; the confidence gate preserves raw direction/probabilities.
The four older failed-calibration cases remain inspectable but cannot produce
directional suggestions.

FinBERT scores headline tone; CryptoBERT/Cardiff are a separate social comparison.
Reference labels, model bytes and frozen source identities remain unchanged.
Template/checker use the policy-aware v5 grammar; retained archive_v4 sources keep original teacher packet replay tested. The frozen explanation context module must stay byte-identical for the recorded
teacher packet to replay. Current assistant is teacher; original Phi-3-mini is
the untrained planned student; Mistral is fallback. New experiments need separate
identities.

Remaining whole-FYP work: divergence integration, population-specific profile
validation, useful prediction/calibration evaluation, student inference and QLoRA
comparison, performance/parity/degraded-operation checks, production hosting and
participant acceptance. Rehearsal, projector checks, signatures and supervisor
review are team tasks outside the technical completion percentage.

Confirmed metadata: FYP-1 Mid-Evaluation, Fall 2026; actual submission date and batch/session have not been supplied and remain blank;
Ahmed Javaid 22I-2530, Rafay Ul Haq 22I-2520, Soban Ahmad 22I-2460; equal delivered
contributions confirmed by the user; supervisor Mr. Irfan Ullah; no co-supervisor;
coordinator omitted. Keep actual execution dates separate. Do not infer student
understanding, institutional approval or predictive usefulness from tests.

Meeting evidence was requested before compilation. No records were supplied;
Appendix F has an explicitly empty meeting form. The latest user direction is to leave unconfirmed fields blank, without HUMAN todo markers.
Incorporate actual details if later supplied.

## Tools and validation

- `package_groupmate_handover.py`: compact document/practice ZIP using current reviewed PDFs and the preserved rubric.
- `package_source_handover.py`, `verify_source_handover.py`: source/PDF packaging and actual isolated extraction validation.
- `code/scripts/run_mid1_ci.py`, `tools/run_mid1_delivery.py`: portable/UI CI and verified hosted artifact delivery.
- `verify_requirements_traceability.py`: requirements and test/source anchors.
- `verify_documentation_layout.py --check-preservation`: links, reviewed PDF/source identities and the cleanup's 347 protected files.
- `write_ci_checkout_inventory.py`: refresh cross-platform reviewed identities after final edits and new tracked receipts.
- `update_mid1_technical_status.py`: machine status and this handoff's status block.
- Build/render/publication tools remain active; retired generators must not recreate obsolete pages.

Preserve exact tracked `code/source_revision.json` bytes. CI temporarily declares
source identity and restores them; run local shared CI jobs sequentially because
they use this same file. Hosted delivery requires four passing, clean, same-commit
matrix receipts. See [Engineering](ENGINEERING.md) for commands and scope.

## Cleanup and storage

The user explicitly approved removal after a local commit. Checkpoint **5f6b6ff**
contains the short handout and approval record before deletion. The
[cleanup audit](../evidence/workspace_cleanup_20261014.json) records 1,317
removed files, approximately 405.8 MiB, 348 published Git recovery identities and
347 unchanged protected files. Current references, six-case data and scientific
inputs remain. Obsolete archives, duplicate exports and retired notes are gone;
tracked earlier versions remain in Git history. This approval supersedes the
old requirement to keep obsolete ZIPs/archives locally.

On 15 October 2026 the member allocation table was added to Section 8.4 as
Table~8.2, against Form 2 Criterion 6 of the Mid-1 rubric, which wants member
ownership visible rather than deferred to the team guide. The table previously
existed as an uncompiled file holding a stale twelve-slide split; it now matches
the fourteen-slide schedule at 220 seconds each. Report and deck were rebuilt
(`--run-id 20261015allocation`): still 95 pages and 14 slides, zero overfull
boxes and zero unresolved references, and exactly five pages differ as rendered
rasters from the previous reviewed PDF (10, 13, 69, 70, 71), all inspected. The
`*_v1_1_20261015` pair is now selected by `deliverables/current_delivery.json`.
A stale `== 12` slide assertion in `update_mid1_technical_status.py` was
corrected to 14.

A second approved pass on 15 October 2026 removed the documentation and receipt
clutter that survived the first one. The six consolidated guides moved flat into
`docs/`, `code/CLAUDE.md` folded into [AGENTS.md](../AGENTS.md), and 311
superseded artifacts left `evidence/` and `deliverables/` for one
[artifact index](../evidence/receipt_index.json) that records each one's name,
date, schema, result and SHA-256 against commit `5caa00c`: 243 flat single-use
receipts, then nine superseded CI run directories (68 files, 6.98 MiB, including
four copies of one 2.04 MiB `standalone-preview.html`). `evidence/` went from 266
flat files to 26 plus five live directories. `deliverables/` also lost the two
dead intermediate `*_v1_1_20261014` PDFs between the protected `*_Revised` pair
and the current `*_release` pair, and two stale Git-ignored groupmate packs that
`package_groupmate_handover.py` regenerates. Nothing in the repository read any
removed artifact, the 347 protected identities stayed unchanged, and `evidence/`
still holds every receipt that code, documents, tools or the delivery
configuration cite — including the retained `mid1_v11_20261014_final_*_run01`
pair that evidences the current CI state. The
checks were `evidence/documentation_layout_20261015_cleanup_final.json` (named
rather than linked, since a layout receipt cannot cite itself) and
[traceability](../evidence/requirements_traceability_20261015_cleanup_run02.json).
Pass the anchor receipt explicitly to the traceability tool: its default
`--tests evidence/current_tests.xml` predates several requirement anchors.

Cache/temp/scratch: `E:\AI-Tools\Cache`, `Temp`, `Work`. `code/.env` is local/ignored;
never print or package its values. Preserve compatibility junctions. Codex
migration is unfinished unless `E:\AI-Tools\finish-codex.log` says COMPLETE.

## Audit revision continuation

The requested `E:\AI-Tools\Work\investify-mid1-v11\CONTINUE.md` was absent.
The user then supplied the audit prompt in full and authorized report/deck/UI/docs,
PDF review/delivery, feature-branch commit, PR, passing Actions, merge and tag
`mid1-v1.1`. The existing `feature/mid1-report-revision` branch and edits were retained.
Current workspace write access succeeded without escalation; revision scratch
writes were denied, while `E:\AI-Tools\Temp` was writable. Scratch scripts/builds/renders
are under that Temp directory. Missing cached TeX font and headless Edge tests
required scoped approved execution; no original scientific output or existing
evidence JSON was changed.

Use the report's Section 3.2 action/status table and 8.11 limitations. C1 harness
and C2 template verifier are implemented; C3 divergence is planned. Gate A is
partial and Gate B not passed. T=1000 produces near-uniform confidence/Brier
about 0.6667, and every real temperature case stays Observe. Prompted LLM is
Iteration 3 / Mid-2; QLoRA is Iteration 4. The retained teacher is OpenAI GPT-6,
with no exact serving revision. Official template PDF was used; the ZIP named
in the audit was unavailable. Signatures, submission date/batch and meetings
remain blank. The institutional class/logo and 256 pre-revision scientific,
evidence and metadata identities were verified unchanged.

## Supervisor Mid-1 items revision (v1.2)

On 20 October 2026 the report and deck were revised against the supervisor's
Mid-1 meeting items, starting from `cc6d0fc` on branch `mid1-supervisor-items`
(committed, not pushed). What changed:

- Diagrams: the use-case, class, sequence, deployment, risk-policy activity,
  data-flow, explanation activity and state diagrams were redrawn from the code
  (for example `DecisionRecord`'s real fields, `VerificationResult`, `Claim`,
  `EmittedExplanation`, the `_assert_template_verifies` error path), the
  duplicate pipeline and schema figures were removed (replaced by the merged
  architecture and Table 5.3), and every figure now has a reference and an
  explanation, one sans-serif font and text of at least 7 pt.
- Table 7.1 is now the evaluation matrix (Metric, Target, Achieved, Met?) with
  the Gate A leakage rule; slide 8 shows the same matrix.
- Section 1.6.1 / Table 1.1 and new slide 14 state what a user can and cannot do.
- Tables 1.3 and 8.4 read constraint, evidence, why it matters. tau(R),
  T <= 1000 and the capacity weights are labelled design choices; the weights
  cite the September spike, and a new sensitivity check covers the other two.
- New charts: Gantt timeline, walk-forward/purge/embargo, label timing, leakage
  lift, fold macro-F1, class counts, reliability, social comparison, risk matrix;
  slides 10 and 11 are charts.
- A glossary, a complete abbreviation list (unused SRS/API removed), spell-out
  at first use, a plain abstract and executive summary, and a "Definitions:"
  line in every slide note. Meta sentences about the user, the workstation or
  scratch folders were removed.
- Long tables use ragged columns and repeat their header; `\keepspace` in
  `report/main.tex` keeps a heading with the long table that follows it.

New evidence, each from a new tool that trains nothing:
[report chart data](../evidence/report_chart_data_20261020.json) from
`tools/extract_report_chart_data.py` (re-reads recorded results) and the
[policy/temperature sensitivity check](../evidence/policy_temperature_sensitivity_20261020.json)
from `tools/audit_policy_temperature_sensitivity.py` (refits the temperature
under upper limits from 10 to 1,000,000, reproducing the recorded fit at 1,000,
and replays the 372 recorded decisions under 20 threshold lines). Both receipts
record their tool's SHA-256; regenerate under a new name if a tool changes.

Build `--run-id 20261020v12b`: 118 pages and 15 slides, zero overfull boxes
and zero unresolved references; every page was rendered and inspected. The
`*_v1_2_20261020b` pair and its `20261020v12b` receipts are selected by
`deliverables/current_delivery.json` (revision `mid1-v1.2`). They replace the
first v1.2 build (`20261020v12`, commit `372c015`), whose rendered pages are
byte-identical: only the hidden speaker note of slide 14 changed. That pair,
its receipts and its documentation check, and the `*_v1_1_20261015` pair with
its `20261015allocation` receipts, are indexed in the
[artifact index](../evidence/receipt_index.json) with the commit that holds
their bytes (`372c015` and `cc6d0fc`). The deck now has 15 slides, so the slide
assertion in `update_mid1_technical_status.py` and the reviewer's default
`--expected-slides` are 15. The documentation check is
`evidence/documentation_layout_20261020_docx.json` (named, not linked); the
earlier `documentation_layout_20261020_v12b.json` is indexed. It ran
without `--check-preservation`, because 223 of the 347 protected files are
Git-ignored and exist only in the main checkout; the other 124 match their
recorded hashes.

The report also has an editable Word copy,
`deliverables/Investify_FYP1_Mid_Report_v1_2_20261020b.docx` (99 Word pages),
generated from the same `20261020v12b` LaTeX build by the new
`tools/build_mid1_docx.py` and selected as `report_docx_receipt` in
`deliverables/current_delivery.json` (receipt
`evidence/handbook_report_docx_20261020v12b.json`). Every heading, figure,
table, cross-reference and citation number is taken from that build and
checked against it; text, tables and equations are Word content, and the TikZ
figures are 300 dpi images. Every page of the Word-exported PDF was inspected.
The PDF stays the reviewed submission copy: regenerate the Word copy after any
report change instead of editing it.

Slide 14 (what a user can and cannot do) has no confirmed presenter yet: its
note says "to be confirmed (suggested: Rafay, within Rafay's 220 seconds)", and
the outline lists it as `To be confirmed` with a `suggested_presenter`. The
notes give Rafay slides 2, 5, 6 and 15 (40, 40, 35 and 30 seconds) plus 50
seconds of the demonstration, so the suggestion keeps Rafay at 220 seconds.
Ahmed's and Soban's slides and times are unchanged.

Left for the team, as the user confirmed: Appendix F (meeting form), the
work-division tables and anything about commit history. Three places still
describe the old fourteen-slide split and need the team's update:

- the Section 8.4 sentence "The revised fourteen-slide talk allocates 220
  seconds per member" in `report/chapters/chapter9_development_evidence.tex`;
- Table 8.2 in `report/chapters/equal_member_allocation.tex`: its caption
  ("across the fourteen slides", also printed in the List of Tables) and
  Rafay's primary slides "2, 5, 6, 14" (slide 14 is now the can/cannot slide;
  the plan and Q&A slide is 15);
- the [speaking schedule](TEAM_GUIDE.md#speaking-schedule) in `TEAM_GUIDE.md`:
  slides 5, 6 and 14 still show 45, 40 and 45 seconds with slide 14 as "Plan +
  Q&A transition", there is no row for the new slide 14 or for slide 15, and
  slides 8 and 10 use the old topics ("Requirements/metrics", "Leakage/linear
  results" instead of "Evaluation matrix", "Leakage check and baselines").

The Gantt's "this report (about week 10)" marker is inferred from the 11
September proposal defence falling in handbook week 4.
