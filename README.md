# Solar battery backup

[Engineering report](Solar_Backup_Engineering_Study.pdf) · [Interactive demo](Outage_Replay.html) · [Simulation results](data/)

Download the HTML file and open it locally to use the interactive demo.

A reproducible hourly simulation of a 5 kW rooftop PV system with three battery sizes and three operating policies. All solar, load, outage and tariff inputs are synthetic. The main sweep tests 135 distinct outages under three forecast assumptions. The 15 kWh fixed reserve delivered the longest mean continuous service at 19.47 hours.

![Battery cost and backup duration for different control policies](figures/cost_vs_backup.png)

## What limits backup time?

With the 15 kWh fixed reserve, 90 of 135 distinct outages were fully served. Starting at 90% charge instead would raise that ceiling to 128. The remaining seven failures all lasted 30 hours. A starting charge of 90% is a diagnostic assumption. The controller may lack sufficient solar energy to reach it.

Run `python sizing.py` for the minimum nameplate capacity by outage in `data/sizing_bounds.csv`. The script checks all 135 thresholds with the original dispatcher at the calculated capacity and 1 Wh below it. The worst case requires 17.835 kWh in this idealized hourly model. This figure excludes design margin and aging.

## Open the results

- The PDF contains the portfolio brief, cost and reliability comparison, worst event, and dispatch-versus-storage analysis.
- Open `Outage_Replay.html` in any modern browser to step through either extreme event. It is self-contained and works offline.
- The `figures/` folder contains editable SVGs and presentation PNGs. The two replay CSVs contain every hourly energy flow for all nine configurations.
- `data/scenario_results.csv` is the 3,645-row main sweep. `equal_initial_energy_results.csv` repeats it at equal opening usable battery energy. `dispatch_vs_extra_storage.csv` provides paired results for both 5 kWh comparisons. `policy_summary.csv` gives the nine mean and tail reliability results.

## Reproduce

Run these commands in the extracted project directory using Python 3.10 or newer.

```sh
python -m pip install -r requirements.txt
python planner.py
python sizing.py
python plot_results.py
python create_replay.py
python create_report.py
```

## Energy model

The 5 kW DC nameplate is represented by a synthetic daylight curve and 0.88 AC derating. The model uses four days of hourly energy in kWh. Synthetic weather is based on clear, broken-cloud and overcast transmittance, with five realizations per class. The same realized weather is used across low, neutral and high forecast cases. The day-ahead forecast has a separate simulated error and nominal multipliers of 0.65, 1.00 and 1.45. A prior-four-hour correction decays with forecast lead time. Load profiles are repeated by clock hour and total 11.58 kWh per day essential and 10.36 kWh per day flexible. Flexible loads are fully shed during the outage and are not rescheduled. Backup-capable PV and an islanding inverter are assumed. Solar goes to demand first, then to the battery. During an outage, surplus after charging is curtailed.

All runs use 20–90% battery SOC limits, a 3 kW charge/discharge limit and 95% one-way charge and discharge efficiency. With grid service, the self-use policy discharges toward 20%. The fixed reserve protects 65% SOC. The forecast reserve recalculates hourly within 35–90% SOC. It estimates the largest cumulative battery deficit over 16-hour hypothetical outages starting 0, 3 or 6 hours after each forecast issue. The controller discounts predicted PV by 15% and uses only the issued day-ahead forecast and completed-hour PV measurements. Battery charging uses excess PV once the grid-connected load is met. Reserve targets can exceed actual stored energy. During the actual outage all policies can discharge down to 20%. Every event begins unexpectedly at 15:00, 16:00 or 17:00 on day two and lasts 18, 24 or 30 hours. The grid outage schedule is used by the simulator only when grid service changes.

Main trials start at 55% SOC, which implies different stored kWh across capacities. The sensitivity trials give all sizes 1.75 kWh of battery energy above their respective 20% floors at the start. Reserve behavior determines battery SOC at outage onset. Terminal stored energy is recorded, and operating comparisons add a common inventory adjustment of $0.171 per kWh of battery energy gained/lost between the start and end of the 96-hour horizon.

## Metrics and assumptions

- Continuous backup is the number of fully served hours from grid loss to the first essential shortfall, capped by the modeled outage duration. PV can restore service later. Unmet essential demand totals every shortfall during the outage, including after service resumes.
- Upfront cost is an illustrative $1,800 common backup cost plus $500 per kWh of nameplate. The already-installed solar array is excluded. Operating cost assumes $0.18/kWh import and $0.06/kWh export. The chart uses upfront cost. The model separately reports operating cost over 96 hours, adjusted for terminal battery energy. Values are scenarios, and do not represent vendor pricing or local rates.
- The 10th percentile is a descriptive statistic across a balanced synthetic design. Frequencies from these scenarios do not estimate utility reliability or the probability of weather or outage duration.
- The model validates SOC bounds, power balance, stored-energy changes, storage losses, prevention of simultaneous charging and discharging, and zero grid exchange during outage. A perturbation of future realized PV verifies that the issued reserve is unchanged before the new measurements become available.
- Hourly resolution omits inverter surge rating, transfer timing, startup, battery aging, thermal derates and site-specific generation. Use measured load, site irradiance and equipment data for actual sizing.

## What the sweep found

At 15 kWh, fixed reserve has the best modeled mean and 10th-percentile backup, at 19.47 and 10 hours. It covers 270 of 405 test runs. The 10 kWh forecast policy beats 15 kWh self-use in 198 events, ties 27 and loses 180. It wins in all 135 modeled overcast events and loses in all 135 clear events, with both types of outcome under broken cloud. At 10 kWh under overcast conditions, optimistic forecasts reduce mean backup from 6.13 h to 4.07 h relative to the neutral forecast. The same count of head-to-head wins survives the equal initial usable energy sensitivity. Reserve policy at equal capacity remains a separate comparison.
