import tkinter as tk


class TelemetryPanel:
    def __init__(self, parent):
        self.frame = tk.LabelFrame(
            parent,
            text="  REPORTED TELEMETRY  ",
            padx=12,
            pady=10,
            bg="#111827",
            fg="#dbeafe",
            bd=1,
            relief="solid",
            font=("Segoe UI", 10, "bold")
        )
        self.frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        self.labels = {}
        fields = [
            ("X Position", " km", "#60a5fa"),
            ("Y Position", " km", "#60a5fa"),
            ("Altitude", " m", "#a78bfa"),
            ("Speed", " units/s", "#34d399"),
            ("Reported Progress", "", "#22d3ee"),
            ("UAV Status", "", "#fbbf24"),
            ("Security Status", "", "#34d399")
        ]

        for field, unit, color in fields:
            row = tk.Frame(self.frame, bg="#111827")
            row.pack(fill=tk.X, pady=5)

            tk.Label(row, text=field.upper(), width=21, anchor="w",
                     bg="#111827", fg="#94a3b8",
                     font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT)

            value = tk.Label(row, text="--", anchor="e",
                             bg="#111827", fg=color,
                             font=("Segoe UI", 10, "bold"))
            value.pack(side=tk.RIGHT, expand=True, fill=tk.X)
            self.labels[field] = value

    def update(self, telemetry, security_status):
        values = {
            "X Position": f"{telemetry.get('x', 0):.2f}",
            "Y Position": f"{telemetry.get('y', 0):.2f}",
            "Altitude": f"{telemetry.get('altitude', 0):.1f}",
            "Speed": f"{telemetry.get('speed', 0):.2f}",
            "Reported Progress": f"{telemetry.get('progress', 0):.1f}%",
            "UAV Status": telemetry.get("status", "Unknown"),
            "Security Status": security_status
        }

        for field, value in values.items():
            label = self.labels[field]
            label.config(text=str(value))
            if field == "Security Status":
                color = "#34d399" if security_status == "SYSTEM NORMAL" else "#f87171"
                label.config(fg=color)

    def reset(self):
        for label in self.labels.values():
            label.config(text="--", fg="#94a3b8")
