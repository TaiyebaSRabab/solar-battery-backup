"""Run a reproducible 5 kW PV and battery backup experiment."""
from dataclasses import dataclass
from itertools import product
from pathlib import Path
import csv
import json

import numpy as np

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
HOURS = 96
PV_KW = 5.0
CHARGE_LIMIT_KW = 3.0
EFF_CHARGE = 0.95
EFF_DISCHARGE = 0.95
SOC_MIN = 0.20
SOC_MAX = 0.90
START_SOC = 0.55
IMPORT_PRICE = 0.18
EXPORT_PRICE = 0.06
TERMINAL_VALUE = IMPORT_PRICE * EFF_DISCHARGE
FIXED_CAPEX = 1800
CAPEX_PER_KWH = 500
CAPACITIES = (5, 10, 15)
POLICIES = ("self_use", "fixed", "forecast")
SEED = 31226
WEATHER = {"clear": (0.89, 0.045), "broken_cloud": (0.53, 0.22), "overcast": (0.20, 0.077)}
BIASES = {"low": 0.65, "neutral": 1.0, "high": 1.45}
LOAD_ESSENTIAL = np.array(
    [.38, .37, .37, .36, .37, .42, .55, .66, .54, .42, .37, .36,
     .35, .36, .39, .43, .51, .70, .83, .78, .66, .54, .46, .40])
LOAD_FLEX = np.array(
    [.06, .06, .06, .06, .06, .12, .49, .73, .36, .31, .38, .45,
     .49, .51, .49, .45, .40, .66, 1.12, 1.28, .91, .59, .22, .10])
FIELDS = (
    "hour", "grid_available", "pv_kWh", "essential_kWh", "flexible_kWh",
    "served_essential_kWh", "shed_flexible_kWh", "unmet_essential_kWh",
    "grid_import_kWh", "grid_export_kWh", "pv_curtailed_kWh", "charge_ac_kWh",
    "discharge_ac_kWh", "loss_kWh", "soc_start_kWh", "soc_end_kWh",
    "reserve_kWh", "forecast_next_12h_pv_kWh",
)


@dataclass(frozen=True)
class Scenario:
    weather: str
    forecast_bias: str
    sample: int
    start: int
    duration: int

    @property
    def key(self):
        return f"{self.weather}-{self.forecast_bias}-r{self.sample}-{self.start}h-{self.duration}h"


