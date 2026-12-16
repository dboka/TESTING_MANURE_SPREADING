"""Empirical hourly soil thermal state and snowmelt evidence on the KIRI grid."""

from __future__ import annotations

import numpy as np


UNFROZEN, FREEZING, FROZEN, PARTIAL, MELTING, UNKNOWN = range(1, 7)


class ThermalState:
    def __init__(self, size, config, checkpoint=None):
        self.c = config
        self.frost, self.thaw, self.valid_hours = (
            np.zeros((3, size), dtype=np.float32) if checkpoint is None else checkpoint.copy()
        )

    def advance(self, weather, deep, grass_distance):
        air, snow, _, grass = weather
        soil, deep_weight, error = deep
        c = self.c
        good = np.isfinite(air) & np.isfinite(snow)
        transmission = np.exp(-snow / c["snow_insulation_cm"])
        exposed = good & np.isfinite(grass) & (snow <= c["grass_max_snow_cm"])
        grass_weight = np.where(exposed, c["grass_weight"] *
                                np.exp(-grass_distance / c["grass_distance_km"]), 0)
        boundary = (1 - grass_weight) * transmission * air + np.where(exposed, grass_weight * grass, 0)
        band = c["temperature_deadband_c"]
        cold = np.maximum(0, -boundary - band)
        warm = np.maximum(0, boundary - band)
        deep_cold = np.where(deep_weight > 0, np.maximum(0, -soil - error), 0)
        deep_warm = np.where(deep_weight > 0, np.maximum(0, soil - error), 0)
        gain = cold + c["deep_cold_rate"] * deep_weight * deep_cold
        loss = c["thaw_rate"] * (1 - c["deep_thaw_protection"] * deep_weight *
                                 (deep_cold > 0)) * warm + c["deep_warm_rate"] * deep_weight * deep_warm
        frost = np.clip(self.frost + gain - loss, 0, c["frost_cap_degree_hours"])
        thaw = np.clip(self.thaw + warm - c["thaw_refreeze_rate"] * gain, 0, c["thaw_cap_degree_hours"])
        self.frost[good] = frost[good]
        self.thaw[good] = np.where(frost > 0, thaw, 0)[good]
        self.valid_hours += good & (self.valid_hours < c["warmup_hours"])
        return boundary, transmission, grass_weight

    def checkpoint(self):
        return np.stack((self.frost, self.thaw, self.valid_hours))

    def classify(self, boundary, weather_window, melt_window, warmed_up):
        c = self.c
        # The window has lag 72 in row 0 and the current hour in the final row.
        air, snow, rain, _ = weather_window
        air_now = air[-1]
        snow_now = snow[-1]
        _, day, long = c["windows_hours"]
        air_day = air[-day:]
        positive = np.maximum(0, air_day)
        negative = np.maximum(0, -air_day)
        core = np.isfinite(air[-long:]) & np.isfinite(snow[-long:])
        enough = (warmed_up & np.isfinite(boundary) &
                  (self.valid_hours >= c["warmup_hours"] * c["warmup_fraction"]) &
                  (core.sum(axis=0) >= long * c["window_fraction"]) &
                  (core[-day:].sum(axis=0) >= day * c["window_fraction"]))
        band = c["temperature_deadband_c"]
        retained = self.frost >= c["freeze_onset_degree_hours"]
        partial = (retained & (boundary > band) & (self.thaw >= c["partial_thaw_degree_hours"]))
        soil_state = np.select(
            [~enough, partial, self.frost >= c["frozen_degree_hours"], retained | (boundary < -band)],
            [UNKNOWN, PARTIAL, FROZEN, FREEZING], default=UNFROZEN,
        ).astype(np.uint8)

        snow_daily = snow[-1 - c["snow_changes_hours"][0]]
        snow_change = [snow_now - snow[-1 - hours] for hours in c["snow_changes_hours"]]
        compaction = c["melt_compaction_cm"] + c["melt_compaction_fraction"] * snow_daily
        precipitation = rain[-day:]
        rain_ok = np.isfinite(precipitation).sum(axis=0) >= day * c["window_fraction"]
        potential = window_sum(melt_window, c)
        melted = (enough & rain_ok & (air_now > c["melt_base_c"]) &
                  (snow_daily >= c["melt_previous_snow_cm"]) &
                  (-snow_change[0] > compaction + c["melt_extra_loss_cm"]) &
                  (potential >= c["melt_min_degree_hours"]))
        category = np.where(melted, MELTING, soil_state).astype(np.uint8)

        covered = np.isfinite(air_day).sum(axis=0) >= day * c["window_fraction"]
        seen_air = np.isfinite(air_day)
        return category, soil_state, {
            "air_mean": window_sum(air_day, c) / np.maximum(1, seen_air.sum(axis=0)),
            "air_min": np.where(covered, np.where(seen_air, air_day, np.inf).min(axis=0), np.nan),
            "air_max": np.where(covered, np.where(seen_air, air_day, -np.inf).max(axis=0), np.nan),
            **{f"air_trend_{lag}": (air_now - air[-1 - lag]) / lag for lag in c["windows_hours"]},
            "positive": window_sum(positive, c),
            "negative": window_sum(negative, c),
            "snow_24": snow_change[0],
            "snow_48": snow_change[1],
            "rain_24": window_sum(precipitation, c),
            "compaction": compaction,
            "melt": potential,
            "frost": self.frost,
            "thaw": self.thaw,
            "coverage_24": core[-day:].sum(axis=0),
            "coverage_72": core.sum(axis=0),
            "rain_hours": np.isfinite(precipitation).sum(axis=0),
            "initialized_hours": self.valid_hours,
        }


def window_sum(values, config):
    valid = np.isfinite(values)
    return np.where(valid.sum(axis=0) >= len(values) * config["window_fraction"],
                    np.where(valid, values, 0).sum(axis=0), np.nan)


def melt_hour(air, snow, previous_snow, precipitation, c):
    present = (snow >= c["melt_snow_cm"]) | (previous_snow >= c["melt_snow_cm"])
    heat = np.maximum(0, air - c["melt_base_c"])
    rain = np.where(air >= c["rain_min_c"], c["rain_bonus_degree_hours_per_mm"] * precipitation, 0)
    return np.where(np.isfinite(air) & np.isfinite(snow) & np.isfinite(previous_snow) & np.isfinite(precipitation),
                    np.where(present, heat + rain, 0), np.nan)
