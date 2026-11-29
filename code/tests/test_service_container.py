"""Static checks of the service image and deployment files.

Docker is not needed: the Dockerfile's copies, the .dockerignore rules, the
compose file, the Caddyfile, the scripts and the image workflow are read as
text. The workflow .github/workflows/service-image.yml builds and runs them.
"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
DEPLOY = REPO / "deploy" / "azure-vm"
WORKFLOW = REPO / ".github" / "workflows" / "service-image.yml"
sys.path.insert(0, str(ROOT / "src"))

try:
    import fastapi  # noqa: F401
except ModuleNotFoundError:
    fastapi = None


def dockerfile_instructions():
    """(instruction, arguments) pairs with continuation lines joined and comments dropped."""
    joined, current = [], ""
    for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines():
        if not current and (not line.strip() or line.lstrip().startswith("#")):
            continue
        current += line.rstrip()[:-1] + " " if line.rstrip().endswith("\\") else line
        if not line.rstrip().endswith("\\"):
            joined.append(current)
            current = ""
    return [(text.split(None, 1)[0].upper(), text.split(None, 1)[1].strip()) for text in joined]


def copied_files():
    """Every context-relative file the Dockerfile copies into the image."""
    files = set()
    for instruction, arguments in dockerfile_instructions():
        if instruction != "COPY":
            continue
        parts = arguments.split()
        assert not any(part.startswith("--") for part in parts), "unexpected COPY option"
        for source in parts[:-1]:
            path = ROOT / source
            if path.is_dir():
                files.update(str(item.relative_to(ROOT)).replace(os.sep, "/") for item in path.rglob("*.py")
                             if "__pycache__" not in item.parts)
            else:
                files.add(source)
    return files


def ignore_rules():
    rules = []
    for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        negate = line.startswith("!")
        pattern, regex, index = line[1:] if negate else line, "", 0
        pattern = pattern.strip("/")
        while index < len(pattern):
            if pattern.startswith("**/", index):
                regex, index = regex + "(?:.*/)?", index + 3
            elif pattern.startswith("**", index):
                regex, index = regex + ".*", index + 2
            elif pattern[index] == "*":
                regex, index = regex + "[^/]*", index + 1
            elif pattern[index] == "?":
                regex, index = regex + "[^/]", index + 1
            else:
                regex, index = regex + re.escape(pattern[index]), index + 1
        rules.append((negate, re.compile(regex)))
    return rules


def in_context(path, rules):
    """Docker's rule: the last pattern matching the path or a parent directory decides."""
    parts = path.split("/")
    candidates = ["/".join(parts[:count]) for count in range(1, len(parts) + 1)]
    excluded = False
    for negate, regex in rules:
        if any(regex.fullmatch(candidate) for candidate in candidates):
            excluded = not negate
    return not excluded


def services(text):
    """Top-level compose services as {name: block text}, by indentation."""
    blocks, name, inside = {}, None, False
    for line in text.splitlines():
        if re.match(r"^\S", line):
            inside, name = line.startswith("services:"), None
            continue
        match = re.match(r"^  ([a-z][a-z0-9_-]*):\s*$", line)
        if inside and match:
            name = match.group(1)
            blocks[name] = ""
        elif inside and name:
            blocks[name] += line + "\n"
    return blocks


