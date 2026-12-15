from collections import deque
from datetime import datetime
import math
import time
import tkinter as tk
from tkinter import ttk, messagebox

import config
from analytics.graphs import SimulationGraphs
from analytics.metrics import MetricsCollector
from attacks.scenario_catalog import (
    ATTACK_INTENDED_EFFECTS,
    ATTACK_SCENARIOS,
    STATEFUL_ATTACK_TYPES,
    create_attack_scenarios,
)
from dashboard.map_3d_view import Map3DView
from logs.csv_logger import CSVLogger
from security.decision_engine import DecisionEngine
from security.detector import AnomalyDetector
from security.safety import SafetyMonitor
from simulation.engine import SimulationEngine


COLORS = {
    "bg": "#08111f",
    "panel": "#0d1b2d",
    "panel2": "#111f33",
    "line": "#20324a",
    "text": "#edf5ff",
    "muted": "#859ab2",
    "blue": "#58a6ff",
    "cyan": "#41d4f5",
    "green": "#42d392",
    "amber": "#f5bd62",
    "red": "#ff6b78",
    "violet": "#a78bfa",
}


class AntiDrone3DApp:
    """Dedicated 3D Tactical Map simulator with its own command interface."""

    MAX_TRAIL_POINTS = 700

    def __init__(self, root, on_close=None):
        self.root = root
        self.on_close = on_close
        self.is_toplevel = isinstance(root, tk.Toplevel)

        self.root.title(f"{config.APP_TITLE} — 3D Tactical Map")
        self.root.geometry("1460x880")
        self.root.minsize(1180, 720)
        self.root.configure(bg=COLORS["bg"])

        self.engine = SimulationEngine()
        self.attacks = create_attack_scenarios()
        self.active_attack = None
        self.active_attack_started_at = None
        self.detector = AnomalyDetector()
        self.safety = SafetyMonitor()
        self.decision = DecisionEngine()
        self.metrics = MetricsCollector()
        self.logger = None

        self.run_started = False
        self.run_had_attack = False
        self.comparison_saved = False
        self.baseline_samples = None
        self.attacked_samples = None

        self.actual_trail = deque(maxlen=self.MAX_TRAIL_POINTS)
        self.reported_trail = deque(maxlen=self.MAX_TRAIL_POINTS)
        self.last_event = None
        self.zone_breach_logged = False
        self.playback_speed = 1
        self.last_telemetry_ui_update = 0.0

        self._sim_after_id = None
        self._anim_after_id = None
        self._clock_after_id = None
        self._closed = False

        self.build_interface()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._update_clock()
        self._tick_simulation()
        self._tick_animation()

    def build_interface(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Dark3D.TCombobox",
            fieldbackground=COLORS["panel2"],
            background=COLORS["panel2"],
            foreground=COLORS["text"],
            bordercolor=COLORS["line"],
            arrowcolor=COLORS["muted"],
            padding=6,
            font=("Segoe UI", 9),
        )

        # Header
        header = tk.Frame(self.root, bg="#0d1928", height=60)
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        brand = tk.Frame(header, bg="#0d1928")
        brand.pack(side=tk.LEFT, padx=18)
        tk.Label(
            brand, text="AERO", bg="#0d1928", fg=COLORS["blue"],
            font=("Segoe UI", 16, "bold"),
        ).pack(side=tk.LEFT)
        tk.Label(
            brand, text="SCOPE", bg="#0d1928", fg=COLORS["text"],
            font=("Segoe UI", 16, "bold"),
        ).pack(side=tk.LEFT)
        tk.Label(
            brand, text="3D TACTICAL MAP", bg="#17324d", fg=COLORS["cyan"],
            font=("Segoe UI", 8, "bold"), padx=8, pady=3,
        ).pack(side=tk.LEFT, padx=(10, 8))
        tk.Label(
            brand, text=config.SCENARIO_SCOPE, bg="#0d1928", fg=COLORS["muted"],
            font=("Segoe UI", 8),
        ).pack(side=tk.LEFT)

        self.clock_label = tk.Label(
            header, bg="#0d1928", fg=COLORS["muted"], font=("Consolas", 9)
        )
        self.clock_label.pack(side=tk.RIGHT, padx=16)

        self.sim_time_label = tk.Label(
            header, text="T+ 00:00.0", bg="#111f33", fg=COLORS["cyan"],
            font=("Consolas", 9, "bold"), padx=10, pady=5,
        )
        self.sim_time_label.pack(side=tk.RIGHT, padx=6)

        self.threat_label = tk.Label(
            header, text="● NORMAL", bg="#10243a", fg=COLORS["green"],
            font=("Segoe UI", 9, "bold"), padx=11, pady=5,
        )
        self.threat_label.pack(side=tk.RIGHT, padx=6)

        self.zone_label = tk.Label(
            header, text="PERIMETER CLEAR", bg="#111f33", fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"), padx=10, pady=5,
        )
        self.zone_label.pack(side=tk.RIGHT, padx=6)

        # Main workspace split: 3D Map left, Tactical Controls right
        body = tk.Frame(self.root, bg=COLORS["bg"])
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0)
        body.grid_rowconfigure(0, weight=1)

        map_card = tk.LabelFrame(
            body, text="  3D AIRSPACE & FACILITY VIEWPORT  ",
            bg=COLORS["panel"], fg=COLORS["muted"], bd=0, relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        map_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        map_host = tk.Frame(map_card, bg="#07111f")
        map_host.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.map_3d = Map3DView(map_host)

        sidebar = tk.Frame(body, bg=COLORS["bg"], width=420)
        sidebar.grid(row=0, column=1, sticky="nsew")
        sidebar.pack_propagate(False)

        self._build_mission_card(sidebar)
        self._build_scenario_card(sidebar)
        self._build_telemetry_card(sidebar)
        self._build_log_and_analytics_card(sidebar)

    def _make_card(self, parent, title, expand=False):
        card = tk.LabelFrame(
            parent, text=f"  {title}  ", bg=COLORS["panel"],
            fg=COLORS["muted"], bd=0, relief="flat",
            font=("Segoe UI", 8, "bold"),
        )
        card.pack(fill=tk.BOTH if expand else tk.X, expand=expand, pady=(0, 8))
        return card

    def _build_mission_card(self, parent):
        card = self._make_card(parent, "MISSION & PLAYBACK")

        top = tk.Frame(card, bg=COLORS["panel"])
        top.pack(fill=tk.X, padx=10, pady=(4, 4))

        self.progress_value = tk.Label(
            top, text="0.0%", bg=COLORS["panel"], fg=COLORS["blue"],
            font=("Segoe UI", 22, "bold"), width=6, anchor="w",
        )
        self.progress_value.pack(side=tk.LEFT)

        info = tk.Frame(top, bg=COLORS["panel"])
        info.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
        self.mission_status = tk.Label(
            info, text="READY", bg=COLORS["panel"], fg=COLORS["text"],
            font=("Segoe UI", 10, "bold"), anchor="w",
        )
        self.mission_status.pack(fill=tk.X)
        self.control_status_label = tk.Label(
            info, text="Control: NOMINAL", bg=COLORS["panel"],
            fg=COLORS["green"], font=("Segoe UI", 8, "bold"), anchor="w",
        )
        self.control_status_label.pack(fill=tk.X)

        self.baseline_badge = tk.Label(
            top, text="No baseline", bg=COLORS["panel2"], fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"), padx=8, pady=4,
        )
        self.baseline_badge.pack(side=tk.RIGHT, anchor="n")

        self.assessment_label = tk.Label(
            card, text="Assessment: Run Baseline then Reset for deadline check",
            bg=COLORS["panel"], fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"), anchor="w", wraplength=390, justify=tk.LEFT,
        )
        self.assessment_label.pack(fill=tk.X, padx=10, pady=(0, 6))

        controls = tk.Frame(card, bg=COLORS["panel"])
        controls.pack(fill=tk.X, padx=10, pady=(0, 6))
        self._button(controls, "START", self.start_simulation, "#176f62").pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 3)
        )
        self._button(controls, "STOP", self.stop_simulation, "#8d6326").pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=3
        )
        self._button(controls, "RESET", self.reset_simulation, "#31445a").pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(3, 0)
        )

        speed_row = tk.Frame(card, bg=COLORS["panel"])
        speed_row.pack(fill=tk.X, padx=10, pady=(0, 8))
        tk.Label(
            speed_row, text="PLAYBACK", bg=COLORS["panel"], fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT)
        self.speed_buttons = {}
        for mult in (1, 2, 5, 10):
            btn = tk.Button(
                speed_row, text=f"{mult}x", bd=0, padx=8, pady=2, cursor="hand2",
                font=("Segoe UI", 8, "bold"),
                bg="#17324d" if mult == self.playback_speed else COLORS["panel2"],
                fg="#87c9ff" if mult == self.playback_speed else COLORS["muted"],
                activebackground="#1d4468", activeforeground="white",
                command=lambda m=mult: self.set_playback_speed(m),
            )
            btn.pack(side=tk.LEFT, padx=3)
            self.speed_buttons[mult] = btn

        self.samples_label = tk.Label(
            speed_row, text="0 samples", bg=COLORS["panel"], fg=COLORS["muted"],
            font=("Segoe UI", 8),
        )
        self.samples_label.pack(side=tk.RIGHT)

    def _build_scenario_card(self, parent):
        card = self._make_card(parent, "CYBERATTACK SCENARIO")

        row = tk.Frame(card, bg=COLORS["panel"])
        row.pack(fill=tk.X, padx=10, pady=(4, 6))
        tk.Label(
            row, text="SCENARIO", bg=COLORS["panel"], fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT)
        self.attack_selection = tk.StringVar(value="Baseline")
        menu = ttk.Combobox(
            row, textvariable=self.attack_selection, style="Dark3D.TCombobox",
            values=["Baseline"] + list(ATTACK_SCENARIOS),
            state="readonly", width=24,
        )
        menu.pack(side=tk.RIGHT)
        menu.bind("<<ComboboxSelected>>", self.preview_attack)

        self.attack_toggle_button = self._button(
            card, "ACTIVATE ATTACK", self.toggle_attack, COLORS["red"]
        )
        self.attack_toggle_button.pack(fill=tk.X, padx=10, pady=(0, 5))

        self.scenario_effect_label = tk.Label(
            card,
            text="Baseline: nominal straight-line flight at 50 m altitude.",
            bg=COLORS["panel"], fg=COLORS["muted"],
            font=("Segoe UI", 8), wraplength=390, justify=tk.LEFT, anchor="w",
        )
        self.scenario_effect_label.pack(fill=tk.X, padx=10, pady=(0, 8))

    def _build_telemetry_card(self, parent):
        card = self._make_card(parent, "ACTUAL vs REPORTED TELEMETRY")

        table = tk.Frame(card, bg=COLORS["panel"])
        table.pack(fill=tk.X, padx=10, pady=(2, 8))
        table.grid_columnconfigure(0, weight=1)
        table.grid_columnconfigure(1, weight=1)
        table.grid_columnconfigure(2, weight=1)

        for col, title in enumerate(("CHANNEL", "ACTUAL", "REPORTED")):
            tk.Label(
                table, text=title, bg=COLORS["panel2"], fg=COLORS["muted"],
                font=("Segoe UI", 7, "bold"), anchor="w", padx=6, pady=3,
            ).grid(row=0, column=col, sticky="ew", padx=1, pady=(0, 2))

        self.telemetry_cells = {}
        rows = (
            ("position", "Position (X, Y)"),
            ("altitude", "Altitude (m)"),
            ("speed", "Speed (u/s)"),
            ("progress", "Progress (%)"),
            ("discrepancy", "Gap / Route Dev"),
            ("link", "Status / Flags"),
        )
        for idx, (key, label_text) in enumerate(rows, start=1):
            tk.Label(
                table, text=label_text, bg=COLORS["panel"], fg=COLORS["muted"],
                font=("Segoe UI", 8, "bold"), anchor="w", padx=4, pady=2,
            ).grid(row=idx, column=0, sticky="w")
            act_lbl = tk.Label(
                table, text="--", bg=COLORS["panel"], fg=COLORS["cyan"],
                font=("Consolas", 8, "bold"), anchor="w", padx=4, pady=2,
            )
            act_lbl.grid(row=idx, column=1, sticky="w")
            rep_lbl = tk.Label(
                table, text="--", bg=COLORS["panel"], fg=COLORS["text"],
                font=("Consolas", 8, "bold"), anchor="w", padx=4, pady=2,
            )
            rep_lbl.grid(row=idx, column=2, sticky="w")
            self.telemetry_cells[key] = (act_lbl, rep_lbl)

    def _build_log_and_analytics_card(self, parent):
        card = self._make_card(parent, "SECURITY LOG & ANALYTICS", expand=True)

        self.alert_box = tk.Text(
            card, height=5, state=tk.DISABLED, wrap="word",
            bg="#091525", fg="#b8c7d9", bd=0, padx=8, pady=6,
            font=("Consolas", 8),
        )
        self.alert_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(4, 6))

        row1 = tk.Frame(card, bg=COLORS["panel"])
        row1.pack(fill=tk.X, padx=10, pady=(0, 4))
        for text, cmd in (
            ("Metrics", self.show_metrics),
            ("Compare Runs", self.show_comparison_graph),
            ("Safety & Limits", self.show_safety_and_limitations),
        ):
            self._button(row1, text, cmd, COLORS["panel2"]).pack(
                side=tk.LEFT, expand=True, fill=tk.X, padx=1
            )

        row2 = tk.Frame(card, bg=COLORS["panel"])
        row2.pack(fill=tk.X, padx=10, pady=(0, 8))
        for text, cmd in (
            ("Path", self.show_path_graph),
            ("Deviation", self.show_deviation_graph),
            ("Progress", self.show_progress_graph),
            ("Timeline", self.show_timeline_graph),
        ):
            self._button(row2, text, cmd, COLORS["panel2"]).pack(
                side=tk.LEFT, expand=True, fill=tk.X, padx=1
            )

    @staticmethod
    def _button(parent, text, command, color):
        btn = tk.Button(
            parent, text=text, command=command, bg=color, fg="white",
            activebackground="#4c6b8a", activeforeground="white", bd=0,
            cursor="hand2", pady=6, font=("Segoe UI", 8, "bold"),
        )
        btn.bind("<Enter>", lambda e: btn.config(bg="#1b4a67"))
        btn.bind("<Leave>", lambda e: btn.config(bg=color))
        return btn

    def set_playback_speed(self, multiplier):
        self.playback_speed = multiplier
        for mult, btn in self.speed_buttons.items():
            active = mult == multiplier
            btn.config(
                bg="#17324d" if active else COLORS["panel2"],
                fg="#87c9ff" if active else COLORS["muted"],
            )

    def configure_attack(self):
        selected = self.attack_selection.get()
        for attack in self.attacks.values():
            attack.deactivate()
        self.active_attack = None if selected == "Baseline" else selected
        if self.active_attack:
            if self.active_attack == "Replay Attack":
                replay = self.attacks[self.active_attack]
                if not replay.history:
                    replay.capture(self.engine.uav.get_telemetry())
            self.attacks[self.active_attack].activate()

    def start_simulation(self):
        if self.engine.uav.status == "Mission Completed":
            messagebox.showinfo(
                "3D Simulation",
                "Mission completed. Press RESET to start a new run.",
                parent=self.root,
            )
            return
        if not self.run_started:
            self.configure_attack()
            self.active_attack_started_at = (
                self.engine.elapsed_time if self.active_attack else None
            )
            self.run_had_attack = self.active_attack is not None
            self.comparison_saved = False
            self.metrics.start(self.engine.elapsed_time)
            self.logger = CSVLogger(directory=config.LOG_DIRECTORY)
            self.run_started = True
            self.attack_toggle_button.config(
                text="END ATTACK" if self.active_attack else "ACTIVATE ATTACK"
            )
            self.decision.history.clear()
            self.decision.authorizations.clear()
            self.last_event = None
            self.zone_breach_logged = False

            initial = self.engine.uav.get_telemetry()
            if not self.actual_trail:
                self.actual_trail.append(
                    (initial["x"], initial["y"], initial["altitude"], bool(self.active_attack))
                )
                self.reported_trail.append(
                    (initial["x"], initial["y"], initial["altitude"])
                )

            threat_info = self.decision.identify_threat(initial)
            self.add_alert("New 3D operation started: " + self.attack_selection.get())
            self.add_alert(f"THREAT ID ({threat_info['status']}): {threat_info['details']}")
            if self.active_attack:
                auth = self.decision.authorize_action(self.active_attack, initial)
                self.add_alert(
                    "AUTH/SAFETY PRECHECK: "
                    + ("PASSED" if auth["authorized"] else "BLOCKED")
                    + f" ({auth['scope']})."
                )
                self.add_alert("Intended simulated effect: " + auth["intended_effect"])
            else:
                self.add_alert("AUTH/SAFETY PRECHECK: Baseline reference bounds verified.")

        if self.engine.start():
            self.mission_status.config(text="FLYING", fg=COLORS["cyan"])

    def stop_simulation(self):
        self.engine.stop()
        actual = self.engine.uav.get_telemetry()
        mission_text = actual.get("status", "Unknown").upper()
        if self.run_had_attack and actual.get("status") != "Mission Completed":
            control_status = actual.get("control_status", "")
            baseline_t = self._baseline_completion_time()
            if control_status.startswith("SAFE HOLD") or (
                baseline_t is not None and self.engine.elapsed_time > baseline_t
            ):
                mission_text = "MISSION FAILED (HELD / STOPPED)"
        self.mission_status.config(text=mission_text, fg=COLORS["amber"])
        self.control_status_label.config(
            text=f"Control: {actual.get('control_status', 'STOPPED')}",
            fg=COLORS["amber"],
        )
        self._update_assessment_banner(
            actual, MetricsCollector.is_in_protected_area(actual["x"], actual["y"])
        )
        self.map_3d.set_state(
            actual,
            reported=actual,
            active_attack=self.active_attack,
            security_status=self.threat_label.cget("text"),
            actual_trail=list(self.actual_trail),
            reported_trail=list(self.reported_trail),
        )
        self.map_3d.render()

    def toggle_attack(self):
        if not self.run_started:
            messagebox.showinfo(
                "Attack Simulation",
                "Start a simulation before toggling an attack.",
                parent=self.root,
            )
            return

        if self.active_attack:
            self.attacks[self.active_attack].deactivate()
            self.add_alert("Attack ended: " + self.active_attack)
            self.active_attack = None
            self.active_attack_started_at = None
        else:
            selected = self.attack_selection.get()
            if selected == "Baseline":
                messagebox.showinfo(
                    "Attack Simulation",
                    "Select an attack scenario before activating an attack.",
                    parent=self.root,
                )
                return
            auth = self.decision.authorize_action(
                selected, self.engine.uav.get_telemetry()
            )
            if not auth["authorized"]:
                messagebox.showwarning(
                    "Safety Precheck",
                    "UAV state is outside configured simulation safety bounds.",
                    parent=self.root,
                )
                return
            self.configure_attack()
            self.active_attack_started_at = self.engine.elapsed_time
            self.run_had_attack = True
            self.add_alert("AUTH/SAFETY PRECHECK PASSED: Approved offline counter-effect selected.")
            self.add_alert("Attack activated: " + selected)
            self.add_alert("Intended simulated effect: " + auth["intended_effect"])

        self.attack_toggle_button.config(
            text="END ATTACK" if self.active_attack else "ACTIVATE ATTACK"
        )

    def save_run_for_comparison(self):
        if not self.run_started or not self.metrics.samples or self.comparison_saved:
            return
        samples = [sample.copy() for sample in self.metrics.samples]
        if self.run_had_attack:
            self.attacked_samples = samples
        else:
            self.baseline_samples = samples
            baseline_t = self._baseline_completion_time()
            if baseline_t is not None:
                self.baseline_badge.config(
                    text=f"Baseline: {baseline_t:.1f}s", fg=COLORS["cyan"]
                )
        self.comparison_saved = True

    def reset_simulation(self):
        self.save_run_for_comparison()
        self.engine.reset()
        for attack in self.attacks.values():
            attack.deactivate()
        self.active_attack = None
        self.active_attack_started_at = None
        self.attack_toggle_button.config(text="ACTIVATE ATTACK")
        self.metrics.start(0)
        self.logger = None
        self.run_started = False
        self.run_had_attack = False
        self.comparison_saved = False
        self.last_event = None
        self.zone_breach_logged = False
        self.detector.alerts.clear()
        self.safety.reset()
        self.decision.history.clear()
        self.attack_selection.set("Baseline")
        self.scenario_effect_label.config(
            text="Baseline: nominal straight-line flight at 50 m altitude."
        )
        self.actual_trail.clear()
        self.reported_trail.clear()
        self.clear_alerts()

        self.threat_label.config(text="● NORMAL", fg=COLORS["green"], bg="#10243a")
        self.zone_label.config(text="PERIMETER CLEAR", fg=COLORS["muted"], bg="#111f33")
        self.sim_time_label.config(text="T+ 00:00.0")
        self.progress_value.config(text="0.0%")
        self.mission_status.config(text="READY", fg=COLORS["text"])
        self.control_status_label.config(text="Control: NOMINAL", fg=COLORS["green"])
        self.assessment_label.config(
            text="Assessment: Run Baseline then Reset for deadline check",
            fg=COLORS["muted"],
        )
        self.samples_label.config(text="0 samples")
        for act_lbl, rep_lbl in self.telemetry_cells.values():
            act_lbl.config(text="--", fg=COLORS["cyan"])
            rep_lbl.config(text="--", fg=COLORS["text"])

        self.map_3d.reset()

    def preview_attack(self, event=None):
        selected = self.attack_selection.get()
        if selected == "Baseline":
            self.scenario_effect_label.config(
                text="Baseline: nominal straight-line flight at 50 m altitude."
            )
            self.add_alert("Baseline scenario selected.")
        else:
            self.scenario_effect_label.config(
                text=ATTACK_INTENDED_EFFECTS.get(selected, "")
            )
            self.add_alert(f"Scenario queued: {selected}")

    def add_alert(self, message):
        self.alert_box.config(state=tk.NORMAL)
        self.alert_box.insert(tk.END, message + "\n")
        self.alert_box.see(tk.END)
        self.alert_box.config(state=tk.DISABLED)

    def clear_alerts(self):
        self.alert_box.config(state=tk.NORMAL)
        self.alert_box.delete("1.0", tk.END)
        self.alert_box.config(state=tk.DISABLED)

    def step_once(self):
        """Advance the 3D simulation by one deterministic step if running."""
        was_running = self.engine.running
        if not was_running:
            return False

        control_source = self.engine.uav.get_telemetry()
        replay = self.attacks["Replay Attack"]
        if self.active_attack != "Replay Attack":
            replay.capture(control_source)

        reported_for_control = control_source.copy()
        if self.active_attack:
            attack = self.attacks[self.active_attack]
            if isinstance(attack, STATEFUL_ATTACK_TYPES):
                reported_for_control = attack.apply(control_source, advance=True)
            else:
                reported_for_control = attack.apply(control_source)

        actual = self.engine.update(
            control_telemetry=reported_for_control,
            attack_name=self.active_attack,
        )

        reported = actual.copy()
        if self.active_attack:
            attack = self.attacks[self.active_attack]
            if isinstance(attack, STATEFUL_ATTACK_TYPES):
                reported = reported_for_control
            else:
                reported = attack.apply(actual)

        alerts = self.detector.detect(reported, actual)
        violations = self.safety.check(actual)
        security_status = self.decision.make_decision(alerts, violations)["decision"]

        self._update_security_badges(security_status, actual)
        self._update_mission_readouts(actual)

        self.actual_trail.append(
            (actual["x"], actual["y"], actual["altitude"], bool(self.active_attack))
        )
        self.reported_trail.append(
            (reported["x"], reported["y"], reported["altitude"])
        )

        self.metrics.record(
            actual_x=actual["x"],
            actual_y=actual["y"],
            reported_x=reported["x"],
            reported_y=reported["y"],
            progress=actual.get("progress", 0),
            attack_name=self.active_attack,
            alerts=alerts,
            simulation_time=self.engine.elapsed_time,
            attack_phase=self.get_attack_phase(),
            reported_progress=reported.get("progress", actual.get("progress", 0)),
            actual_telemetry=actual,
            reported_telemetry=reported,
            decision=security_status,
            violations=violations,
            attack_start_time=self.active_attack_started_at,
        )
        self.samples_label.config(text=f"{len(self.metrics.samples)} samples")

        if self.logger:
            sample = self.metrics.samples[-1]
            self.logger.log(
                telemetry=reported,
                attack=self.active_attack,
                alerts=alerts,
                violations=violations,
                decision=security_status,
                simulation_time=self.engine.elapsed_time,
                actual_x=actual["x"],
                actual_y=actual["y"],
                deviation=sample["deviation"],
                route_deviation=sample["route_deviation"],
                attack_phase=sample["attack_phase"],
                actual_telemetry=actual,
                event_metrics=sample,
            )

        now = time.monotonic()
        if (
            now - self.last_telemetry_ui_update >= 0.15
            or actual["status"] == "Mission Completed"
        ):
            self._update_telemetry_table(actual, reported, self.metrics.samples[-1])
            self.last_telemetry_ui_update = now

        self.map_3d.set_state(
            actual=actual,
            reported=reported,
            active_attack=self.active_attack,
            security_status=security_status,
            actual_trail=list(self.actual_trail),
            reported_trail=list(self.reported_trail),
            replay_frames=list(replay.history)
            if self.active_attack == "Replay Attack"
            else [],
        )

        event = (security_status, tuple(alerts), tuple(violations))
        if event != self.last_event:
            if alerts or violations:
                self.add_alert("ALERT: " + security_status)
                for item in alerts + violations:
                    self.add_alert("• " + item)
            self.last_event = event

        if actual["status"] == "Mission Completed":
            self._handle_completion(actual)
            self.map_3d.render()

        return True

    def _tick_simulation(self):
        if self._closed:
            return
        if self._sim_after_id is not None:
            try:
                self.root.after_cancel(self._sim_after_id)
            except tk.TclError:
                pass
            self._sim_after_id = None

        ran = self.step_once()
        delay_ms = (
            max(10, int(config.SIMULATION_INTERVAL / max(self.playback_speed, 1)))
            if ran
            else config.SIMULATION_INTERVAL
        )
        if not self._closed:
            self._sim_after_id = self.root.after(delay_ms, self._tick_simulation)

    def _tick_animation(self):
        if self._closed:
            return
        if self._anim_after_id is not None:
            try:
                self.root.after_cancel(self._anim_after_id)
            except tk.TclError:
                pass
            self._anim_after_id = None
        self.map_3d.step_animation(running=self.engine.running)
        interval_ms = 35 if self.engine.running else 220
        if not self._closed:
            self._anim_after_id = self.root.after(interval_ms, self._tick_animation)

    def _update_security_badges(self, security_status, actual):
        if security_status == "SYSTEM NORMAL":
            t_text, t_fg, t_bg = "● NORMAL", COLORS["green"], "#10243a"
        elif security_status == "SAFETY ALERT":
            t_text, t_fg, t_bg = "● CRITICAL", COLORS["red"], "#351925"
        else:
            t_text, t_fg, t_bg = "● ELEVATED", COLORS["amber"], "#342713"
        self.threat_label.config(text=t_text, fg=t_fg, bg=t_bg)

        in_protected = MetricsCollector.is_in_protected_area(
            actual["x"], actual["y"]
        )
        if in_protected:
            self.zone_label.config(
                text="RESTRICTED SITE BREACH", fg=COLORS["red"], bg="#351925"
            )
            if not self.zone_breach_logged:
                self.zone_breach_logged = True
                self.add_alert(
                    f"ZONE ENTRY: UAV entered {config.PROTECTED_AREA_NAME} "
                    f"at t={self.engine.elapsed_time:.1f}s."
                )
        else:
            self.zone_label.config(
                text="PERIMETER CLEAR", fg=COLORS["muted"], bg="#111f33"
            )

    def _update_mission_readouts(self, actual):
        progress = actual.get("progress", 0)
        self.progress_value.config(text=f"{progress:.1f}%")

        elapsed = self.engine.elapsed_time
        mins = int(elapsed) // 60
        secs = elapsed % 60
        self.sim_time_label.config(text=f"T+ {mins:02d}:{secs:04.1f}")

        baseline_t = self._baseline_completion_time()
        if (
            self.run_had_attack
            and baseline_t is not None
            and elapsed > baseline_t
            and actual.get("status") != "Mission Completed"
        ):
            self.mission_status.config(
                text="MISSION FAILED (DEADLINE MISSED)", fg=COLORS["amber"]
            )
        else:
            self.mission_status.config(
                text=actual.get("status", "Unknown").upper(), fg=COLORS["text"]
            )

        ctrl = actual.get("control_status", "NOMINAL")
        ctrl_col = (
            COLORS["red"] if ctrl.startswith("SAFE HOLD")
            else COLORS["amber"] if ctrl != "NOMINAL"
            else COLORS["green"]
        )
        self.control_status_label.config(text=f"Control: {ctrl}", fg=ctrl_col)
        in_protected = MetricsCollector.is_in_protected_area(
            actual["x"], actual["y"]
        )
        self._update_assessment_banner(actual, in_protected)

    def _update_telemetry_table(self, actual, reported, sample):
        ax, ay = actual.get("x", 0), actual.get("y", 0)
        rx, ry = reported.get("x", ax), reported.get("y", ay)
        pos_gap = math.hypot(rx - ax, ry - ay) > 0.05
        self.telemetry_cells["position"][0].config(text=f"({ax:.1f}, {ay:.1f})")
        self.telemetry_cells["position"][1].config(
            text=f"({rx:.1f}, {ry:.1f})",
            fg=COLORS["red"] if pos_gap else COLORS["text"],
        )

        a_alt = actual.get("altitude", 0)
        r_alt = reported.get("altitude", a_alt)
        alt_gap = abs(r_alt - a_alt) > 0.5
        self.telemetry_cells["altitude"][0].config(text=f"{a_alt:.1f} m")
        self.telemetry_cells["altitude"][1].config(
            text=f"{r_alt:.1f} m",
            fg=COLORS["red"] if alt_gap else COLORS["text"],
        )

        a_spd = actual.get("speed", 0)
        r_spd = reported.get("speed", a_spd)
        spd_gap = abs(r_spd - a_spd) > 0.05
        self.telemetry_cells["speed"][0].config(text=f"{a_spd:.2f}")
        self.telemetry_cells["speed"][1].config(
            text=f"{r_spd:.2f}",
            fg=COLORS["amber"] if spd_gap else COLORS["text"],
        )

        a_prg = actual.get("progress", 0)
        r_prg = reported.get("progress", a_prg)
        prg_gap = abs(r_prg - a_prg) > 0.5
        self.telemetry_cells["progress"][0].config(text=f"{a_prg:.1f}%")
        self.telemetry_cells["progress"][1].config(
            text=f"{r_prg:.1f}%",
            fg=COLORS["amber"] if prg_gap else COLORS["text"],
        )

        dev = sample.get("deviation", 0)
        rdev = sample.get("route_deviation", 0)
        self.telemetry_cells["discrepancy"][0].config(
            text=f"e(k) {dev:.2f}u",
            fg=COLORS["amber"] if dev > 0.1 else COLORS["cyan"],
        )
        self.telemetry_cells["discrepancy"][1].config(
            text=f"Route {rdev:.2f}u",
            fg=COLORS["amber"] if rdev >= config.ROUTE_DEVIATION_THRESHOLD else COLORS["text"],
        )

        flags = []
        for field in (
            "gps_status",
            "communication_status",
            "replay_status",
            "jamming_status",
            "altitude_status",
            "mitm_status",
        ):
            val = reported.get(field, "NORMAL")
            if val != "NORMAL":
                flags.append(val)
        if reported.get("packet_loss"):
            flags.append("PKT_LOSS")
        link_txt = ", ".join(flags) if flags else "NOMINAL"
        self.telemetry_cells["link"][0].config(
            text=actual.get("status", "Ready"), fg=COLORS["cyan"]
        )
        self.telemetry_cells["link"][1].config(
            text=link_txt[:22],
            fg=COLORS["red"] if flags else COLORS["green"],
        )

    def _handle_completion(self, actual):
        self.save_run_for_comparison()
        in_protected = MetricsCollector.is_in_protected_area(
            actual["x"], actual["y"]
        )
        if not self.run_had_attack:
            self.mission_status.config(text="BASELINE COMPLETED", fg=COLORS["cyan"])
        elif self.baseline_samples:
            assessment = MetricsCollector.assess_vs_baseline(
                self.baseline_samples, self.metrics.samples
            )
            if assessment["mission_disrupted"]:
                self.mission_status.config(
                    text="MISSION FAILED (DISRUPTED)", fg=COLORS["green"]
                )
            else:
                self.mission_status.config(
                    text="UAV MISSION SUCCEEDED (ON TIME)", fg=COLORS["red"]
                )
        else:
            self.mission_status.config(
                text="ARRIVED (NO BASELINE)", fg=COLORS["amber"]
            )
        self._update_assessment_banner(actual, in_protected)

    def _update_assessment_banner(self, actual, in_protected):
        if self.run_had_attack and self.baseline_samples and self.metrics.samples:
            assessment = MetricsCollector.assess_vs_baseline(
                self.baseline_samples, self.metrics.samples
            )
            delay = assessment["delay_seconds"]
            suffix = f" (+{delay:.1f}s)" if delay is not None else ""
            text = f"Assessment: {assessment['verdict']}{suffix}"
            if assessment["mission_disrupted"] is True:
                color = (
                    COLORS["green"]
                    if actual["status"] != "Mission Completed"
                    else COLORS["amber"]
                )
            elif assessment["mission_disrupted"] is False:
                color = (
                    COLORS["red"]
                    if actual["status"] == "Mission Completed"
                    else COLORS["cyan"]
                )
            else:
                color = COLORS["muted"]
        elif in_protected:
            text = "Threat: RESTRICTED SITE BREACH (no baseline loaded)"
            color = COLORS["red"]
        elif self.run_had_attack:
            text = "Assessment: Attack active (run Baseline first to measure delay)"
            color = COLORS["amber"]
        else:
            text = "Threat: Unauthorized approach (Baseline reference run)"
            color = COLORS["cyan"]
        self.assessment_label.config(text=text, fg=color)

    def _baseline_completion_time(self):
        if not self.baseline_samples:
            return None
        return next(
            (
                sample["time"]
                for sample in self.baseline_samples
                if sample.get("actual_status") == "Mission Completed"
            ),
            None,
        )

    def get_attack_phase(self):
        if self.active_attack:
            return "during_attack"
        if self.run_had_attack:
            return "after_attack"
        return "before_attack"

    def _update_clock(self):
        if self._closed:
            return
        if self._clock_after_id is not None:
            try:
                self.root.after_cancel(self._clock_after_id)
            except tk.TclError:
                pass
            self._clock_after_id = None
        now = datetime.now()
        self.clock_label.config(text=now.strftime("%H:%M:%S  •  %d %b %Y"))
        if not self._closed:
            self._clock_after_id = self.root.after(1000, self._update_clock)

    def show_metrics(self):
        summary = self.metrics.get_summary()
        if summary["samples"] == 0:
            messagebox.showinfo(
                "3D Simulation Metrics", "Run a simulation first.", parent=self.root
            )
            return
        safety_outcome = (
            "UNSAFE" if summary["safety_violations"] else "WITHIN SIMULATED LIMITS"
        )
        disruption_block = ""
        if self.run_had_attack and self.baseline_samples:
            assessment = MetricsCollector.assess_vs_baseline(
                self.baseline_samples, self.metrics.samples
            )
            delay_str = (
                f" (+{assessment['delay_seconds']} s)"
                if assessment["delay_seconds"] is not None
                else ""
            )
            disruption_block = (
                f"Baseline Deadline: {assessment['baseline_completion_time']} s\n"
                f"Mission Disruption Assessment: {assessment['verdict']}{delay_str}\n"
            )
        elif self.run_had_attack:
            disruption_block = (
                "Mission Disruption Assessment: Run a Baseline first (then RESET) "
                "for paired deadline comparison.\n"
            )
        acc = f"{summary['accuracy']}%" if summary.get("accuracy") is not None else "N/A"
        prec = f"{summary['precision']}%" if summary.get("precision") is not None else "N/A"
        rec = f"{summary['recall']}%" if summary.get("recall") is not None else "N/A"
        f1 = f"{summary['f1_score']}%" if summary.get("f1_score") is not None else "N/A"
        report = (
            f"Recorded Samples: {summary['samples']}\n"
            f"Average Deviation: {summary['average_deviation']}\n"
            f"Maximum Deviation: {summary['maximum_deviation']}\n"
            f"Confusion Matrix (TP/FP/TN/FN): "
            f"{summary.get('true_positives', 0)} / {summary.get('false_positives', 0)} / "
            f"{summary.get('true_negatives', 0)} / {summary.get('false_negatives', 0)}\n"
            f"Accuracy / Precision / Recall / F1: {acc} / {prec} / {rec} / {f1}\n"
            f"Attack Detection Rate: {summary['detection_rate']}%\n"
            f"Detection Delay: {summary['detection_delay']} s\n"
            f"Decision Latency: {summary['decision_latency']} s\n"
            f"Actual / Reported Progress: {summary['mission_progress']}% / "
            f"{summary['reported_mission_progress']}%\n"
            f"Mission Outcome: {summary['mission_outcome']}\n"
            f"Completion Time: {summary['completion_time']} s\n"
            f"{disruption_block}"
            f"Safety Outcome: {safety_outcome} ({summary['safety_violations']} violations)\n"
            f"Maximum Route Deviation: {summary['maximum_route_deviation']}"
        )
        if self.logger:
            report += f"\n\nCSV File:\n{self.logger.filename}"
        messagebox.showinfo("3D Simulation Metrics", report, parent=self.root)

    def show_comparison_graph(self):
        baseline = self.baseline_samples
        attacked = self.attacked_samples
        if self.run_started and self.metrics.samples:
            current = [s.copy() for s in self.metrics.samples]
            if self.run_had_attack:
                attacked = current
            else:
                baseline = current
        if baseline and attacked:
            SimulationGraphs.plot_comparison(baseline, attacked)
        elif self.metrics.samples and self.run_had_attack:
            SimulationGraphs.plot_attack_phases(self.metrics.samples)
        else:
            messagebox.showinfo(
                "Graph Comparison",
                "Run and reset a Baseline simulation, then run an attack simulation "
                "to compare them.",
                parent=self.root,
            )

    def show_path_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first.", parent=self.root)
            return
        SimulationGraphs.plot_path(self.metrics.samples)

    def show_deviation_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first.", parent=self.root)
            return
        SimulationGraphs.plot_deviation(self.metrics.samples)

    def show_progress_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first.", parent=self.root)
            return
        SimulationGraphs.plot_progress(self.metrics.samples)

    def show_timeline_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first.", parent=self.root)
            return
        SimulationGraphs.plot_detection_timeline(self.metrics.samples)

    def show_safety_and_limitations(self):
        summary = self.metrics.get_summary()
        violations = summary.get("safety_violations", 0)
        safety_outcome = "UNSAFE" if violations else "WITHIN SIMULATED LIMITS"
        details = (
            f"Safety Monitor Outcome: {safety_outcome} ({violations} violations)\n"
            f"Checked Bounds: Map [{config.SAFE_BOUNDARY_MIN}..{config.SAFE_BOUNDARY_MAX}], "
            f"Altitude [0..{config.UAV_MAX_ALTITUDE} m], Speed [0..{config.UAV_SPEED}], "
            "Step stability & SAFE HOLD immobility.\n\n"
            "Scope & Limitations:\n"
            "• Offline deterministic kinematic model only; no real RF/GNSS or UAV.\n"
            "• 3D visualization reflects live simulated actual and reported CPS telemetry."
        )
        messagebox.showinfo(
            "Safety Check & Remaining Limitations", details, parent=self.root
        )

    def close(self):
        if self._closed:
            return
        self._closed = True
        self.engine.stop()
        for after_id in (self._sim_after_id, self._anim_after_id, self._clock_after_id):
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except tk.TclError:
                    pass
        if self.on_close:
            self.on_close()
        self.root.destroy()
