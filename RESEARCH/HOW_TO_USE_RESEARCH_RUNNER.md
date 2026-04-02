# LPSim Research Runner - How To Use + Features

This guide explains how to use the headless research runner for thesis and paper workflows.

Target file:
- research_runner.py

---

## 1. What this runner gives you

The research runner is built for repeatable, publication-style simulation studies.

### Core features

1. Headless execution
- No GUI clicks needed.
- Runs fully from terminal.

2. Replicate support
- Run the same scenario multiple times with controlled seeds.
- Useful for mean, variance, confidence interval calculations.

3. Parameter sweep support
- Built-in sweeps for Spreading Factor and routing protocol variants.

4. Research outputs
- CSV for statistical analysis and plotting.
- JSON summary for quick report tables.
- Full JSON logs for reproducibility and audit trail.

5. Regulatory evidence capture
- Includes duty-cycle/regulatory violation reports in outputs.

---

## 2. Available studies

## A) sf-duty
Purpose:
- Study SF7 to SF12 tradeoff vs PDR, collision behavior, energy, and duty-cycle violations.

Baseline topology:
- Uses LAB-03 setup from utils/project.py.

Output files:
- sf_duty_runs.csv
- sf_duty_summary.json
- sf_duty_full.json

## B) routing-energy
Purpose:
- Compare routing strategies for delivery reliability and energy usage.

Variants:
- flooding
- aodv
- rpl
- leach

Baseline topology:
- Uses LAB-06 setup from utils/project.py.

Output files:
- routing_energy_runs.csv
- routing_energy_full.json

---

## 3. Prerequisites

1. Open terminal in project root folder.
2. Ensure dependencies are installed from requirements.txt.
3. Use Python environment where PyQt5 and project dependencies are available.

Optional quick check:
- python -m pytest -q

---

## 4. Quick start commands

## Run SF vs duty-cycle study
python research_runner.py --study sf-duty --replicates 3 --duration-sec 3600 --packet-interval-sec 15

## Run routing vs energy study
python research_runner.py --study routing-energy --replicates 5 --duration-sec 7200

## Custom output folder
python research_runner.py --study sf-duty --replicates 10 --output-dir my_research_runs

---

## 5. CLI options reference

- --study
  - Required.
  - Values: sf-duty, routing-energy

- --replicates
  - Default: 3
  - Number of repeated runs per parameter setting.

- --duration-sec
  - Default: 3600
  - Simulation duration per run in seconds.

- --packet-interval-sec
  - Default: 15.0
  - Used by sf-duty study to set sensor TX interval.

- --energy-tier
  - Default: state
  - Values: linear, state, rv

- --region
  - Default: EU_868
  - Regulatory region for compliance checks.

- --seed
  - Default: 42
  - Base random seed for reproducibility.

- --output-dir
  - Default: research_results
  - Parent folder for run artifacts.

---

## 6. Output structure

Each execution creates a timestamped folder:
- research_results/study_YYYYMMDD_HHMMSS

Inside you get study-specific files.

### For sf-duty
1. sf_duty_runs.csv
- One row per (SF, replicate).
- Includes:
  - originated
  - delivered
  - pdr
  - collisions
  - collision_rate
  - total_energy_mj
  - duty_cycle_violations

2. sf_duty_summary.json
- Mean metrics grouped by SF.
- Best for quick charts and table summaries.

3. sf_duty_full.json
- Full per-run payload with metrics + regulatory detail.
- Keep this for reproducibility appendix.

### For routing-energy
1. routing_energy_runs.csv
- One row per (protocol, replicate).
- Includes pdr, collisions, total_energy_mj, lifetime_hours, etc.

2. routing_energy_full.json
- Full per-run payload with detailed summaries.

---

## 7. Suggested thesis workflow

1. Define study design
- Choose study type.
- Set replicates >= 10 for stronger statistics.

2. Run batch
- Execute runner command once.

3. Analyze
- Use CSV in pandas, Excel, R, or MATLAB.

4. Plot
- sf-duty: PDR vs SF, Violations vs SF, Energy vs SF
- routing-energy: PDR/Energy/Lifetime by protocol

5. Report
- Use summary JSON for quick table values.
- Use full JSON for reproducibility references.

---

## 8. Example: Paper 4 (SF effect on duty-cycle compliance)

Recommended command:
python research_runner.py --study sf-duty --replicates 10 --duration-sec 3600 --packet-interval-sec 15 --region EU_868 --energy-tier state

Key metrics to report:
1. Mean PDR by SF
2. Mean duty_cycle_violations by SF
3. Mean total_energy_mj by SF
4. Collision trend vs SF

Interpretation direction:
- Lower SF usually improves airtime efficiency.
- Higher SF may increase airtime pressure and can affect duty-cycle behavior depending on load.

---

## 9. Troubleshooting

1. Import/module error
- Run from project root.
- Verify Python environment and dependencies.

2. Empty output
- Check if replicates is greater than 0.
- Confirm study name is valid.

3. Very long runtime
- Reduce duration-sec or replicates for smoke tests first.

4. Different numbers across machines
- Fix seed, replicates, and environment versions.

---

## 10. Recommended defaults

For quick validation:
- --replicates 1
- --duration-sec 300

For publication-quality run:
- --replicates 10 to 30
- --duration-sec 3600 or higher
- same seed strategy documented in methodology

---

If you want, next step can be adding an auto-plot script that converts the generated CSV files directly into publication-ready figures.
