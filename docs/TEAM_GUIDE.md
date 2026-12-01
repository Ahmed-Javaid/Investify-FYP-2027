# Investify FYP-1 final team guide

The FYP-1 Final Evaluation follows the committee's format: an uninterrupted
talk of 5–7 minutes, then a live demonstration, then questions. Deck v2.0 has
fourteen slides. Slides 1–13 are the talk, 390 planned seconds (6 minutes 30
seconds); slide 14 is the live demonstration that follows it, 210 planned
seconds. Soban Ahmad 22I-2460, Rafay Ul Haq 22I-2520 and Ahmed Javaid 22I-2530
each speak for 130 seconds in the talk and 70 seconds in the demonstration.
Supervisor: Mr. Irfan Ullah; no co-supervisor.

## Documents and scope

The deck source is [presentation/main.tex](../presentation/main.tex). Slide 8
(C3) comes from [presentation/iteration2_late.tex](../presentation/iteration2_late.tex)
and slide 12 (first deployment) from
[presentation/deployment_frame.tex](../presentation/deployment_frame.tex). The
poster slide shows [presentation/poster_f26003.png](../presentation/poster_f26003.png),
rendered from the final poster
[Poster/FYPPoster-F26-003-Investify.pdf](../Poster/FYPPoster-F26-003-Investify.pdf)
(commit `dee67f4`). [The outline](../deliverables/presentation_outline.json)
mirrors every slide's notes, seconds and presenter, and report Table 9.2 gives
each member's slides and demonstration segment.
[Demonstration](DEMONSTRATION.md) is the click script for slide 14. Technical
setup and tests are in [Engineering](ENGINEERING.md), results and model details
in [Research](RESEARCH.md), and requirements and panel responses in
[Requirements](REQUIREMENTS.md).

Forms 10 and 13 of the handbook are completed in the report as appendices:
Form 10, the Panel Action Register, is Appendix G, and Form 13, the External
Tool/API/GenAI Disclosure Sheet, is Appendix H. All three members sign Form 13
by hand, with the date, before submission.

The panel scores the talk and demonstration on Form 4 of the FYP Handbook, and
the deck answers each criterion:

| Form 4 criterion | Marks | Where the deck answers it |
| --- | ---: | --- |
| Poster | 10 | Slide 2 and the printed poster |
| Previous mid/proposal actions addressed | 10 | Slide 3; Form 10 on slide 13 |
| Implementation progress against approved scope | 25 | Slides 5–12 |
| Quality and robustness of the live demonstration | 15 | Slide 14, with three cases beyond the happy path |
| Testing on completed modules | 10 | Slide 11 |
| Design evolution and updated artefacts | 10 | The design-change line on slide 5; slides 9 and 10 |
| Code quality, modularity and integration readiness | 10 | Slide 11 and the questions |
| Responsible tool/API/GenAI ownership defence | 5 | Slide 13 and Form 13 |
| Presentation, questions and team coordination | 5 | 130 seconds per member in the talk, 70 in the demonstration |

The report is marked on Form 5: report matches the system 5, requirements and
traceability 15, design artefacts 20, implementation and reproducibility 20,
testing evidence 20, research continuation and the FYP-2 evaluation plan 10,
and tool/API/GenAI disclosure 10. Every member must be able to explain the
member's own modules without the tool that helped write them.

What Iteration 2 delivered, which every member should be able to state:

| Approved item | Outcome | Owner |
| --- | --- | --- |
| 1. More companies whose news passes NVDA's timestamp audit | All six candidates (AAPL, TSLA, MSFT, META, AMD, PLTR) admitted beside NVDA | Ahmed |
| 2. News against social divergence (C3), test plan fixed first | Rule v1 fixed 15 Nov 16:39; rule v2 (three subreddits) 29 Nov 16:49, before any title was scored. No measurable value: NSD minus N at 5 sessions is −0.0055 (−0.0136 to +0.0024) | Rafay |
| 3. Service in a container and a first deployment, after a threat model, access control and terms check | Service with a sign-in page, access control, threat model, terms table and container done; 101 service tests pass. The first deployment runs on Render at https://investify-mim7.onrender.com (slide 12) | Rafay, Ahmed |
| 4. Canary test in continuous integration (CI), so the build fails if it stops firing | Job `leakage-canary` on Ubuntu and Windows; delivery waits for it | Ahmed |
| 5. Re-evaluate Gate B | Not passed: B1 and B4 met, B2 and B3 not met | Soban |
| 6. Actual-close cutoff, dividend adjustment, risk wording | All three done | Ahmed, Rafay |

