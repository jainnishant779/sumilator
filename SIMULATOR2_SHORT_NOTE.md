# Simulator2 Short Note (April 2026)

Ye short note project ka current practical snapshot hai: kya ready hai, kya run karna hai, aur recent updates kya hain.

## 1) Project summary
- `simulator2` ek DES-based IoT/WSN simulator hai.
- GUI mode: topology design + live simulation + metrics dashboard.
- Research mode: reproducible headless studies with CSV/JSON outputs.
- Validation mode: physics/energy/PDR sanity checks with markdown report.

## 2) Confirmed current structure (checked)
- Core: `core/models.py`, `core/engine.py`, `core/radio.py`, `core/energy.py`, `core/regulatory.py`, `core/mobility.py`.
- Protocols: `protocols/lorawan.py`, `protocols/mac.py`, `protocols/routing.py`, `protocols/zigbee.py`, `protocols/ble.py`, `protocols/physical.py`, `protocols/zigbee_ble.py`.
- GUI: `gui/canvas.py`, `gui/panels.py`, `gui/controls.py`, `gui/dashboard.py`, plus extended modules (`palette.py`, `properties.py`, `sim_controls.py`, `results_panel.py`, `animations.py`).
- Research and validation: `research_runner.py`, `validation/validate_all.py`, `VALIDATION_REPORT.md`.

## 3) Latest implemented GUI updates
1. Properties UX improved:
- Side properties panel auto-visible on selection (splitter expand logic).

2. Dedicated Properties popup window:
- Device properties can now open in a separate popup window for proper full editing.
- `Alt+P` shortcut added via View menu.
- Double-click / Properties action flow opens popup.
- Side panel and popup remain synchronized through same config pipeline.

3. Controls + status polish:
- Better tooltips and readability in simulation controls.
- Stronger status feedback for run/pause/stop and live state labels.

4. Dashboard table polish:
- Improved readability/selection behavior and safer sorting behavior.

## 4) Research runner status (current)
`research_runner.py` supports:
- `sf-duty`
- `routing-energy`
- `node-scalability`
- `fading-comparison`
- `all` (runs all studies sequentially)

## 5) Validation status (current report)
`VALIDATION_REPORT.md` latest summary:
- Overall: `FAIL (13/21 checks)`
- Pass: Path Loss Sanity, PDR Sanity
- Fail: Semtech Airtime match, Energy Lifetime targets

Iska matlab simulator functional hai, lekin calibration/refinement ka kaam abhi pending hai for airtime and energy benchmark alignment.

## 6) Quick run commands
1. GUI
```bash
python main.py
```

2. Run all research studies (quick smoke style)
```bash
python research_runner.py --study all --replicates 1 --duration-sec 120
```

3. Run validation suite
```bash
python validation/validate_all.py
```

4. Run tests
```bash
python -m pytest -q
```

## 7) Output locations
- `results.json` and timestamped `results_*.json/.csv` from GUI runs.
- `research_results/study_*/` with `*_runs.csv`, `*_summary.json`, `*_full.json`.
- `VALIDATION_REPORT.md` for validation snapshot.

## 8) One-line practical description
"Simulator2 ab GUI + research + validation tino modes me working hai, jahan topology simulation ke saath reproducible studies aur measurable model-quality checks dono available hain."