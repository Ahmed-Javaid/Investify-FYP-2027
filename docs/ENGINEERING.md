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
| Portable, both platforms | 185 portable tests, seven metadata/source guards, 372 archived records, 228 comparator probes, preview/plan-only and 124 real HTTP checks (31 for each of the four record sets). |
| UI, both platforms | Ruff plus 24 legacy, 30 presenter and four selector tests: 58 UI tests. |
| Delivery | Nine guards; four same-commit passing receipts; source/log identities; reviewed PDF packaging and isolated extraction verification. |

Retained [hosted success](https://github.com/Ahmed-Javaid/Investify-FYP-2027/actions/runs/38426650755)
and [download verification](../evidence/remote_ci_delivery_download_check_20261013.json)
prove their dated source snapshots. The previously checked main run is
https://github.com/Ahmed-Javaid/Investify-FYP-2027/actions/runs/38428835203.
The [revised-source run](https://github.com/Ahmed-Javaid/Investify-FYP-2027/actions/runs/38469231692) passed all five jobs for commit 5089998. Its delivered bundle was downloaded and its server digest, nested file manifest and current reviewed PDFs were independently checked; [download receipt](../evidence/remote_ci_revision_download_20261014.json).

The v1.1 implementation [commit 8bd6e09](https://github.com/Ahmed-Javaid/Investify-FYP-2027/commit/8bd6e09827052213f8f0d1fbde1ae63c1fdbf86a) passed all five jobs in [PR run 38487127348](https://github.com/Ahmed-Javaid/Investify-FYP-2027/actions/runs/38487127348). The [release tag](https://github.com/Ahmed-Javaid/Investify-FYP-2027/tree/mid1-v1.1) resolves the final source with publication evidence.

CD delivers the source and PDF artifacts, and since Iteration 2 Render builds and
deploys the research service from each push that changes `code/` on
`iteration2`. Data acquisition, large-model training and inference, the full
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

Iteration 2 puts the recorded demo behind an authenticated FastAPI service, packages it as a container image and deploys it; the report's deployment section records the first deployment and its outside check. The service, its access control, the image and a workflow that builds and runs the image are built and tested.

The first deployment runs on Render as a free web service at https://investify-mim7.onrender.com. Render builds the image from `code/Dockerfile` in the team repository, branch `iteration2`, root directory `code`, and rebuilds it on each push that changes `code/`. [render.yaml](../render.yaml) records the settings: health check `/health`, `PORT` 8000 and `INVESTIFY_ENV=production`. The credential is a salted PBKDF2 hash set only in Render's dashboard, never in Git. Render ends HTTPS at its edge with a certificate it manages and redirects plain HTTP (301). The free instance has 0.1 CPU and 512 MB; it sleeps after 15 minutes without requests, and the next request wakes it in about a minute. On Render the service is a container that runs as the non-root user 10001. A read-only file system, dropped capabilities, blocked internet access and per-container memory caps are not available for Render web services; they belong to the Compose and Caddy files in `deploy/azure-vm/`, the self-hosting option, and the image workflow runs that stack on every pull request. Those files were written for an Azure for Students VM, but Azure for Students did not accept the team's university email domain during student verification; the [self-hosting guide](../deploy/azure-vm/README.md) lists the steps for a VM.

### Service

The [service package](../code/src/investify/service/) serves the routes of [demo_server.py](../code/src/investify/demo_server.py): `GET /`, `/static/demo_state.js`, `/health`, `/api/catalog`, `/api/profile-contract`, `/api/explainer-status` and `/api/record`, and `POST /api/verify`, `/api/explain` and `/api/risk-comparator`. Each route calls the existing `DemoCatalog`, `record_view`, `risk_view`, `verify_view` or `explain_view` and encodes the result with the same `json.dumps` call, so the page and the recorded checks run unchanged. [test_service_parity.py](../code/tests/test_service_parity.py) compares the response bytes with the view functions and with a live standard-library server: `/api/record` and `/api/explain` for all 744 recorded decisions, eleven explanation cases on six sessions for `/api/verify` (clean, the six labelled corruptions, a wrong payload, text only, a malformed payload and lenient prose), and the comparator on held-out and refused sessions. Headless Microsoft Edge, sending HTTP Basic credentials, loaded the unchanged page through the service under its content security policy, with both corpora in the selector, the 186 sessions of the selected corpus, the record with all eleven features and the eight profile questions, and no policy violation.

Since 29 November 2026 the catalog holds four record sets of 186 sessions, 744 records: served copies of the two Mid-1 temperature-calibrated sets (frozen and refit), which the confidence policy was designed for, then the archived September Alpaca and FNSPID sets. [served_records.py](../code/src/investify/served_records.py) and [export_served_records.py](../code/scripts/export_served_records.py) write the copies to `code/artifacts/decision_records_temperature_{frozen,refit}.json`. Every record's numbers stay exactly as the run wrote them; the run's provenance text, which names folders on the team's machine, is cut to identifiers, so no local path enters the image. `test_served_temperature_records_are_exact_copies_of_the_run` rebuilds both copies from the run and compares the bytes. `/api/record` adds a `policy` field from `apply_risk_policy` in [risk_profile_gl.py](../code/src/investify/risk_profile_gl.py): the confidence required at the boldest and the most cautious profile (50% and 80%) and the outcome every profile sees. The archived sets are not eligible and always show Observe. `/api/risk-comparator` adds the policy for the chosen profile, and `/api/catalog` adds each session's decision for the page's session strip. The image therefore also copies `risk_profile_gl.py` and the two served copies.

The page, [mideval_demo.html](../code/app/mideval_demo.html), is the Investify home page and showcase: a hero, a live explanation certificate (`POST /api/verify` on load), the four-step story, the team and the progress chart, then six tabs (Decision, Evidence, AI explainer, Explanation check, Risk profile, Research findings). Daylight is the default colour scheme, for projectors; `?palette=paper|slate|midnight` or the switcher picks another, and the browser remembers it. [test_service_web_findings.py](../code/tests/test_service_web_findings.py) checks the page's fixed research numbers against the receipts. `python tools/capture_web_showcase.py --output report/figures/web_final1_20261129 --receipt evidence/web_capture_final1_20261129.json` recaptures the report's figures with headless Edge and writes the receipt.

Nothing is trained or fetched at serving time. No local LLM is configured, so `/api/explain` returns the verified deterministic explanation; the prompted explainer arrives in Iteration 3. Strict Pydantic request models (exact types, unknown fields refused) sit in front of the views. The differences from the standard-library server all concern requests the page never sends: unknown body fields get 400 (that server ignored them), a body over 64 KiB gets 413 (it allowed 128 KiB), a body sent without a length is read up to the same limit (it refused one), a JSON body nested too deeply gets 400 and a body that stops arriving gets 408 instead of a dropped connection, a wrong method gets 405, and body type errors are worded by the request model.

The parity work found one defect in the existing verifier, D7: a percentage written with hundreds of digits was read as infinity, which `json.dumps(allow_nan=False)` cannot encode, so the standard-library server dropped the connection and the service answered 500. Commit 239fade fixed it in [verifier.py](../code/src/investify/explain/verifier.py), separately from the service: a claim whose number is not finite is now an invalid claim with the reason "claimed number is not finite", and an over-long integer, such as a rank past `int()`'s 4,300-digit limit, takes the same path. The claim kind is kept, so the verdict and the metrics for every finite input are unchanged. The service now answers a normal 200 rejection and shows the verified template fallback, as `test_a_percentage_beyond_the_float_range_is_a_normal_rejection` checks; two portable tests in [test_mideval_verifier.py](../code/tests/test_mideval_verifier.py) cover every displayed number field. All 744 recorded explanations and the live HTTP checks, now 124, still pass.

From `code`, in a Python 3.11 environment kept apart from the scientific and viewer environments:

```powershell
python -m pip install --require-hashes -r requirements-service.txt
$env:PYTHONPATH = "src"
python -m investify.service.credentials new-user ahmed    # prints a password and its entry
$env:INVESTIFY_ENV = "development"; $env:INVESTIFY_BASIC_AUTH_USERS = "<printed entry>"
python -m investify.service --port 8000                   # then open http://127.0.0.1:8000/
python -B -m unittest discover -s tests -p "test_service_*.py" -v
```

The 70 service tests passed on 15 November 2026 and again on 29 November 2026, after the D7 fix. The sign-in page added 15 tests the same day in [test_service_signin.py](../code/tests/test_service_signin.py), the served temperature records 2 and the web page's research numbers 6 in [test_service_web_findings.py](../code/tests/test_service_web_findings.py) and the optional Gemini explainer 8 in [test_service_gemini.py](../code/tests/test_service_gemini.py), and all 101 service tests pass. Without FastAPI the 55 standard-library tests run and the other 46 skip, so the existing evidence job is unaffected. [requirements-service.txt](../code/requirements-service.txt) pins 17 releases, three of them test-only, with the SHA-256 of every file PyPI publishes for each; the set resolves on Windows and on Linux x86-64 and arm64. The [image workflow](../.github/workflows/service-image.yml) runs these tests, builds the image from the [Dockerfile](../code/Dockerfile) and [.dockerignore](../code/.dockerignore), and runs the [compose stack](../deploy/azure-vm/compose.yaml) with Caddy on `localhost`; it pushes nothing.

### Optional Gemini explainer

[gemini.py](../code/src/investify/explain/gemini.py) lets `/api/explain` use Google's Gemini API in place of a local model. It is off unless both variables are set; otherwise the service serves the checked guided explanation as before. It reuses the local pilot's `LocalExplainer`: the same prompt (`build_messages`), the same output contract (`response_schema`, sent as `responseJsonSchema`), at most two attempts, `verify_generated` on every reply and the checked guided fallback. Only the record's derived numbers and the reference text are sent. The endpoint host is fixed (`https://generativelanguage.googleapis.com/v1beta`), the key goes only in the `x-goog-api-key` header, redirects are refused, and errors report Google's status code and status name, never its message or the key. Verified generations are cached per prompt (256 entries), so repeated clicks do not spend the quota. [test_service_gemini.py](../code/tests/test_service_gemini.py) drives it with labelled mock replies and never reaches Google.

To switch it on for the deployed service:

1. Sign in to Google AI Studio (https://aistudio.google.com/apikey) with an account of someone 18 or older, and create an API key. Keep it out of Git, chat and screenshots.
2. In Render's dashboard, open the service, then Environment, and add `INVESTIFY_EXPLAINER` = `gemini` and `GEMINI_API_KEY` = the key. `INVESTIFY_GEMINI_MODEL` is optional; the default is `gemini-3.5-flash-lite`, Google's stable, lowest-cost Flash-Lite model on 29 November 2026. Saving redeploys the service.
3. Signed in, `/api/explainer-status` now reports `"provider": "gemini"` and the data notice, and the AI explainer tab names the model. **Explain this record** shows "Checked language-model explanation" when the reply passed, or the guided explanation with the reason, for example `Gemini returned HTTP 429 (RESOURCE_EXHAUSTED)` when the free quota is spent.
4. To switch it off, delete `INVESTIFY_EXPLAINER` or set it to `none`; to replace a leaked key, revoke it in AI Studio and enter the new one.

Locally, set the same two variables before `python -m investify.demo_server` or `python -m investify.service`. The self-hosting stack in `deploy/azure-vm/` gives the service no internet access, so Gemini cannot work there unless that is changed. A wrong `INVESTIFY_EXPLAINER` value, or `gemini` without a key, stops the service before it opens a port.

On the free tier Google may use prompts and replies to improve its products, and human reviewers may read them; the paid tier, which needs a Cloud billing account, excludes that use. The free tier's rate limits are shown per project in AI Studio. Because the checker reads only the fixed sentence patterns, Gemini must write in them; free prose and its checking are Gate C in Iteration 3, where Gemini can be compared with the local Phi-3-mini under the same rule.

### Access control

| Control | Design |
| --- | --- |
| Who may call | Every route except `/health` and the sign-in page needs credentials, and there are no default credentials. Browsers use the sign-in page: a browser opening the service is sent (303) to `/login`, a styled page with no script, and the right username and password set the session cookie `investify_session`, which holds the user and its expiry signed with HMAC-SHA256 under a random per-process key. The cookie is HttpOnly and SameSite=Strict, lasts eight hours and is Secure in production; sessions end when the process restarts, and `POST /logout` clears the cookie. Scripts use HTTP Basic credentials or an `X-API-Key` header and get 401 with the Basic challenge when credentials are missing. An altered or stale cookie gets 401 without the challenge, so no browser prompt appears, and does not count as a failed sign-in. A request that changes data on the strength of the cookie must carry the browser's same-origin marks (`Sec-Fetch-Site: same-origin`, or an `Origin` equal to the host), else 403. |
| Secrets | Environment variables only, holding salted hashes. `INVESTIFY_BASIC_AUTH_USERS` takes `name:pbkdf2-sha256.600000.<salt>.<hash>` entries (PBKDF2-HMAC-SHA256, 600,000 iterations, 16-byte salt); `INVESTIFY_API_KEYS` takes `name:hmac-sha256.<salt>.<hash>` entries for 256-bit random keys. `python -m investify.service.credentials` prints a new password or key once, beside its entry, and stores nothing. |
| Comparison | `hmac.compare_digest`; every API-key entry is checked. An unknown username is checked against a random decoy, so it costs the same 600,000 iterations as a wrong password. A successful Basic sign-in is remembered for five minutes under an HMAC with a per-process random key, because a Basic client resends its credentials with every request; failures are never remembered. |
| Start-up | `INVESTIFY_ENV` defaults to `production`, which exits with status 2 before opening a port when no credential is configured. `development` starts without credentials but then refuses every sign-in: only `/health` and the sign-in page answer without 401. |
| Limits | Per client address (an IPv4 address or an IPv6 /64): 60 requests at once, refilled at 120 a minute, then 429 with `Retry-After`; ten failed sign-ins a minute, on the sign-in page or with Basic credentials or a key, then 429 before the next attempt is checked. At most 10,000 addresses are tracked. Behind Caddy the address is the last `X-Forwarded-For` entry, which Caddy writes itself (`INVESTIFY_TRUST_PROXY_HEADERS=1`); otherwise the header is ignored. |
| Requests | API bodies are JSON only (415), at most 64 KiB (413), received within 10 seconds (408). The sign-in form must be URL-encoded and at most 2 KiB; any other sign-in body gets 400 and no cookie. |
| Browser | CORS is off; `INVESTIFY_CORS_ORIGINS` can list exact HTTPS origins for API-key callers. Every response carries `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a content security policy with `frame-ancestors 'none'`; in production every response also carries `Strict-Transport-Security: max-age=31536000` (HSTS for one year). The page's policy allows same-origin scripts and its one inline script by SHA-256, computed after the browser's newline normalisation. The sign-in page has no script, and its own policy allows only its style block by hash. |
| Documentation | `/docs` and `/openapi.json` exist only in development, behind credentials. |
| Logs | One line per request: method, path, status, duration, client address and principal name. Request bodies (risk-profile answers), query strings, headers, credentials and attempted usernames are never logged; unexpected errors are logged by type and source line. Uvicorn's access log, Caddy's access log (it would record `X-API-Key`) and FastAPI's built-in OpenTelemetry hooks are off. |

### Threat model

On Render the flow is browser to Render's edge, which ends HTTPS, then over Render's own network to the FastAPI service and the recorded artifacts. The trust boundaries are the internet and Render's edge (HTTPS only; plain HTTP is redirected), the edge and the service (the container's port 8000, which the internet reaches only through the edge) and the service and its files (inside the image, owned by root and served by the non-root user 10001). The self-hosting option puts Caddy in the edge's place: only ports 80 and 443 are open, the service sits on an internal Docker network, publishes no port and has no internet access, and its files are on a read-only file system. Test names are in [test_service_signin.py](../code/tests/test_service_signin.py), [test_service_security.py](../code/tests/test_service_security.py), [test_service_credentials.py](../code/tests/test_service_credentials.py), [test_service_parity.py](../code/tests/test_service_parity.py) and [test_service_container.py](../code/tests/test_service_container.py); "workflow" means the image workflow.

| STRIDE | Threat | Mitigation | Covered by |
| --- | --- | --- | --- |
| Spoofing | A stranger uses the service or guesses a password | Credentials on every route but `/health` and the sign-in page; 600,000-iteration hashes; decoy hash for unknown names; ten failed sign-ins a minute per address, on the sign-in page or with Basic credentials, then 429; session cookies signed with a per-process key and ended after eight hours | `test_health_is_open_and_every_other_route_needs_credentials`, `test_wrong_or_malformed_credentials_are_refused`, `test_failed_sign_ins_lock_out_only_the_failing_client`, `test_wrong_passwords_count_towards_the_lockout_and_the_page_says_so`, `test_altered_foreign_and_malformed_tokens_are_refused`, `test_unknown_users_cost_one_key_derivation_like_known_users`; workflow smoke test; deployment check |
| Spoofing | A client forges `X-Forwarded-For` to escape its limits | The header counts only with `INVESTIFY_TRUST_PROXY_HEADERS=1`, set only in compose, where Caddy is the sole peer and discards client values; the last entry is used | `test_forwarded_addresses_are_ignored_unless_trusted`, `ClientKeyTests` |
| Spoofing | The service runs with no or default credentials | None exist; production exits with status 2 before binding | `test_production_is_the_default_and_refuses_to_start_without_credentials`, `test_entry_point_exits_before_binding_without_credentials`; workflow |
| Tampering | Credentials or answers read or altered in transit | On Render, HTTPS at Render's edge with a certificate Render manages and plain HTTP redirected; the service itself sends HSTS for a year in production. Self-hosting: HTTPS from Caddy with an automatic certificate, HTTP redirected, HSTS for a year | `test_production_sets_a_secure_cookie_and_hsts_on_every_response`; deployment check (certificate, redirect, HSTS header); workflow stack step (HTTPS, 308 redirect, HSTS header) |
| Tampering | Served records or code changed on the host | Image built from one Git commit; files owned by root, on a read-only file system when self-hosted; the service runs as user 10001; `/health` reports the SHA-256 of the 13 served source files, the page among them, which the deployment check compares with the commit | `test_the_image_copies_exactly_the_files_the_service_reads`; deployment check (served-file fingerprints); workflow (user, contents, write refused) |
| Tampering | A cross-site page makes a signed-in browser change data | The session cookie is SameSite=Strict, so requests started by other sites do not carry it; a request that changes data on the strength of the cookie must carry `Sec-Fetch-Site: same-origin` or an `Origin` equal to the host, else 403; the sign-in form refuses posts from other sites; POST routes require `application/json`, which a cross-site form cannot send and a cross-site script cannot send without a CORS preflight, which fails; no route changes stored state | `test_cookie_requests_that_change_state_must_come_from_the_service_pages`, `test_a_sign_in_posted_from_another_site_is_refused`, `test_cors_is_off_by_default`; the 415 cases in `test_rejected_bodies_match_the_standard_library_where_both_decide` |
| Tampering | Injected script in the page | The page writes data with `textContent`; the policy admits only same-origin scripts and the inline script's hash; `nosniff`. The sign-in page has no script, and its policy admits only its style block | `test_page_policy_allows_exactly_the_page_scripts`, `test_the_sign_in_page_is_open_scriptless_and_allowed_by_its_own_policy`; the headless Edge load |
| Repudiation | Actions cannot be traced to a user | A log line per request with principal name and client address, sign-ins included; when self-hosted, Docker keeps three 10 MB log files per container | `test_logs_hold_no_bodies_query_values_or_credentials` (it also requires the line), `test_logs_name_the_user_but_never_the_password` |
| Information disclosure | Profile answers, explanations or credentials reach the logs | Bodies, query strings, headers and attempted usernames are never logged; errors by type and line only | `test_logs_hold_no_bodies_query_values_or_credentials`, `test_unexpected_errors_answer_500_without_details`; workflow log checks |
| Information disclosure | Shared browsers or proxies keep responses | `Cache-Control: no-store` and `Referrer-Policy: no-referrer` on every response | `test_security_headers_are_on_every_response` |
| Information disclosure | Record numbers sent to a third party by the optional Gemini explainer | Off unless the operator switches it on; only the record's derived numbers and the reference text; a fixed Google endpoint, the key in a header, no redirects; the page states Google's free-tier data use | `test_gemini_is_off_unless_the_operator_switches_it_on`, `test_only_the_records_prompt_and_output_contract_are_sent`, `test_the_request_goes_only_to_google_with_the_key_in_a_header` |
| Information disclosure | Licensed source content leaves the service | Only derived numbers for 744 recorded decisions; no price, volume, headline, post or tweet in what the service reads; signed-in users only | `test_only_identifiers_dates_hashes_and_the_notice_are_text`, `test_the_real_context_is_only_the_copied_files` |
| Information disclosure | Reconnaissance of the API | Authentication runs before routing, so an unauthenticated caller cannot tell routes apart; no documentation routes in production; no `Server` or `Via` header. `/health` stays open with the record count and source hashes, which match the team repository | `test_production_disables_documentation_routes`; workflow (`/docs` 404, no `Server` header) |
| Information disclosure | Secrets leak through the image, the build or the repository | Render's dashboard holds the credential only as a salted hash, never in Git; when self-hosted, `.env` on the VM holds only hashes and is ignored by Git; the build context is an allow-list; images are never pushed | `DockerIgnoreTests`, `test_no_secret_material_in_deployment_files`; workflow decoy check |
| Denial of service | Request floods | Token buckets; uvicorn takes at most 64 concurrent connections; at most two password derivations run at once | `test_requests_past_the_rate_limit_get_429_with_retry_after`, `RateLimiterTests` |
| Denial of service | Large, slow or deeply nested bodies | 413 above 64 KiB, 408 after 10 seconds, 400 for deep nesting; sign-in forms above 2 KiB get 400; when self-hosted, Caddy stops at 128 KiB, times out headers and bodies after 10 seconds and caps headers at 16 KiB | `test_body_size_and_content_type_limits`, `test_deeply_nested_json_is_refused_instead_of_failing`, `test_malformed_sign_in_forms_are_refused_without_a_cookie` |
| Denial of service | One container exhausts its host | On Render the free instance holds the service to 512 MB. Self-hosting: memory caps of 384 MiB (service) and 256 MiB (Caddy) on the 1 GiB VM, 128 processes each; restart unless stopped; `deploy.sh` returns to the previous tag when a release is unhealthy | Workflow stack step (`compose up --wait`); `shellcheck` of the scripts |
| Elevation of privilege | A flaw in the service gives code execution | User 10001 on Render and when self-hosted; the self-hosting stack adds all Linux capabilities dropped, `no-new-privileges`, a read-only file system and no internet access, and Caddy keeps only `NET_BIND_SERVICE` | `test_base_image_user_port_health_and_command`; workflow stack step (user, internet access refused, write refused) |
| Elevation of privilege | Someone takes over the host | Render builds only the team repository's `iteration2` branch, and its dashboard holds the credential only as a salted hash. Self-hosting VM: SSH by key only and only from the deployer's address; the docker group (root-equivalent) only for deployers; Ubuntu's automatic security updates | [render.yaml](../render.yaml); [self-hosting guide](../deploy/azure-vm/README.md) inbound rules and VM preparation |
| Elevation of privilege | A tampered dependency or base image | Exact releases with SHA-256 hashes (`--require-hashes`); official `python:3.11-slim` and `caddy:2.11.9-alpine` images; every pull request builds and checks the image | Workflow `service-tests` and `image` jobs |

`POST /logout` clears the session cookie, and a session also ends after eight hours or when the service restarts, because the signing key lives only in the process; scripts send HTTP Basic credentials or a key with every request and need no sign-out. Every signed-in user sees the same recorded data, which suits a deployment for the team, the supervisor and evaluators. The rate limits live in one process and reset on restart; the deployment runs a single uvicorn worker, so they are complete there.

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
| Gemini API (Google), optional explainer | [Gemini API terms](https://aistudio.google.com/docs/terms), read 29 November 2026 | Developers 18 or older, building with the API rather than consumer use. On the free tier Google may use prompts and replies to improve its products and human reviewers may read them, and nothing sensitive, confidential or personal may be sent; the paid tier excludes that use | Only when switched on: one record's derived numbers (inputs, SHAP values, probabilities) and the reference text go to Google; no price, volume, headline, post or profile answer |
| Deployment software | [Caddy licence](https://github.com/caddyserver/caddy/blob/master/LICENSE); [Python image](https://hub.docker.com/_/python) | Caddy Apache-2.0; CPython PSF-2.0, with Debian packages under their own licences. | Runs the service; serves nothing of its own. |

### What must not be exposed publicly

No current response contains raw headline, post or tweet text, or a price or volume. The four record files the service reads hold only identifiers, dates, hashes and the advisory notice as text (`test_only_identifiers_dates_hashes_and_the_notice_are_text`); every other string in a response is project-written (feature definitions, notices, template sentences) or the caller's own explanation, which `/api/verify` returns to that caller. No route therefore had to be restricted or removed for headline text. All routes except `/health` and the sign-in page stay behind sign-in regardless, because the served indicators and sentiment aggregates derive from Yahoo prices and from Benzinga and FNSPID headlines, whose terms allow private research use but not public display.

The deployment must never make public raw Benzinga or FNSPID headlines, Reddit posts, StockNet tweets, Alpaca or Yahoo prices and volumes, or the FinBERT weights, and credentials go only to the team, the supervisor and evaluators. Opening the service to anonymous visitors would first need written consent from Alpaca and Yahoo (or price and news sources whose terms permit display), Reddit's terms read for the C3 features, and the Grable-Lytton authors' confirmation for the adapted items.
