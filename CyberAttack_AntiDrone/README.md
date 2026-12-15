# Offline Cyberattack-Based Anti-Drone Simulation (CCY4301)

An offline, deterministic Cyber-Physical Systems (CPS) simulation demonstrating how synthetic cyberattack effects impact a modeled unauthorized UAV approaching a simulated restricted industrial facility, paired with anomaly detection, rule-based decision recording, safety monitoring, and baseline-versus-attack mission disruption evaluation.

> **Safety & Academic Boundary:** All behaviors, telemetry mutations, and results are strictly offline software simulations. No real UAV, radio link, GNSS receiver, or third-party system is connected, transmitted to, or controlled.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Running the Simulation

- **Interactive GUI Dashboard (2D + Graphs):**
  ```powershell
  .\.venv\Scripts\python.exe main.py
  ```
  (Or double-click `run_app.bat` on Windows. You can also launch the 3D simulator from the **3D Map Simulator** sidebar button.)

- **Standalone 3D Tactical Map Interface:**
  ```powershell
  .\.venv\Scripts\python.exe main_3d.py
  ```
  (Or double-click `run_3d_app.bat` on Windows.)
  Provides an interactive 3D airspace & industrial facility map with a 3D quadcopter, reported ghost drone & attack visuals, camera presets (`Orbit`, `Follow UAV`, `Facility`, `Top`, `Side`), and full simulation, scenario, telemetry, baseline-comparison, and CSV logging controls.

- **Live Demo Flow in the GUI:**
  1. Keep `SCENARIO = Baseline` and click **START** to record the no-attack reference flight from `(10, 10)` to `(90, 90)`.
  2. When completed, click **RESET** (this stores `Baseline` for comparison).
  3. Choose an attack scenario (e.g., `GPS Spoofing` or `Communication Delay`), click **START** (or **ACTIVATE ATTACK** mid-flight, then **END ATTACK** after ~15 s).
  4. Inspect the live **Actual / Reported** telemetry, **Graphs / Map**, **Timeline**, **Metrics** (including baseline-deadline disruption verdict), **COMPARE RUNS**, and **SAFETY & LIMITS**.

- **Reproducible Paired Experiments & PNG Figures:**
  ```powershell
  .\.venv\Scripts\python.exe -m analytics.experiment_runner --figures-directory docs/figures
  ```
  Exports timestamped `experiment_trials_*.csv`, `experiment_samples_*.csv`, `experiment_timeline_*.csv`, and `experiment_summary_*.csv` into `logs/experiments/` plus PNG figures into `docs/figures/`.

- **Unit Tests:**
  ```powershell
  .\.venv\Scripts\python.exe -m unittest discover -s tests -v
  ```

## Project Structure

- `config.py` — Scenario boundaries, protected zone `(70, 70)–(100, 100)`, speed/altitude limits, and detection thresholds.
- `simulation/` — `UAV`, `FlightController`, and `SimulationEngine` kinematic model.
- `attacks/` — Allowlisted synthetic effects (`GPS Spoofing`, `Communication Delay`, `Replay Attack`, `Signal Jamming`, `Altitude Spoofing`, `Man-in-the-Middle`).
- `security/` — `AnomalyDetector`, `DecisionEngine`, and `SafetyMonitor`.
- `analytics/` — `MetricsCollector`, `SimulationGraphs`, and `ExperimentRunner`.
- `dashboard/` — `ModernAntiDroneApp` (2D/Graphs dashboard) and `AntiDrone3DApp` + `Map3DView` (3D tactical map interface).
- `logs/` — Runtime simulation CSV logs and reproducible experiment exports.
- `PROJECT_CASE_STUDY.md` — Full CPS technical case study, Mermaid diagrams, results, and safety discussion.
- `PRESENTATION_OUTLINE.md` — 12-minute slide-by-slide presentation and live demonstration guide.