class DockerfileTests(unittest.TestCase):
    def test_base_image_user_port_health_and_command(self):
        instructions = dockerfile_instructions()
        by_name = {}
        for instruction, arguments in instructions:
            by_name.setdefault(instruction, []).append(arguments)
        self.assertEqual(by_name["FROM"], ["python:3.11-slim"])
        self.assertEqual(by_name["USER"], ["10001:10001"])
        self.assertEqual(instructions[-1][0], "CMD")
        self.assertEqual(json.loads(by_name["CMD"][0]),
                         ["python", "-m", "investify.service", "--host", "0.0.0.0", "--port", "8000"])
        self.assertEqual(by_name["EXPOSE"], ["8000"])
        self.assertIn("http://127.0.0.1:8000/health", by_name["HEALTHCHECK"][0])
        self.assertIn("--require-hashes", " ".join(by_name["RUN"]))
        self.assertIn("INVESTIFY_ENV=production", " ".join(by_name["ENV"]))
        names = [name for name, _ in instructions]
        self.assertLess(names.index("RUN"), names.index("USER"))
        self.assertGreater(names.index("USER"), max(i for i, name in enumerate(names) if name == "COPY"))
        text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        for secret_name in ("INVESTIFY_BASIC_AUTH_USERS", "INVESTIFY_API_KEYS"):
            self.assertNotIn(secret_name, text)

    def test_the_image_copies_exactly_the_files_the_service_reads(self):
        from investify.demo_server import CORPORA

        copied = copied_files()
        data = {"app/mideval_demo.html", "app/demo_state.js"} | {f"artifacts/{name}" for _, name in CORPORA.values()}
        self.assertLessEqual(data, copied)
        self.assertIn("requirements-service.txt", copied)
        for path in copied:
            self.assertTrue((ROOT / path).is_file(), path)
            self.assertRegex(path, r"^(requirements-service\.txt|src/investify/[a-z_/]+\.py|app/[a-z_.]+"
                                   r"|artifacts/decision_records(_alpaca|_temperature_frozen|_temperature_refit)?\.json)$")

    @unittest.skipIf(fastapi is None, "FastAPI is not installed (requirements-service.txt)")
    def test_every_investify_module_the_service_imports_is_copied(self):
        script = ("import json, sys; import investify.service.app, investify.service.__main__; "
                  "print(json.dumps(sorted(m.__file__ for n, m in sys.modules.items() "
                  "if n.split('.')[0] == 'investify' and getattr(m, '__file__', None))))")
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        output = subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env, capture_output=True,
                                text=True, check=True, timeout=120).stdout
        loaded = {str(Path(path).resolve().relative_to(ROOT)).replace(os.sep, "/") for path in json.loads(output)}
        self.assertIn("src/investify/demo_server.py", loaded)
        self.assertLessEqual(loaded, copied_files())

    def test_health_sources_are_in_the_image(self):
        app_source = (ROOT / "src/investify/service/app.py").read_text(encoding="utf-8")
        block = re.search(r"HEALTH_SOURCES = \((.*?)\n\)", app_source, re.S).group(1)
        sources = set(re.findall(r'"([^"]+)"', block))
        # Eleven since the first deployment; the Gemini client and the risk policy since 29 November.
        self.assertEqual(len(sources), 13)
        self.assertLessEqual(sources, copied_files())


class DockerIgnoreTests(unittest.TestCase):
    def setUp(self):
        self.rules = ignore_rules()

    def test_deny_everything_first(self):
        self.assertEqual(self.rules[0][1].pattern, "[^/]*")
        self.assertFalse(self.rules[0][0])

    def test_every_copied_file_is_in_the_context(self):
        for path in copied_files():
            with self.subTest(path=path):
                self.assertTrue(in_context(path, self.rules))

    def test_secrets_raw_data_caches_and_weights_never_enter_the_context(self):
        for path in (".env", ".env.local", "data/raw/fnspid_all_external.csv", "data/raw/.alpaca_pull_checkpoint.json",
                     "data/store/feature_matrix.parquet", ".cache/huggingface/finbert/model.bin",
                     "huggingface_cache/x", "models/phi3.safetensors", "src/investify/model.gguf",
                     "src/investify/service/__pycache__/app.cpython-311.pyc", "src/investify/service/.env",
                     "artifacts/scientific_runs/run/records.json", "artifacts/ci_evidence/evidence/job_receipt.json",
                     "artifacts/results.json", "tests/test_service_parity.py", "scripts/serve_mideval_demo.py",
                     "src/investify/engine.py", "app/streamlit_app.py", "source_revision.json", "uv.lock",
                     ".venv/Scripts/python.exe", "Dockerfile", ".dockerignore"):
            with self.subTest(path=path):
                self.assertFalse(in_context(path, self.rules))

    def test_the_real_context_is_only_the_copied_files(self):
        context = set()
        for directory, subdirectories, files in os.walk(ROOT):
            relative = Path(directory).relative_to(ROOT)
            subdirectories[:] = [name for name in subdirectories if name not in {".git", "__pycache__", ".venv"}]
            for name in files:
                path = str(relative / name).replace(os.sep, "/").removeprefix("./")
                if in_context(path, self.rules):
                    context.add(path)
        self.assertEqual(context, copied_files())


