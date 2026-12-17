"""Package the immutable reference archive for an off-machine backup."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from ssm_archive import ROOT, START, END, read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    reference = read_json(args.archive / "climatology.json")
    paths = sorted(p for p in (args.archive / "daily").glob("*/*")
                   if START <= p.name[:10] <= END and p.suffix in (".gz", ".json"))
    day_count = sum(p.suffix == ".json" for p in paths)
    if day_count != reference["reference_source_days"]:
        raise ValueError("Reference daily archive is incomplete")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".tmp")
    with ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for path in paths + [args.archive / p for p in ("grid.json", "climatology.json", "climatology.bin")]:
            archive.write(path, path.relative_to(args.archive).as_posix())
        hsaf = read_json(ROOT / "data/hsaf/index.json")
        if hsaf["point_layout_hash"] != read_json(args.archive / "grid.json")["point_layout_hash"]:
            raise ValueError("Backup geometry differs from the reference")
        archive.write(ROOT / hsaf["geometry_path"], "cell_geometry.json")
        archive.write(ROOT / "SSM_METHODOLOGY.md", "SSM_METHODOLOGY.md")
        archive.writestr("README.txt", "CLMS Sentinel-1 SSM v1 Latvia KIRI 1 km samples. Reference: 2016-01-01 to 2025-12-31.\n"
                         "Daily uint8 raw samples (0..200 * 0.5%, source flags preserved), gzip, ordered by grid.json cell_ids.\n"
                         "Each daily JSON includes product UUID, name, publication time and uncompressed SHA-256.\n"
                         "Climatology layout and hash: climatology.json. No credentials or full European rasters included.\n"
                         "Code and methodology: https://github.com/dboka/TESTING_MANURE_SPREADING/blob/main/SSM_METHODOLOGY.md\n")
    with ZipFile(temporary) as archive:
        if archive.testzip() is not None:
            raise ValueError("Archive integrity check failed")
    temporary.replace(args.output)
    digest = hashlib.sha256(args.output.read_bytes()).hexdigest()
    args.output.with_suffix(".sha256").write_text(f"{digest}  {args.output.name}\n", encoding="utf-8")
    print(json.dumps({"path": str(args.output), "bytes": args.output.stat().st_size, "days": day_count, "sha256": digest}))


if __name__ == "__main__":
    main()
