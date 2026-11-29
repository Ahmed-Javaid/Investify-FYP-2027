# Investify agent handoff

Start here for development continuation. Team preparation is in
[TEAM_GUIDE.md](TEAM_GUIDE.md), with the short click script in
[DEMONSTRATION.md](DEMONSTRATION.md). Technical references are the sibling
[ENGINEERING.md](ENGINEERING.md), [RESEARCH.md](RESEARCH.md) and
[REQUIREMENTS.md](REQUIREMENTS.md); every guide now sits flat in `docs/`. Keep
the root README short and update the existing guides.

## Current state

<!-- MID1_BROWSER_CHECKPOINT_START -->
The current work is **report v2.0 and its deck for the FYP-1 Final Evaluation** (Iteration 2) on branch `iteration2` of the team repository; the cover reads "FYP-1 Final Evaluation" and "Submission date: December 2026". The deck has 14 frames: a 390-second talk at 130 seconds per member, then a 210-second live demonstration at 70 seconds per member. Local checks on `iteration2` pass: 185 portable tests (183 before the D7 fix), 7 CI-runner guards, UI suites 24/30/4, 9 delivery guards, 34 panel and canary tests and 101 service tests, 15 of them for the browser sign-in page and HSTS (commit `0d1d295`), 2 for the served temperature records, 6 for the web page's research numbers (commits `d064735`, `35c82fc`) and 8 for the optional Gemini explainer. The research service's first deployment runs on Render at https://investify-mim7.onrender.com, with its settings in `render.yaml`; the `deploy/azure-vm/` files are the self-hosting option that the image workflow tests. Defect D7, a percentage with hundreds of digits that the verifier read as infinity, is fixed in Iteration 2 (commit `239fade`): a non-finite claimed number is now an invalid claim instead of a crash. `tools/reproduce_iteration2.py` re-ran the audit, Gate B and C3 and matched all 4,334 compared values exactly (commit `bda36c6`). The previous published delivery is **v1.3** for Mid-1 (22 October 2026, run `20261022v13c`, described [below](#v13-delivery-22-october-2026)): a 134-page report, a 113-page Word copy and a 15-slide deck of 660 planned seconds.
Mid-1 records: [selected delivery](../deliverables/current_delivery.json) · [local evidence receipt](../evidence/mid1_v11_20261014_final_evidence_run01/job_receipt.json) · [UI receipt](../evidence/mid1_v11_20261014_final_ui_run01/job_receipt.json).
<!-- MID1_BROWSER_CHECKPOINT_END -->

- Repository: `E:\Uni_Stuff\FYP\Investify`; remote `original` is the team repository, https://github.com/Schwifty101/investify, and remote `origin` is Ahmed Javaid's development repository, https://github.com/Ahmed-Javaid/Investify-FYP-2027, whose history was merged into the team repository on 19 October 2026. Code commands run from `code`.
- [Delivery configuration](../deliverables/current_delivery.json) selects the reviewed receipts of the published revision, `mid1-v1.3`.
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

The remaining whole-FYP work follows report Chapter 10. Iteration 2 (FYP-1 final)
delivered the seven audited companies, the C3 divergence ablation (no measurable
value), the service with its access control and container, the Gate B
re-evaluation (not passed) and the D7 verifier fix; the report's deployment
section records the first deployment. Iteration 3 (FYP-2 mid) adds the prompted
explainer, the NFR, parity and degraded-operation tests, human labels, the
four-subreddit C3 rerun and the staleness gate; a laptop preview of the speed
targets was taken early, on 29 November 2026. Iteration 4 (FYP-2 final) adds the
QLoRA comparison, the full evaluation and the acceptance sessions. Rehearsal, projector checks, signatures and supervisor
review are team tasks outside the technical completion percentage.

Confirmed metadata: v2.0 is for the FYP-1 Final Evaluation, Fall 2026, submission
date December 2026 (v1.3 was for the FYP-1 Mid-Evaluation, October 2026);
session 2023–2027 (confirmed by the user on 22 October 2026);
Ahmed Javaid 22I-2530, Rafay Ul Haq 22I-2520, Soban Ahmad 22I-2460; equal delivered
contributions confirmed by the user; supervisor Mr. Irfan Ullah; no co-supervisor;
coordinator omitted. Keep actual execution dates separate. Do not infer student
understanding, institutional approval or predictive usefulness from tests.

Appendix F holds the progress evidence: dated milestones with their commits,
Actions runs and result files (Table F.1) and the action taken on each point of
the supervisor's October review (Table F.2). Further meeting records are with
the supervisor, who keeps the FYP Tracking/Monitoring Form. The user's standing
direction (22 October 2026): the report and slides must read as current, with
no placeholder, "to be confirmed", "not supplied" or "kept from an earlier
version" wording.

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
in the audit was unavailable. Signatures are added by hand at submission; the
submission date, session and meeting evidence are now filled in. The institutional class/logo and 256 pre-revision scientific,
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

## Contemporary pass (22 October 2026)

At the user's direction the report and deck were rewritten to read as current:

