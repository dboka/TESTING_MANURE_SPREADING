"""Universal kriging following the supplied LVĢMC map interpolation function."""

from __future__ import annotations

import csv
import hashlib
import sqlite3
from pathlib import Path

import numpy as np


class Kriging:
    def __init__(self, directory, ids, targets, config):
        self.c = config
        self.targets = targets
        directory = Path(directory)
        grid_path = directory / "1x1_LV_grid_2024_xy.csv"
        stations_path = directory / "Stacijas_LKS_2023.gpkg"
        signature = hashlib.sha256()
        for path in (grid_path, stations_path):
            with path.open("rb") as stream:
                signature.update(hashlib.file_digest(stream, "sha256").digest())
        self.signature = signature.hexdigest()
        with grid_path.open(encoding="utf-8-sig", newline="") as stream:
            fields = ("x", "y", "h5", "cont_tas", "cont_pr")
            values = {int(row["ID"]): tuple(number(row[name]) for name in fields) for row in csv.DictReader(stream)}
        grid = np.array([values[ident] for ident in ids])
        if (np.linalg.norm(grid[:, :2] - targets, axis=1) > config["grid_match_m"]).any():
            raise ValueError("Reference interpolation grid does not match the KIRI cell centres")
        self.grid = {"temperature": drift(grid[:, (0, 1, 2, 3)]),
                     "precipitation": drift(grid[:, (0, 1, 2, 4)])}
        self.incomplete = {family: ~np.isfinite(data).all(axis=1) for family, data in self.grid.items()}
        with sqlite3.connect(f"{stations_path.as_uri()}?mode=ro", uri=True) as db:
            rows = db.execute("SELECT GH_ID,X,Y,ELEVATION,cont_tas,cont_pr FROM Stacijas_LKS_2023").fetchall()
        self.stations = {}
        for ident, *values in rows:
            if ident in self.stations:
                raise ValueError(f"Duplicate station in reference interpolation layer: {ident}")
            self.stations[ident] = tuple(number(value) for value in values)

    def geometry(self, stations):
        station = np.array([self.stations.get(ident.split("/")[0], (np.nan,) * 5) for ident in stations])
        return station

    def predict(self, family, indices, source, values, distance):
        source = source[indices]
        settings = self.c["kriging"]
        cov = self.c["kriging"]["ranges_km"][family]
        column = 3 if family == "temperature" else 4
        design = drift(source[:, (0, 1, 2, column)])
        if len(source) < settings["min_stations"] or np.linalg.matrix_rank(design) < design.shape[1]:
            return None
        pairwise = np.linalg.norm(source[:, None, :2] - source[None, :, :2], axis=2) / 1000
        covariance = np.exp(-pairwise / cov)
        design_count = design.shape[1]
        system = np.block([[covariance, design], [design.T, np.zeros((design_count, design_count))]])
        if np.linalg.cond(system) > settings["max_condition"]:
            return None
        if np.ptp(values) == 0:
            return np.full(len(distance), values[0])
        try:
            alpha_beta = np.linalg.solve(system, np.concatenate((values, np.zeros(design_count))))
        except np.linalg.LinAlgError:
            return None
        # Distances for interpolation use the reference station positions.
        predicted = (np.einsum("ij,j->i", np.exp(-distance / cov), alpha_beta[:len(values)]) +
                     np.einsum("ij,j->i", self.grid[family], alpha_beta[len(values):]))
        return np.clip(predicted, values.min(), values.max())


def number(value):
    return float(value) if value not in (None, "", "NA") else np.nan


def drift(values):
    # Numerical scaling changes the basis, not the span of the R trend formula.
    x = (values[:, 0] - 500000) / 100000
    y = (values[:, 1] - 300000) / 100000
    return np.column_stack((np.ones(len(x)), x, y, x*x, y*y, x*y,
                            values[:, 3] / 30, values[:, 2] / 100))
