"""Run the research service: ``python -m investify.service --host 0.0.0.0 --port 8000``.

Configuration comes only from environment variables (see settings.py). The
process exits with status 2 before binding a port when the configuration is
unsafe, for example production without credentials. Uvicorn's access log is
off; the service writes its own request lines without query strings, bodies
or credentials.
"""
from __future__ import annotations

import argparse
import logging.config
import sys

LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"stderr": {"class": "logging.StreamHandler", "formatter": "plain",
                            "stream": "ext://sys.stderr"}},
    "loggers": {
        "investify.service": {"handlers": ["stderr"], "level": "INFO", "propagate": False},
        "uvicorn": {"handlers": ["stderr"], "level": "INFO", "propagate": False},
        "uvicorn.access": {"handlers": [], "level": "CRITICAL", "propagate": False},
    },
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m investify.service",
                                     description="Run the authenticated Investify research service.")
    parser.add_argument("--host", default="127.0.0.1", help="interface to bind; the container uses 0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    logging.config.dictConfig(LOG_CONFIG)

    from investify.explain.gemini import explainer_from_environ
    from investify.service.settings import ConfigurationError, ServiceSettings
    try:
        settings = ServiceSettings.from_environ()
        explainer = explainer_from_environ()
    except (ConfigurationError, ValueError) as error:
        print(f"Refusing to start: {error}", file=sys.stderr)
        return 2

    import uvicorn

    from investify.service.app import create_app
    app = create_app(settings, explainer=explainer)
    uvicorn.run(app, host=args.host, port=args.port, http="h11", ws="none", log_config=LOG_CONFIG,
                access_log=False, server_header=False, proxy_headers=False, limit_concurrency=64,
                timeout_keep_alive=5, timeout_graceful_shutdown=10, h11_max_incomplete_event_size=16 * 1024)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
