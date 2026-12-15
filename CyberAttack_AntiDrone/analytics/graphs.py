import math

import matplotlib.pyplot as plt

import config
from analytics.metrics import MetricsCollector


class SimulationGraphs:
    TELEMETRY_CHANNELS = (
        ("position", "Position", "#60a5fa"),
        ("altitude", "Altitude", "#a78bfa"),
        ("speed", "Speed", "#34d399"),
        ("progress", "Progress", "#f5bd62"),
        ("route_deviation", "Route deviation", "#fb923c"),
        ("communication_delay", "Communication delay", "#e879f9"),
        ("packet_loss", "Packet loss", "#fb7185")
    )

    ATTACK_EFFECTS = {
        "GPS Spoofing": (
            "The controller follows the offset GPS position, diverting the "
            "actual route and delaying mission completion."
        ),
        "Communication Delay": (
            "The controller enters a safe hold when telemetry delay reaches "
            "the configured threshold."
        ),
        "Replay Attack": (
            "Replayed state triggers a safe hold until fresh telemetry is "
            "available."
        ),
        "Signal Jamming": (
            "The controller holds on dropped packets and resumes when "
            "telemetry is delivered."
        ),
        "Altitude Spoofing": (
            "A reported altitude above the operating limit triggers a safe "
            "hold; physical altitude remains bounded."
        ),
        "Man-in-the-Middle": (
            "Tampered position guidance diverts the actual route while speed "
            "and progress reports are also altered."
        )
    }

    @staticmethod
    def _style(ax):
        ax.set_facecolor("#111827")
        ax.tick_params(colors="#94a3b8")
        ax.xaxis.label.set_color("#cbd5e1")
        ax.yaxis.label.set_color("#cbd5e1")
        ax.title.set_color("#f8fafc")
        ax.grid(True, color="#334155", alpha=0.55)
        for spine in ax.spines.values():
            spine.set_color("#475569")

    @staticmethod
    def attack_name(samples):
        return next(
            (
                sample.get("attack")
                for sample in reversed(samples)
                if sample.get("attack") not in (None, "", "None")
            ),
            None
        )

    @staticmethod
    def normalized_disagreement(sample, channel):
        if channel == "position":
            value = sample.get("deviation", 0) or 0
            scale = math.hypot(config.MAP_WIDTH, config.MAP_HEIGHT)
        elif channel == "altitude":
            actual = sample.get("actual_altitude")
            reported = sample.get("reported_altitude")
            if actual is None or reported is None:
                return 0
            value = abs(reported - actual)
            scale = max(abs(config.UAV_MAX_ALTITUDE), 1)
        elif channel == "speed":
            actual = sample.get("actual_speed")
            reported = sample.get("reported_speed")
            if actual is None or reported is None:
                return 0
            value = abs(reported - actual)
            scale = max(abs(config.UAV_SPEED), 1)
        elif channel == "progress":
            value = abs(
                sample.get("reported_progress", sample.get("progress", 0))
                - sample.get("progress", 0)
            )
            scale = 100
        elif channel == "route_deviation":
            value = sample.get("route_deviation", 0) or 0
            scale = math.hypot(config.MAP_WIDTH, config.MAP_HEIGHT)
        elif channel == "communication_delay":
            value = sample.get("communication_delay", 0) or 0
            scale = max(config.COMMUNICATION_DELAY_THRESHOLD, 1)
        elif channel == "packet_loss":
            return 100 if sample.get("packet_loss", False) else 0
        else:
            raise ValueError(f"Unknown telemetry channel: {channel}")

        return value / scale * 100

    @classmethod
    def telemetry_series(cls, samples):
        return {
            channel: [
                cls.normalized_disagreement(sample, channel)
                for sample in samples
            ]
            for channel, _, _ in cls.TELEMETRY_CHANNELS
        }

    @classmethod
    def attack_annotation(cls, samples, graph):
        attack = cls.attack_name(samples)
        if not attack:
            return "Baseline run: no simulated attack selected."

        parts = [part.strip() for part in str(attack).split("+")]
        if len(parts) > 1:
            effect = " ".join(
                cls.ATTACK_EFFECTS.get(part, "Synthetic effect recorded.")
                for part in parts
            )
        else:
            effect = cls.ATTACK_EFFECTS.get(
                attack, "Synthetic telemetry effect recorded."
            )
        attacked = [
            sample for sample in samples
            if sample.get("attack") == attack
        ]
        if not attacked:
            return f"{attack}: {effect}"

        if graph == "path":
            max_deviation = max(
                (sample.get("deviation", 0) or 0 for sample in attacked),
                default=0
            )
            max_route_deviation = max(
                (sample.get("route_deviation", 0) or 0 for sample in attacked),
                default=0
            )
            position_result = (
                f"Peak position disagreement: {max_deviation:.2f}; "
                f"maximum route deviation: {max_route_deviation:.2f}."
                if max_deviation
                else (
                    "No position disagreement observed for this effect; "
                    f"maximum route deviation: {max_route_deviation:.2f}."
                )
            )
            latest = attacked[-1]
            control_status = latest.get("control_status", "NOMINAL")
            outcome = latest.get("mission_outcome", "IN PROGRESS")
            return (
                f"{attack}: {effect}\n{position_result} "
                f"Control: {control_status}; outcome: {outcome}. "
                "Attack samples are circled on the actual path and marked "
                "with X on the reported path; overlap can reflect safe hold."
            )

        if graph == "progress":
            max_difference = max(
                (
                    abs(
                        sample.get(
                            "reported_progress", sample.get("progress", 0)
                        ) - sample.get("progress", 0)
                    )
                    for sample in attacked
                ),
                default=0
            )
            latest = attacked[-1]
            actual_progress = latest.get("progress", 0)
            outcome = latest.get("mission_outcome", "IN PROGRESS")
            control_status = latest.get("control_status", "NOMINAL")
            return (
                f"{attack}: {effect}\n"
                f"Peak reported-progress difference: {max_difference:.1f} "
                "percentage points; actual progress is the physical reference. "
                f"Latest actual progress: {actual_progress:.1f}% "
                f"({outcome}; {control_status})."
            )

        latest = attacked[-1]
        changed_channels = [
            label
            for channel, label, _ in cls.TELEMETRY_CHANNELS
            if any(
                abs(cls.normalized_disagreement(sample, channel)) > 0.001
                for sample in attacked
            )
        ]
        statuses = []
        for key in (
            "gps_status", "communication_status", "replay_status",
            "jamming_status", "altitude_status", "mitm_status",
            "control_status"
        ):
            status = latest.get(key, "NORMAL" if key != "control_status" else "")
            if status not in ("NORMAL", "NOMINAL", ""):
                if status:
                    statuses.append(status)
        packet_loss_rate = sum(
            sample.get("packet_loss", False) for sample in attacked
        ) / len(attacked) * 100
        if packet_loss_rate:
            statuses.append(f"packet loss {packet_loss_rate:.0f}%")
        status_text = ", ".join(statuses) or "no abnormal status flag"
        channel_text = ", ".join(changed_channels) or "no numeric mismatch yet"
        return (
            f"{attack}: {effect}\n"
            f"Observed: {channel_text}; status: {status_text}."
        )

    @classmethod
    def plot_telemetry_disagreement(cls, ax, samples, label_suffix=""):
        times = [sample["time"] for sample in samples]
        series = cls.telemetry_series(samples)
        plotted = []
        for channel, label, color in cls.TELEMETRY_CHANNELS:
            values = series[channel]
            if not any(abs(value) > 0.001 for value in values):
                continue
            display_label = f"{label}{label_suffix}"
            if channel == "packet_loss":
                line, = ax.step(
                    times, values, where="post", color=color, linewidth=1.8,
                    label=display_label
                )
            else:
                line, = ax.plot(
                    times, values, color=color, linewidth=1.7,
                    label=display_label
                )
            plotted.append(line)
        if plotted:
            ax.legend(
                facecolor="#1e293b", edgecolor="#475569",
                labelcolor="#e5e7eb", fontsize=8
            )
        return plotted

    @staticmethod
    def _attack_note(ax, samples, graph):
        ax.text(
            0.02, 0.96, SimulationGraphs.attack_annotation(samples, graph),
            transform=ax.transAxes, va="top", ha="left", wrap=True,
            fontsize=7.5, color="#e2e8f0",
            bbox={
                "boxstyle": "round,pad=0.35",
                "facecolor": "#0f172a",
                "edgecolor": "#475569",
                "alpha": 0.9
            }
        )

    @staticmethod
    def plot_path(samples):
        if not samples:
            return
        actual_x = [s["actual_x"] for s in samples]
        actual_y = [s["actual_y"] for s in samples]
        reported_x = [s["reported_x"] for s in samples]
        reported_y = [s["reported_y"] for s in samples]

        fig, ax = plt.subplots(figsize=(9, 6), facecolor="#0f172a")
        SimulationGraphs._style(ax)
        ax.plot(
            [config.UAV_START_X, config.MISSION_DESTINATION_X],
            [config.UAV_START_Y, config.MISSION_DESTINATION_Y],
            color="#94a3b8", linestyle=":", linewidth=1.6,
            label="Nominal straight-line route"
        )
        ax.plot(actual_x, actual_y, color="#22d3ee", linewidth=2.2, label="Actual UAV Path")
        ax.plot(reported_x, reported_y, color="#f87171", linestyle="--", linewidth=1.8, label="Reported UAV Path")
        attacked = [
            sample for sample in samples
            if sample.get("attack") not in (None, "", "None")
        ]
        if attacked:
            ax.plot(
                [sample["actual_x"] for sample in attacked],
                [sample["actual_y"] for sample in attacked],
                linestyle="None", marker="o", markersize=4,
                markerfacecolor="none", markeredgecolor="#f5bd62",
                label="Attack samples"
            )
            ax.plot(
                [sample["reported_x"] for sample in attacked],
                [sample["reported_y"] for sample in attacked],
                linestyle="None", marker="x", markersize=4,
                markeredgecolor="#f87171",
                label="Reported attack samples"
            )
        SimulationGraphs._attack_note(ax, samples, "path")
        ax.set_xlabel("X Coordinate")
        ax.set_ylabel("Y Coordinate")
        ax.set_title("Actual vs Reported UAV Path", fontsize=13, fontweight="bold")
        ax.legend(facecolor="#1e293b", edgecolor="#475569", labelcolor="#e5e7eb")
        fig.tight_layout()
        plt.show()

    @staticmethod
    def plot_deviation(samples):
        if not samples:
            return

        fig, ax = plt.subplots(figsize=(9, 5), facecolor="#0f172a")
        SimulationGraphs._style(ax)
        SimulationGraphs.plot_telemetry_disagreement(ax, samples)
        SimulationGraphs._attack_note(ax, samples, "telemetry")
        ax.set_ylim(bottom=0)
        ax.set_xlabel("Simulation Time (seconds)")
        ax.set_ylabel("Normalized effect (% of configured range)")
        ax.set_title(
            "Telemetry Integrity, Link & Route Effects",
            fontsize=13, fontweight="bold"
        )
        fig.tight_layout()
        plt.show()

    @staticmethod
    def plot_progress(samples):
        if not samples:
            return
        times = [s["time"] for s in samples]
        actual_progress = [s["progress"] for s in samples]
        reported_progress = [
            s.get("reported_progress", s["progress"]) for s in samples
        ]

        fig, ax = plt.subplots(figsize=(9, 5), facecolor="#0f172a")
        SimulationGraphs._style(ax)
        ax.fill_between(times, actual_progress, 0, color="#34d399", alpha=0.12)
        ax.plot(times, actual_progress, color="#34d399", linewidth=2.4,
                label="Actual Progress")
        ax.plot(times, reported_progress, color="#f87171", linestyle="--",
                linewidth=2, label="Reported Progress")
        attacked = [
            sample for sample in samples
            if sample.get("attack") not in (None, "", "None")
        ]
        if attacked:
            ax.plot(
                [sample["time"] for sample in attacked],
                [sample["progress"] for sample in attacked],
                linestyle="None", marker="o", markersize=3,
                markerfacecolor="none", markeredgecolor="#f5bd62",
                label="Attack samples"
            )
        SimulationGraphs._attack_note(ax, samples, "progress")
        ax.set_ylim(0, 105)
        ax.set_xlabel("Simulation Time (seconds)")
        ax.set_ylabel("Mission Progress (%)")
        ax.set_title("Actual vs Reported Mission Progress", fontsize=13,
                     fontweight="bold")
        ax.legend(facecolor="#1e293b", edgecolor="#475569",
                  labelcolor="#e5e7eb")
        fig.tight_layout()
        plt.show()

    @staticmethod
    def plot_detection_timeline(samples, save_path=None):
        if not samples:
            return
        times = [s["time"] for s in samples]
        detected = [1 if s["detected"] else 0 for s in samples]

        fig, ax = plt.subplots(figsize=(9, 4.5), facecolor="#0f172a")
        SimulationGraphs._style(ax)
        colors = ["#ef4444" if value else "#475569" for value in detected]
        ax.scatter(times, detected, c=colors, s=28, alpha=0.9)
        ax.plot(times, detected, color="#64748b", linewidth=1, alpha=0.7)

        attacked = [
            s for s in samples if s.get("attack") not in (None, "", "None")
        ]
        if attacked:
            attack_start = attacked[0].get("attack_start_time")
            if attack_start is None:
                attack_start = attacked[0]["time"]
            first_det = attacked[-1].get("first_detection_time")
            first_dec = attacked[-1].get("first_decision_time")
            ax.axvspan(
                attack_start, attacked[-1]["time"],
                color="#f5bd62", alpha=0.12, label="Attack Window"
            )
            if first_det is not None:
                ax.axvline(
                    first_det, color="#ef4444", linestyle="--",
                    linewidth=1.5, label=f"First Detection ({first_det:.1f}s)"
                )
            if first_dec is not None:
                ax.axvline(
                    first_dec, color="#a78bfa", linestyle=":",
                    linewidth=1.5, label=f"First Decision ({first_dec:.1f}s)"
                )

        completed_time = next(
            (s["time"] for s in samples
             if s.get("actual_status") == "Mission Completed"),
            None
        )
        if completed_time is not None:
            ax.axvline(
                completed_time, color="#34d399", linestyle="-.",
                linewidth=1.5, label=f"Mission Completed ({completed_time:.1f}s)"
            )

        ax.set_yticks([0, 1], ["Normal", "Threat Detected"])
        ax.set_xlabel("Simulation Time (seconds)")
        ax.set_title(
            "Attack, Detection, Decision & Outcome Timeline",
            fontsize=13, fontweight="bold"
        )
        if attacked or completed_time is not None:
            ax.legend(facecolor="#1e293b", edgecolor="#475569",
                      labelcolor="#e5e7eb", fontsize=8, loc="center right")
        fig.tight_layout()
        if save_path:
            fig.savefig(save_path, dpi=150, facecolor=fig.get_facecolor())
            plt.close(fig)
        else:
            plt.show()

    @staticmethod
    def plot_comparison(baseline, attacked, save_path=None):
        assessment = MetricsCollector.assess_vs_baseline(baseline, attacked)
        attack_label = SimulationGraphs.attack_name(attacked) or "Attack"
        baseline_t = assessment["baseline_completion_time"]
        attacked_t = assessment["attacked_completion_time"]
        delay_s = assessment["delay_seconds"]
        timing_text = (
            f"Baseline: {baseline_t:.1f}s | {attack_label}: {attacked_t:.1f}s "
            f"(+{delay_s:.1f}s)"
            if baseline_t is not None and attacked_t is not None
            and delay_s is not None
            else (
                f"Baseline: {baseline_t:.1f}s | {attack_label}: not completed"
                if baseline_t is not None
                else "Baseline incomplete"
            )
        )

        fig, (path_ax, deviation_ax, progress_ax) = plt.subplots(
            3, 1, figsize=(9, 11.5), facecolor="#0f172a"
        )
        fig.suptitle(
            f"{assessment['verdict']}\n"
            f"{timing_text} | Max route dev: "
            f"{assessment['maximum_route_deviation']:.2f}\n"
            f"Safety: {assessment['safety_outcome']} "
            f"({assessment['safety_violations']} violations)",
            color="#f8fafc", fontsize=9.5, fontweight="bold", y=0.985
        )
        for ax in (path_ax, deviation_ax, progress_ax):
            SimulationGraphs._style(ax)

        path_ax.plot(
            [sample["actual_x"] for sample in baseline],
            [sample["actual_y"] for sample in baseline],
            color="#22d3ee", linewidth=2, label="Baseline Path"
        )
        path_ax.plot(
            [config.UAV_START_X, config.MISSION_DESTINATION_X],
            [config.UAV_START_Y, config.MISSION_DESTINATION_Y],
            color="#94a3b8", linestyle=":", linewidth=1.6,
            label="Nominal straight-line route"
        )
        path_ax.plot(
            [sample["actual_x"] for sample in attacked],
            [sample["actual_y"] for sample in attacked],
            color="#f87171", linewidth=2, label="Attacked Actual Path"
        )
        path_ax.plot(
            [sample["reported_x"] for sample in attacked],
            [sample["reported_y"] for sample in attacked],
            color="#f5bd62", linestyle="--", linewidth=1.8,
            label="Attacked Reported Path"
        )
        attacked_samples = [
            sample for sample in attacked
            if sample.get("attack") not in (None, "", "None")
        ]
        if attacked_samples:
            path_ax.plot(
                [sample["actual_x"] for sample in attacked_samples],
                [sample["actual_y"] for sample in attacked_samples],
                linestyle="None", marker="o", markersize=4,
                markerfacecolor="none", markeredgecolor="#f5bd62",
                label="Attack samples"
            )
            path_ax.plot(
                [sample["reported_x"] for sample in attacked_samples],
                [sample["reported_y"] for sample in attacked_samples],
                linestyle="None", marker="x", markersize=4,
                markeredgecolor="#f87171",
                label="Reported attack samples"
            )
        SimulationGraphs._attack_note(path_ax, attacked, "path")
        path_ax.set_xlabel("X Coordinate")
        path_ax.set_ylabel("Y Coordinate")
        path_ax.set_title("Baseline vs Attacked Path", fontsize=13, fontweight="bold")
        path_ax.legend(facecolor="#1e293b", edgecolor="#475569",
                       labelcolor="#e5e7eb")

        SimulationGraphs.plot_telemetry_disagreement(
            deviation_ax, attacked, " under attack"
        )
        SimulationGraphs._attack_note(deviation_ax, attacked, "telemetry")
        deviation_ax.set_ylim(bottom=0)
        deviation_ax.set_xlabel("Simulation Time (seconds)")
        deviation_ax.set_ylabel("Normalized effect (% of configured range)")
        deviation_ax.set_title("Attack Telemetry Effects vs Baseline",
                               fontsize=13,
                               fontweight="bold")

        progress_ax.plot(
            [sample["time"] for sample in baseline],
            [sample["progress"] for sample in baseline],
            color="#22d3ee", linewidth=2, label="Baseline Progress"
        )
        progress_ax.plot(
            [sample["time"] for sample in attacked],
            [sample["progress"] for sample in attacked],
            color="#f87171", linewidth=2, label="Attacked Actual Progress"
        )
        progress_ax.plot(
            [sample["time"] for sample in attacked],
            [sample.get("reported_progress", sample["progress"])
             for sample in attacked],
            color="#f5bd62", linestyle="--", linewidth=1.8,
            label="Attacked Reported Progress"
        )
        if attacked_samples:
            progress_ax.plot(
                [sample["time"] for sample in attacked_samples],
                [sample["progress"] for sample in attacked_samples],
                linestyle="None", marker="o", markersize=3,
                markerfacecolor="none", markeredgecolor="#f5bd62",
                label="Attack samples"
            )
        SimulationGraphs._attack_note(progress_ax, attacked, "progress")
        progress_ax.set_ylim(0, 105)
        progress_ax.set_xlabel("Simulation Time (seconds)")
        progress_ax.set_ylabel("Mission Progress (%)")
        progress_ax.set_title("Baseline vs Attacked Progress", fontsize=13,
                              fontweight="bold")
        progress_ax.legend(facecolor="#1e293b", edgecolor="#475569",
                           labelcolor="#e5e7eb")
        fig.tight_layout(rect=(0, 0, 1, 0.945))
        if save_path:
            fig.savefig(save_path, dpi=150, facecolor=fig.get_facecolor())
            plt.close(fig)
        else:
            plt.show()

    @staticmethod
    def plot_attack_phases(samples):
        phases = (
            ("before_attack", "Before attack", "#22d3ee"),
            ("during_attack", "During attack", "#f87171"),
            ("after_attack", "After attack", "#f5bd62")
        )
        fig, ax = plt.subplots(figsize=(9, 5), facecolor="#0f172a")
        SimulationGraphs._style(ax)
        for phase, label, color in phases:
            phase_samples = [
                sample for sample in samples
                if sample.get("attack_phase") == phase
            ]
            if phase_samples:
                ax.scatter(
                    [sample["time"] for sample in phase_samples],
                    [sample["deviation"] for sample in phase_samples],
                    color=color, marker="o", s=12,
                    label=label
                )
        SimulationGraphs._attack_note(ax, samples, "path")
        ax.set_xlabel("Simulation Time (seconds)")
        ax.set_ylabel("Position Deviation")
        ax.set_title("Deviation Before, During, and After Attack",
                     fontsize=13, fontweight="bold")
        ax.legend(facecolor="#1e293b", edgecolor="#475569",
                  labelcolor="#e5e7eb")
        fig.tight_layout()
        plt.show()

    @staticmethod
    def plot_experiment_summary(summary_rows, save_path=None):
        if not summary_rows:
            return
        labels = [row["scenario"] for row in summary_rows]
        completion_times = [
            row.get("mean_completion_time_seconds") or 0 for row in summary_rows
        ]
        peak_errors = [
            row.get("mean_peak_position_error") or 0 for row in summary_rows
        ]
        route_devs = [
            row.get("maximum_route_deviation") or 0 for row in summary_rows
        ]
        baseline_deadline = summary_rows[0].get("baseline_deadline_seconds")

        fig, (time_ax, dev_ax) = plt.subplots(
            2, 1, figsize=(10.5, 8), facecolor="#0f172a"
        )
        for ax in (time_ax, dev_ax):
            SimulationGraphs._style(ax)

        x_pos = list(range(len(labels)))
        bar_colors = [
            "#22d3ee" if label == "Baseline" else "#f87171"
            for label in labels
        ]
        bars = time_ax.bar(x_pos, completion_times, color=bar_colors, width=0.55)
        if baseline_deadline is not None:
            time_ax.axhline(
                baseline_deadline, color="#34d399", linestyle="--",
                linewidth=1.6,
                label=f"Baseline Deadline ({baseline_deadline:.1f} s)"
            )
        for bar, value in zip(bars, completion_times):
            time_ax.text(
                bar.get_x() + bar.get_width() / 2, value + 0.8,
                f"{value:.1f}s", ha="center", va="bottom",
                color="#e5e7eb", fontsize=8
            )
        time_ax.set_xticks(x_pos, labels, rotation=15, ha="right")
        time_ax.set_ylabel("Mean Completion Time (s)")
        time_ax.set_title(
            "Mission Completion Time vs. Paired Baseline Deadline (Simulated)",
            fontsize=12, fontweight="bold"
        )
        time_ax.set_ylim(0, max(completion_times, default=120) * 1.14)
        time_ax.legend(facecolor="#1e293b", edgecolor="#475569",
                       labelcolor="#e5e7eb", fontsize=8)

        width = 0.36
        bars_err = dev_ax.bar(
            [p - width / 2 for p in x_pos], peak_errors, width=width,
            color="#60a5fa", label="Peak Position Disagreement (sim units)"
        )
        bars_route = dev_ax.bar(
            [p + width / 2 for p in x_pos], route_devs, width=width,
            color="#fb923c", label="Max Route Deviation (sim units)"
        )
        dev_ax.axhline(
            config.ROUTE_DEVIATION_THRESHOLD, color="#f5bd62",
            linestyle=":", linewidth=1.4,
            label=f"Route Diversion Threshold ({config.ROUTE_DEVIATION_THRESHOLD:.1f})"
        )
        for bar, value in zip(bars_err, peak_errors):
            if value > 0:
                dev_ax.text(
                    bar.get_x() + bar.get_width() / 2, value + 0.25,
                    f"{value:.2f}", ha="center", va="bottom",
                    color="#cbd5e1", fontsize=7.5
                )
        for bar, value in zip(bars_route, route_devs):
            if value > 0:
                dev_ax.text(
                    bar.get_x() + bar.get_width() / 2, value + 0.25,
                    f"{value:.2f}", ha="center", va="bottom",
                    color="#cbd5e1", fontsize=7.5
                )
        dev_ax.set_xticks(x_pos, labels, rotation=15, ha="right")
        dev_ax.set_ylabel("Simulation Units")
        dev_ax.set_title(
            "Position Disagreement & Physical Route Deviation by Scenario",
            fontsize=12, fontweight="bold"
        )
        dev_ax.set_ylim(
            0, max(max(peak_errors, default=1), max(route_devs, default=1)) * 1.2
        )
        dev_ax.legend(facecolor="#1e293b", edgecolor="#475569",
                      labelcolor="#e5e7eb", fontsize=8)

        fig.tight_layout()
        if save_path:
            fig.savefig(save_path, dpi=150, facecolor=fig.get_facecolor())
            plt.close(fig)
        else:
            plt.show()
