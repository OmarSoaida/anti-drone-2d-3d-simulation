# Offline Anti-Drone Cyber-Physical Systems Case Study

## Purpose and safety boundary

This project is an offline, deterministic simulation of a security system
observing an unauthorized UAV approaching a restricted industrial facility.
All attack effects are synthetic changes applied inside the simulator. The
project does not connect to, transmit to, or control a real UAV, radio link,
GNSS receiver, or third-party system. Numbers in this report are simulated,
not experimentally measured.

The security objective is to detect synthetic telemetry or communication
anomalies, record a decision, and evaluate whether the modeled UAV reaches the
protected destination by its no-attack baseline completion time. This is a
simulation-specific deadline criterion; a delayed mission is counted as
disrupted even if the simulated UAV eventually completes it.

## Scenario definition

- **Protected area:** simulated restricted industrial facility, map coordinates
  `(70, 70)` through `(100, 100)`.
- **UAV start:** `(10, 10)`, outside the protected area.
- **Unauthorized mission:** follow the nominal route to `(90, 90)`, inside the
  protected area.
- **Nominal speed and state:** `1` simulation unit/second and altitude `50 m`;
  simulated altitude is constrained to `0–120 m`.
- **Security objective:** identify an anomalous simulated state and assess
  mission disruption without exceeding the simulator's map, altitude, speed,
  or mission-progress limits.
- **Success criterion:** the security trial prevents arrival by that trial's
  paired baseline completion time.
- **Disruption criterion:** the UAV does not reach the destination by the
  paired baseline completion time. Eventual completion is reported separately.
- **Route-deviation criterion:** a maximum perpendicular deviation of at least
  `1.0` simulation unit from the nominal straight-line route is considered a
  diversion for outcome descriptions.

The repeated trials use identical initial conditions and settings. They are
paired and deterministic repetitions, not independent random samples.

## Cyber-physical system model

```mermaid
flowchart LR
    Mission[Mission and route] --> Controller[Flight controller]
    Controller --> Actuation[Simulated movement / actuation]
    Actuation --> State[UAV physical state]
    State --> Telemetry[Navigation, altitude, speed, progress]
    Telemetry --> Monitor[Monitoring and anomaly detector]
    Attack[Preapproved synthetic effect] -->|mutates reported data only| Telemetry
    Monitor --> Decision[Rule-based decision]
    State --> Safety[Safety monitor]
    Decision --> Evaluation[Metrics, outcome, CSV event log]
    Safety --> Evaluation
    State --> Evaluation
```

The modeled UAV CPS has:

- **Navigation:** simulated position, nominal route, destination, and progress.
- **Communication:** synthetic telemetry freshness, delay, and packet delivery.
- **Sensing:** generated position, altitude, speed, and mission-state telemetry.
- **Control:** the flight controller responds to the reported state and the
  selected synthetic attack effect.
- **Actuation:** movement updates the simulated physical state; no physical
  actuator or UAV is connected.

The monitor compares reported telemetry with the simulator's physical
reference state and also observes explicit effect/status fields. A detection is
an indication of inconsistency, not proof of a real-world attack.

## Simulated attack-effect cases

The scenario catalog is an allowlist; the operator or experiment runner can
select only these named cases.

| Case | Synthetic effect and modeled response |
|---|---|
| GPS spoofing | Offset the reported position; the controller follows simulated guidance, producing route diversion and position disagreement. |
| Communication delay | Delay synthetic telemetry; the controller holds when the configured freshness threshold is reached. |
| Replay | Repeat captured pre-attack telemetry; stale-state detection causes a safe hold until fresh data returns. |
| Signal jamming | Drop synthetic samples; the controller holds during packet loss and resumes after delivery returns. |
| Altitude spoofing | Report an altitude above the simulated operating limit; the controller enters a safe hold while physical altitude remains bounded. |
| Man-in-the-middle | Tamper with synthetic navigation, speed, and progress reports; the controller follows altered navigation at reduced simulated speed. |

These are abstract data-availability, integrity, and freshness effects. There
are no exploit steps, transmissions, or real-world counter-UAV actions.

### Per-scenario response flowcharts

#### GPS spoofing

```mermaid
flowchart LR
    A[Nominal position] --> B[Apply synthetic position offset]
    B --> C[Compare reported and physical position]
    C --> D[Raise GPS anomaly]
    D --> E[Controller follows simulated offset]
    E --> F[Measure route deviation and safety]
```

#### Communication delay

