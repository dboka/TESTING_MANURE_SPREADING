"""Run IFS refresh while publishing its status and retaining the last valid forecast."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone

from update_snow import ROOT, write_json


def main() -> int:
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "update_ifs.py")],
                            cwd=ROOT, capture_output=True, text=True)
    message = (result.stdout if result.returncode == 0 else result.stderr).strip().splitlines()
    status = {"ok": result.returncode == 0,
              "attempted_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
              "message": message[-1][:300] if message else ""}
    write_json(ROOT / "data" / "ifs" / "status.json", status)
    print(json.dumps(status, ensure_ascii=False), flush=True)
    if result.returncode:
        print("::warning::IFS refresh failed; retained the last valid forecast", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
