"""Publish only derived frost products from a workstation authorized for CLIDATA."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import update_frost
import update_thermal


ROOT = update_frost.ROOT
REMOTE = "https://github.com/dboka/TESTING_MANURE_SPREADING.git"
THERMAL = ("latest.json", "metrics.bin.gz", "checkpoint.npz")
SOIL = ("latest.json", "stations.json")


def git(*args, env=None, capture=True, **options):
    return subprocess.run(["git", *map(str, args)], cwd=ROOT, env=env, capture_output=capture,
                          check=True, **options).stdout


def current_base():
    git("fetch", "--quiet", "origin", "main")
    return git("rev-parse", "FETCH_HEAD").decode().strip()


def remote_json(base, path):
    return json.loads(git("show", f"{base}:{path}"))


def verify_code(base):
    paths = ["scripts/publish_thermal_local.py", "scripts/frost_model.py",
             "scripts/frost_observations.py", "scripts/frost_spatial.py", "scripts/update_thermal.py", "scripts/update_frost.py",
             "data/thermal/config.json"]
    if git("diff", "--name-only", base, "--", *paths).strip():
        raise RuntimeError("The workstation frost calculator differs from origin/main")


def commit_products(base, paths, index):
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    git("read-tree", base, env=env)
    for relative, local in paths.items():
        blob = git("hash-object", "-w", local).decode().strip()
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{relative}", env=env)
    tree = git("write-tree", env=env).decode().strip()
    if tree == git("rev-parse", f"{base}^{{tree}}").decode().strip():
        return None
    return git("commit-tree", tree, "-p", base, "-m", "Refresh derived KIRI frost assessment", env=env).decode().strip()


def main():
    if git("remote", "get-url", "origin").decode().strip() != REMOTE:
        raise RuntimeError("Unexpected Git publication destination")
    now = datetime.now(timezone.utc)
    base = current_base()
    verify_code(base)
    with TemporaryDirectory(prefix="kiri-frost-") as directory:
        root = Path(directory)
        soil, thermal = root / "soil", root / "thermal"
        soil.mkdir()
        thermal.mkdir()
        previous = remote_json(base, "data/frost/latest.json")
        # Update the 15 cm display product once a new complete day is possible.
        yesterday = now.astimezone(update_frost.RIGA).date().toordinal() - 1
        if datetime.fromisoformat(previous["date"]).date().toordinal() < yesterday:
            update_frost.OUTPUT = soil
            try:
                update_frost.main()
            except Exception:
                # The last published day remains available to the thermal model with age weighting.
                print("15 cm refresh unavailable; using the last published daily surface.", flush=True)
        has_soil = all((soil / name).is_file() for name in SOIL)
        if not has_soil:
            for name in SOIL:
                (soil / name).write_bytes(git("show", f"{base}:data/frost/{name}"))
        checkpoint = "data/thermal/checkpoint.npz"
        (thermal / "checkpoint.npz").write_bytes(git("show", f"{base}:{checkpoint}"))
        result = update_thermal.calculate(thermal, soil, now)
        paths = {f"data/thermal/{name}": thermal / name for name in THERMAL}
        if has_soil:
            paths.update({f"data/frost/{name}": soil / name for name in SOIL})
            paths.update({f"data/frost/history/{path.name}": path for path in (soil / "history").glob("*.json")
                          if path.stem.isdigit()})
        for attempt in range(3):
            verify_code(base)
            if result["layout"] != remote_json(base, "data/snow/forecast.json")["point_layout_hash"]:
                raise RuntimeError("GitHub uses a different KIRI grid")
            remote = remote_json(base, "data/thermal/latest.json")
            if remote["generated_at_utc"] >= result["generated_at_utc"]:
                return
            commit = commit_products(base, paths, root / "git-index")
            if not commit:
                return
            try:
                print(git("push", "origin", f"{commit}:refs/heads/main").decode().strip(), flush=True)
                return
            except subprocess.CalledProcessError:
                new_base = current_base()
                if new_base == base or attempt == 2:
                    raise RuntimeError("GitHub did not accept the derived-product commit") from None
                base = new_base


if __name__ == "__main__":
    main()