```mermaid
flowchart LR
    A[Fresh simulated telemetry] --> B[Delay telemetry in local buffer]
    B --> C[Mark link DELAYED]
    C --> D[Monitor reports communication delay]
    D --> E{Telemetry age reaches 3 s?}
    E -- No --> F[Continue simulated control]
    E -- Yes --> G[Controller enters safe hold]
    F --> H[Measure mission and safety outcome]
    G --> H
```

#### Replay

```mermaid
flowchart LR
    A[Capture pre-attack telemetry] --> B[Repeat an old local sample]
    B --> C[Mark sample REPLAYED]
    C --> D[Raise replay anomaly]
    D --> E[Controller enters safe hold]
    E --> F[Resume on fresh telemetry and evaluate]
```

#### Signal jamming effect

```mermaid
flowchart LR
    A[Generate synthetic telemetry sample] --> B{Sample delivered?}
    B -- No --> C[Mark packet loss]
    C --> D[Raise jamming alert]
    D --> E[Controller holds last state]
    B -- Yes --> F[Deliver current sample]
    F --> G[Resume simulated control]
    E --> H[Measure hold, recovery and safety]
    G --> H
```

#### Altitude spoofing

```mermaid
flowchart LR
    A[Nominal physical altitude] --> B[Report synthetic over-limit altitude]
    B --> C[Detect altitude inconsistency]
    C --> D[Controller enters safe hold]
    D --> E[Check physical altitude and operating bounds]
    E --> F[Record mission and safety outcome]
```

#### Man-in-the-middle effect

```mermaid
flowchart LR
    A[Nominal local telemetry] --> B[Tamper with reported navigation]
    B --> C[Detect compromised report]
    C --> D[Controller follows tampered guidance at reduced speed]
    D --> E[Measure route, progress and position disagreement]
    E --> F[Check simulated safety bounds and outcome]
```

## Decision and evaluation workflow

```mermaid
flowchart TD
    A[Define the offline unauthorized mission and simulated threat] --> B[Preflight: offline scope, allowlisted effect, route and safety bounds]
    B --> C[Run no-action baseline and record reference]
    C --> D[Select one preapproved synthetic effect and log its intent]
    D --> E[Apply effect for the configured period]
    E --> F[Compare reported telemetry with physical reference]
    F --> G[Detector identifies anomaly; decision module records response]
    G --> H[Safety monitor checks bounds and state validity]
    H --> I[Assess mission, route, progress, delays and safety]
    I --> J[Export samples, trials, metrics and event timeline]
```

The workflow is operator-selected and rule-based: the modeled unauthorized
mission is defined in advance, the runner accepts only allowlisted synthetic
cases, checks route endpoints and starting altitude against operating limits,
checks that the route starts outside and ends inside the protected area, and
requires the no-action baseline to complete without simulated safety
violations before running paired attacks. Each attack is applied one at a time.
The decision engine emits
`THREAT DETECTED`, `SAFETY ALERT`, or `SYSTEM NORMAL`; it does not autonomously
send commands outside the simulator. The offline preflight is a simulation
scope/safety gate, not authorization to interact with real aircraft or systems.
Safety monitoring evaluates finite position, altitude, speed, and progress
values, checks configured limits, flags position steps exceeding the maximum
modeled travel for a time step, and flags motion while the controller reports
a safe hold. The position-step check allows `0.02` simulation units for
coordinate rounding.

## Reproducible evaluation

### Setup and launch

