from collections import deque
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
import math
import time
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from simulation.engine import SimulationEngine
from attacks.scenario_catalog import (
    ATTACK_INTENDED_EFFECTS, ATTACK_SCENARIOS, STATEFUL_ATTACK_TYPES,
    create_attack_scenarios
)

from security.detector import AnomalyDetector
from security.safety import SafetyMonitor
from security.decision_engine import DecisionEngine
from analytics.metrics import MetricsCollector
from analytics.graphs import SimulationGraphs
from dashboard.app_3d import AntiDrone3DApp
from logs.csv_logger import CSVLogger
import config


COLORS = {
    "bg": "#08111f", "panel": "#0d1b2d", "panel2": "#111f33",
    "line": "#20324a", "text": "#edf5ff", "muted": "#859ab2",
    "blue": "#58a6ff", "cyan": "#41d4f5", "green": "#42d392",
    "amber": "#f5bd62", "red": "#ff6b78", "violet": "#a78bfa"
}


class ModernAntiDroneApp:
    LIVE_GRAPH_MAX_POINTS = 700

    def __init__(self, root):
        self.root = root
        self.root.title(config.APP_TITLE)
        self.root.geometry(f"{config.WINDOW_WIDTH}x{config.WINDOW_HEIGHT}")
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
        self.live_graph = None
        self.last_live_graph_update = 0.0
        self.last_telemetry_display_update = 0.0
        self.map_sample_counter = 0
        self.last_event = None
        self.zone_breach_logged = False
        self.playback_speed = 1
        self.current_nav = "Dashboard"
        self.window_3d = None
        self.app_3d = None

        self.build_interface()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.update_clock()
        self.update_simulation()

    def build_interface(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Dark.TCombobox", fieldbackground=COLORS["panel2"],
                        background=COLORS["panel2"], foreground=COLORS["text"],
                        bordercolor=COLORS["line"], arrowcolor=COLORS["muted"],
                        padding=8, font=("Segoe UI", 9))

        sidebar = tk.Frame(self.root, bg="#091522", width=210)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        brand = tk.Frame(sidebar, bg="#091522")
        brand.pack(fill=tk.X, pady=(22, 20), padx=18)
        tk.Label(brand, text="AERO", bg="#091522", fg=COLORS["blue"],
                 font=("Segoe UI", 20, "bold")).pack(side=tk.LEFT)
        tk.Label(brand, text="SCOPE", bg="#091522", fg=COLORS["text"],
                 font=("Segoe UI", 20, "bold")).pack(side=tk.LEFT)

        operator = tk.Frame(sidebar, bg=COLORS["panel"], height=66)
        operator.pack(fill=tk.X, padx=12, pady=(0, 18))
        tk.Label(operator, text="OP", bg="#1c4e78", fg="white", width=4,
                 font=("Segoe UI", 11, "bold"), pady=12).pack(side=tk.LEFT, padx=10, pady=8)
        tk.Label(operator, text="Defense Operator\nLevel 04", bg=COLORS["panel"], fg=COLORS["text"],
                 justify="left", font=("Segoe UI", 9)).pack(side=tk.LEFT)

        self.nav_buttons = {}
        nav_items = [
            ("⌂", "Dashboard", None), ("✈", "Flights", self.show_flights),
            ("◎", "Missions", self.show_missions), ("⌁", "Networks", self.show_networks),
            ("▥", "Reports", self.show_metrics), ("⚙", "Settings", self.show_settings)
        ]
        for icon, label, action in nav_items:
            button = tk.Button(sidebar, text=f"  {icon}   {label}", anchor="w",
                               bg="#17324d" if label == "Dashboard" else "#091522",
                               fg="#87c9ff" if label == "Dashboard" else COLORS["muted"],
                               activebackground="#1a3b5a", activeforeground="white",
                               bd=0, relief="flat", padx=16, pady=11,
                               cursor="hand2", font=("Segoe UI", 9, "bold"),
                               command=lambda l=label, a=action: self.navigate(l, a))
            button.bind("<Enter>", lambda e, b=button: b.config(bg="#15304a"))
            button.bind("<Leave>", lambda e, b=button, l=label:
                        b.config(bg="#17324d" if l == self.current_nav else "#091522"))
            button.pack(fill=tk.X, padx=10, pady=2)
            self.nav_buttons[label] = button

        tk.Label(sidebar, text="SIMULATION MODE", bg="#091522", fg=COLORS["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=20, pady=(28, 5))
        link = tk.Frame(sidebar, bg="#091522")
        link.pack(fill=tk.X, padx=20)
        tk.Label(link, text="●", bg="#091522", fg=COLORS["green"], font=("Segoe UI", 12)).pack(side=tk.LEFT)
        tk.Label(link, text="Offline simulator", bg="#091522", fg=COLORS["text"],
                 font=("Segoe UI", 9)).pack(side=tk.LEFT, padx=4)

        tk.Label(sidebar, text="3D VISUALIZATION", bg="#091522", fg=COLORS["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=20, pady=(24, 6))
        launch_3d_btn = tk.Button(
            sidebar, text="  ◈   3D Map Simulator", anchor="w",
            bg="#15324e", fg=COLORS["cyan"],
            activebackground="#1d4468", activeforeground="white",
            bd=0, relief="flat", padx=14, pady=10, cursor="hand2",
            font=("Segoe UI", 9, "bold"), command=self.open_3d_simulator
        )
        launch_3d_btn.bind("<Enter>", lambda e: launch_3d_btn.config(bg="#1d4468"))
        launch_3d_btn.bind("<Leave>", lambda e: launch_3d_btn.config(bg="#15324e"))
        launch_3d_btn.pack(fill=tk.X, padx=12, pady=2)

        main = tk.Frame(self.root, bg=COLORS["bg"])
        main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        header = tk.Frame(main, bg="#0d1928", height=72)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="OFFLINE SIMULATION | OPERATIONS", bg="#0d1928", fg=COLORS["text"],
                 font=("Segoe UI", 15, "bold")).pack(side=tk.LEFT, padx=22)

        self.clock_label = tk.Label(header, bg="#0d1928", fg=COLORS["muted"],
                                    font=("Consolas", 9))
        self.clock_label.pack(side=tk.RIGHT, padx=18)
        self.threat_label = tk.Label(header, text="● NORMAL", bg="#10243a", fg=COLORS["green"],
                                     font=("Segoe UI", 9, "bold"), padx=12, pady=7)
        self.threat_label.pack(side=tk.RIGHT, pady=14)

        body = tk.Frame(main, bg=COLORS["bg"])
        body.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=4)
        body.grid_rowconfigure(1, weight=2)

        map_card = self.make_card(body, "LIVE SIMULATION GRAPHS", 0, 0)
        self.build_dashboard_views(map_card)

        telemetry_card = self.make_card(
            body, "ACTUAL / REPORTED TELEMETRY", 1, 0
        )
        self.build_telemetry(telemetry_card)

        mission_card = self.make_card(body, "MISSION CONTROL", 0, 1)
        self.build_mission(mission_card)

        security_card = self.make_card(body, "SECURITY CONTROL", 1, 1)
        self.build_security(security_card)

    def make_card(self, parent, title, col, row):
        card = tk.LabelFrame(parent, text=f"  {title}  ", bg=COLORS["panel"], fg=COLORS["muted"],
                             bd=0, relief="flat", font=("Segoe UI", 9, "bold"))
        card.grid(row=row, column=col, sticky="nsew", padx=7, pady=7)
        return card

    def build_dashboard_views(self, parent):
        views = ttk.Notebook(parent)
        views.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        graph_tab = tk.Frame(views, bg=COLORS["panel"])
        map_tab = tk.Frame(views, bg=COLORS["panel"])
        self.dashboard_views = views
        self.graph_tab = graph_tab
        self.map_tab = map_tab
        views.add(graph_tab, text="Graphs")
        views.add(map_tab, text="Map")
        views.select(graph_tab)

        self.build_live_graph(graph_tab)
        self.build_map(map_tab)
        views.bind("<<NotebookTabChanged>>", self.on_dashboard_tab_changed)

    def on_dashboard_tab_changed(self, event=None):
        selected = self.dashboard_views.select()
        if selected == str(self.map_tab):
            self.update_map()
        elif selected == str(self.graph_tab):
            self.update_live_graph(force=True)

    def build_map(self, parent):
        self.map_canvas = tk.Canvas(parent, bg="#091525", highlightthickness=0)
        self.map_canvas.pack(fill=tk.BOTH, expand=True, padx=8, pady=(4, 8))
        self.map_canvas.bind("<Configure>", lambda event: self.draw_map())
        self.map_path = deque(maxlen=self.LIVE_GRAPH_MAX_POINTS)
        self.map_zoom = 1.0
        self.draw_map()

        toolbar = tk.Frame(parent, bg=COLORS["panel"])
        toolbar.place(relx=0.018, rely=0.025)
        self.action_button(toolbar, "−", self.map_zoom_out, 38)
        self.action_button(toolbar, "+", self.map_zoom_in, 38)
        self.action_button(toolbar, "Center", self.center_map, 68)
        self.action_button(toolbar, "3D Map", self.open_3d_simulator, 68)

    def draw_map(self):
        c = self.map_canvas
        c.delete("all")
        w = max(c.winfo_width(), 600)
        h = max(c.winfo_height(), 380)
        c.create_rectangle(0, 0, w, h, fill="#091525", outline="")

        spacing = int(38 * self.map_zoom)
        spacing = max(18, min(spacing, 55))
        for x in range(0, w, spacing):
            c.create_line(x, 0, x, h, fill="#17304a", width=1)
        for y in range(0, h, spacing):
            c.create_line(0, y, w, y, fill="#17304a", width=1)

        area_min_x, area_min_y, area_max_x, area_max_y = (
            config.PROTECTED_AREA_BOUNDS
        )
        area_left, area_top = self.map_to_canvas(
            area_min_x, area_max_y, w, h
        )
        area_right, area_bottom = self.map_to_canvas(
            area_max_x, area_min_y, w, h
        )
        c.create_rectangle(
            area_left, area_top, area_right, area_bottom,
            outline=COLORS["amber"], dash=(6, 3), width=2
        )
        c.create_text(
            (area_left + area_right) / 2, area_top + 8, anchor="n",
            width=max(area_right - area_left - 8, 1),
            text="SIMULATED RESTRICTED SITE", fill=COLORS["amber"],
            font=("Segoe UI", 8, "bold")
        )

        start_x, start_y = self.map_to_canvas(
            config.UAV_START_X, config.UAV_START_Y, w, h
        )
        dest_x, dest_y = self.map_to_canvas(
            config.MISSION_DESTINATION_X, config.MISSION_DESTINATION_Y, w, h
        )
        c.create_line(start_x, start_y, dest_x, dest_y, fill="#52677d", dash=(5, 5), width=2)
        c.create_oval(dest_x - 7, dest_y - 7, dest_x + 7, dest_y + 7,
                      fill="#f5bd62", outline="#ffe0a0", width=2)

        self.map_path_item = c.create_line(
            0, 0, 0, 0, fill=COLORS["cyan"], width=2.5, smooth=True
        )
        self.uav_outer_item = c.create_oval(
            0, 0, 0, 0, fill="#164a70", outline=COLORS["cyan"], width=2
        )
        self.uav_inner_item = c.create_oval(
            0, 0, 0, 0, fill="white", outline=""
        )
        self.uav_label_item = c.create_text(
            0, 0, text="UAV-01", fill=COLORS["text"],
            font=("Segoe UI", 8, "bold")
        )
        self.update_map()

    def update_map(self, update_path=True):
        c = self.map_canvas
        w = max(c.winfo_width(), 600)
        h = max(c.winfo_height(), 380)

        if update_path:
            if len(self.map_path) > 1:
                points = [
                    coord for point in self.map_path
                    for coord in self.map_to_canvas(point[0], point[1], w, h)
                ]
            else:
                points = [0, 0, 0, 0]
            c.coords(self.map_path_item, *points)

        uav_x, uav_y = self.map_to_canvas(
            self.engine.uav.x, self.engine.uav.y, w, h
        )
        c.coords(
            self.uav_outer_item,
            uav_x - 13, uav_y - 13, uav_x + 13, uav_y + 13
        )
        c.coords(
            self.uav_inner_item,
            uav_x - 4, uav_y - 4, uav_x + 4, uav_y + 4
        )
        c.coords(self.uav_label_item, uav_x, uav_y - 24)

    def map_to_canvas(self, x, y, w=None, h=None):
        if w is None:
            w = max(self.map_canvas.winfo_width(), 600)
        if h is None:
            h = max(self.map_canvas.winfo_height(), 380)
        return (
            int(18 + x / max(config.MAP_WIDTH, 1) * (w - 36)),
            int(h - 18 - y / max(config.MAP_HEIGHT, 1) * (h - 36))
        )

    def map_zoom_in(self):
        self.map_zoom = min(2.0, self.map_zoom + 0.25)
        self.draw_map()

    def map_zoom_out(self):
        self.map_zoom = max(0.5, self.map_zoom - 0.25)
        self.draw_map()

    def center_map(self):
        self.map_zoom = 1.0
        self.draw_map()

    def action_button(self, parent, text, command, width):
        button = tk.Button(parent, text=text, command=command, width=width,
                           bg=COLORS["panel2"], fg=COLORS["text"], bd=0,
                           padx=8, pady=6, cursor="hand2", font=("Segoe UI", 8, "bold"))
        button.bind("<Enter>", lambda e: button.config(bg="#1b3852"))
        button.bind("<Leave>", lambda e: button.config(bg=COLORS["panel2"]))
        button.pack(side=tk.LEFT, padx=2)

    def build_telemetry(self, parent):
        self.telemetry_labels = {}
        self.telemetry_link_label = tk.Label(
            parent,
            text="Offline telemetry • actual / reported values",
            bg=COLORS["panel"], fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"), wraplength=280, justify=tk.LEFT
        )
        self.telemetry_link_label.pack(
            anchor="w", padx=14, pady=(4, 2)
        )
        fields = [
            ("POSITION X", "x", COLORS["cyan"]), ("POSITION Y", "y", COLORS["cyan"]),
            ("ALTITUDE", "altitude", COLORS["violet"]), ("VELOCITY", "speed", COLORS["green"]),
            ("PROGRESS", "progress", COLORS["blue"]), ("UAV STATUS", "status", COLORS["amber"])
        ]
        for title, key, color in fields:
            row = tk.Frame(parent, bg=COLORS["panel"])
            row.pack(fill=tk.X, padx=14, pady=8)
            tk.Label(row, text=title, bg=COLORS["panel"], fg=COLORS["muted"],
                     font=("Segoe UI", 8, "bold")).pack(anchor="w")
            value = tk.Label(row, text="--", bg=COLORS["panel"], fg=color,
                             font=("Segoe UI", 10, "bold"))
            value.pack(anchor="w", pady=(2, 0))
            self.telemetry_labels[key] = value

        tk.Frame(parent, bg=COLORS["line"], height=1).pack(fill=tk.X, padx=14, pady=8)
        tk.Label(parent, text="SECURITY STATE", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=14)
        self.security_label = tk.Label(parent, text="SYSTEM NORMAL", bg=COLORS["panel"],
                                       fg=COLORS["green"], font=("Segoe UI", 12, "bold"))
        self.security_label.pack(anchor="w", padx=14, pady=5)

    def update_telemetry_display(self, actual, reported):
        actual_x = actual.get("x", 0)
        actual_y = actual.get("y", 0)
        actual_altitude = actual.get("altitude", 0)
        actual_speed = actual.get("speed", 0)
        actual_progress = actual.get("progress", 0)

        self.telemetry_labels["x"].config(
            text=f"{actual_x:.2f} / {reported.get('x', actual_x):.2f} sim units"
        )
        self.telemetry_labels["y"].config(
            text=f"{actual_y:.2f} / {reported.get('y', actual_y):.2f} sim units"
        )
        self.telemetry_labels["altitude"].config(
            text=(
                f"{actual_altitude:.1f} / "
                f"{reported.get('altitude', actual_altitude):.1f} m"
            )
        )
        self.telemetry_labels["speed"].config(
            text=(
                f"{actual_speed:.2f} / "
                f"{reported.get('speed', actual_speed):.2f} units/s"
            )
        )
        self.telemetry_labels["progress"].config(
            text=(
                f"{actual_progress:.1f} / "
                f"{reported.get('progress', actual_progress):.1f}%"
            )
        )
        self.telemetry_labels["status"].config(
            text=(
                f"{actual.get('status', 'Unknown')} / "
                f"{reported.get('status', actual.get('status', 'Unknown'))}"
            )
        )

        if self.active_attack == "Signal Jamming":
            link_text = (
                "JAMMING ACTIVE • 3/4 synthetic samples dropped; "
                "reported values hold between deliveries"
            )
            link_color = COLORS["amber"]
        else:
            link_text = "Offline telemetry • actual / reported values"
            link_color = COLORS["muted"]
        if self.telemetry_link_label.cget("text") != link_text:
            self.telemetry_link_label.config(
                text=link_text, fg=link_color
            )

    def build_mission(self, parent):
        left = tk.Frame(parent, bg=COLORS["panel"])
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=12, pady=10)

        self.progress_value = tk.Label(left, text="0%", bg=COLORS["panel"], fg=COLORS["blue"],
                                       font=("Segoe UI", 30, "bold"))
        self.progress_value.pack(pady=(8, 2))
        tk.Label(left, text="MISSION COMPLETION", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=("Segoe UI", 8, "bold")).pack()

        middle = tk.Frame(parent, bg=COLORS["panel"])
        middle.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, pady=10)
        self.mission_status = tk.Label(middle, text="READY", bg=COLORS["panel"], fg=COLORS["text"],
                                       font=("Segoe UI", 12, "bold"))
        self.mission_status.pack(anchor="w", pady=(12, 4))
        self.control_status_label = tk.Label(
            middle, text="Control: NOMINAL", bg=COLORS["panel"],
            fg=COLORS["green"], font=("Segoe UI", 8, "bold"),
            wraplength=250, justify=tk.LEFT
        )
        self.control_status_label.pack(anchor="w", pady=(0, 4))
        self.elapsed_label = tk.Label(middle, text="Elapsed  00:00", bg=COLORS["panel"], fg=COLORS["muted"],
                                      font=("Segoe UI", 9))
        self.elapsed_label.pack(anchor="w")
        route_distance = math.hypot(
            config.MISSION_DESTINATION_X - config.UAV_START_X,
            config.MISSION_DESTINATION_Y - config.UAV_START_Y
        )
        self.route_label = tk.Label(
            middle, text=f"Route  {route_distance:.2f} sim units",
                                    bg=COLORS["panel"], fg=COLORS["muted"],
                                    font=("Segoe UI", 9))
        self.route_label.pack(anchor="w", pady=5)
        self.assessment_label = tk.Label(
            middle, text="Assessment: Awaiting baseline/attack run",
            bg=COLORS["panel"], fg=COLORS["muted"],
            font=("Segoe UI", 8, "bold"), wraplength=250, justify=tk.LEFT
        )
        self.assessment_label.pack(anchor="w", pady=(0, 2))

        right = tk.Frame(parent, bg=COLORS["panel"])
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=12, pady=10)
        self.status_label = tk.Label(right, text="● SYSTEM READY", bg=COLORS["panel"], fg=COLORS["green"],
                                     font=("Segoe UI", 10, "bold"))
        self.status_label.pack(anchor="e", pady=(12, 8))
        self.samples_label = tk.Label(right, text="0 samples", bg=COLORS["panel"], fg=COLORS["muted"],
                                      font=("Segoe UI", 9))
        self.samples_label.pack(anchor="e")

    def build_security(self, parent):
        row = tk.Frame(parent, bg=COLORS["panel"])
        row.pack(fill=tk.X, padx=10, pady=(8, 5))
        tk.Label(row, text="SCENARIO", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT)
        self.attack_selection = tk.StringVar(value="Baseline")
        menu = ttk.Combobox(row, textvariable=self.attack_selection, style="Dark.TCombobox",
                            values=["Baseline"] + list(ATTACK_SCENARIOS), state="readonly", width=19)
        menu.pack(side=tk.RIGHT)
        menu.bind("<<ComboboxSelected>>", self.preview_attack)
        self.attack_toggle_button = self.control_button(
            parent, "ACTIVATE ATTACK", self.toggle_attack, COLORS["red"]
        )
        self.attack_toggle_button.pack(fill=tk.X, padx=10, pady=(0, 5))

        self.alert_box = tk.Text(parent, height=4, state=tk.DISABLED, wrap="word",
                                 bg="#091525", fg="#b8c7d9", bd=0, padx=8, pady=7,
                                 font=("Consolas", 8))
        self.alert_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(3, 5))

        controls = tk.Frame(parent, bg=COLORS["panel"])
        controls.pack(fill=tk.X, padx=10, pady=5)
        self.control_button(controls, "START", self.start_simulation, "#176f62").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.control_button(controls, "STOP", self.stop_simulation, "#8d6326").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        self.control_button(controls, "RESET", self.reset_simulation, "#31445a").pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        graphs = tk.Frame(parent, bg=COLORS["panel"])
        graphs.pack(fill=tk.X, padx=10, pady=(3, 8))
        for text, command in (("Metrics", self.show_metrics), ("Path", self.show_path_graph),
                              ("Deviation", self.show_deviation_graph), ("Progress", self.show_progress_graph),
                              ("Timeline", self.show_timeline_graph)):
            self.control_button(graphs, text, command, COLORS["panel2"]).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
        live_graphs = tk.Frame(parent, bg=COLORS["panel"])
        live_graphs.pack(fill=tk.X, padx=10, pady=(0, 7))
        self.control_button(
            live_graphs, "COMPARE RUNS", self.show_comparison_graph, COLORS["panel2"]
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
        self.control_button(
            live_graphs, "SAFETY & LIMITS", self.show_safety_and_limitations, COLORS["panel2"]
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

    def control_button(self, parent, text, command, color):
        button = tk.Button(parent, text=text, command=command, bg=color, fg="white",
                           activebackground="#4c6b8a", activeforeground="white", bd=0,
                           cursor="hand2", pady=7, font=("Segoe UI", 8, "bold"))
        button.bind("<Enter>", lambda e: button.config(bg="#1b4a67"))
        button.bind("<Leave>", lambda e: button.config(bg=color))
        return button

    def navigate(self, name, action):
        self.current_nav = name
        for label, button in self.nav_buttons.items():
            button.config(bg="#17324d" if label == name else "#091522",
                          fg="#87c9ff" if label == name else COLORS["muted"])
        if action:
            action()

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
            messagebox.showinfo("Simulation", "Mission completed. Press RESET to start a new run.")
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
            threat_info = self.decision.identify_threat(
                self.engine.uav.get_telemetry()
            )
            self.add_alert("New operation started: " + self.attack_selection.get())
            self.add_alert(
                f"THREAT ID ({threat_info['status']}): {threat_info['details']}"
            )
            if self.active_attack:
                auth = self.decision.authorize_action(
                    self.active_attack, self.engine.uav.get_telemetry()
                )
                self.add_alert(
                    "AUTH/SAFETY PRECHECK: "
                    + ("PASSED" if auth["authorized"] else "BLOCKED")
                    + f" ({auth['scope']})."
                )
                self.add_alert(
                    "Intended simulated effect: " + auth["intended_effect"]
                )
            else:
                self.add_alert(
                    "AUTH/SAFETY PRECHECK: Baseline reference bounds verified."
                )
        if self.engine.start():
            self.status_label.config(text="● SIMULATION RUNNING", fg=COLORS["blue"])

    def stop_simulation(self):
        self.engine.stop()
        actual = self.engine.uav.get_telemetry()
        status_text = "● SIMULATION STOPPED"
        status_color = COLORS["amber"]
        mission_text = actual.get("status", "Unknown").upper()
        if self.run_had_attack and actual.get("status") != "Mission Completed":
            control_status = actual.get("control_status", "")
            baseline_t = self._baseline_completion_time()
            if control_status.startswith("SAFE HOLD") or (
                baseline_t is not None and self.engine.elapsed_time > baseline_t
            ):
                status_text = "● MISSION FAILED (INTERRUPTED)"
                status_color = COLORS["green"]
                mission_text = "MISSION FAILED (HELD / STOPPED)"
        self.status_label.config(text=status_text, fg=status_color)
        self.mission_status.config(text=mission_text)
        self.control_status_label.config(
            text=f"Control: {actual.get('control_status', 'STOPPED')}",
            fg=COLORS["amber"]
        )
        self._update_assessment_banner(
            actual,
            MetricsCollector.is_in_protected_area(actual["x"], actual["y"])
        )
        self.update_map(update_path=False)

    def toggle_attack(self):
        if not self.run_started:
            messagebox.showinfo("Attack Simulation", "Start a simulation before toggling an attack.")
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
                    "Select an attack scenario before activating an attack."
                )
                return
            auth = self.decision.authorize_action(
                selected, self.engine.uav.get_telemetry()
            )
            if not auth["authorized"]:
                messagebox.showwarning(
                    "Safety Precheck",
                    "UAV state is outside configured simulation safety bounds."
                )
                return
            self.configure_attack()
            self.active_attack_started_at = self.engine.elapsed_time
            self.run_had_attack = True
            self.add_alert(
                "AUTH/SAFETY PRECHECK PASSED: Approved offline counter-effect selected."
            )
            self.add_alert("Attack activated: " + selected)
            self.add_alert(
                "Intended simulated effect: " + auth["intended_effect"]
            )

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
        self.comparison_saved = True

    def reset_simulation(self):
        self.save_run_for_comparison()
        self.engine.reset()
        for attack in self.attacks.values():
            attack.deactivate()
        self.active_attack = None
        self.attack_toggle_button.config(text="ACTIVATE ATTACK")
        self.metrics.start(0)
        self.update_live_graph(force=True)
        self.logger = None
        self.run_started = False
        self.run_had_attack = False
        self.active_attack_started_at = None
        self.comparison_saved = False
        self.last_event = None
        self.zone_breach_logged = False
        self.detector.alerts.clear()
        self.safety.reset()
        self.decision.history.clear()
        self.attack_selection.set("Baseline")
        self.map_path.clear()
        self.map_sample_counter = 0
        self.clear_alerts()
        self.threat_label.config(text="● NORMAL", fg=COLORS["green"], bg="#10243a")
        self.security_label.config(text="SYSTEM NORMAL", fg=COLORS["green"])
        self.progress_value.config(text="0%")
        self.mission_status.config(text="READY")
        self.control_status_label.config(text="Control: NOMINAL", fg=COLORS["green"])
        self.elapsed_label.config(text="Elapsed  00:00")
        self.assessment_label.config(
            text="Assessment: Awaiting baseline/attack run",
            fg=COLORS["muted"]
        )
        self.status_label.config(text="● SYSTEM READY", fg=COLORS["green"])
        self.samples_label.config(text="0 samples")
        for key, label in self.telemetry_labels.items():
            label.config(text="--")
        self.update_map()

    def preview_attack(self, event=None):
        selected = self.attack_selection.get()
        if selected == "Baseline":
            self.add_alert("Baseline scenario selected.")
        else:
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

    def update_simulation(self):
        was_running = self.engine.running
        if not was_running:
            self.root.after(config.SIMULATION_INTERVAL, self.update_simulation)
            return

        control_source = self.engine.uav.get_telemetry()
        replay = self.attacks["Replay Attack"]
        if was_running and self.active_attack != "Replay Attack":
            replay.capture(control_source)
        reported_for_control = control_source.copy()
        if self.active_attack:
            attack = self.attacks[self.active_attack]
            if isinstance(attack, STATEFUL_ATTACK_TYPES):
                reported_for_control = attack.apply(
                    control_source, advance=was_running
                )
            else:
                reported_for_control = attack.apply(control_source)

        if was_running:
            actual = self.engine.update(
                control_telemetry=reported_for_control,
                attack_name=self.active_attack
            )
        else:
            actual = self.engine.update()

        reported = actual.copy()
        if self.active_attack:
            if isinstance(
                self.attacks[self.active_attack],
                STATEFUL_ATTACK_TYPES
            ):
                reported = reported_for_control
            else:
                reported = self.attacks[self.active_attack].apply(actual)

        alerts = self.detector.detect(reported, actual)
        violations = self.safety.check(actual)
        result = self.decision.make_decision(alerts, violations)
        security_status = result["decision"]

        if security_status == "SYSTEM NORMAL":
            threat_text, threat_color, threat_bg = "● NORMAL", COLORS["green"], "#10243a"
        elif security_status == "SAFETY ALERT":
            threat_text, threat_color, threat_bg = "● CRITICAL", COLORS["red"], "#351925"
        else:
            threat_text, threat_color, threat_bg = "● ELEVATED", COLORS["amber"], "#342713"
        self.threat_label.config(text=threat_text, fg=threat_color, bg=threat_bg)
        self.security_label.config(text=security_status, fg=threat_color)

        display_time = time.monotonic()
        if display_time - self.last_telemetry_display_update >= 0.2:
            self.update_telemetry_display(actual, reported)
            self.last_telemetry_display_update = display_time

        progress = actual.get("progress", 0)
        self.progress_value.config(text=f"{progress:.1f}%")
        baseline_t = self._baseline_completion_time()
        if (
            self.run_had_attack
            and baseline_t is not None
            and self.engine.elapsed_time > baseline_t
            and actual.get("status") != "Mission Completed"
        ):
            self.mission_status.config(
                text="MISSION FAILED (DEADLINE MISSED)", fg=COLORS["amber"]
            )
        else:
            self.mission_status.config(
                text=actual.get("status", "Unknown").upper(), fg=COLORS["text"]
            )
        control_status = actual.get("control_status", "NOMINAL")
        control_color = (
            COLORS["red"] if control_status.startswith("SAFE HOLD")
            else COLORS["amber"] if control_status != "NOMINAL"
            else COLORS["green"]
        )
        self.control_status_label.config(
            text=f"Control: {control_status}", fg=control_color
        )
        elapsed = int(self.engine.elapsed_time)
        self.elapsed_label.config(text=f"Elapsed  {elapsed // 60:02d}:{elapsed % 60:02d}")
        in_protected = MetricsCollector.is_in_protected_area(
            actual["x"], actual["y"]
        )
        if in_protected and not self.zone_breach_logged:
            self.zone_breach_logged = True
            self.add_alert(
                f"ZONE ENTRY: UAV entered {config.PROTECTED_AREA_NAME} "
                f"at t={self.engine.elapsed_time:.1f}s."
            )
        self._update_assessment_banner(actual, in_protected)

        if was_running:
            self.map_sample_counter += 1
            update_path = (
                self.map_sample_counter % 2 == 0
                or actual["status"] == "Mission Completed"
            )
            if update_path:
                self.map_path.append((actual["x"], actual["y"]))
            if self.dashboard_views.select() == str(self.map_tab):
                self.update_map(update_path=update_path)
            self.metrics.record(actual_x=actual["x"], actual_y=actual["y"],
                                reported_x=reported["x"], reported_y=reported["y"],
                                progress=progress, attack_name=self.active_attack,
                                alerts=alerts, simulation_time=self.engine.elapsed_time,
                                attack_phase=self.get_attack_phase(),
                                reported_progress=reported.get("progress", progress),
                                actual_telemetry=actual,
                                reported_telemetry=reported,
                                decision=security_status,
                                violations=violations,
                                attack_start_time=self.active_attack_started_at)
            self.samples_label.config(text=f"{len(self.metrics.samples)} samples")
            if self.logger:
                sample = self.metrics.samples[-1]
                self.logger.log(telemetry=reported, attack=self.active_attack,
                                alerts=alerts, violations=violations,
                                decision=security_status, simulation_time=self.engine.elapsed_time,
                                actual_x=actual["x"], actual_y=actual["y"],
                                deviation=sample["deviation"],
                                route_deviation=sample["route_deviation"],
                                attack_phase=sample["attack_phase"],
                                actual_telemetry=actual,
                                event_metrics=sample)
            self.update_live_graph()

        event = (security_status, tuple(alerts), tuple(violations))
        if event != self.last_event:
            if alerts or violations:
                self.add_alert("ALERT: " + security_status)
                for item in alerts + violations:
                    self.add_alert("• " + item)
            self.last_event = event

        if actual["status"] == "Mission Completed":
            self.save_run_for_comparison()
            in_protected = MetricsCollector.is_in_protected_area(
                actual["x"], actual["y"]
            )
            if not self.run_had_attack:
                self.mission_status.config(
                    text="BASELINE COMPLETED", fg=COLORS["cyan"]
                )
                self.status_label.config(
                    text="● BASELINE COMPLETED", fg=COLORS["cyan"]
                )
            elif self.baseline_samples:
                assessment = MetricsCollector.assess_vs_baseline(
                    self.baseline_samples, self.metrics.samples
                )
                if assessment["mission_disrupted"]:
                    self.mission_status.config(
                        text="MISSION FAILED (DISRUPTED)", fg=COLORS["green"]
                    )
                    self.status_label.config(
                        text="● UAV MISSION FAILED (ARRIVED LATE)",
                        fg=COLORS["green"]
                    )
                else:
                    self.mission_status.config(
                        text="UAV MISSION SUCCEEDED (ON TIME)",
                        fg=COLORS["red"]
                    )
                    self.status_label.config(
                        text="● NOT DISRUPTED (ARRIVED ON TIME)",
                        fg=COLORS["red"]
                    )
            else:
                self.mission_status.config(
                    text="ARRIVED (NO BASELINE)", fg=COLORS["amber"]
                )
                self.status_label.config(
                    text="● ARRIVED (RUN BASELINE FIRST)", fg=COLORS["amber"]
                )
            self._update_assessment_banner(actual, in_protected)

        delay_ms = max(
            10, int(config.SIMULATION_INTERVAL / max(self.playback_speed, 1))
        )
        self.root.after(delay_ms, self.update_simulation)

    def get_attack_phase(self):
        if self.active_attack:
            return "during_attack"
        if self.run_had_attack:
            return "after_attack"
        return "before_attack"

    def update_clock(self):
        now = datetime.now()
        self.clock_label.config(text=now.strftime("%H:%M:%S  •  %d %b %Y"))
        self.root.after(1000, self.update_clock)

    def show_metrics(self):
        summary = self.metrics.get_summary()
        if summary["samples"] == 0:
            messagebox.showinfo("Simulation Metrics", "Run a simulation first.")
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
                if assessment["delay_seconds"] is not None else ""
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

        acc_str = (
            f"{summary['accuracy']}%" if summary.get("accuracy") is not None else "N/A"
        )
        prec_str = (
            f"{summary['precision']}%" if summary.get("precision") is not None else "N/A"
        )
        rec_str = (
            f"{summary['recall']}%" if summary.get("recall") is not None else "N/A"
        )
        f1_str = (
            f"{summary['f1_score']}%" if summary.get("f1_score") is not None else "N/A"
        )

        report = (f"Recorded Samples: {summary['samples']}\n"
                  f"Average Deviation: {summary['average_deviation']}\n"
                  f"Maximum Deviation: {summary['maximum_deviation']}\n"
                  f"Confusion Matrix (TP/FP/TN/FN): "
                  f"{summary.get('true_positives', 0)} / "
                  f"{summary.get('false_positives', 0)} / "
                  f"{summary.get('true_negatives', 0)} / "
                  f"{summary.get('false_negatives', 0)}\n"
                  f"Accuracy / Precision / Recall / F1: "
                  f"{acc_str} / {prec_str} / {rec_str} / {f1_str}\n"
                  f"Attack Detection Rate: {summary['detection_rate']}%\n"
                  f"False Positive Rate: {summary['false_positive_rate']}%\n"
                  f"False Negative Rate: {summary['false_negative_rate']}%\n"
                  f"Detection Delay: {summary['detection_delay']} s\n"
                  f"Attack-to-decision delay: {summary['decision_delay']} s\n"
                  f"Decision latency after detection: "
                  f"{summary['decision_latency']} s\n"
                  f"Actual Mission Progress: {summary['mission_progress']}%\n"
                  f"Reported Mission Progress: {summary['reported_mission_progress']}%\n"
                  f"Mission Outcome: {summary['mission_outcome']}\n"
                  f"Mission Completion Time: {summary['completion_time']} s\n"
                  f"{disruption_block}"
                  f"Safety Outcome: {safety_outcome} "
                  f"({summary['safety_violations']} violations)\n"
                  f"Maximum Route Deviation: "
                  f"{summary['maximum_route_deviation']}\n\n"
                  "Scope & Limitations: Offline synthetic simulation only; "
                  "detector inspects synthetic status/telemetry flags; no "
                  "aerodynamics or RF physics modeled.")
        if self.logger:
            report += f"\n\nCSV File:\n{self.logger.filename}"
        messagebox.showinfo("Simulation Metrics", report)

    def _baseline_completion_time(self):
        if not self.baseline_samples:
            return None
        return next(
            (
                sample["time"] for sample in self.baseline_samples
                if sample.get("actual_status") == "Mission Completed"
            ),
            None
        )

    def _update_assessment_banner(self, actual, in_protected):
        if self.run_had_attack and self.baseline_samples and self.metrics.samples:
            assessment = MetricsCollector.assess_vs_baseline(
                self.baseline_samples, self.metrics.samples
            )
            if assessment["mission_disrupted"] is True:
                color = COLORS["green"] if actual["status"] != "Mission Completed" else COLORS["amber"]
                delay = assessment["delay_seconds"]
                suffix = f" (+{delay:.1f}s)" if delay is not None else ""
                text = f"Assessment: {assessment['verdict']}{suffix}"
            elif assessment["mission_disrupted"] is False:
                text = f"Assessment: {assessment['verdict']}"
                color = COLORS["red"] if actual["status"] == "Mission Completed" else COLORS["cyan"]
            else:
                text = f"Assessment: {assessment['verdict']}"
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

    def show_timeline_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first."); return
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
            "Model Limitations:\n"
            "• Offline deterministic kinematic model only; no aerodynamics, wind, "
            "or real RF/GNSS propagation.\n"
            "• Rule-based detector checks synthetic telemetry/status flags alongside "
            "position disagreement, producing idealized detection metrics.\n"
            "• Short attack windows delay arrival rather than permanently stopping "
            "the UAV once fresh telemetry resumes.\n\n"
            "Remaining Real-World Safety Concerns & Safeguards:\n"
            "• Real counter-UAV interventions risk loss of control, mid-air collision, "
            "or diversion into populated/protected areas.\n"
            "• Responsible deployment requires legal authorization, human-in-the-loop "
            "approval, geofenced keep-out corridors, and safety-abort thresholds."
        )
        messagebox.showinfo("Safety Check & Remaining Limitations", details)

    def show_path_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first."); return
        SimulationGraphs.plot_path(self.metrics.samples)

    def show_deviation_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first."); return
        SimulationGraphs.plot_deviation(self.metrics.samples)

    def show_progress_graph(self):
        if not self.metrics.samples:
            messagebox.showinfo("Graph", "Run a simulation first."); return
        SimulationGraphs.plot_progress(self.metrics.samples)

    def build_live_graph(self, parent):
        figure = Figure(figsize=(10, 8), dpi=100, facecolor="#0f172a")
        path_ax, deviation_ax, progress_ax = figure.subplots(3, 1)

        for ax in (path_ax, deviation_ax, progress_ax):
            SimulationGraphs._style(ax)

        path_ax.set_title("Actual vs Reported UAV Path", color="#f8fafc")
        path_ax.set_xlabel("X Coordinate")
        path_ax.set_ylabel("Y Coordinate")
        nominal_path_line, = path_ax.plot(
            [config.UAV_START_X, config.MISSION_DESTINATION_X],
            [config.UAV_START_Y, config.MISSION_DESTINATION_Y],
            color="#94a3b8", linestyle=":", linewidth=1.6,
            label="Nominal straight-line route"
        )
        actual_line, = path_ax.plot([], [], color="#22d3ee", label="Actual Path")
        reported_line, = path_ax.plot([], [], color="#f87171", linestyle="--",
                                      label="Reported Path")
        actual_position_marker, = path_ax.plot(
            [], [], linestyle="None", marker="o", markersize=7,
            color="#22d3ee", markeredgecolor="#e2e8f0",
            label="Latest actual position"
        )
        reported_position_marker, = path_ax.plot(
            [], [], linestyle="None", marker="X", markersize=7,
            color="#f87171", markeredgecolor="#e2e8f0",
            label="Latest reported position"
        )
        attack_path_line, = path_ax.plot(
            [], [], linestyle="None", marker="o", markersize=4,
            markerfacecolor="none", markeredgecolor="#f5bd62",
            label="Attack samples"
        )
        reported_attack_path_line, = path_ax.plot(
            [], [], linestyle="None", marker="x", markersize=4,
            markeredgecolor="#f87171", label="Reported attack samples"
        )
        path_note = path_ax.text(
            0.02, 0.96, "", transform=path_ax.transAxes, va="top",
            ha="left", wrap=True, fontsize=7.5, color="#e2e8f0",
            bbox={"boxstyle": "round,pad=0.35", "facecolor": "#0f172a",
                  "edgecolor": "#475569", "alpha": 0.9}
        )
        path_ax.legend(facecolor="#1e293b", edgecolor="#475569",
                       labelcolor="#e5e7eb")

        deviation_ax.set_title(
            "Telemetry Integrity, Link & Route Effects", color="#f8fafc"
        )
        deviation_ax.set_xlabel("Simulation Time (seconds)")
        deviation_ax.set_ylabel("Normalized effect (% of configured range)")
        channel_labels = {
            "position": "Position",
            "altitude": "Altitude",
            "speed": "Speed",
            "progress": "Mission progress",
            "route_deviation": "Route deviation",
            "communication_delay": "Communication delay",
            "packet_loss": "Packet loss"
        }
        channel_colors = {
            "position": "#60a5fa",
            "altitude": "#a78bfa",
            "speed": "#34d399",
            "progress": "#f5bd62",
            "route_deviation": "#fb923c",
            "communication_delay": "#e879f9",
            "packet_loss": "#fb7185"
        }
        channel_lines = {}
        for channel, label in channel_labels.items():
            line, = deviation_ax.plot(
                [], [], color=channel_colors[channel], linewidth=1.7,
                drawstyle="steps-post" if channel == "packet_loss" else "default",
                label=label
            )
            line.set_visible(False)
            channel_lines[channel] = line

        phase_colors = {
            "before_attack": "#22d3ee",
            "during_attack": "#f87171",
            "after_attack": "#f5bd62"
        }
        phase_labels = {
            "before_attack": "Before attack",
            "during_attack": "During attack",
            "after_attack": "After attack"
        }
        phase_markers = {}
        for phase, color in phase_colors.items():
            phase_markers[phase], = deviation_ax.plot(
                [], [], linestyle="None", marker="o", markersize=3,
                color=color, label=phase_labels[phase],
                transform=deviation_ax.get_xaxis_transform()
            )
        telemetry_note = deviation_ax.text(
            0.02, 0.96, "", transform=deviation_ax.transAxes, va="top",
            ha="left", wrap=True, fontsize=7.5, color="#e2e8f0",
            bbox={"boxstyle": "round,pad=0.35", "facecolor": "#0f172a",
                  "edgecolor": "#475569", "alpha": 0.9}
        )

        progress_ax.set_title("Mission Progress", color="#f8fafc")
        progress_ax.set_xlabel("Simulation Time (seconds)")
        progress_ax.set_ylabel("Progress (%)")
        progress_ax.set_ylim(0, 105)
        actual_progress_line, = progress_ax.plot(
            [], [], color="#34d399", linewidth=2, label="Actual Progress"
        )
        reported_progress_line, = progress_ax.plot(
            [], [], color="#f87171", linestyle="--", linewidth=2,
            label="Reported Progress"
        )
        attack_progress_line, = progress_ax.plot(
            [], [], linestyle="None", marker="o", markersize=3,
            markerfacecolor="none", markeredgecolor="#f5bd62",
            label="Attack samples"
        )
        progress_note = progress_ax.text(
            0.02, 0.96, "", transform=progress_ax.transAxes, va="top",
            ha="left", wrap=True, fontsize=7.5, color="#e2e8f0",
            bbox={"boxstyle": "round,pad=0.35", "facecolor": "#0f172a",
                  "edgecolor": "#475569", "alpha": 0.9}
        )
        progress_ax.legend(facecolor="#1e293b", edgecolor="#475569",
                           labelcolor="#e5e7eb")
        figure.tight_layout(pad=2)

        canvas = FigureCanvasTkAgg(figure, master=parent)
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self.live_graph = {
            "canvas": canvas,
            "axes": (path_ax, deviation_ax, progress_ax),
            "nominal_path_line": nominal_path_line,
            "actual_line": actual_line,
            "reported_line": reported_line,
            "actual_position_marker": actual_position_marker,
            "reported_position_marker": reported_position_marker,
            "attack_path_line": attack_path_line,
            "reported_attack_path_line": reported_attack_path_line,
            "path_note": path_note,
            "channel_lines": channel_lines,
            "phase_markers": phase_markers,
            "telemetry_note": telemetry_note,
            "actual_progress_line": actual_progress_line,
            "reported_progress_line": reported_progress_line,
            "attack_progress_line": attack_progress_line,
            "progress_note": progress_note,
            "legend_signature": None
        }
        self.update_live_graph(force=True)

    def update_live_graph(self, force=False):
        if not self.live_graph:
            return

        if not force and self.dashboard_views.select() != str(self.graph_tab):
            return

        now = time.monotonic()
        if not force and now - self.last_live_graph_update < 0.2:
            return
        self.last_live_graph_update = now

        graph = self.live_graph
        if not self.metrics.samples:
            lines = [
                graph["actual_line"],
                graph["reported_line"],
                graph["actual_position_marker"],
                graph["reported_position_marker"],
                graph["attack_path_line"],
                graph["reported_attack_path_line"],
                graph["actual_progress_line"],
                graph["reported_progress_line"],
                graph["attack_progress_line"],
                *graph["channel_lines"].values(),
                *graph["phase_markers"].values()
            ]
            for line in lines:
                line.set_data([], [])
            for line in graph["channel_lines"].values():
                line.set_visible(False)
            legend = graph["axes"][1].get_legend()
            if legend:
                legend.remove()
            graph["legend_signature"] = ()
            graph["path_note"].set_text(
                SimulationGraphs.attack_annotation([], "path")
            )
            graph["telemetry_note"].set_text(
                SimulationGraphs.attack_annotation([], "telemetry")
            )
            graph["progress_note"].set_text(
                SimulationGraphs.attack_annotation([], "progress")
            )
            for ax in graph["axes"]:
                ax.relim()
                ax.autoscale_view()
            graph["axes"][2].set_ylim(0, 105)
            graph["canvas"].draw_idle()
            return

        all_samples = self.metrics.samples
        samples = self._render_samples(all_samples)
        times = [sample["time"] for sample in samples]
        attacked = [
            sample for sample in samples
            if sample.get("attack") not in (None, "", "None")
        ]
        graph["actual_line"].set_data(
            [sample["actual_x"] for sample in samples],
            [sample["actual_y"] for sample in samples]
        )
        graph["reported_line"].set_data(
            [sample["reported_x"] for sample in samples],
            [sample["reported_y"] for sample in samples]
        )
        latest = samples[-1]
        graph["actual_position_marker"].set_data(
            [latest["actual_x"]], [latest["actual_y"]]
        )
        graph["reported_position_marker"].set_data(
            [latest["reported_x"]], [latest["reported_y"]]
        )
        graph["attack_path_line"].set_data(
            [sample["actual_x"] for sample in attacked],
            [sample["actual_y"] for sample in attacked]
        )
        graph["reported_attack_path_line"].set_data(
            [sample["reported_x"] for sample in attacked],
            [sample["reported_y"] for sample in attacked]
        )
        graph["path_note"].set_text(
            SimulationGraphs.attack_annotation(all_samples, "path")
        )

        telemetry_series = SimulationGraphs.telemetry_series(samples)
        for channel, line in graph["channel_lines"].items():
            values = telemetry_series[channel]
            line.set_data(times, values)
            line.set_visible(any(abs(value) > 0.001 for value in values))

        phase_marker_y = {
            "before_attack": 0.03,
            "during_attack": 0.07,
            "after_attack": 0.11
        }
        for phase, line in graph["phase_markers"].items():
            phase_times = [
                sample["time"] for sample in samples
                if sample["attack_phase"] == phase
            ]
            line.set_data(
                phase_times, [phase_marker_y[phase]] * len(phase_times)
            )
        graph["telemetry_note"].set_text(
            SimulationGraphs.attack_annotation(all_samples, "telemetry")
        )
        deviation_ax = graph["axes"][1]
        visible_lines = [
            line for line in graph["channel_lines"].values()
            if line.get_visible()
        ]
        visible_lines.extend(
            line for line in graph["phase_markers"].values()
            if len(line.get_xdata()) > 0
        )
        legend_signature = tuple(line.get_label() for line in visible_lines)
        if legend_signature != graph["legend_signature"]:
            legend = deviation_ax.get_legend()
            if legend:
                legend.remove()
            if visible_lines:
                deviation_ax.legend(
                    handles=visible_lines,
                    labels=legend_signature,
                    facecolor="#1e293b", edgecolor="#475569",
                    labelcolor="#e5e7eb", fontsize=7
                )
            graph["legend_signature"] = legend_signature

        graph["actual_progress_line"].set_data(
            times, [sample["progress"] for sample in samples]
        )
        graph["reported_progress_line"].set_data(
            times,
            [sample["reported_progress"] for sample in samples]
        )
        graph["attack_progress_line"].set_data(
            [sample["time"] for sample in attacked],
            [sample["progress"] for sample in attacked]
        )
        graph["progress_note"].set_text(
            SimulationGraphs.attack_annotation(all_samples, "progress")
        )
        for ax in graph["axes"]:
            ax.relim()
            ax.autoscale_view()
        graph["axes"][1].set_ylim(bottom=0)
        graph["axes"][2].set_ylim(0, 105)
        graph["canvas"].draw_idle()

    @classmethod
    def _render_samples(cls, samples):
        if len(samples) <= cls.LIVE_GRAPH_MAX_POINTS:
            return samples

        stride = math.ceil(len(samples) / cls.LIVE_GRAPH_MAX_POINTS)
        rendered = samples[::stride]
        if rendered[-1] is not samples[-1]:
            rendered.append(samples[-1])
        return rendered

    def show_comparison_graph(self):
        baseline = self.baseline_samples
        attacked = self.attacked_samples
        if self.run_started and self.metrics.samples:
            current_samples = [sample.copy() for sample in self.metrics.samples]
            if self.run_had_attack:
                attacked = current_samples
            else:
                baseline = current_samples

        if baseline and attacked:
            SimulationGraphs.plot_comparison(baseline, attacked)
        elif self.metrics.samples and self.run_had_attack:
            SimulationGraphs.plot_attack_phases(self.metrics.samples)
        else:
            messagebox.showinfo(
                "Graph Comparison",
                "Run and reset a baseline simulation, then run an attack simulation "
                "to compare the two. The live graph shows before/during/after attack phases."
            )

    def show_flights(self):
        t = self.engine.uav.get_telemetry()
        messagebox.showinfo("Fleet / Flights", f"UAV-01\nStatus: {t['status']}\nPosition: ({t['x']:.2f}, {t['y']:.2f})\nAltitude: {t['altitude']:.1f} m\nSpeed: {t['speed']:.2f}")

    def show_missions(self):
        t = self.engine.uav.get_telemetry()
        messagebox.showinfo(
            "Mission Control",
            f"Scenario: {config.SCENARIO_NAME} "
            f"({config.SCENARIO_SCOPE})\n"
            f"Mission: unauthorized simulated UAV approaches "
            f"{config.PROTECTED_AREA_NAME}\nStatus: {t['status']}\n"
            f"Progress: {t['progress']:.1f}%\n"
            f"Destination: ({config.MISSION_DESTINATION_X:.2f}, "
            f"{config.MISSION_DESTINATION_Y:.2f}) sim units\n"
            f"On-time success: {config.MISSION_SUCCESS_CRITERION}"
        )

    def show_networks(self):
        messagebox.showinfo("Network Security", f"Network state: {'SECURE' if not self.detector.alerts else 'UNDER OBSERVATION'}\nActive alerts: {len(self.detector.alerts)}\nSafety violations: {len(self.safety.violations)}")

    def show_settings(self):
        window = tk.Toplevel(self.root)
        window.title("Simulation Settings")
        window.geometry("420x360")
        window.configure(bg=COLORS["panel"])
        window.transient(self.root)
        tk.Label(window, text="SIMULATION SETTINGS", bg=COLORS["panel"], fg=COLORS["blue"],
                 font=("Segoe UI", 12, "bold")).pack(pady=16)
        tk.Label(window, text="Physics step interval (milliseconds)", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=("Segoe UI", 9)).pack(anchor="w", padx=24)
        interval = tk.IntVar(value=config.SIMULATION_INTERVAL)
        scale = tk.Scale(window, from_=50, to=500, resolution=50, orient=tk.HORIZONTAL,
                         variable=interval, bg=COLORS["panel"], fg=COLORS["text"],
                         highlightthickness=0, troughcolor="#31445a", activebackground=COLORS["blue"])
        scale.pack(fill=tk.X, padx=24, pady=8)

        tk.Label(window, text="Demo playback speed (UI rate; preserves 0.1s physics)",
                 bg=COLORS["panel"], fg=COLORS["muted"],
                 font=("Segoe UI", 9)).pack(anchor="w", padx=24, pady=(8, 0))
        speed_var = tk.IntVar(value=self.playback_speed)
        speed_scale = tk.Scale(window, from_=1, to=10, resolution=1, orient=tk.HORIZONTAL,
                               variable=speed_var, bg=COLORS["panel"], fg=COLORS["text"],
                               highlightthickness=0, troughcolor="#31445a", activebackground=COLORS["blue"])
        speed_scale.pack(fill=tk.X, padx=24, pady=8)

        def apply_settings():
            config.SIMULATION_INTERVAL = interval.get()
            self.playback_speed = speed_var.get()
            messagebox.showinfo(
                "Settings",
                f"Applied: {config.SIMULATION_INTERVAL} ms step, "
                f"{self.playback_speed}x demo playback."
            )
            window.destroy()

        tk.Button(window, text="APPLY SETTINGS", command=apply_settings, bg="#176f62",
                  fg="white", bd=0, padx=12, pady=8, cursor="hand2",
                  font=("Segoe UI", 9, "bold")).pack(pady=14)

    def open_3d_simulator(self):
        if self.window_3d is not None:
            try:
                if self.window_3d.winfo_exists():
                    self.window_3d.deiconify()
                    self.window_3d.lift()
                    self.window_3d.focus_force()
                    return
            except tk.TclError:
                pass

        window = tk.Toplevel(self.root)
        self.window_3d = window

        def handle_3d_close():
            self.window_3d = None
            self.app_3d = None

        self.app_3d = AntiDrone3DApp(window, on_close=handle_3d_close)

    def close(self):
        if self.app_3d is not None:
            try:
                self.app_3d.close()
            except Exception:
                pass
        self.engine.stop()
        self.root.destroy()
