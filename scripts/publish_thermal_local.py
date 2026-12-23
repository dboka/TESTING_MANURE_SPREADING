"""Publish only derived frost products from a workstation authorized for CLIDATA."""

from __future__ import annotations

import json
import time
import requests
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import update_frost
import update_thermal
from thermal_snapshots import archive_product, publication_slot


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
             "scripts/thermal_snapshots.py", "data/thermal/config.json"]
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


def dispatch_publication():
    # Align a prepared local product with its Riga publication slot.
    now = datetime.now(update_frost.RIGA)
    if now.hour in (0, 6, 12, 18) and 25 <= now.minute < 35:
        due = now.replace(minute=35, second=0, microsecond=0)
        while datetime.now(update_frost.RIGA) < due:
            time.sleep(min(30, (due - datetime.now(update_frost.RIGA)).total_seconds()))
    result = git("credential", "fill", input=b"protocol=https\nhost=github.com\n\n")
    account = dict(line.split("=", 1) for line in result.decode().splitlines() if "=" in line)
    token = account.get("password")
    if not token:
        raise RuntimeError("GitHub publication credential unavailable")
    endpoint = "https://api.github.com/repos/dboka/TESTING_MANURE_SPREADING/actions/workflows/operations.yml/dispatches"
    for attempt in range(3):
        try:
            response = requests.post(endpoint, json={"ref": "main"},
                                     headers={"Authorization": "Bearer " + token,
                                              "Accept": "application/vnd.github+json"}, timeout=30)
            if response.status_code == 204:
                print("GitHub publication requested successfully", flush=True)
                return
        except requests.RequestException:
            pass
        if attempt < 2:
            time.sleep(20)
    raise RuntimeError("GitHub publication request failed after three attempts")


def main():
    raise RuntimeError("Archived repository: operational publication is disabled; use Izstrade_kutsmesli")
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
                dispatch_publication()
                return
            publication_paths = dict(paths)
            try:
                slot = publication_slot(now)
            except ValueError:
                slot = None
            if slot is not None:
                history = remote_json(base, "data/thermal/history/index.json")
                _, archived = archive_product(root / "history", result,
                    (thermal / "metrics.bin.gz").read_bytes(), slot, index=history)
                publication_paths.update({f"data/thermal/history/{p.relative_to(root / 'history').as_posix()}": p
                                          for p in archived})
            commit = commit_products(base, publication_paths, root / "git-index")
            if not commit:
                dispatch_publication()
                return
            try:
                print(git("push", "origin", f"{commit}:refs/heads/main").decode().strip(), flush=True)
            except subprocess.CalledProcessError:
                new_base = current_base()
                if new_base == base or attempt == 2:
                    raise RuntimeError("GitHub did not accept the derived-product commit") from None
                base = new_base
                continue
            dispatch_publication()
            return


if __name__ == "__main__":
    main()