def profiles(scenario):
    """Return realized profiles and the separately issued day-ahead PV forecast."""
    mean, spread = WEATHER[scenario.weather]
    rng = np.random.default_rng(SEED + 100 * tuple(WEATHER).index(scenario.weather) + scenario.sample)
    hour = np.arange(HOURS + 24)
    clock = hour % 24
    daylight = PV_KW * .88 * np.sin(np.pi * np.clip((clock + .5 - 7) / 11, 0, 1)) ** 1.45
    daylight[(clock < 7) | (clock >= 18)] = 0
    weather_noise = np.convolve(rng.normal(0, 1, len(hour) + 4), [.13, .25, .42, .25, .13], mode="valid")
    day_shift = rng.normal(0, spread * .36, len(hour) // 24)
    transmittance = np.clip(mean + day_shift[hour // 24] + spread * weather_noise, .045, 1)
    forecast = np.clip(mean * BIASES[scenario.forecast_bias]
                       + rng.normal(0, spread * .23, len(hour)//24)[hour // 24], .04, 1)
    return daylight * transmittance, daylight * forecast, LOAD_ESSENTIAL[clock], LOAD_FLEX[clock]


def issue_forecasts(realized, day_ahead, essential):
    """Only observations through the previous completed hour can affect a forecast."""
    reserve_dc = np.empty(HOURS)
    pv_12h = np.empty(HOURS)
    horizon = np.arange(22)
    for hour in range(HOURS):
        daysolar = day_ahead[max(0, hour-4):hour]
        recently_seen = realized[max(0, hour-4):hour]
        observed_ratio = ((recently_seen.sum() + .25) / (daysolar.sum() + .25))
        adjustment = 1 + (np.clip(observed_ratio, .35, 1.8) - 1) * np.exp(-horizon / 5)
        prediction = day_ahead[hour:hour+22] * adjustment
        pv_12h[hour] = prediction[:12].sum()
        net = essential[hour:hour+22] - .85 * prediction
        battery_draw = np.where(net > 0, net / EFF_DISCHARGE,
                                -np.minimum(-net, CHARGE_LIMIT_KW) * EFF_CHARGE)
        # Look at three hypothetical outage starts from each issue hour.
        reserve_dc[hour] = max(0.0, *(np.cumsum(battery_draw[s:s+16]).max() for s in (0, 3, 6)))
    return reserve_dc, pv_12h


def simulate(capacity, policy, pv, essential, flexible, wanted_reserve, forecast_pv,
             grid_available, initial_soc=START_SOC):
    """Dispatch energy at one-hour resolution. Reserve floors apply with grid up."""
    minimum, maximum = SOC_MIN * capacity, SOC_MAX * capacity
    stored = initial_soc * capacity
    if not minimum <= stored <= maximum:
        raise ValueError("Initial battery charge is outside its allowed range.")
    values = []
    for hour, (solar, critical, flex, grid) in enumerate(
        zip(pv[:HOURS], essential[:HOURS], flexible[:HOURS], grid_available, strict=True)
    ):
        begin = stored
        if not grid or policy == "self_use":
            floor = minimum
        elif policy == "fixed":
            floor = .65 * capacity
        elif policy == "forecast":
            floor = np.clip(minimum + wanted_reserve[hour], .35 * capacity, maximum)
        else:
            raise ValueError(f"Unknown policy {policy}")

        demand = critical + flex if grid else critical
        net = solar - demand
        charge = min(max(0, net), CHARGE_LIMIT_KW, max(0, maximum - stored) / EFF_CHARGE)
        discharge = min(max(0, -net), CHARGE_LIMIT_KW, max(0, stored - floor) * EFF_DISCHARGE)
        stored += EFF_CHARGE * charge - discharge / EFF_DISCHARGE
        surplus = max(0, net - charge)
        deficit = max(0, -net - discharge)
        imported, exported = (deficit, surplus) if grid else (0.0, 0.0)
        unmet = 0.0 if grid else deficit
        curtailed = 0.0 if grid else surplus
        shed_flex = 0.0 if grid else flex
        losses = (1-EFF_CHARGE)*charge + (1/EFF_DISCHARGE-1)*discharge

        assert minimum - 1e-8 <= stored <= maximum + 1e-8
        assert charge * discharge < 1e-10
        assert abs(solar + imported - exported - curtailed - (demand - unmet) - losses
                   - (stored - begin)) < 1e-8
        assert grid or imported + exported < 1e-10
        values.append((hour, int(grid), solar, critical, flex, critical-unmet, shed_flex,
                       unmet, imported, exported, curtailed, charge, discharge, losses,
                       begin, stored, floor, forecast_pv[hour]))
    return np.array(values, dtype=float)


def metrics(trace, scenario, capacity, policy):
    t = dict(zip(FIELDS, trace.T))
    a, b = scenario.start, scenario.start + scenario.duration
    failed = np.flatnonzero(t["unmet_essential_kWh"][a:b] > 1e-7)
    billed = IMPORT_PRICE * t["grid_import_kWh"].sum() - EXPORT_PRICE * t["grid_export_kWh"].sum()
    final = t["soc_end_kWh"][-1]
    return dict(
        scenario=scenario.key, weather=scenario.weather, bias=scenario.forecast_bias,
        sample=scenario.sample, outage_start_hour=a, outage_duration_h=scenario.duration,
        capacity_kWh=capacity, policy=policy, capex_USD=FIXED_CAPEX+CAPEX_PER_KWH*capacity,
        backup_h=int(failed[0]) if len(failed) else scenario.duration,
        full_outage=int(len(failed) == 0), unmet_kWh=float(t["unmet_essential_kWh"][a:b].sum()),
        essential_demand_kWh=float(t["essential_kWh"][a:b].sum()),
        outage_solar_kWh=float(t["pv_kWh"][a:b].sum()),
        shed_flexible_kWh=float(t["shed_flexible_kWh"][a:b].sum()),
        outage_start_soc_kWh=t["soc_start_kWh"][a], outage_end_soc_kWh=t["soc_end_kWh"][b-1],
        initial_soc_kWh=t["soc_start_kWh"][0], final_soc_kWh=final,
        grid_import_kWh=t["grid_import_kWh"].sum(), grid_export_kWh=t["grid_export_kWh"].sum(),
        terminal_credit_USD=TERMINAL_VALUE*(final-t["soc_start_kWh"][0]),
        unadjusted_energy_cost_USD=billed,
        adjusted_energy_cost_USD=billed-TERMINAL_VALUE*(final-t["soc_start_kWh"][0]),
    )


def evaluate(scenario, equal_initial_energy=False):
    realized, day_ahead, critical, flex = profiles(scenario)
    reserve, forecast = issue_forecasts(realized, day_ahead, critical)
    clock = np.arange(HOURS)
    grid = (clock < scenario.start) | (clock >= scenario.start + scenario.duration)
    for capacity, policy in product(CAPACITIES, POLICIES):
        initial = SOC_MIN + 1.75/capacity if equal_initial_energy else START_SOC
        trace = simulate(capacity, policy, realized, critical, flex, reserve, forecast, grid, initial)
        yield metrics(trace, scenario, capacity, policy), trace


def write_csv(name, rows):
    with (DATA/name).open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def aggregates(rows):
    out = []
    for capacity, policy in product(CAPACITIES, POLICIES):
        subset = [r for r in rows if r["capacity_kWh"] == capacity and r["policy"] == policy]
        get = lambda key: np.asarray([r[key] for r in subset])
        out.append(dict(capacity_kWh=capacity, policy=policy, capex_USD=subset[0]["capex_USD"],
                        mean_backup_h=float(get("backup_h").mean()),
                        p10_backup_h=float(np.quantile(get("backup_h"), .10)),
                        median_backup_h=float(np.median(get("backup_h"))),
                        full_pct=float(100*get("full_outage").mean()),
                        mean_unmet_kWh=float(get("unmet_kWh").mean()),
                        worst_unmet_kWh=float(get("unmet_kWh").max()),
                        mean_adjusted_cost_USD=float(get("adjusted_energy_cost_USD").mean())))
    return out


def head_to_head(rows):
    """Compare the forecast policy to a self-use battery 5 kWh larger."""
    indexed = {(r["scenario"], r["capacity_kWh"], r["policy"]): r for r in rows}
    paired = []
    for a in rows:
        cap = a["capacity_kWh"]
        if cap == 15 or a["policy"] != "forecast":
            continue
        b = indexed[(a["scenario"], cap+5, "self_use")]
        paired.append(dict(
            scenario=a["scenario"], weather=a["weather"], bias=a["bias"], smaller_kWh=cap,
            outage_duration_h=a["outage_duration_h"], start_hour=a["outage_start_hour"],
            forecast_backup_h=a["backup_h"], larger_backup_h=b["backup_h"],
            delta_backup_h=a["backup_h"]-b["backup_h"], forecast_unmet_kWh=a["unmet_kWh"],
            larger_unmet_kWh=b["unmet_kWh"], delta_unmet_kWh=a["unmet_kWh"]-b["unmet_kWh"],
            forecast_start_deliverable_kWh=(a["outage_start_soc_kWh"]-SOC_MIN*cap)*EFF_DISCHARGE,
            larger_start_deliverable_kWh=(b["outage_start_soc_kWh"]-SOC_MIN*(cap+5))*EFF_DISCHARGE,
            outage_solar_kWh=a["outage_solar_kWh"],
        ))
    return paired


def main():
    DATA.mkdir(exist_ok=True)
    cases = [Scenario(*p) for p in product(WEATHER, BIASES, range(5), (39, 40, 41), (18, 24, 30))]
    rows, equal = [], []
    primary = []
    for scenario in cases:
        current = [r for r, _ in evaluate(scenario)]
        rows.extend(current)
        equal.extend(r for r, _ in evaluate(scenario, equal_initial_energy=True))
        reference = next(r for r in current if r["capacity_kWh"] == 10 and r["policy"] == "forecast")
        primary.append((reference["unmet_kWh"], -reference["backup_h"], scenario.key, scenario))
    worst = max(primary)[-1]
    world_worst = max(rows, key=lambda r: (r["unmet_kWh"], -r["backup_h"], r["scenario"]))
    worst_world_case = next(case for case in cases if case.key == world_worst["scenario"])
    summaries, comparisons = aggregates(rows), head_to_head(rows)
    write_csv("scenario_results.csv", rows)
    write_csv("equal_initial_energy_results.csv", equal)
    write_csv("policy_summary.csv", summaries)
    write_csv("equal_initial_energy_summary.csv", aggregates(equal))
    write_csv("dispatch_vs_extra_storage.csv", comparisons)

    for filename, case in (("worst_reference_replay.csv",worst),
                           ("worst_ensemble_replay.csv",worst_world_case)):
        replay = []
        for result, trace in evaluate(case):
            for row in trace:
                replay.append(dict(scenario=case.key, capacity_kWh=result["capacity_kWh"],
                                   policy=result["policy"], **dict(zip(FIELDS, row)),
                                   outage_hour=case.start, outage_duration_h=case.duration))
        write_csv(filename, replay)

    def paired_counts(items):
        diff = np.array([i["delta_backup_h"] for i in items])
        return dict(win=int((diff>0).sum()), tie=int((diff==0).sum()), loss=int((diff<0).sum()),
                    mean_delta_h=float(diff.mean()))

    cross = {}
    for capacity in (5, 10):
        same = [r for r in comparisons if r["smaller_kWh"] == capacity]
        cross[str(capacity)] = {
            "all": paired_counts(same),
            "by_weather": {weather: paired_counts([r for r in same if r["weather"]==weather])
                           for weather in WEATHER},
            "by_duration": {str(n): paired_counts([r for r in same if r["outage_duration_h"]==n])
                            for n in (18,24,30)},
            "equal_initial_energy": paired_counts(
                [r for r in head_to_head(equal) if r["smaller_kWh"]==capacity]),
            "largest_win": max(same, key=lambda r: (r["delta_backup_h"], -r["delta_unmet_kWh"])),
            "largest_loss": min(same, key=lambda r: (r["delta_backup_h"], -r["delta_unmet_kWh"])),
        }

    # Identical measured prefix and issued day-ahead forecast must produce identical policy decisions.
    pv, forecast, essential, _ = profiles(worst)
    before, _ = issue_forecasts(pv, forecast, essential)
    future_perturbed = pv.copy()
    future_perturbed[worst.start:] *= .05
    after, _ = issue_forecasts(future_perturbed, forecast, essential)
    assert np.array_equal(before[:worst.start+1], after[:worst.start+1])
    for capacity in CAPACITIES:
        for scenario in cases[:3]:
            trio = [r for r, _ in evaluate(scenario) if r["capacity_kWh"] == capacity]
            assert all(r["initial_soc_kWh"] == START_SOC * capacity for r in trio)
    output = dict(cases=len(cases), configs=len(summaries), initial_soc=START_SOC,
                  summaries=summaries, equal_initial=aggregates(equal), crossover=cross,
                  reference_worst=worst.key, overall_worst=world_worst,
                  worst_reference_metrics=[r for r, _ in evaluate(worst)],
                  worst_ensemble_metrics=[r for r, _ in evaluate(worst_world_case)])
    (DATA/"results.json").write_text(json.dumps(output, indent=2)+"\n")
    print(f"{len(cases)} scenarios, {len(rows)} primary runs and {len(equal)} equal-energy runs.")
    print(f"Worst reference outage: {worst.key}. Ensemble worst: {worst_world_case.key}.")


if __name__ == "__main__":
    main()