Also part of Iteration 2, after its main runs:

- **Defect D7 fixed** (commit `239fade`, Soban's verifier): a percentage
  written with hundreds of digits used to parse as infinity. The verifier now
  reports a non-finite claimed number as an invalid claim, the service answers
  with a normal rejection and the verified template fallback, and all 744
  recorded explanations still pass. No defect found in Iteration 2 is open.
- **Reproduction check** (commit `bda36c6`): the company audit, Gate B and C3
  were re-run from the frozen data, and all 4,334 compared values matched the
  committed receipts exactly
  ([receipt](../evidence/reproduction_iteration2_20261129.json)).
- **Speed preview on the development laptop**
  ([receipt](../evidence/nfr_preview_20261129.json)): service p95 of 0.97 ms
  for `/api/record` and 1.95 ms for `/api/verify`, and TreeSHAP p95 of 3.75 ms
  against the 50 ms target. It is a laptop preview; Iteration 3 measures the
  NFRs on the Render instance.
- **Sign-in page** (commit `0d1d295`): a browser opening the service is sent to
  `/login`, a page without any script. The right username and password set a
  session cookie that names the user and its expiry, signed with HMAC-SHA256
  under a random key that changes whenever the service restarts; it is HttpOnly
  and SameSite=Strict, lasts eight hours and is Secure in production, and
  `POST /logout` clears it. Scripts keep HTTP Basic or an `X-API-Key` header.
  Production responses also carry HSTS for a year. Its 15 tests bring the
  service tests to 85; the served records, the web page and the optional Gemini
  explainer then add 16, for 101,
  all passing.
- **First deployment on Render:** Azure for Students did not accept the
  university email domain during student verification, so the service runs as
  a Render free web service at https://investify-mim7.onrender.com, built from
  `code/Dockerfile` on branch `iteration2` and rebuilt on each push that
  changes `code/`; [render.yaml](../render.yaml) records its settings. The
  report's first-deployment section gives both outside checks.
- **Web page:** signing in opens the Investify home page and a live showcase
  (Decision, Evidence, AI explainer, Explanation check, Risk profile, Research
  findings) in the Daylight colour scheme, chosen for projectors. It serves
  four record sets, 744 records, and opens on the Mid-1 temperature records,
  where the confidence policy shows Observe. The report's web page section
  shows every tab.
- **Optional Gemini explainer:** the service can hand the explanation to
  Google's Gemini API (`gemini-3.5-flash-lite`). It is off unless
  `INVESTIFY_EXPLAINER=gemini` and `GEMINI_API_KEY` are set in Render's
  dashboard; every reply still passes the claim checker or the guided
  explanation is shown. The engineering guide gives the steps and Google's
  free-tier data use.
- **Tests:** the portable suite now holds 185 tests, all passing.

Implemented and shown live: saved historical cases with a candlestick price
chart and a confidence gauge, the "Not sure what to decide?" helper whose
answers are built by fixed rules from the record, complete evidence, the full
profile with the rewritten questions, the confidence gate, the deterministic
template, independent text and JSON checking with the checked fallback, the
research findings for the company audit, Gate B and C3, and the signed-in
research service. The prompted language-model explainer is Iteration 3 (FYP-2
mid, spring week 8); QLoRA is Iteration 4 (FYP-2 final, spring week 15).

## Demo setup

Prepare all four parts the evening before and check them again before the
session. The viewer uses the Git-ignored `.venv` inside the clone; create the
canary and service environments beside the clone, so nothing new appears in
Git. Caches, temporary files and scratch on the project machine stay under
`E:\AI-Tools`; source and deliverables stay in the project.

### 1. Recorded viewer (slide 14, Rafay and Soban)

From the repository root, install the recorded viewer in its own environment:

```powershell
git clone https://github.com/Schwifty101/investify.git
cd investify
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r code\requirements-demo-runtime.txt
.\.venv\Scripts\python.exe -B tools\restore_ci_checkout.py
.\.venv\Scripts\python.exe -m streamlit run code\app\streamlit_app.py --server.address=127.0.0.1 --server.port=8507 --theme.base=light --browser.gatherUsageStats=false
```

Keep the server terminal open and browse http://127.0.0.1:8507. On the prepared
project laptop use `powershell -File tools\start_guided_demo.ps1`. Supply a
prepared Python with `-PythonExe` on another machine. Use another port if 8507
is occupied. Recorded viewing needs no API key, GPU or model download. Do not
install the scientific `pyproject.toml` into this viewer environment: its
NumPy/pandas bounds belong to a separate training runtime.

### 2. Leakage canary run (slide 14, Ahmed)

The CI job installs `code\requirements-canary.txt` and runs the canary test from
`code`. Run the same test before the talk and keep its terminal open:

```powershell
py -3.11 -m venv ..\investify-canary-env
$canary = (Resolve-Path ..\investify-canary-env\Scripts\python.exe).Path
& $canary -m pip install -r code\requirements-canary.txt
cd code
& $canary -B -m pytest tests\test_ci_leak_canary.py -v -p no:cacheprovider
cd ..
```

The run ends with three passed tests, among them
`test_canary_fires_and_the_clean_arm_does_not` and the mutation test
`test_the_check_fails_when_the_leak_is_removed`.

### 3. Research service (slide 14, Ahmed)

Use the first deployment, https://investify-mim7.onrender.com (the report's
first-deployment section in Chapter 7), in a private browser window; it opens
on the sign-in page. Render's free instance sleeps after 15 minutes without
requests and the next request wakes it in about a minute, so open its `/health`
just before the talk begins. The member who created the demonstration account
types its password; the password is never shown on screen or written into the
repository, the slides or a chat.

