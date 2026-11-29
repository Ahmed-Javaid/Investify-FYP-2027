# Investify research service (Iteration 2). The build context is this code/ folder:
#   docker build --tag investify-service:local code
# The image holds the service package, the demo modules it imports, the page and
# the two recorded decision files, and nothing else (.dockerignore allows only
# these). It needs no secret at build time: credentials are salted hashes passed
# as environment variables at run time, and production refuses to start without.
FROM python:3.11-slim

ARG INVESTIFY_REVISION=unknown
LABEL org.opencontainers.image.title="investify-service" \
      org.opencontainers.image.description="Authenticated research service over recorded Investify decisions" \
      org.opencontainers.image.source="https://github.com/Schwifty101/investify" \
      org.opencontainers.image.revision="${INVESTIFY_REVISION}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/code/src \
    INVESTIFY_ENV=production

COPY requirements-service.txt /tmp/requirements-service.txt
RUN python -m pip install --no-cache-dir --root-user-action=ignore --require-hashes \
        -r /tmp/requirements-service.txt \
    && rm /tmp/requirements-service.txt \
    && groupadd --system --gid 10001 investify \
    && useradd --system --uid 10001 --gid investify --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin investify

WORKDIR /app/code
# The service reads only these files: DemoCatalog loads artifacts/<corpus file>
# for the four corpora, the page routes read app/, and /health hashes the sources.
COPY src/investify/__init__.py src/investify/decision_record.py src/investify/demo_server.py \
     src/investify/risk_comparator.py src/investify/risk_profile.py src/investify/risk_profile_gl.py \
     src/investify/
COPY src/investify/explain/__init__.py src/investify/explain/context.py src/investify/explain/gemini.py \
     src/investify/explain/local_llm.py \
     src/investify/explain/pipeline.py src/investify/explain/template.py src/investify/explain/verifier.py \
     src/investify/explain/
COPY src/investify/service/ src/investify/service/
COPY app/mideval_demo.html app/demo_state.js app/
# The Mid-1 temperature records (served copies, the page's main case) and the
# archived September records.
COPY artifacts/decision_records_temperature_frozen.json artifacts/decision_records_temperature_refit.json \
     artifacts/decision_records.json artifacts/decision_records_alpaca.json artifacts/
# Compile as root so the unprivileged user never needs to write bytecode.
RUN python -m compileall -q /app/code/src

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import json, sys, urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4); sys.exit(0 if json.load(r).get('ready') is True else 1)"]
CMD ["python", "-m", "investify.service", "--host", "0.0.0.0", "--port", "8000"]