@unittest.skipUnless(DEPLOY.is_dir(), "deploy/azure-vm is not part of this source bundle")
class DeploymentFileTests(unittest.TestCase):
    def read(self, path):
        return path.read_text(encoding="utf-8")

    def test_compose_isolates_the_service_behind_caddy(self):
        text = self.read(DEPLOY / "compose.yaml")
        blocks = services(text)
        self.assertEqual(set(blocks), {"service", "caddy"})
        service, caddy = blocks["service"], blocks["caddy"]
        for expected in ("pull_policy: never", "read_only: true", "no-new-privileges:true", "- ALL",
                         "INVESTIFY_ENV: production", 'INVESTIFY_TRUST_PROXY_HEADERS: "1"', "expose:",
                         "image: investify-service:${INVESTIFY_IMAGE_TAG:?"):
            self.assertIn(expected, service)
        self.assertNotIn("ports:", service)
        for expected in ('"80:80"', '"443:443"', "./Caddyfile:/etc/caddy/Caddyfile:ro", "NET_BIND_SERVICE",
                         "condition: service_healthy", "image: caddy:2.11.9-alpine", "read_only: true"):
            self.assertIn(expected, caddy)
        self.assertRegex(text, r"backend:\n\s+internal: true")

    def test_env_example_lists_every_interpolated_name_and_no_values(self):
        names = set()
        for line in self.read(DEPLOY / "example.env").splitlines():
            if line.strip() and not line.startswith("#"):
                self.assertRegex(line, r"^[A-Z][A-Z0-9_]*=$")
                names.add(line[:-1])
        interpolated = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", self.read(DEPLOY / "compose.yaml")))
        self.assertEqual(interpolated - {"INVESTIFY_IMAGE_TAG"}, names)

    def test_no_secret_material_in_deployment_files(self):
        for path in (*DEPLOY.iterdir(), WORKFLOW, ROOT / "Dockerfile"):
            if path.is_file():
                with self.subTest(path=path.name):
                    text = self.read(path)
                    self.assertIsNone(re.search(r"(pbkdf2-sha256|hmac-sha256)\.[0-9A-Za-z_-]{10}", text))
                    self.assertNotIn("BEGIN OPENSSH PRIVATE KEY", text)

    def test_caddy_proxies_to_the_service_without_an_access_log(self):
        text = self.read(DEPLOY / "Caddyfile")
        for expected in ("{$INVESTIFY_DOMAIN} {", "reverse_proxy service:8000", "max_size 128KiB",
                         'Strict-Transport-Security "max-age=31536000"', "admin off", "-Server"):
            self.assertIn(expected, text)
        self.assertIsNone(re.search(r"^\s*log(\s|\{|$)", text, re.M), "an access log would record X-API-Key")

    def test_scripts_are_strict_bash_with_unix_line_endings(self):
        for name in ("deploy.sh", "rollback.sh"):
            with self.subTest(script=name):
                raw = (DEPLOY / name).read_bytes()
                self.assertNotIn(b"\r", raw)
                text = raw.decode("utf-8")
                self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
                self.assertIn("set -Eeuo pipefail", text)
                self.assertIsNone(re.search(r"docker\s+(push|login)", text))
                self.assertIn("--wait", text)

    def test_the_image_workflow_never_pushes(self):
        text = self.read(WORKFLOW)
        self.assertIsNone(re.search(r"docker\s+(push|login)|docker/login-action|packages:\s*write", text))
        self.assertIn("permissions:\n  contents: read\n", text)
        self.assertIn('-p "test_service_*.py"', text)
        self.assertIn("--require-hashes", text)
        self.assertNotIn("mideval-evidence", text)


if __name__ == "__main__":
    unittest.main()