Keep the local service ready as the alternative. Run it in development mode on
127.0.0.1; in development every route except `/health` and the sign-in page
still needs the credentials created with `python -m investify.service.credentials`:

```powershell
py -3.11 -m venv ..\investify-service-env
$service = (Resolve-Path ..\investify-service-env\Scripts\python.exe).Path
& $service -m pip install --require-hashes -r code\requirements-service.txt
cd code
$env:PYTHONPATH = "src"
& $service -m investify.service.credentials new-user demo
# Keep the printed password private; copy the entry printed after "Add to INVESTIFY_BASIC_AUTH_USERS:".
$env:INVESTIFY_ENV = "development"
$env:INVESTIFY_BASIC_AUTH_USERS = "<the printed entry>"
& $service -m investify.service --host 127.0.0.1 --port 8000
```

Keep that terminal open, out of sight (it shows the printed password), and use
http://127.0.0.1:8000/ in a private window. Without `INVESTIFY_ENV=development`
the service starts in production mode, which refuses to start without
credentials.

### 4. Tabs to open

- the viewer at http://127.0.0.1:8507 on **Overview**;
- `.github/workflows/mideval-evidence.yml` in an editor, scrolled to the
  `leakage-canary` job;
- `evidence/panel_gate_b_20261115_run01.json` in the editor, the backup for the
  research findings;
- the canary terminal from step 2;
- the service in a private window, signed out (step 3);
- the backup video in a player, paused at the start.

## Speaking schedule

