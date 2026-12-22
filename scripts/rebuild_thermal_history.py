"""Replay one configured model from August, retaining historical reference times."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

# Small station systems run faster with one BLAS worker.
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['OMP_NUM_THREADS'] = '1'
import update_thermal as model
from thermal_snapshots import archive_product, slots_between


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', type=datetime.fromisoformat, required=True)
    parser.add_argument('--end', type=datetime.fromisoformat)
    args = parser.parse_args()
    now = args.end or datetime.now(timezone.utc)
    if args.start.tzinfo is None or now.tzinfo is None:
        parser.error('Dates must include their time zone')
    config_bytes = (model.OUTPUT / 'config.json').read_bytes()
    config = json.loads(config_bytes)
    history_root = model.OUTPUT / 'history'
    old_index = json.loads((history_root / 'index.json').read_bytes())
    destination = history_root / f"v{config['version']}"
    # Refuse to mix a completed replay with a new run.
    if destination.exists():
        raise RuntimeError(f'Replay directory already exists: {destination}')
    references = defaultdict(list)
    for key, entry in old_index['entries'].items():
        if not entry.get('thermal_snapshot'):
            at = datetime.fromisoformat(entry['reference_time_utc'].replace('Z', '+00:00'))
            if args.start <= at <= now:
                references[at].append((key, entry))
    slots = set(slot.astimezone(timezone.utc) for slot in slots_between(args.start, now))
    for at in slots:
        references[at]  # Include every six-hour term, including November.
    geo = model.grid_geometry()
    spatial = model.Kriging(Path(os.getenv('KIRI_FROST_COVARIATES',
        Path.home() / 'Desktop/interpolacija_Qgis/Kodi/interpolacija')), geo[0], geo[1], config)
    signature = hashlib.sha256(config_bytes + spatial.signature.encode()).hexdigest()
    first = model.initial_hour(now.astimezone(timezone.utc), config) - model.ONE_HOUR
    print(f'Read {model.iso(first)} to {model.iso(now)}; {len(slots)} risk terms', flush=True)
    hours, stations = model.read_climate(first, now, config)
    print(f'Read {len(hours)} hourly periods; {len(stations)} station versions', flush=True)
    deep = json.loads((model.ROOT / 'data/frost/stations.json').read_bytes())
    index = {'version': 1, 'model_version': config['version'], 'entries': {}}
    with TemporaryDirectory(prefix='kiri-model-replay-') as temporary:
        staging = Path(temporary)
        def capture(metadata, metrics, reference):
            metadata.update(config_sha256=hashlib.sha256(config_bytes).hexdigest(),
                            spatial_sha256=spatial.signature)
            model.publish(staging, metadata, metrics, (reference, None, signature), now)
            if reference in slots:
                archive_product(destination, metadata, (staging / 'metrics.bin.gz').read_bytes(),
                                reference, reconstructed=True)
            for key, previous in references[reference]:
                name = 'daily/' + key.replace('operational:', '')
                folder = destination / name
                folder.mkdir(parents=True, exist_ok=True)
                daily = {**metadata, 'reconstructed': True, 'reference_time_utc': model.iso(reference)}
                if previous.get('daily_model'):
                    daily.update(daily_model=True, reference_hour_local='12:00', reference_timezone='Europe/Riga')
                (folder / 'latest.json').write_text(json.dumps(daily, separators=(',', ':')), encoding='utf-8')
                (folder / 'metrics.bin.gz').write_bytes((staging / 'metrics.bin.gz').read_bytes())
                index['entries'][key] = {**previous, 'path': f"v{config['version']}/{name}"}
            print(f"V{config['version']} {model.iso(reference)} {metadata['counts']}", flush=True)
        metadata, metrics, checkpoint = model.summarize(hours, now, staging, config, signature,
            stations, geo, deep, spatial, snapshot_stops=sorted(references), on_snapshot=capture)
        metadata.update(config_sha256=hashlib.sha256(config_bytes).hexdigest(), spatial_sha256=spatial.signature)
        model.publish(model.OUTPUT, metadata, metrics, checkpoint, now)
    slot_index = json.loads((destination / 'index.json').read_bytes())
    for key, entry in slot_index['entries'].items():
        index['entries'][key] = {**entry, 'path': f"v{config['version']}/{entry['path']}"}
    index['entries'] = dict(sorted(index['entries'].items()))
    target = history_root / 'index.json'
    pending = target.with_suffix('.json.tmp')
    pending.write_text(json.dumps(index, separators=(',', ':')), encoding='utf-8')
    pending.replace(target)
    print(f"Published V{config['version']}: {len(slots)} terms and {len(index['entries'])} historical references", flush=True)


if __name__ == '__main__':
    main()
