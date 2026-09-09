# Investify — CLAUDE.md

FAST NUCES FYP (F26-003-QuantamentalAI). A leakage-audited, point-in-time advisory pipeline with a deterministic explanation verifier. Full context: `docs/Investify_Concept.docx` (the proposal), `docs/Investify Updated.pdf` (defence deck), `docs/FAST_FYP_Student_Idea_Selection_Guide_School_of_Computing.pdf` (university requirements this project is judged against).

## Active work right now

`docs/investify_poc_claude_code_brief.md` — the proposal-defence POC spike, due **Friday**. Read it before touching anything under `src/`. It is phased and self-gating:

- **Phase 0 is a hard stop.** Probe FNSPID on Hugging Face (list files, don't download the corpus), report findings, wait for confirmation before writing any pipeline code.
- Every phase boundary after that also stops for a report before continuing.
- If Phase 0 shows FNSPID unworkable, that is a finding to report, not a gap to paper over — do not silently swap in a different corpus or synthetic headlines.

Do not skip ahead to Phase 1+ code because it seems obvious what's next. The brief's sequencing exists because the team is time-boxed to Friday.

## Hard constraints

- macOS, Apple M1 Pro, 16GB, **no CUDA**. CPU, or `torch` MPS where it helps.
- Python 3.11, managed via `uv` — the system `python3` is 3.14, don't build the venv against it. Pin every dependency in a lock file.
- The panel demo must run on this machine in under two minutes from cached artefacts.
- Never fabricate a result — every number in `POC_REPORT.md` comes from a run that actually happened.
- Never substitute synthetic text for real dated headlines in the real experiment. Synthetic fixtures are fine for unit tests only, and must be labelled as fixtures.
- Fail loudly. No silent `except: pass`, no default fallback that hides a missing input.
- A leaking result and a clean result are both findings. Don't tune anything to make `A_CLEAN` or any control look better than it is.

## Repo layout

Once Phase 1 starts, code lives at repo root per the brief's layout: `src/investify/`, `tests/`, `config/`, `artifacts/` (committed — results, hashes, figures), `app/streamlit_app.py`. `artifacts/` is evidence, not scratch — don't gitignore it. Raw corpus pulls and model caches go under `data/raw/` / `.cache/`, which are gitignored.

## Team ownership (full two-semester project)

From the concept doc's work division — relevant once the project moves past the Friday spike:

- **Ahmed Javaid** — point-in-time harness, leakage tests, dual-timestamp schema, parity test, deployment.
- **Rafay Ul Haq** — risk profiling, sentiment pipeline, degraded operation, acceptance testing, frontend.
- **Soban Ahmad** (you) — decision engine, calibration, SHAP, verifier, QLoRA distillation.

**Note for future sessions:** the Friday POC spike is harness/leakage work — Ahmed's declared area, not Soban's. Soban is building it solo for the proposal defence because that's the highest-risk assumption the whole team needs proven regardless of who owns it long-term. Don't assume a mismatch between "who's coding this" and the ownership table above means the table is stale.

## Explicitly out of scope for the spike (do not build)

No LLM (local or hosted) — explanation layer is a deterministic template only. No Optuna/hyperparameter search — one fixed XGBoost config everywhere. No Docker, cloud deployment, FastAPI, schedulers. No live news feeds — historical only. No social/crypto sentiment, CryptoBERT, divergence features. No 1-month horizon, portfolio logic, position sizing, Sharpe/drawdown. These all belong to the full-semester build, not this spike.

## Change control

Once a scope decision is made (committed core, evaluation metrics, architecture), changing it gets recorded — what changed, why, what evidence prompted it — not silently altered. This mirrors the university's own requirement (guide §5.3) and the concept doc's change-control section.