| Slide | Topic | Presenter | Seconds |
| ---: | --- | --- | ---: |
| 1 | Title | Ahmed | 10 |
| 2 | Project poster | Rafay | 30 |
| 3 | Mid-evaluation feedback and actions | Ahmed | 35 |
| 4 | Iteration plan | Soban | 30 |
| 5 | Iteration 2: six items and results | Soban | 30 |
| 6 | Seven companies pass the audit | Ahmed | 35 |
| 7 | Gate B: not passed | Soban | 45 |
| 8 | C3: news against Reddit divergence | Rafay | 35 |
| 9 | Service and access control | Rafay | 35 |
| 10 | Threat model and terms check | Rafay | 30 |
| 11 | Testing, CI and defects | Ahmed | 30 |
| 12 | First deployment | Ahmed | 20 |
| 13 | Forms 10 and 13 | Soban | 25 |
| | **Talk, uninterrupted** | 130 seconds each | **390** |
| 14 | Live demonstration | Rafay 70, Soban 70, Ahmed 70 | 210 |
| | **Talk and demonstration** | 200 seconds each | **600** |

Ahmed presents slides 1, 3, 6, 11 and 12; Rafay slides 2, 8, 9 and 10; Soban
slides 4, 5, 7 and 13. The talk must stay under the committee's 7 minutes
(420 seconds); the plan leaves 30 seconds of margin. Questions follow the
demonstration.

## Demonstration segments

The click script is [Demonstration](DEMONSTRATION.md); each member runs one
70-second part, in this order.

- **Rafay Ul Haq: the decision, its evidence and the risk profile.** The
  walkthrough on NVDA, 21 December 2023: the Observe headline, the confidence
  gauge and the candlestick chart; one question in "Not sure what to decide?";
  a technical and a news input in the evidence view; the plain-language risk
  questions; and the two example profiles, which need 80% and 50% confidence
  against the recorded 33.34%, so both show Observe.
- **Soban Ahmad: a tampered explanation and the research findings.** The clean
  explanation accepted; a wrong probability rejected, with the checked fallback
  still saying Observe; then Research findings: Gate B not passed and C3 with
  no measurable value. If asked, the D7 case: a percentage with hundreds of
  digits is rejected as an invalid claim.
- **Ahmed Javaid: the canary in CI and the service sign-in.** The
  `leakage-canary` job and its run with the mutation test; the service address
  opening the sign-in page; a wrong password answered with "That username and
  password do not match." (status 401); `/health` open; then the signed-in
  research page.

The three cases beyond the happy path are the tampered explanation (Soban), the
wrong password (Ahmed) and the confidence below the profile's threshold
(Rafay).

## Demo-video backup

The panel asks for a live demonstration; the video is played only if the live
one fails, for example when the room's network or the laptop does not
cooperate.

- **What to show, in order (3–4 minutes):** the three parts of
  [Demonstration](DEMONSTRATION.md) exactly as they are done live, Rafay's,
  then Soban's, then Ahmed's, with all three cases beyond the happy path. Each
  member speaks over that member's own part. Never show a password, the
  service terminal that printed one, a password manager or a `.env` file.
- **Recording with Windows Game Bar:** press **Win+G** once to open Game Bar
  and turn on the microphone in its capture settings, then press **Win+Alt+R**
  to start and again to stop. Game Bar records one application window, so it
  suits a take that stays in one browser window (the viewer, the workflow page
  on GitHub and the service, in tabs). It cannot capture the desktop or File
  Explorer, and switching to another application does not move the recording
  to it. The file is saved as MP4 under `Videos\Captures` in the user's
  folder.
- **Recording with OBS Studio:** add a **Display Capture** source for the
  whole screen and a microphone source, set the recording format to MP4 at
  1920 × 1080 and 30 frames per second, and use **Start Recording** and **Stop
  Recording**. OBS records every window, so it suits a take that moves between
  the browser, the editor and the terminal.
- **Where to keep it:** name the file `Investify_F26-003_demo_backup.mp4` and
  keep two copies outside Git, one on the presentation laptop's desktop and one
  on a USB drive, with a third in the team's shared drive. A video does not
  belong in the repository: it would add its full size to every clone.
- **Check before the evaluation:** play it once, from both copies, in the
  player that will be used in the room, without internet access, and check
  that its length is between 3 and 4 minutes.

## Ahmed Javaid: timing, harness, CI and deployment

