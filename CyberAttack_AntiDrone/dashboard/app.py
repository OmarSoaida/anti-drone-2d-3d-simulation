import math
import tkinter as tk
from tkinter import ttk, messagebox

from simulation.engine import SimulationEngine

from attacks.gps_attack import GPSAttack
from attacks.communication_attack import CommunicationAttack
from attacks.replay_attack import ReplayAttack
from attacks.jamming_attack import JammingAttack
from attacks.altitude_spoof_attack import AltitudeSpoofAttack
from attacks.mitm_attack import MITMAttack

from security.detector import AnomalyDetector
from security.safety import SafetyMonitor
from security.decision_engine import DecisionEngine

from analytics.metrics import MetricsCollector
from analytics.graphs import SimulationGraphs

from logs.csv_logger import CSVLogger

from dashboard.map_view import MapView
from dashboard.telemetry import TelemetryPanel

import config


class AntiDroneApp:

    def __init__(self, root):

        self.root = root

        self.root.title(config.APP_TITLE)
        self.root.geometry(
            f"{config.WINDOW_WIDTH}x{config.WINDOW_HEIGHT}"
        )

        self.engine = SimulationEngine()

        self.gps_attack = GPSAttack()
        self.communication_attack = CommunicationAttack()
        self.replay_attack = ReplayAttack()
        self.jamming_attack = JammingAttack()
        self.altitude_spoof_attack = AltitudeSpoofAttack()
        self.mitm_attack = MITMAttack()

        self.attacks = {
            "GPS Spoofing": self.gps_attack,
            "Communication Delay": self.communication_attack,
            "Replay Attack": self.replay_attack,
            "Signal Jamming": self.jamming_attack,
            "Altitude Spoofing": self.altitude_spoof_attack,
            "Man-in-the-Middle": self.mitm_attack
        }

        self.active_attack = None

        self.detector = AnomalyDetector()
        self.safety = SafetyMonitor()
        self.decision = DecisionEngine()

        self.metrics = MetricsCollector()
        self.logger = None

        self.run_started = False
        self.last_event = None

        self.build_interface()

        self.root.protocol(
            "WM_DELETE_WINDOW",
            self.close
        )

        self.update_clock()
        self.update_simulation()

    def build_interface(self):
        self.root.configure(bg="#07111f")
        self.root.minsize(1100, 700)

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Modern.TCombobox", fieldbackground="#111d2e", background="#111d2e",
                        foreground="#dce8f5", bordercolor="#26384f", arrowcolor="#6e87a5",
                        padding=8, font=("Segoe UI", 9))

        # Persistent left navigation
        sidebar = tk.Frame(self.root, bg="#0a1728", width=190)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        tk.Label(sidebar, text="AEROSCOPE", bg="#0a1728", fg="#69aef8",
                 font=("Segoe UI", 18, "bold"), pady=18).pack(fill=tk.X, padx=18)

        profile = tk.Frame(sidebar, bg="#111d2e", height=56)
        profile.pack(fill=tk.X, padx=10, pady=(0, 16))
        tk.Label(profile, text="OP", bg="#1e5b92", fg="#ffffff",
                 width=3, font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT, padx=10, pady=10)
        tk.Label(profile, text="Defense Operator", bg="#111d2e", fg="#e5edf7",
                 font=("Segoe UI", 9)).pack(side=tk.LEFT)

        self.nav_buttons = {}
        nav_items = [
            ("⌂", "Dashboard", lambda: self.select_navigation("Dashboard", None)),
            ("✈", "Flights", lambda: self.select_navigation("Flights", self.show_flights)),
            ("◎", "Missions", lambda: self.select_navigation("Missions", self.show_missions)),
            ("⌁", "Networks", lambda: self.select_navigation("Networks", self.show_networks)),
            ("▥", "Reports", lambda: self.select_navigation("Reports", self.show_metrics)),
            ("⚙", "Settings", lambda: self.select_navigation("Settings", self.show_settings)),
        ]
        for icon, label, command in nav_items:
            active = label == "Dashboard"
            button = tk.Button(sidebar, text=f"  {icon}   {label}", anchor="w",
                               bg="#17324d" if active else "#0a1728",
                               fg="#87c9ff" if active else "#7e91a8",
                               activebackground="#17324d", activeforeground="#ffffff",
                               bd=0, relief="flat", pady=9, padx=14,
                               cursor="hand2", font=("Segoe UI", 9, "bold"),
                               command=command)
            button.bind("<Enter>", lambda event, b=button: b.config(bg="#15314a"))
            button.bind("<Leave>", lambda event, b=button, name=label:
                        b.config(bg="#17324d" if name == getattr(self, "active_nav", "Dashboard") else "#0a1728"))
            button.pack(fill=tk.X, padx=8, pady=2)
            self.nav_buttons[label] = button
        self.active_nav = "Dashboard"

        # Top header
        header = tk.Frame(self.root, bg="#0d1a2b", height=64)
        header.pack(side=tk.TOP, fill=tk.X)

        tk.Label(header, text="Anti-Drone Operations", bg="#0d1a2b", fg="#edf6ff",
                 font=("Segoe UI", 15, "bold")).pack(side=tk.LEFT, padx=18, pady=16)

        self.scenario_label = tk.Label(header, text="SCENARIO  •  BASELINE", bg="#0d1a2b",
                                       fg="#69aef8", font=("Segoe UI", 8, "bold"))
        self.scenario_label.pack(side=tk.RIGHT, padx=12)
        self.threat_label = tk.Label(header, text="SYSTEM  •  NORMAL", bg="#0d1a2b",
                                     fg="#40d6a7", font=("Segoe UI", 8, "bold"))
        self.threat_label.pack(side=tk.RIGHT, padx=12)

        self.clock_label = tk.Label(header, text="", bg="#0d1a2b", fg="#7e91a8",
                                    font=("Consolas", 9))
        self.clock_label.pack(side=tk.RIGHT, padx=12)

        search_entry = tk.Entry(header, width=20, bg="#111d2e", fg="#64748b",
                                insertbackground="#dce8f5", bd=0,
                                font=("Segoe UI", 9))
        search_entry.insert(0, "  Search operation...")

        def clear_placeholder(event):
            if search_entry.get().strip() == "Search operation...":
                search_entry.delete(0, tk.END)
                search_entry.config(fg="#dce8f5")

        def restore_placeholder(event):
            if not search_entry.get():
                search_entry.insert(0, "  Search operation...")
                search_entry.config(fg="#64748b")

        def perform_search(event=None):
            query = search_entry.get().strip().lower()
            if query and query != "search operation...":
                messagebox.showinfo("Operation Search", f"Found operation reference: {query}\n\nUse Flights, Missions, Networks, or Reports to inspect details.")

        search_entry.bind("<FocusIn>", clear_placeholder)
        search_entry.bind("<FocusOut>", restore_placeholder)
        search_entry.bind("<Return>", perform_search)
        search_entry.pack(side=tk.RIGHT, padx=14, ipady=7)

        # Main content grid
        content = tk.Frame(self.root, bg="#07111f")
        content.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=12, pady=12)
        content.grid_columnconfigure(0, weight=3)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(0, weight=4)
        content.grid_rowconfigure(1, weight=2)

        def card(parent, title, col, row, colspan=1, rowspan=1):
            frame = tk.LabelFrame(parent, text=f"  {title}  ", bg="#0d1a2b", fg="#a9b9ca",
                                  bd=0, relief="flat", font=("Segoe UI", 9, "bold"))
            frame.grid(column=col, row=row, columnspan=colspan, rowspan=rowspan,
                       sticky="nsew", padx=6, pady=6)
            return frame

        # Map card
        map_card = card(content, "LIVE FLIGHT MAP", 0, 0)
        self.map_view = MapView(map_card)

        # Right telemetry card
        right_card = card(content, "REAL-TIME TELEMETRY", 1, 0)
        self.telemetry = TelemetryPanel(right_card)

        # Bottom mission card
        mission_card = card(content, "MISSION STATUS", 0, 1)

        mission_card.grid_columnconfigure(0, weight=1)
        mission_card.grid_columnconfigure(1, weight=1)
        mission_card.grid_columnconfigure(2, weight=1)

        self.progress_label = tk.Label(mission_card, text="0%", bg="#0d1a2b", fg="#69aef8",
                                       font=("Segoe UI", 28, "bold"))
        self.progress_label.grid(row=0, column=0, rowspan=2, padx=16, pady=12)

        self.mission_status_label = tk.Label(mission_card, text="Ready", bg="#0d1a2b", fg="#e5edf7",
                                             font=("Segoe UI", 11, "bold"))
        self.mission_status_label.grid(row=0, column=1, sticky="w", pady=(12, 2))
        route_distance = math.hypot(
            config.MISSION_DESTINATION_X - config.UAV_START_X,
            config.MISSION_DESTINATION_Y - config.UAV_START_Y
        )
        self.distance_label = tk.Label(mission_card,
                                       text=f"Route distance: {route_distance:.2f}",
                                       bg="#0d1a2b",
                                       fg="#7e91a8", font=("Segoe UI", 9))
        self.distance_label.grid(row=1, column=1, sticky="w", pady=(2, 12))

        self.status_label = tk.Label(mission_card, text="● SYSTEM READY", bg="#0d1a2b", fg="#40d6a7",
                                     font=("Segoe UI", 9, "bold"))
        self.status_label.grid(row=0, column=2, sticky="e", padx=18, pady=(12, 2))

        # Bottom right security card
        security_card = card(content, "SECURITY CENTER", 1, 1)

        attack_row = tk.Frame(security_card, bg="#0d1a2b")
        attack_row.pack(fill=tk.X, padx=10, pady=(8, 4))
        tk.Label(attack_row, text="ATTACK", bg="#0d1a2b", fg="#7e91a8",
                 font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT)

        self.attack_selection = tk.StringVar(value="Baseline")
        self.attack_menu = ttk.Combobox(
            attack_row, textvariable=self.attack_selection, style="Modern.TCombobox",
            values=["Baseline", "GPS Spoofing", "Communication Delay", "Replay Attack",
                    "Signal Jamming", "Altitude Spoofing", "Man-in-the-Middle"],
            state="readonly", width=20
        )
        self.attack_menu.pack(side=tk.RIGHT)
        self.attack_menu.bind("<<ComboboxSelected>>", self.preview_attack)

        self.alert_box = tk.Text(security_card, height=5, state=tk.DISABLED, wrap="word",
                                 bg="#091425", fg="#b8c7d9", bd=0, padx=8, pady=7,
                                 font=("Consolas", 8))
        self.alert_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        controls = tk.Frame(security_card, bg="#0d1a2b")
        controls.pack(fill=tk.X, padx=8, pady=(3, 8))

        def control_button(text, command, color):
            button = tk.Button(controls, text=text, command=command, bg=color, fg="#ffffff",
                               activebackground="#4c6b8a", activeforeground="#ffffff", bd=0,
                               cursor="hand2", padx=8, pady=6, font=("Segoe UI", 8, "bold"))
            button.bind("<Enter>", lambda event, b=button: b.config(bg="#4c6b8a"))
            button.bind("<Leave>", lambda event, b=button, c=color: b.config(bg=c))
            return button

        control_button("START", self.start_simulation, "#1b8d72").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        control_button("STOP", self.stop_simulation, "#9a6a28").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        control_button("RESET", self.reset_simulation, "#31435a").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        # Compact graph menu
        graph_card = tk.Frame(security_card, bg="#0d1a2b")
        graph_card.pack(fill=tk.X, padx=8, pady=(0, 6))
        for text, command in (
            ("Metrics", self.show_metrics), ("Path", self.show_path_graph),
            ("Deviation", self.show_deviation_graph), ("Progress", self.show_progress_graph),
        ):
            graph_button = tk.Button(graph_card, text=text, command=command, bg="#111d2e", fg="#9fb0c3",
                                     activebackground="#17324d", activeforeground="#ffffff", bd=0,
                                     padx=5, pady=4, font=("Segoe UI", 7, "bold"), cursor="hand2")
            graph_button.bind("<Enter>", lambda event, b=graph_button: b.config(bg="#17324d", fg="#87c9ff"))
            graph_button.bind("<Leave>", lambda event, b=graph_button: b.config(bg="#111d2e", fg="#9fb0c3"))
            graph_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def configure_attack(self):

        selected = self.attack_selection.get()

        for attack in self.attacks.values():
            attack.deactivate()

        self.active_attack = None

        if selected != "Baseline":

            self.active_attack = selected
            if selected == "Replay Attack" and not self.replay_attack.history:
                self.replay_attack.capture(self.engine.uav.get_telemetry())
            self.attacks[selected].activate()

    def start_simulation(self):

        if self.engine.uav.status == "Mission Completed":
            messagebox.showinfo(
                "Simulation",
                "Mission completed. Press RESET before starting again."
            )
            return

        if not self.run_started:

            self.configure_attack()

            self.metrics.start(
                self.engine.elapsed_time
            )

            self.logger = CSVLogger()
            self.run_started = True

            self.decision.history.clear()
            self.last_event = None

            self.add_alert(
                "New simulation started: "
                + self.attack_selection.get()
            )
            self.scenario_label.config(
                text="SCENARIO  •  " + self.attack_selection.get().upper()
            )

        if self.engine.start():

            self.status_label.config(
                text="● SIMULATION RUNNING",
                fg="#22d3ee"
            )

    def stop_simulation(self):

        self.engine.stop()

        self.status_label.config(
            text="● SIMULATION STOPPED",
            fg="#fbbf24"
        )

    def reset_simulation(self):

        self.engine.reset()

        for attack in self.attacks.values():
            attack.deactivate()

        self.active_attack = None

        self.metrics.start(0)
        self.logger = None

        self.run_started = False
        self.last_event = None

        self.detector.alerts.clear()
        self.safety.reset()
        self.decision.history.clear()

        self.attack_selection.set("Baseline")
        self.scenario_label.config(text="SCENARIO  •  BASELINE", fg="#22d3ee")
        self.threat_label.config(text="THREAT LEVEL  •  NORMAL", fg="#34d399")

        self.map_view.reset()
        self.telemetry.reset()
        self.progress_label.config(text="0%", fg="#69aef8")
        self.mission_status_label.config(text="Ready")

        self.clear_alerts()

        self.status_label.config(
            text="● SYSTEM RESET",
            fg="#94a3b8"
        )

    def add_alert(self, message):

        self.alert_box.config(state=tk.NORMAL)

        self.alert_box.insert(
            tk.END,
            message + "\n"
        )

        self.alert_box.see(tk.END)

        self.alert_box.config(
            state=tk.DISABLED
        )

    def clear_alerts(self):

        self.alert_box.config(state=tk.NORMAL)

        self.alert_box.delete(
            "1.0",
            tk.END
        )

        self.alert_box.config(
            state=tk.DISABLED
        )

    def update_simulation(self):

        was_running = self.engine.running

        actual_telemetry = self.engine.update()

        reported_telemetry = actual_telemetry.copy()

        if was_running and self.active_attack != "Replay Attack":
            self.replay_attack.capture(actual_telemetry)

        if self.active_attack:
            attack = self.attacks[self.active_attack]
            if isinstance(attack, (CommunicationAttack, ReplayAttack, JammingAttack)):
                reported_telemetry = attack.apply(
                    actual_telemetry, advance=was_running
                )
            else:
                reported_telemetry = attack.apply(actual_telemetry)

        # Detect attacks using reported telemetry
        alerts = self.detector.detect(reported_telemetry, actual_telemetry)

        # Safety checks use actual UAV telemetry

        violations = self.safety.check(
            actual_telemetry
        )

        result = self.decision.make_decision(
            alerts,
            violations
        )

        security_status = result["decision"]

        if security_status == "SYSTEM NORMAL":
            threat_text = "THREAT LEVEL  •  NORMAL"
            threat_color = "#34d399"
        elif security_status == "SAFETY ALERT":
            threat_text = "THREAT LEVEL  •  CRITICAL"
            threat_color = "#f87171"
        else:
            threat_text = "THREAT LEVEL  •  ELEVATED"
            threat_color = "#fbbf24"

        self.threat_label.config(text=threat_text, fg=threat_color)

        # Update dashboard

        self.telemetry.update(
            reported_telemetry,
            security_status
        )

        progress = actual_telemetry.get("progress", 0)
        self.progress_label.config(text=f"{progress:.1f}%")
        self.mission_status_label.config(
            text=actual_telemetry.get("status", "Unknown")
        )

        if was_running:

            self.map_view.update(
                actual_telemetry["x"],
                actual_telemetry["y"]
            )

            self.metrics.record(
                actual_x=actual_telemetry["x"],
                actual_y=actual_telemetry["y"],
                reported_x=reported_telemetry["x"],
                reported_y=reported_telemetry["y"],
                progress=actual_telemetry["progress"],
                attack_name=self.active_attack,
                alerts=alerts,
                simulation_time=self.engine.elapsed_time,
                attack_phase=(
                    "during_attack" if self.active_attack else "before_attack"
                ),
                reported_progress=reported_telemetry.get(
                    "progress", actual_telemetry["progress"]
                ),
                actual_telemetry=actual_telemetry,
                reported_telemetry=reported_telemetry
            )

            if self.logger:

                self.logger.log(
                    telemetry=reported_telemetry,
                    attack=self.active_attack,
                    alerts=alerts,
                    violations=violations,
                    decision=security_status,
                    simulation_time=self.engine.elapsed_time,
                    actual_x=actual_telemetry["x"],
                    actual_y=actual_telemetry["y"],
                    actual_telemetry=actual_telemetry,
                    attack_phase=(
                        "during_attack" if self.active_attack else "before_attack"
                    )
                )

        # Avoid repeating identical alerts every update

        event = (
            security_status,
            tuple(alerts),
            tuple(violations)
        )

        if event != self.last_event:

            if alerts or violations:

                self.add_alert(
                    "ALERT: " + security_status
                )

                for item in alerts + violations:
                    self.add_alert("- " + item)

            self.last_event = event

        if actual_telemetry["status"] == "Mission Completed":

            self.status_label.config(
                text="● MISSION COMPLETED",
                fg="#34d399"
            )

        self.root.after(
            config.SIMULATION_INTERVAL,
            self.update_simulation
        )

    def update_clock(self):
        from datetime import datetime
        self.clock_label.config(text=datetime.now().strftime("%H:%M:%S  •  %d %b %Y"))
        self.root.after(1000, self.update_clock)

    def select_navigation(self, name, action):
        self.active_nav = name
        for label, button in self.nav_buttons.items():
            active = label == name
            button.config(bg="#17324d" if active else "#0a1728",
                          fg="#87c9ff" if active else "#7e91a8")
        if action:
            action()

    def preview_attack(self, event=None):
        selected = self.attack_selection.get()
        if selected == "Baseline":
            message = "Baseline selected: no cyber threat scenario is active."
        else:
            message = f"{selected} selected. The scenario will activate when you press START."
        self.scenario_label.config(text="SCENARIO  •  " + selected.upper())
        self.add_alert("INFO: " + message)

    def show_flights(self):
        telemetry = self.engine.uav.get_telemetry()
        messagebox.showinfo(
            "Fleet / Flights",
            f"UAV-01\nStatus: {telemetry['status']}\nPosition: ({telemetry['x']:.2f}, {telemetry['y']:.2f})\n"
            f"Altitude: {telemetry['altitude']:.1f}\nSpeed: {telemetry['speed']:.2f}"
        )

    def show_missions(self):
        telemetry = self.engine.uav.get_telemetry()
        messagebox.showinfo(
            "Mission Control",
            f"Mission: Sector A → Sector B\nStatus: {telemetry['status']}\n"
            f"Progress: {telemetry['progress']:.1f}%\n"
            f"Destination: ({config.MISSION_DESTINATION_X:.2f}, "
            f"{config.MISSION_DESTINATION_Y:.2f})"
        )

    def show_networks(self):
        summary = {
            "Normal": len(self.detector.alerts) == 0,
            "Active alerts": len(self.detector.alerts),
            "Safety violations": len(self.safety.violations),
        }
        messagebox.showinfo(
            "Network Security",
            f"Network state: {'SECURE' if summary['Normal'] else 'UNDER OBSERVATION'}\n"
            f"Active alerts: {summary['Active alerts']}\nSafety violations: {summary['Safety violations']}"
        )

    def show_settings(self):
        window = tk.Toplevel(self.root)
        window.title("Simulation Settings")
        window.geometry("420x300")
        window.configure(bg="#0d1a2b")
        window.transient(self.root)

        tk.Label(window, text="SIMULATION SETTINGS", bg="#0d1a2b", fg="#69aef8",
                 font=("Segoe UI", 12, "bold")).pack(pady=16)

        tk.Label(window, text="Update interval (milliseconds)", bg="#0d1a2b", fg="#a9b9ca",
                 font=("Segoe UI", 9)).pack(anchor="w", padx=24)
        interval = tk.IntVar(value=config.SIMULATION_INTERVAL)
        scale = tk.Scale(window, from_=50, to=500, orient=tk.HORIZONTAL, variable=interval,
                         resolution=50, bg="#0d1a2b", fg="#dce8f5", highlightthickness=0,
                         troughcolor="#31435a", activebackground="#69aef8")
        scale.pack(fill=tk.X, padx=24, pady=8)

        tk.Label(window, text=f"Map bounds: {config.MAP_WIDTH} × {config.MAP_HEIGHT}",
                 bg="#0d1a2b", fg="#7e91a8").pack(pady=8)

        def apply_settings():
            config.SIMULATION_INTERVAL = interval.get()
            messagebox.showinfo("Settings", "Simulation update interval applied.")
            window.destroy()

        tk.Button(window, text="APPLY SETTINGS", command=apply_settings, bg="#1b8d72",
                  fg="#ffffff", bd=0, padx=12, pady=8, cursor="hand2",
                  font=("Segoe UI", 9, "bold")).pack(pady=16)

    def close(self):

        self.engine.stop()
        self.root.destroy()

    def select_navigation(self, page, command):

        for label, button in self.nav_buttons.items():
            button.config(
                bg="#0a1728",
                fg="#7e91a8"
            )

        self.nav_buttons[page].config(
            bg="#17324d",
            fg="#87c9ff"
        )

        self.active_nav = page

        if command:
            command()

    def show_metrics(self):
        summary = self.metrics.get_summary()
        if summary["samples"] == 0:
            messagebox.showinfo("Simulation Metrics", "Run a simulation first.")
            return

        report = (
            f"Recorded Samples: {summary['samples']}\n"
            f"Average Deviation: {summary['average_deviation']}\n"
            f"Maximum Deviation: {summary['maximum_deviation']}\n"
            f"Attack Detection Rate: {summary['detection_rate']}%\n"
            f"Actual Mission Progress: {summary['mission_progress']}%\n"
            f"Reported Mission Progress: "
            f"{summary['reported_mission_progress']}%"
        )
        if self.logger:
            report += f"\n\nCSV File:\n{self.logger.filename}"
        messagebox.showinfo("Simulation Metrics", report)

    def show_path_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first.")
            return
        SimulationGraphs.plot_path(self.metrics.samples)

    def show_deviation_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first.")
            return
        SimulationGraphs.plot_deviation(self.metrics.samples)

    def show_progress_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first.")
            return
        SimulationGraphs.plot_progress(self.metrics.samples)

    def show_detection_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first.")
            return
        SimulationGraphs.plot_detection_timeline(self.metrics.samples)