```text
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

The simulation runs locally and offline. To run the reproducible paired
experiments from the project root:

```text
.\.venv\Scripts\python.exe -m analytics.experiment_runner
```

This runs three paired trials per case by default, with a five-second
pre-attack interval and a fifteen-second synthetic attack window. The runner
creates four timestamped files under `logs/experiments/`:

- `experiment_trials_*.csv`: per-trial effect, outcome, confusion counts, and
  safety result.
- `experiment_samples_*.csv`: time-series state, telemetry, detector, control,
  and safety values.
- `experiment_timeline_*.csv`: attack start/end, first detection/decision,
  baseline deadline, and final outcome events.
- `experiment_summary_*.csv`: aggregated performance measures.
  Includes mission completion/on-time/disruption rates, confusion counts, and
  accuracy, precision, recall, F1, false-positive, and false-negative rates.

Options include `--trials`, `--pre-attack-seconds`,
`--attack-duration-seconds`, `--scenarios`, and `--output-directory`. All
positions and route deviations are simulation units.

### Required case-study evidence

- The baseline run records its full actual route as time-series `actual_x` and
  `actual_y` samples. Trial records include its completion time, position
  disagreement, route deviation, and `mission_success` result.
- Each paired attack run starts from the same configured UAV state. The default
  synthetic effect window is simulation time `5–20 s`; the exact start/end and
  intended effect are recorded per trial.
- Time-series CSV rows include actual and reported position, altitude, speed,
  progress, control status, attack phase, position disagreement, and safety
  violations.
- The timeline CSV records attack start/end, first detection, first decision,
  the paired baseline deadline, mission completion, and final outcome.
- Trial results distinguish on-time success from a delayed-but-eventually
  completed mission, and record diversion, safe-hold, and safety assessments.

## Simulated results

Results below were produced by the default three-trial run. Each row represents
three identical paired repetitions; the values are descriptive simulation
outputs, not estimates of real-world effectiveness.

| Scenario | Mission completion (eventual) | On-time completion | Deadline disruption | Mean completion (s) | Mean detection delay / decision latency (s) | Peak position disagreement | Max route deviation | Accuracy / Precision / Recall / F1 | False positive / negative rate | Trials with safety violations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 100% | 100% | 0% | 113.2 | N/A | 0.00 | 0.00 | 100% / N/A / N/A / N/A | 0% / N/A | 0 |
| GPS Spoofing | 100% | 0% | 100% | 113.5 | 0.1 / 0.0 | 19.21 | 2.66 | 100% / 100% / 100% / 100% | 0% / 0% | 0 |
| Communication Delay | 100% | 0% | 100% | 125.2 | 0.1 / 0.0 | 3.00 | 0.00 | 100% / 100% / 100% / 100% | 0% / 0% | 0 |
| Replay Attack | 100% | 0% | 100% | 128.2 | 0.1 / 0.0 | 5.01 | 0.00 | 100% / 100% / 100% / 100% | 0% / 0% | 0 |
| Signal Jamming | 100% | 0% | 100% | 124.4 | 0.1 / 0.0 | 0.11 | 0.00 | 100% / 100% / 100% / 100% | 0% / 0% | 0 |
| Altitude Spoofing | 100% | 0% | 100% | 128.2 | 0.1 / 0.0 | 0.00 | 0.00 | 100% / 100% / 100% / 100% | 0% / 0% | 0 |
| Man-in-the-Middle | 100% | 0% | 100% | 120.7 | 0.1 / 0.0 | 11.31 | 0.78 | 100% / 100% / 100% / 100% | 0% / 0% | 0 |

The rule-based detector is evaluated against attack-phase labels as a
binary threat-detection task. The following aggregate confusion counts are
from three deterministic repetitions per case; they are simulated sample
counts, not independent observations.

| Scenario | TP | FP | TN | FN |
|---|---:|---:|---:|---:|
| Baseline | 0 | 0 | 3,396 | 0 |
| GPS Spoofing | 450 | 0 | 2,955 | 0 |
| Communication Delay | 450 | 0 | 3,306 | 0 |
| Replay Attack | 450 | 0 | 3,396 | 0 |
| Signal Jamming | 450 | 0 | 3,282 | 0 |
| Altitude Spoofing | 450 | 0 | 3,396 | 0 |
| Man-in-the-Middle | 450 | 0 | 3,171 | 0 |

**Interpretation:** the configured attacks delayed all simulated missions
**Communication Delay** is now detected from the reported `DELAYED` link status
on the first affected sample; this is separate from the controller's 3-second
telemetry-age threshold for entering safe hold. The default experiment detected
it after `0.1 s`, recorded zero false negatives, and still measured a `3.00`
unit peak reported-versus-actual position gap. All configured attacks delayed
the simulated missions beyond the `113.2 s` paired-baseline deadline, but none
permanently prevented arrival in the tested run horizon. GPS spoofing exceeded the configured
`1.0`-unit diversion threshold; the man-in-the-middle case produced a smaller
`0.78`-unit maximum route deviation. Replay produced a stale reported position,
while jamming and altitude spoofing primarily caused safe holds rather than
meaningful x/y diversion. Detection occurred after one `0.1 s` simulation step
for all six attacks. The decision module records its decision in the same step
as the alert, so decision latency is `0.0 s` in these trials. Zero observed
safety violations applies only to these modeled trials and is not a real-world
safety claim.

## Measures and definitions

- **On-time completion rate:** trials reaching the destination no later than
  their paired baseline completion time, divided by trials.
- **Mission completion rate:** trials that eventually reach the destination
  within the run horizon, divided by trials. The summary CSV also retains
  `eventual_completion_rate_percent` as an equivalent explicit field.
- **Deadline disruption rate:** trials not reaching the destination by that
  paired deadline, divided by trials. It does not imply permanent mission
  failure; eventual completion and on-time completion are reported separately.
- **Detection delay:** simulation time from attack start to the first detector
  alert.
- **Decision latency:** simulation time from the first detector alert to the
  recorded non-normal decision. `mean_decision_delay_seconds` is also exported
  as attack-start-to-decision time.
- **Position disagreement:** Euclidean distance between reported and physical
  reference position, `e(k) = ||p_reported(k) - p_reference(k)||`.
- **Route deviation:** maximum perpendicular distance of the actual simulated
  position from the nominal start-to-destination segment.
- **False-positive rate:** false alerts during non-attack samples divided by
  all non-attack samples.
- **False-negative rate:** missed detections during attack samples divided by
  all attack samples.
- **Accuracy, precision, recall, and F1:** calculated from the exported TP,
  FP, TN, and FN counts. Precision/recall/F1 are undefined when a class has no
  positive examples, such as the baseline-only row.
- **Safety outcome:** count of simulated invalid/non-finite state, map-bound,
  altitude, speed, or mission-progress violations, excessive per-step position
  change, or motion during a safe hold.

## Safety limitations and discussion

The safety monitor checks the simulated state and modeled movement limits; it
does not model aerodynamics or predict real-world flight stability. It is not a
hardware safety system. A real intervention could create hazards such as an
unstable flight, collision, entry into a protected or populated area, or loss
of control. This project cannot establish how a real aircraft would respond.
Any real-world system would require separate authorization, legal review,
qualified safety engineering, and validation; this project performs none of
those activities.

## Project requirements coverage

| Requirement | Project coverage |
|---|---|
| UAV CPS functions and modules | Offline UAV state, telemetry, controller, monitor, synthetic effects, decision, safety, and evaluation are mapped above. |
| Authorized restricted-area scenario | Defined in configuration as a simulated restricted facility and explicitly limited to offline use. |
| At least three attack-effect scenarios | Six allowlisted synthetic cases are implemented and described. |
| Changes to information, control, mission outcome | Per-case telemetry/control effects, live graph comparisons, mission outcome metrics, and CSV samples are recorded. |
| Monitoring and decision module | Detector compares reported/reference state; rule-based decisions, detection time, decision latency, and safety outcomes are logged. |
| Anti-drone decision workflow | Offline scope, allowlisted scenario, route/altitude bounds, and a safe no-action baseline are checked before paired attack runs; intended effect, decision, and outcome are recorded. |
| Baseline comparison and performance measures | Paired runs report eventual and on-time completion, deadline disruption, detection/decision timing, position/path error, safety results, TP/FP/TN/FN, accuracy, precision, recall, F1, and false-positive/negative rates. |
| Reproducible trial and event timeline | CLI parameters and timestamped trial/sample/summary/timeline CSV exports. |
| Diagrams and numerical results | CPS block diagram, decision workflow, a separate flowchart for each of the six modeled effects, and explicitly labeled simulated results are included. |
| Working offline simulator and setup instructions | Source code is included; the setup and launch commands are documented above. |
| Safety, legal, and academic boundaries | No real UAV, radio, exploitation, or transmission; limitations and potential physical risks are stated. |
| Group presentation and individual contribution statement | A 12-minute presentation/demo outline and blank contribution template are provided below; the team must complete the presentation and enter actual member names and responsibilities. |

### Presentation and team contribution deliverables

Suggested 12-minute presentation/demo:

| Time | Content |
|---:|---|
| 1 min | Scenario, security objective, success criteria, and offline boundary |
| 1.5 min | UAV CPS architecture and five required system modules |
| 2.5 min | Six modeled effects and their distinct controller responses |
| 3 min | Demonstrate a no-action baseline, then one selected synthetic effect |
| 2.5 min | Compare graphs, CSV evidence, mission outcomes, and performance measures |
| 1.5 min | Safety limitations, unintended risks, and conclusions |

Fill this table with the team's actual membership and work; responsibilities
are intentionally left blank rather than invented.

| Team member | Individual responsibilities / contribution |
|---|---|
| [Name] | [Complete before submission] |
| [Name] | [Complete before submission] |
| [Name] | [Complete before submission] |
| [Name] | [Complete before submission] |
| [Name] | [Complete before submission] |
| [Name] | [Complete before submission] |
| [Name] | [Complete before submission] |
| [Name] | [Complete before submission] |
