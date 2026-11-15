"""Load a rule file (code/config/protocols/*.yaml) only if it matches its committed version.

Every Iteration 2 run records the rule file's SHA-256, the commit that fixed it and that
commit's time, so a reader can check from Git history that the rule existed before the run.
"""
import hashlib
from pathlib import Path
import subprocess

import yaml


def load_committed(path: Path, repository: Path) -> tuple[dict, dict]:
    path, repository = Path(path).resolve(), Path(repository).resolve()
    relative = path.relative_to(repository).as_posix()
    blob = subprocess.check_output(["git", "-C", str(repository), "show", f"HEAD:{relative}"])
    canonical = blob.replace(b"\r\n", b"\n")
    if canonical != path.read_bytes().replace(b"\r\n", b"\n"):
        raise ValueError(f"{relative} differs from its committed version")
    commit, committed_at = subprocess.check_output(
        ["git", "-C", str(repository), "log", "-1", "--format=%H %cI", "--", relative], text=True).split()
    identity = {"path": relative, "sha256": hashlib.sha256(canonical).hexdigest(), "commit": commit,
                "committed_at": committed_at}
    return yaml.safe_load(canonical), identity
