"""Authenticated FastAPI service over the recorded Investify demo (Iteration 2).

`app.create_app` builds the service; `python -m investify.service` runs it with
uvicorn. The credential, rate-limit and settings modules use only the standard
library, so `python -m investify.service.credentials` works without FastAPI.
"""
import logging

# `python -m investify.service` attaches the real handler; elsewhere, records
# propagate to whatever the host application configured.
logging.getLogger(__name__).addHandler(logging.NullHandler())
