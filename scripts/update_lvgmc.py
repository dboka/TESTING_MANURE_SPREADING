"""Run both LVĢMC refreshes and publish their independent success states."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    outcomes = {}
    for name, script in (("snow", "update_snow.py"), ("precipitation", "update_precipitation.py")):
        run = subprocess.run([sys.executable, str(ROOT / "scripts" / script)],
                             cwd=ROOT, capture_output=True, text=True)
        output = run.stdout + run.stderr
        message = output.strip().splitlines()[-1] if output.strip() else ""
        outcomes[name] = {"ok": run.returncode == 0, "message": message,
                          "attempted_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
        print(f"{name}: {run.returncode}\n{output[-3000:]}", flush=True)
    status = ROOT / "data" / "precipitation" / "status.json"
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps(outcomes["precipitation"], ensure_ascii=False,
                                 separators=(",", ":")), encoding="utf-8")
    return 0 if all(value["ok"] for value in outcomes.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
