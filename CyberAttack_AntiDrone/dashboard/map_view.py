import tkinter as tk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

import config


class MapView:
    def __init__(self, parent):
        self.figure = Figure(figsize=(7, 5), dpi=100, facecolor="#111827")
        self.ax = self.figure.add_subplot(111)

        self.ax.set_title("UAV Navigation Map", color="#e5e7eb", fontweight="bold", pad=12)
        self.ax.set_xlabel("X Coordinate", color="#94a3b8")
        self.ax.set_ylabel("Y Coordinate", color="#94a3b8")
        self.ax.set_xlim(config.SAFE_BOUNDARY_MIN, config.MAP_WIDTH)
        self.ax.set_ylim(config.SAFE_BOUNDARY_MIN, config.MAP_HEIGHT)
        self.ax.set_facecolor("#0f172a")
        self.ax.grid(True, color="#334155", alpha=0.55)
        self.ax.tick_params(colors="#94a3b8")
        for spine in self.ax.spines.values():
            spine.set_color("#475569")

        self.path_x = []
        self.path_y = []

        self.ax.plot(
            [config.UAV_START_X, config.MISSION_DESTINATION_X],
            [config.UAV_START_Y, config.MISSION_DESTINATION_Y],
            "--", color="#64748b", linewidth=1.5, label="Planned Route"
        )
        self.ax.plot(
            [config.MISSION_DESTINATION_X], [config.MISSION_DESTINATION_Y],
            "x", color="#fbbf24", markersize=11, markeredgewidth=3,
            label="Destination"
        )
        self.uav_point, = self.ax.plot(
            [config.UAV_START_X], [config.UAV_START_Y],
            "o", color="#22d3ee", markersize=10, markeredgecolor="#cffafe",
            markeredgewidth=1.5, label="UAV Position"
        )
        self.path_line, = self.ax.plot([], [], color="#38bdf8", linewidth=2,
                                       label="Actual Path")

        legend = self.ax.legend(facecolor="#1e293b", edgecolor="#475569",
                                labelcolor="#e5e7eb", loc="upper left")
        self.figure.subplots_adjust(left=0.10, right=0.97, top=0.92, bottom=0.10)

        toolbar = tk.Frame(parent, bg="#0d1a2b", height=34)
        toolbar.pack(side=tk.BOTTOM, fill=tk.X)

        tk.Button(toolbar, text="RESET VIEW", command=self.reset_view,
                  bg="#111d2e", fg="#9fb0c3", bd=0, padx=8, pady=5,
                  font=("Segoe UI", 8, "bold"), cursor="hand2").pack(side=tk.LEFT, padx=6, pady=4)
        tk.Button(toolbar, text="CENTER UAV", command=self.center_uav,
                  bg="#17324d", fg="#87c9ff", bd=0, padx=8, pady=5,
                  font=("Segoe UI", 8, "bold"), cursor="hand2").pack(side=tk.LEFT, padx=2, pady=4)

        self.canvas = FigureCanvasTkAgg(self.figure, master=parent)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

    def update(self, x, y):
        self.path_x.append(x)
        self.path_y.append(y)
        self.uav_point.set_data([x], [y])
        self.path_line.set_data(self.path_x, self.path_y)
        self.canvas.draw_idle()

    def reset(self):
        self.path_x.clear()
        self.path_y.clear()
        self.uav_point.set_data([config.UAV_START_X], [config.UAV_START_Y])
        self.path_line.set_data([], [])
        self.canvas.draw_idle()

    def reset_view(self):
        self.ax.set_xlim(config.SAFE_BOUNDARY_MIN, config.MAP_WIDTH)
        self.ax.set_ylim(config.SAFE_BOUNDARY_MIN, config.MAP_HEIGHT)
        self.canvas.draw_idle()

    def center_uav(self):
        if not self.path_x:
            x, y = config.UAV_START_X, config.UAV_START_Y
        else:
            x, y = self.path_x[-1], self.path_y[-1]
        self.ax.set_xlim(
            max(config.SAFE_BOUNDARY_MIN, x - 25),
            min(config.MAP_WIDTH, x + 25)
        )
        self.ax.set_ylim(
            max(config.SAFE_BOUNDARY_MIN, y - 25),
            min(config.MAP_HEIGHT, y + 25)
        )
        self.canvas.draw_idle()
