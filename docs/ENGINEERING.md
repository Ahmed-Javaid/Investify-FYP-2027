# Investify engineering reference

Technical setup, implementation, testing, CI/CD and PDF builds belong here.
Preparation and speaking allocations live in the [team guide](TEAM_GUIDE.md);
continuation instructions live in the [agent handoff](AGENT_HANDOFF.md).

## Setup and implementation

Follow the [Windows setup](TEAM_GUIDE.md#demo-setup). The recorded
Streamlit viewer needs Git, Python 3.11 and pinned demo dependencies. Fresh science
needs separate raw inputs, runtime and publisher weights. Credentials remain in
ignored `code/.env`; caches/scratch stay on E:\AI-Tools.

The portable interface runs from `code` with
`python -B scripts/serve_mideval_demo.py --port 8768`. It calls the real saved-record
checking/comparator path and has a separate layout from Streamlit.

| Component | Source | Contract |
| --- | --- | --- |
| UI and recorded cases | [presenter.py](../code/app/presenter.py), [presenter_data.py](../code/app/presenter_data.py) | One page/step; source-bound cases; invalidation on changes. |
| Authoritative record | [decision_record.py](../code/src/investify/decision_record.py) | Probability, class, feature and attribution invariants. |
| Evidence context | [context.py](../code/src/investify/explain/context.py) | Values/missing status, maintained meanings and raw-score scope. |
| Verification/recovery | [verifier.py](../code/src/investify/explain/verifier.py), [pipeline.py](../code/src/investify/explain/pipeline.py) | Check text and JSON independently; keep the rejection report; check the fallback separately. |
| Profile/policy | [risk_profile_gl.py](../code/src/investify/risk_profile_gl.py), [risk_comparator.py](../code/src/investify/risk_comparator.py) | Eighteen explicit answers, restrictive allowance, confidence gate and fixed classifier; earlier scaling belongs to the historical comparator. |
| Scientific engine | [engine.py](../code/src/investify/engine.py), [splits.py](../code/src/investify/harness/splits.py) | Training/calibration/TreeSHAP, causal inputs and available-label purging. |
| Social replay | [recorded_social_replay.py](../code/src/investify/recorded_social_replay.py) | Portable opaque provenance paths without changing frozen module/source bytes. |
| Teacher evidence | [teacher_session.py](../code/src/investify/explain/teacher_session.py) | Genuine prose, deterministic JSON targets and grouped exports remain distinct. |

The profile implements five capacity factors and thirteen Grable-Lytton scoring items, using concise paraphrases; Iteration 2 reviews the wording, and suitability advice for real investors is outside an educational tool's scope. Comparator
scaling fits the first 148 records and scores only the later 38. Missing technical
inputs refuse scoring; absent sentiment is disclosed. Neither branch personalizes
XGBoost or establishes suitability/performance. See [research](RESEARCH.md).

## CI/CD and tests

[Workflow](../.github/workflows/mideval-evidence.yml): push main/gpt/**, pull
request and manual dispatch run Python 3.11 portable/UI jobs on Windows and
Ubuntu. Delivery depends on all four. Permissions are read-only; timeouts,
duplicate-run cancellation and fourteen-day retention are configured.

| Stage | Scope |
| --- | --- |
| Portable, both platforms | 185 portable tests, seven metadata/source guards, 372 archived records, 228 comparator probes, preview/plan-only and 62 real HTTP checks. |
| UI, both platforms | Ruff plus 24 legacy, 19 presenter and four selector tests: 47 UI tests. |
| Delivery | Nine guards; four same-commit passing receipts; source/log identities; reviewed PDF packaging and isolated extraction verification. |

Retained [hosted success](https://github.com/Ahmed-Javaid/Investify-FYP-2027/actions/runs/38426650755)
and [download verification](../evidence/remote_ci_delivery_download_check_20261013.json)
prove their dated source snapshots. The previously checked main run is
https://github.com/Ahmed-Javaid/Investify-FYP-2027/actions/runs/38428835203.
The [revised-source run](https://github.com/Ahmed-Javaid/Investify-FYP-2027/actions/runs/38469231692) passed all five jobs for commit 5089998. Its delivered bundle was downloaded and its server digest, nested file manifest and current reviewed PDFs were independently checked; [download receipt](../evidence/remote_ci_revision_download_20261014.json).

The v1.1 implementation [commit 8bd6e09](https://github.com/Ahmed-Javaid/Investify-FYP-2027/commit/8bd6e09827052213f8f0d1fbde1ae63c1fdbf86a) passed all five jobs in [PR run 38487127348](https://github.com/Ahmed-Javaid/Investify-FYP-2027/actions/runs/38487127348). The [release tag](https://github.com/Ahmed-Javaid/Investify-FYP-2027/tree/mid1-v1.1) resolves the final source with publication evidence.

CD delivers the source and PDF artifacts; the first server deployment follows in
Iteration 2. Data acquisition, large-model training and inference, the full
scientific study and the PDF build run outside CI with their own dated receipts,
and participant benefit is measured in the Iteration 4 sessions. Iteration 2 adds
the canary test to CI so that the build fails if the canary stops firing. Corpus,
label and plan checks state when an input is a new acquisition rather than a
reconstruction of the original. Overlapping
suite counts must not be added into a synthetic total.

Tests cover contradictions, omissions, malformed/nonfinite claims, strict-mode
rejection, fallback, 32,400 questionnaire combinations, scaling isolation,
thresholds, missing inputs, source/session changes, stale verdicts and incomplete
studies. Separate scientific tests cover calendars, joins, label availability,
purging, calibration endpoints, cache/store integrity and leakage canaries.
Software correctness is distinct from prediction quality.

From `code`, use new run directories:

```powershell
python -B scripts/run_mid1_ci.py --job evidence --output artifacts/ci_evidence/NEW_evidence
python -B scripts/run_mid1_ci.py --job streamlit-ui --output artifacts/ci_evidence/NEW_ui
```

Prepared dependencies and the owned Git checkout are required. Dirty receipts
cannot satisfy hosted clean-source delivery. CI temporarily declares source
identity and restores the original tracked `code/source_revision.json` bytes.

## Report and slide builds

Entries: [report/main.tex](../report/main.tex) and
[presentation/main.tex](../presentation/main.tex). Reviewed PDF/source hashes:
[current_delivery.json](../deliverables/current_delivery.json). Current PDFs
are selected by the delivery configuration; this revision has 15 slides. Read the matching new review receipt for the report page count.

Use prepared Tectonic with TEMP/TMP and compiler cache under E:\AI-Tools. From
each source folder: `tectonic --outdir <new-directory> --keep-logs --keep-intermediates main.tex`.
Render with [render_pdf_windows.ps1](../tools/render_pdf_windows.ps1), inspect
changed pages and publish a new dated receipt with
[review_mid1_artifacts.py](../tools/review_mid1_artifacts.py). Preserve old outputs.

The Word (.docx) copy of the report is generated from the finished LaTeX build,
never edited by hand: [build_mid1_docx.py](../tools/build_mid1_docx.py) reads that
build's numbering and bibliography, converts the text and tables with pandoc,
inserts every TikZ figure as a 300 dpi image and lets Microsoft Word lay out the
contents lists. It needs Windows with Word and its own environment from
[requirements-docx.txt](../tools/requirements-docx.txt). Run `build` with
`--report-build` set to the reviewed report build, inspect every page in the new
`E:\AI-Tools\Temp\investify-docx-build-<ID>\sheets`, then `publish` it beside
the PDF; the receipt is `evidence/handbook_report_docx_<ID>.json`, selected as
`report_docx_receipt` in the delivery configuration.

## Packaging and maintenance

[Groupmate packaging](../tools/package_groupmate_handover.py) selects the
reviewed report/slides, original rubric, team guide and brief demonstration handout. The source delivery
uses [package_source_handover.py](../tools/package_source_handover.py) and
[verify_source_handover.py](../tools/verify_source_handover.py); hosted delivery
uses [run_mid1_delivery.py](../tools/run_mid1_delivery.py).

Maintain these consolidated guides. Superseded generators, exports and planning
pages were removed with user approval after checkpoint `5f6b6ff`; tracked earlier
versions remain in Git history. The [cleanup audit](../evidence/workspace_cleanup_20261014.json)
records removal and protected current-file identities.

## Audit revision environments and checks

`code/pyproject.toml` and `uv.lock` describe scientific training (NumPy 1/pandas 2).
`code/requirements-demo-runtime.txt` is the separate recorded viewer (NumPy 2/pandas 3).
Do not combine them. The proposed NFR-5 uses a 16 GB-class GPU; the recorded local
10,240 MiB device is a different environment. No QLoRA timing or memory target
is claimed as met.

The institutional class/logo are unchanged. This workstation has prepared
Tectonic 0.17.0 (XeTeX and bibliography processing); standalone xelatex/bibtex
executables are unavailable. Build with `python -B tools/build_mid1_pdfs.py --run-id NEW`
from the repository root, then render and inspect before publishing new PDFs.
Use `--expected-slides 15` (now the default) with the publication reviewer. Original evidence JSON
and scientific run files must remain unchanged; new receipts get fresh identities.

## Research service and first deployment

Iteration 2 puts the recorded demo behind an authenticated FastAPI service, packages it as a container image and prepares its first deployment, which the report's deployment section records. The service, its access control, the image, a workflow that builds and runs the image, and the deployment scripts for an Azure for Students Ubuntu VM are built and tested; the steps that need an Azure account and a VM are listed in the [deployment guide](../deploy/azure-vm/README.md).

### Service

The [service package](../code/src/investify/service/) serves the routes of [demo_server.py](../code/src/investify/demo_server.py): `GET /`, `/static/demo_state.js`, `/health`, `/api/catalog`, `/api/profile-contract`, `/api/explainer-status` and `/api/record`, and `POST /api/verify`, `/api/explain` and `/api/risk-comparator`. Each route calls the existing `DemoCatalog`, `record_view`, `risk_view`, `verify_view` or `explain_view` and encodes the result with the same `json.dumps` call, so the page and the recorded checks run unchanged. [test_service_parity.py](../code/tests/test_service_parity.py) compares the response bytes with the view functions and with a live standard-library server: `/api/record` and `/api/explain` for all 372 recorded sessions, eleven explanation cases on six sessions for `/api/verify` (clean, the six labelled corruptions, a wrong payload, text only, a malformed payload and lenient prose), and the comparator on held-out and refused sessions. Headless Microsoft Edge, given the Basic header a browser sends after its prompt, loaded the unchanged page through the service under its content security policy, with both corpora in the selector, the 186 sessions of the selected corpus, the record with all eleven features and the eight profile questions, and no policy violation.

Nothing is trained or fetched at serving time. No local LLM is configured, so `/api/explain` returns the verified deterministic explanation; the prompted explainer arrives in Iteration 3. Strict Pydantic request models (exact types, unknown fields refused) sit in front of the views. The differences from the standard-library server all concern requests the page never sends: unknown body fields get 400 (that server ignored them), a body over 64 KiB gets 413 (it allowed 128 KiB), a body sent without a length is read up to the same limit (it refused one), a JSON body nested too deeply gets 400 and a body that stops arriving gets 408 instead of a dropped connection, a wrong method gets 405, and body type errors are worded by the request model.

The parity work found one defect in the existing verifier, D7: a percentage written with hundreds of digits was read as infinity, which `json.dumps(allow_nan=False)` cannot encode, so the standard-library server dropped the connection and the service answered 500. Commit 239fade fixed it in [verifier.py](../code/src/investify/explain/verifier.py), separately from the service: a claim whose number is not finite is now an invalid claim with the reason "claimed number is not finite", and an over-long integer, such as a rank past `int()`'s 4,300-digit limit, takes the same path. The claim kind is kept, so the verdict and the metrics for every finite input are unchanged. The service now answers a normal 200 rejection and shows the verified template fallback, as `test_a_percentage_beyond_the_float_range_is_a_normal_rejection` checks; two portable tests in [test_mideval_verifier.py](../code/tests/test_mideval_verifier.py) cover every displayed number field. All 744 recorded explanations and the 62 live HTTP checks still pass.

From `code`, in a Python 3.11 environment kept apart from the scientific and viewer environments:

```powershell
python -m pip install --require-hashes -r requirements-service.txt
$env:PYTHONPATH = "src"
python -m investify.service.credentials new-user ahmed    # prints a password and its entry
$env:INVESTIFY_ENV = "development"; $env:INVESTIFY_BASIC_AUTH_USERS = "<printed entry>"
python -m investify.service --port 8000                   # then open http://127.0.0.1:8000/
python -B -m unittest discover -s tests -p "test_service_*.py" -v
```

The 70 service tests passed on 15 November 2026 and again on 29 November 2026, after the D7 fix. Without FastAPI the 38 standard-library tests run and the other 32 skip, so the existing evidence job is unaffected. [requirements-service.txt](../code/requirements-service.txt) pins 17 releases, three of them test-only, with the SHA-256 of every file PyPI publishes for each; the set resolves on Windows and on Linux x86-64 and arm64. The [image workflow](../.github/workflows/service-image.yml) runs these tests, builds the image from the [Dockerfile](../code/Dockerfile) and [.dockerignore](../code/.dockerignore), and runs the [compose stack](../deploy/azure-vm/compose.yaml) with Caddy on `localhost`; it pushes nothing.

### Access control

| Control | Design |
| --- | --- |
| Who may call | Every route except `/health` needs HTTP Basic credentials (the page uses the browser's own prompt) or an `X-API-Key` header (scripts). There are no default credentials. |
| Secrets | Environment variables only, holding salted hashes. `INVESTIFY_BASIC_AUTH_USERS` takes `name:pbkdf2-sha256.600000.<salt>.<hash>` entries (PBKDF2-HMAC-SHA256, 600,000 iterations, 16-byte salt); `INVESTIFY_API_KEYS` takes `name:hmac-sha256.<salt>.<hash>` entries for 256-bit random keys. `python -m investify.service.credentials` prints a new password or key once, beside its entry, and stores nothing. |
| Comparison | `hmac.compare_digest`; every API-key entry is checked. An unknown username is checked against a random decoy, so it costs the same 600,000 iterations as a wrong password. A successful Basic sign-in is remembered for five minutes under an HMAC with a per-process random key, because browsers resend credentials with every request; failures are never remembered. |
| Start-up | `INVESTIFY_ENV` defaults to `production`, which exits with status 2 before opening a port when no credential is configured. `development` starts without credentials but then answers 401 everywhere except `/health`. |
| Limits | Per client address (an IPv4 address or an IPv6 /64): 60 requests at once, refilled at 120 a minute, then 429 with `Retry-After`; ten failed sign-ins a minute, then 429 before the next attempt is checked. At most 10,000 addresses are tracked. Behind Caddy the address is the last `X-Forwarded-For` entry, which Caddy writes itself (`INVESTIFY_TRUST_PROXY_HEADERS=1`); otherwise the header is ignored. |
| Requests | JSON bodies only (415), at most 64 KiB (413), received within 10 seconds (408). |
| Browser | CORS is off; `INVESTIFY_CORS_ORIGINS` can list exact HTTPS origins for API-key callers. Every response carries `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a content security policy with `frame-ancestors 'none'`. The page's policy allows same-origin scripts and its one inline script by SHA-256, computed after the browser's newline normalisation. |
| Documentation | `/docs` and `/openapi.json` exist only in development, behind credentials. |
| Logs | One line per request: method, path, status, duration, client address and principal name. Request bodies (risk-profile answers), query strings, headers, credentials and attempted usernames are never logged; unexpected errors are logged by type and source line. Uvicorn's access log, Caddy's access log (it would record `X-API-Key`) and FastAPI's built-in OpenTelemetry hooks are off. |

### Threat model

The flow is browser to Caddy to the FastAPI service to the recorded artifacts. The trust boundaries are the internet and Caddy (HTTPS; only ports 80 and 443 open), Caddy and the service (an internal Docker network: the service publishes no port and has no internet access) and the service and its files (inside the image, on a read-only file system). Test names are in [test_service_security.py](../code/tests/test_service_security.py), [test_service_credentials.py](../code/tests/test_service_credentials.py), [test_service_parity.py](../code/tests/test_service_parity.py) and [test_service_container.py](../code/tests/test_service_container.py); "workflow" means the image workflow.

| STRIDE | Threat | Mitigation | Covered by |
| --- | --- | --- | --- |
| Spoofing | A stranger uses the service or guesses a password | Credentials on every route but `/health`; 600,000-iteration hashes; decoy hash for unknown names; ten failed sign-ins a minute per address, then 429 | `test_health_is_open_and_every_other_route_needs_credentials`, `test_wrong_or_malformed_credentials_are_refused`, `test_failed_sign_ins_lock_out_only_the_failing_client`, `test_unknown_users_cost_one_key_derivation_like_known_users`; workflow smoke test |
| Spoofing | A client forges `X-Forwarded-For` to escape its limits | The header counts only with `INVESTIFY_TRUST_PROXY_HEADERS=1`, set only in compose, where Caddy is the sole peer and discards client values; the last entry is used | `test_forwarded_addresses_are_ignored_unless_trusted`, `ClientKeyTests` |
| Spoofing | The service runs with no or default credentials | None exist; production exits with status 2 before binding | `test_production_is_the_default_and_refuses_to_start_without_credentials`, `test_entry_point_exits_before_binding_without_credentials`; workflow |
| Tampering | Credentials or answers read or altered in transit | HTTPS from Caddy with an automatic certificate, HTTP redirected, HSTS for a year | Workflow stack step (HTTPS, 308 redirect, HSTS header) |
| Tampering | Served records or code changed on the VM | Image built from one Git commit; files owned by root on a read-only file system; the service runs as user 10001; `/health` reports the SHA-256 of eleven demo source files | `test_the_image_copies_exactly_the_files_the_service_reads`; workflow (user, contents, write refused) |
| Tampering | A cross-site page reuses the browser's cached Basic credentials | POST routes require `application/json`, which a cross-site form cannot send and a cross-site script cannot send without a CORS preflight, which fails; no route changes stored state | `test_cors_is_off_by_default`; the 415 cases in `test_rejected_bodies_match_the_standard_library_where_both_decide` |
| Tampering | Injected script in the page | The page writes data with `textContent`; the policy admits only same-origin scripts and the inline script's hash; `nosniff` | `test_page_policy_allows_exactly_the_page_scripts`; the headless Edge load |
| Repudiation | Actions cannot be traced to a user | A log line per request with principal name and client address; Docker keeps three 10 MB log files per container | `test_logs_hold_no_bodies_query_values_or_credentials` (it also requires the line) |
| Information disclosure | Profile answers, explanations or credentials reach the logs | Bodies, query strings, headers and attempted usernames are never logged; errors by type and line only | `test_logs_hold_no_bodies_query_values_or_credentials`, `test_unexpected_errors_answer_500_without_details`; workflow log checks |
| Information disclosure | Shared browsers or proxies keep responses | `Cache-Control: no-store` and `Referrer-Policy: no-referrer` on every response | `test_security_headers_are_on_every_response` |
| Information disclosure | Licensed source content leaves the service | Only derived numbers for 372 recorded sessions; no price, volume, headline, post or tweet in what the service reads; signed-in users only | `test_only_identifiers_dates_hashes_and_the_notice_are_text`, `test_the_real_context_is_only_the_copied_files` |
| Information disclosure | Reconnaissance of the API | Authentication runs before routing, so an unauthenticated caller cannot tell routes apart; no documentation routes in production; no `Server` or `Via` header. `/health` stays open with the record count and source hashes, which match the team repository | `test_production_disables_documentation_routes`; workflow (`/docs` 404, no `Server` header) |
| Information disclosure | Secrets leak through the image, the build or the repository | `.env` on the VM holds only hashes and is ignored by Git; the build context is an allow-list; images are never pushed | `DockerIgnoreTests`, `test_no_secret_material_in_deployment_files`; workflow decoy check |
| Denial of service | Request floods | Token buckets; uvicorn takes at most 64 concurrent connections; at most two password derivations run at once | `test_requests_past_the_rate_limit_get_429_with_retry_after`, `RateLimiterTests` |
| Denial of service | Large, slow or deeply nested bodies | 413 above 64 KiB (Caddy stops at 128 KiB), 408 after 10 seconds, 400 for deep nesting; Caddy times out headers and bodies after 10 seconds and caps headers at 16 KiB | `test_body_size_and_content_type_limits`, `test_deeply_nested_json_is_refused_instead_of_failing` |
| Denial of service | One container exhausts the 1 GiB VM | Memory caps of 384 MiB (service) and 256 MiB (Caddy), 128 processes each; restart unless stopped; `deploy.sh` returns to the previous tag when a release is unhealthy | Workflow stack step (`compose up --wait`); `shellcheck` of the scripts |
| Elevation of privilege | A flaw in the service gives code execution | User 10001, all Linux capabilities dropped, `no-new-privileges`, read-only file system, no internet access; Caddy keeps only `NET_BIND_SERVICE` | Workflow stack step (user, internet access refused, write refused) |
| Elevation of privilege | Someone takes over the VM | SSH by key only and only from the deployer's address; the docker group (root-equivalent) only for deployers; Ubuntu's automatic security updates | [Deployment guide](../deploy/azure-vm/README.md) inbound rules and VM preparation |
| Elevation of privilege | A tampered dependency or base image | Exact releases with SHA-256 hashes (`--require-hashes`); official `python:3.11-slim` and `caddy:2.11.9-alpine` images; every pull request builds and checks the image | Workflow `service-tests` and `image` jobs |

Basic authentication has no sign-out: closing the browser ends a session, and every signed-in user sees the same recorded data, which suits a deployment for the team, the supervisor and evaluators. The rate limits live in one process and reset on restart; the deployment runs a single uvicorn worker, so they are complete there.

### Data and model terms

All pages were read on 15 November 2026; text is paraphrased, not quoted.

| Source | Terms read | What they permit | What the deployed service exposes |
| --- | --- | --- | --- |
| Alpaca market data (SIP daily bars of the October fresh run) | [Alpaca terms and conditions](https://files.alpaca.markets/disclosures/library/TermsAndConditions.pdf); [redistribution answer](https://alpaca.markets/support/redistribute-alpaca-api) | Personal, non-commercial use. Public display of the content, market data included, needs Alpaca's prior written consent, and the support answer rules out redistributing API data. The terms are silent on derived values; an informal Alpaca staff reply on its forum also keeps derivations from third parties. | Nothing. The served records are the archived September runs, priced from Yahoo Finance (next row); the Alpaca-priced October records are not in the image. |
| Yahoo Finance through yfinance (prices behind both served corpora) | [yfinance README](https://github.com/ranaroussi/yfinance); [Yahoo terms of service](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html), updated 1 November 2026 | yfinance code is Apache-2.0 and meant for research and education; its README notes that Yahoo's API is for personal use. Yahoo's terms forbid reproducing, distributing or making derivative works of its content without written permission. | Five indicators per session derived from the prices (RSI, MACD histogram, distance from the 200-session average, Bollinger position, on-balance-volume slope); never a price or volume; signed-in users only. |
| Benzinga news through Alpaca's News API (the "Alpaca / Benzinga" corpus) | [Alpaca news documentation](https://docs.alpaca.markets/us/docs/historical-news-data) and the Alpaca terms above, which cover news as content. Benzinga's own terms page returned HTTP 403 and could not be read. | As for Alpaca market data: no public display or redistribution without written consent. | Per-session aggregates only: headline count, mean FinBERT polarity, two sentiment-momentum terms, news-attention z-score and dispersion. No headline text; signed-in users only. |
| FNSPID (the "FNSPID" corpus) | [Dataset card](https://huggingface.co/datasets/Zihan1004/FNSPID); [repository](https://github.com/Zdong104/FNSPID_Financial_News_Dataset) | CC BY-NC 4.0: non-commercial use, sharing and adaptation with attribution (Dong, Fan and Peng, 2024). The card bars commercial use without the authors' permission; a 2025 repository note releasing rights conflicts with it, so the card is followed. The headlines are third-party news that the licence cannot grant. | The same aggregates; no headline text; signed-in users only. |
| Reddit posts through Arctic Shift (planned C3 study) | [Arctic Shift README](https://github.com/ArthurHeitmann/arctic_shift): no licence file, and removal requests go through a form. Reddit's Data API Terms, Developer Terms and Public Content Policy refused automated reading (HTTP 403). | Reddit's conditions on research use, display and deletion are therefore not established here; a team member reads them in a browser as part of the Iteration 2 C3 study, before any C3 feature is served. | Nothing. Raw posts stay in the Git-ignored `code/data/raw`, which the build context excludes. |
| StockNet tweets (Mid-1 social benchmark) | [stocknet-dataset](https://github.com/yumoxu/stocknet-dataset); [X Developer Policy](https://docs.x.com/developer-terms/policy) | MIT (Yumo Xu, 2018) covers the repository's code and packaging, not the tweet text. X lets collectors share post IDs only and requires deleted posts to be removed. | Nothing; `sources/stocknet/` is Git-ignored and not in the image. |
| FinBERT (`ProsusAI/finbert`) | [Model card](https://huggingface.co/ProsusAI/finbert) | Weights CC BY-NC-SA 4.0, tagged on the card since 12 October 2026 (the GitHub code is Apache-2.0): non-commercial use and sharing with attribution, adaptations under the same licence. | No weights and no per-headline score; only the per-session polarity aggregates stored in the records. |
| Cardiff (`cardiffnlp/twitter-roberta-base-sentiment-latest`) | [Model card](https://huggingface.co/cardiffnlp/twitter-roberta-base-sentiment-latest) | CC BY 4.0: any use, sharing and adaptation, commercial included, with attribution. | Nothing; social comparison only. |
| CryptoBERT (`ElKulako/cryptobert`) | [Model card](https://huggingface.co/ElKulako/cryptobert) | MIT, from the card's licence tag (the repository has no licence file): any use with the notice and the paper citation. | Nothing. |
| Grable-Lytton risk-tolerance items | Grable and Lytton (1999), [Financial Services Review archive](https://openjournals.libs.uga.edu/fsr/article/view/3890); 2015 retrospective, [archive](https://openjournals.libs.uga.edu/fsr/article/view/3240) | No licence is given for the items. The archive labels both articles CC BY-NC 4.0 while their PDFs print all-rights-reserved notices; the 1999 article encourages providers, educators and researchers to use the instrument. | `/api/profile-contract` serves the three-question prototype in `risk_profile.py`: its first question paraphrases Grable-Lytton item 1 and its third follows item 2's choice between a sure gain and chances of larger ones. The thirteen paraphrased items in `risk_profile_gl.py` belong to the Streamlit presenter and are not served. Cite Grable and Lytton (1999). |
| Service libraries (in the image) | PyPI metadata of the pinned releases | FastAPI, Pydantic, pydantic-core, AnyIO, h11, typing-inspection, annotated-types and annotated-doc are MIT; Starlette, Uvicorn, Click and idna BSD-3-Clause; typing-extensions PSF-2.0; opentelemetry-api Apache-2.0; the test-only httpx2 and httpcore2 BSD-3-Clause and truststore MIT. All allow use and redistribution with their notices, which the installed packages keep. | Library code only. |
| Scientific libraries (produced the records; not in the image) | PyPI metadata of the `uv.lock` versions | XGBoost 3.2.0, transformers 5.17.0, pyarrow 25.0.1 and yfinance 1.7.0 Apache-2.0; SHAP 0.49.1, DuckDB 1.5.5 and pandas-market-calendars 5.4.0 MIT; pandas 2.3.3, NumPy 1.26.4 and scikit-learn 1.9.0 BSD; PyTorch 2.14.0 Apache-2.0 with BSD and MIT parts. | Nothing. |
| Deployment software | [Caddy licence](https://github.com/caddyserver/caddy/blob/master/LICENSE); [Python image](https://hub.docker.com/_/python) | Caddy Apache-2.0; CPython PSF-2.0, with Debian packages under their own licences. | Runs the service; serves nothing of its own. |

### What must not be exposed publicly

No current response contains raw headline, post or tweet text, or a price or volume. The two record files the service reads hold only identifiers, dates, hashes and the advisory notice as text (`test_only_identifiers_dates_hashes_and_the_notice_are_text`); every other string in a response is project-written (feature definitions, notices, template sentences) or the caller's own explanation, which `/api/verify` returns to that caller. No route therefore had to be restricted or removed for headline text. All routes except `/health` stay behind sign-in regardless, because the served indicators and sentiment aggregates derive from Yahoo prices and from Benzinga and FNSPID headlines, whose terms allow private research use but not public display.

The deployment must never make public raw Benzinga or FNSPID headlines, Reddit posts, StockNet tweets, Alpaca or Yahoo prices and volumes, or the FinBERT weights, and credentials go only to the team, the supervisor and evaluators. Opening the service to anonymous visitors would first need written consent from Alpaca and Yahoo (or price and news sources whose terms permit display), Reddit's terms read for the C3 features, and the Grable-Lytton authors' confirmation for the adapted items.