Study the [panel calendar](../code/src/investify/panel/calendar.py) (cutoff at
each session's actual close), the [company audit](../code/src/investify/panel/audit.py)
with its [rule](../code/config/protocols/company_audit_20261115_v1.yaml) and
[audit runner](../code/scripts/audit_panel_companies.py), the
[panel harness](../code/src/investify/panel/harness.py) and
[splits](../code/src/investify/panel/splits.py), the
[workflow](../.github/workflows/mideval-evidence.yml) job `leakage-canary`, the
[CI canary test](../code/tests/test_ci_leak_canary.py), the
[Dockerfile](../code/Dockerfile), the deployment files in
[deploy/](../deploy/) and the report's first-deployment section. Read the
[company audit receipt](../evidence/company_audit_20261115.json), the
[download receipt](../evidence/company_download_20261115.json), the
[reproduction receipt](../evidence/reproduction_iteration2_20261129.json) and
the [speed preview](../evidence/nfr_preview_20261129.json). Practise
`test_panel_calendar.py` (8 tests), `test_panel_audit.py` (5),
`test_panel_harness.py` (6), `test_ci_leak_canary.py` (3) and
`test_service_container.py`.

Be ready to explain:

- why news counts up to each session's actual close: 12 of the 1,509 New York
  Stock Exchange (NYSE) sessions in 2018–2023 closed at 13:00, and the rule
  moves 34 headlines;
- why event time stays the later of creation and update (NVDA has 4,009 updated
  headlines, 51 of them moved to a later session), and why labels use split- and
  cash-dividend-adjusted closes while the split-only series is kept;
- the six audit thresholds (under 1% midnight-only timestamps, 100% symbol tags,
  0 missing and 0 extra sessions, split-date moves under 30%, at least 50%
  coverage in every year, longest gap of 20 sessions or fewer) and why PLTR has
  818 sessions (listed 30 September 2020);
- the panel: 8,444 rows at 5 sessions, six date-block test folds from
  17 July 2019 to 21 December 2023, scaling fitted per company inside each fold;
- why the CI canary runs on a seeded synthetic market (the NVDA store is
  Git-ignored and licensed), what its results mean (centred arm LEAK +0.2439,
  clean arm PASS +0.0137) and why the mutation test makes the job meaningful;
- the reproduction check: the audit, Gate B and C3 re-run from the frozen data
  matched all 4,334 compared receipt values exactly;
- the container (python:3.11-slim, non-root user 10001, hash-pinned
  dependencies); the first deployment on Render as the report records it: a
  release is a push to `iteration2`, which Render builds and deploys, and a
  rollback is Render's rollback to a previous deploy (the free plan keeps the
  two most recent) or a reverted commit; and the self-hosting option in
  `deploy/azure-vm/`, whose `deploy.sh` returns to the previous tag when a
  release is unhealthy;
- the speed preview (service p95 0.97 ms and 1.95 ms; TreeSHAP p95 3.75 ms
  against 50 ms) and why it is only a laptop preview: Iteration 3 measures the
  eight non-functional requirements (NFRs) on the Render instance.

## Rafay Ul Haq: risk profile, sentiment, C3 and the service