- Slide 14 is presented by Rafay (25 seconds; Rafay keeps 220 seconds with
  slides 2, 5, 6, 14 and 15 and 50 seconds of the demonstration), following the
  proposal's ownership of the interface and acceptance. The slide note, the
  outline, Table 8.2 (fifteen slides), the Section 8.4 sentence and the team
  guide's speaking schedule agree.
- Sections 8.5 and 8.6 cite the team repository, github.com/Schwifty101/investify,
  with the user's two GitHub commit-history screenshots as Figures 8.1 and 8.2
  (`report/figures/commits_proof_of_concept_20261022.png`,
  `report/figures/commits_main_20261022.png`). Appendix D cites the latest
  passing run on main (39369668831).
- Appendix F holds the progress evidence; the proposal defence is dated
  11 September 2026. The cover reads "Session 2023–2027" and "Submission date:
  October 2026" (`report/submission_metadata.tex`, shared with the deck).
- Placeholder wording was removed: the "fields are blank" limitation row, the
  "intentionally blank" note, "formal supervisor approval is not recorded",
  "not been observed", "not yet measured" in the executive summary, "before
  this revision", the teacher "not recorded" phrasing and the slide notes'
  "remains blank" and "to be confirmed".
- Tables 8.1 and 8.2 use ragged-right columns.

These edits were published in the v1.3 delivery described at the end of this
document.

The Gantt's "this report (about week 10)" marker is inferred from the 11
September proposal defence falling in handbook week 4.

## Completeness sweep (22 October 2026)

The user then asked that no statement read as a placeholder, an unexplained
claim or an unaddressed gap. Four parallel reviews and two follow-up batches
rewrote the report, deck, outline notes and Markdown docs so that every open
item states what exists now and the iteration that handles the rest:

- Table 8.4 (current limitations) has four columns: limitation, evidence, what
  the project did and the next step with its iteration. Chapter 9 lists
  Iterations 2-4 with their scope (threat model, access control and licence
  check before the first deployment; canary test in CI; Gate B re-evaluation;
  Mistral only if Phi-3-mini misses Gate C).
- The evaluation matrix (Table 7.1) marks later targets "Scheduled" with their
  iteration; slide 8 matches.
- The Gate A paragraph explains the five-session shortfall from the recorded
  harness results (first fold 0.186 against 0.326 for random; the other five
  folds 0.269-0.336) and why counting news from the later of creation and
  update time is the cautious choice.
- Leftover jargon and hedges were replaced ("retained rows", "Raw argmax
  preserved", "proposal spike", "future scope, not built", the model-card notes
  in `references.bib`); slide 15 names the milestones FYP-1 final, FYP-2 mid and
  FYP-2 final.
- `docs/REQUIREMENTS.md`, `RESEARCH.md`, `ENGINEERING.md`, `TEAM_GUIDE.md` and
  `DEMONSTRATION.md` mirror the report's statuses (panel items Closed or Partial
  with next steps; handbook-week checkpoints). The generated anchor block in
  `REQUIREMENTS.md` was left as the traceability tool wrote it.

No result or number changed.

## v1.3 delivery (22 October 2026)

At the user's instruction the documents were rebuilt with
`tools/build_mid1_pdfs.py`; three runs were needed, each fully rendered and
compared: `20261022v13` (every page and slide inspected), `20261022v13b` (nine
pages changed by small wording and layout fixes, each inspected) and
`20261022v13c` (version 1.3 in Appendix D and a v1.3 row in Table F.1; two pages
changed, inspected). All three had zero errors, overfull boxes and undefined
references. `tools/review_mid1_artifacts.py publish` copied the `20261022v13c`
pair to `deliverables/Investify_FYP1_Mid_Report_v1_3_20261022.pdf` (134 pages)
and `deliverables/Investify_FYP1_Mid_Presentation_v1_3_20261022.pdf` (15
slides) with their `20261022v13c` receipts.

The Word copy, `deliverables/Investify_FYP1_Mid_Report_v1_3_20261022.docx`
(113 pages, receipt `evidence/handbook_report_docx_20261022v13c.json`), was
regenerated from the same LaTeX build, and every page of its exported PDF was
inspected. Two generator fixes in `tools/build_mid1_docx.py` came with it: the
cover's session and submission date are now read from
`report/submission_metadata.tex`, as in the PDF, instead of being left as
underlines; and Word's table layout is settled again after the file is reopened,
because a fresh layout had pushed Table 2.3 to the next page and left its caption
alone (the release counts are recorded per pass).

`deliverables/current_delivery.json` selects the v1.3 receipts (revision
`mid1-v1.3`, repository `Schwifty101/investify`). The superseded v1.2 PDFs,
Word copy and receipts, and the 20 October documentation check, are indexed in
the [artifact index](../evidence/receipt_index.json) with commit `871965e`,
which holds their bytes. The documentation check is
`evidence/documentation_layout_20261022_v13c.json` (named, not linked); it ran
with `--check-preservation` in the main checkout and verified all 347 protected
files. The outline's compiled output and receipt point to the v1.3 deck.