Study the [risk scoring and questions](../code/src/investify/risk_profile_gl.py),
the [wording review](../evidence/risk_wording_review_20261115.json), the
[presenter](../code/app/presenter.py), the
[C3 social features](../code/src/investify/panel/social.py), the C3 rules
[v1](../code/config/protocols/c3_divergence_20261115_v1.yaml) and
[v2](../code/config/protocols/c3_divergence_20261129_v2.yaml), the
[Reddit downloader](../tools/acquire_reddit_titles.py) and its
[receipt](../evidence/reddit_download_20261129.json), the
[C3 runner](../code/scripts/run_c3_ablation.py) and
[C3 receipt](../evidence/c3_divergence_20261129_run01.json), the
[service package](../code/src/investify/service/) and the engineering guide's
[research service section](ENGINEERING.md#research-service-and-first-deployment)
with its threat model and terms table. Practise `test_panel_social.py` (12
tests), `test_service_security.py`, `test_service_credentials.py`,
`test_service_parity.py`, `test_service_signin.py` (15),
`test_service_web_findings.py` (6) and `test_presenter_ui.py`.

Be ready to explain:

- the poster: its objective, system flow, five work stages, team and tools, and
  how it meets the guidelines (22.5 × 34.5 inches, portrait, members by roll
  number, the supervisor as Mr. Irfan Ullah);
- the rewrite: the 13 Grable–Lytton tolerance items became complete
  plain-language questions in the project's own words, reviewed against the
  published items on 15 November 2026, with no run of more than five words
  shared; weights, option counts and order, and every amount are unchanged
  ("Game-show choice?" became "On a TV game show, you can pick one of these
  options. Which do you take?"); how readers understand the wording is tested
  with participants in the Iteration 4 acceptance sessions;
- the C3 arms N, NS, NSD and NDT on the same rows, folds, scaling, XGBoost
  settings and seed; the primary test, NSD minus N at 5 sessions, whose interval
  had to lie above zero with the canary LEAK and both permuted controls PASS;
  and the result, no measurable value (the full table is on slide 8);
- why only Reddit titles are used (titles cannot be edited after posting), why
  scores and comment counts are never features (the archive fills them in after
  posting), the Cardiff model revision 3216a57, polarity as P(positive) minus
  P(negative), and the prior-session join;
- why rule v2 drops r/wallstreetbets: title search kept timing out, only NVDA
  (5,857 posts) and part of Nvidia (1,112 posts in about five hours) finished,
  and the other 12 company terms were not started when the download stopped on
  16 November; v2 was committed before any title was scored, and Iteration 3
  reruns the four-subreddit design under rule v1;
- the Reddit terms: Arctic Shift states no licence, so Reddit's terms govern;
  use is non-commercial academic research, raw posts stay local and Git-ignored,
  and only per-session aggregates are used;
- the service: same routes and byte-identical responses for all 744 recorded
  decisions; on every route except `/health` and the sign-in page, browsers use
  the sign-in page and its session cookie (HMAC-SHA256-signed, HttpOnly,
  SameSite=Strict, eight hours; `POST /logout` ends it) and scripts use HTTP
  Basic or `X-API-Key`; a request that changes data on the strength of the
  cookie must come from the service's own pages, else 403; salted PBKDF2-SHA256
  hashes with 600,000 iterations from environment variables only; 60 requests
  in a burst refilled at 120 a minute; ten failed sign-ins a minute, then 429;
  JSON bodies of at most 64 KiB and sign-in forms of at most 2 KiB; HSTS in
  production; logs without bodies, query strings or credentials; no price,
  volume, headline, post or tweet in any response.

## Soban Ahmad: engine, calibration, Gate B and the verifier

Study the [Gate B code](../code/src/investify/panel/gate_b.py), the
[panel calibration](../code/src/investify/panel/calibration.py), the
[Gate B rule](../code/config/protocols/gate_b_20261115_v1.yaml), the
[panel runner](../code/scripts/run_panel_experiment.py), the
[harness arms](../code/src/investify/harness/arms.py), the
[Gate B receipt](../evidence/panel_gate_b_20261115_run01.json) with its run
folder `code/artifacts/scientific_runs/panel7_actualclose_divadj_20261115_run01/`,
and the [verifier](../code/src/investify/explain/verifier.py), including the D7
fix of commit `239fade`. Practise `test_panel_harness.py` (its Gate B and
control tests), `test_mideval_verifier.py` and
`test_mideval_policy_explanation.py`.

Be ready to explain:

- the four conditions at 5 sessions: B1 met (+0.0269, interval +0.0093 to
  +0.0448), B2 not met (−0.0156, interval −0.0290 to −0.0036), B3 not met
  (−0.0342, interval −0.0437 to −0.0226), B4 met (permuted labels PASS at 1 and
  5 sessions; canary LEAK at +0.2548);
- why beating the linear rule is not enough: that rule (0.2883) is itself below
  chance (0.3308), and XGBoost scores 0.3152;
- how the rule reads the proposal: the linear rule C = 0.5·S + 0.5·T gives a
  class, so calibration is compared with the class-frequency forecast; the
  controls are the two permuted-label arms; "beats" means the 95% interval of
  the fold-level difference lies above zero, because at Mid-1 the NVDA six-fold
  average was uncertain by about ±0.02 (fold standard deviation 0.0537) and
  XGBoost led the linear rule by only +0.0047;
- the three details settled in `a3221b4` before any result: the PLTR scaling
  fallback (fewer than 20 training rows in a fold), the panel temperature fit
  (bounds 0.05–1000, 120-step search) and the permutation seed;
- calibration: fold temperatures 10.70, 7.64, 3.87, 15.38 and 1000 (fold 5 at
  the upper bound); calibrated Brier about 0.665–0.669 against 0.618–0.658 for
  the class-frequency forecast; mean top probability 0.33–0.39, so the
  confidence policy still shows Observe;
- the 2023 block, where the model predicted Sell 848 times against 433 true
  Sells in a rising year, and the 1-session horizon, which is reported and
  decides nothing (XGBoost 0.3428, linear 0.3176, random 0.3321);
- the D7 fix: a non-finite claimed number is now an invalid claim, the service
  answers with a normal rejection and the verified template fallback, and all
  744 recorded explanations still pass.

## Question-and-answer preparation

The handbook's Sample Evaluator Question Bank lets the panel pick three to five
questions per group from eight areas: problem and research, the complex
computing challenge, requirements, architecture, code ownership,
tool/API/GenAI use, testing and evaluation, and individual contribution. Each
member prepares the questions below with the answers' numbers; the last area,
individual contribution, asks every member to explain one owned module and one
design decision in it.

### Ahmed Javaid

- **Complex computing challenge: which part is technically hard?** Keeping
  every input to what was known before each decision across seven companies:
  the actual-close cutoff, labels that end on real session dates, purge and
  embargo, scaling fitted per company inside each training fold, and the
  canary that must fire (+0.2548 on the panel) while both permuted-label
  controls stay at chance.
- **Architecture: what breaks if the calendar fails?** A headline could join
  the wrong session and leak the future into a feature. The calendar tests,
  the canary in every run and the CI job that fails the build catch it.
- **Code ownership: show the file and function.** `NYSEActualCloseCalendar` in
  `panel/calendar.py`; `panel_purged_walk_forward` in `panel/splits.py`; the
  audit checks in `panel/audit.py`. If the cutoff rule changed,
  `test_half_day_afternoon_maps_to_the_next_session` would fail, and a new rule
  version would be committed before any rerun.
- **Testing: show one failed test or edge case.** D3, where the runner's input
  check found one missing AAPL New-Year headline before any result, and D4,
  where the one-company equivalence test caught empty test blocks before
  commit; the CI mutation test is the deliberate failure.
- **Testing: how do you know the results reproduce?** The reproduction check
  re-ran the audit, Gate B and C3 from the frozen data, and all 4,334 compared
  values matched the receipts exactly.
- **Requirements: what about speed and memory?** The laptop preview gives
  service p95 of 0.97 ms and 1.95 ms and TreeSHAP p95 of 3.75 ms against the
  50 ms target; Iteration 3 measures the eight NFRs on the Render instance.
- **Architecture: why is the host not the Azure VM that `deploy/azure-vm/`
  targets?** Azure for Students refused the university email domain, so the
  service runs on Render's free web service, built from the same Dockerfile;
  the VM files stay the self-hosting option, and the image workflow runs their
  stack on every pull request.
- **Individual contribution:** the actual-close calendar, built in a new
  package so that the Mid-1 modules named in the recorded experiment stay
  byte-identical.

### Rafay Ul Haq

- **Problem and research: what existing solution is closest, and what gap
  remains?** Report Table 2.1: tools such as Wealthfront, PortfolioPilot,
  Danelfin and Magnifi give profiles, scores or chat, but none reports
  leakage-safe evaluation or checks its explanation text against the data.
- **Requirements: what changed since the proposal, and why?** The risk
  questions are now plain language with unchanged scoring; the social labels
  came from one AI pass, so human labels with Cohen's kappa follow in
  Iteration 3; C3 ran on three subreddits under rule v2 because the
  r/wallstreetbets title search kept timing out.
- **Architecture: why does the service call the demonstration server's
  functions?** One code path: the responses are byte-identical for all 744
  recorded decisions, and sign-in is checked before routing, so a caller without
  credentials cannot tell which routes exist.
- **Code ownership: show the file and function.** The authentication and rate
  limits in `service/middleware.py`, the sign-in page and session cookie in
  `service/session.py`, the password hashing in `service/credentials.py`, the
  C3 features in `panel/social.py` and the questions in `risk_profile_gl.py`.
- **Tool/API/GenAI: what did the archive and the model do, and what is the
  fallback?** Arctic Shift supplied titles only; Cardiff revision 3216a57
  scored them; when title search timed out, the rule's listing fallback took
  over, with 0 gaps.
- **Testing: what metric proves usefulness?** For C3 none does: NSD minus N
  is −0.0055 with an interval from −0.0136 to +0.0024, so the divergence
  features stay out of the served engine.
- **Security: what can someone without credentials reach?** Only `/health`
  and the sign-in page; after ten failed sign-ins in a minute the client gets
  429.
- **Individual contribution:** the plain-language rewrite of the 13 tolerance
  questions, checked against the published key.

### Soban Ahmad

- **Problem and research: what baseline do you compare against?** The linear
  rule C = 0.5·S + 0.5·T, the stratified random guesser and the
  class-frequency forecast; every new experiment keeps them.
- **Complex computing challenge: why is this not a course project?** It needs
  time-ordered evaluation without leakage, calibration on a multi-company
  panel, rules fixed before results, and a verifier that checks every claim in
  a generated explanation against the record.
- **Testing and evaluation: what limitation remains?** Gate B is not passed:
  XGBoost 0.3152 against 0.3308 for random, and calibrated Brier worse than the
  class-frequency forecast. The project claims no useful prediction, and the
  policy shows Observe.
- **Code ownership: what would change if a rule changed?** In `verifier.py`,
  probabilities match within 0.5 percentage points (`PROB_TOLERANCE`); a
  tighter tolerance would change which candidates pass, and the D7 fix shows
  how a non-finite number became an invalid claim instead of an error.
- **Architecture: what happens if the fallback fails too?** The fallback is
  checked on its own; if it fails, the user sees an error and no success claim
  (test case TC-08).
- **Tool/API/GenAI: what did the teacher do?** The OpenAI GPT-6 assistant
  wrote six example explanations; code built their JSON from the record; all
  six pass the strict check; the local Phi-3-mini student follows in
  Iteration 3.
- **Individual contribution:** the exact reading of Gate B in its rule file:
  the class-frequency forecast for calibration, the permuted-label controls
  and the 95% interval above zero.

### Shared questions

- What did each rule fix before any data or result, and how do the commit times
  prove the order?
- How was AI assistance used? Claude was used for AI-assisted workflows,
  under the team's direction (Form 13). Every result is checked by tests, rule
  files committed first, receipts, CI and the reproduction check.
- Which results run live in the demonstration, and which were recorded before
  it?
- Which baselines and controls judge every new experiment in FYP-2?

## Team tasks

- Rehearse the 390-second talk with a timer, stopping well before 7 minutes,
  then the 210-second demonstration, including every hand-over.
- Record the backup video the evening before, after a full rehearsal, and keep
  its two copies as described above.
- Prepare the demonstration machine with the four setup parts and check the
  deployed address on the room's network; keep the local service ready as the
  alternative.
- Keep credentials private: the member who created an account types its
  password, and no password appears on screen, in the repository, the slides or
  a chat.
- Bring the printed poster; the panel scores it.
- Sign Form 13 (report Appendix H) and the declarations by hand, with the
  date, before submission.
- Ask the supervisor to add the meeting record (the FYP Tracking/Monitoring
  Form) where it is needed.
- Test the projector before the session.

These are team activities that the automated checks do not cover.
