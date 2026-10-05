"""ALOHA & CSMA simulator, corrected educational discrete-time model.

Every device shares one collision channel. Equal-length packets occupy
[start, end) ticks. An overlap at ANY tick corrupts the whole attempt.
Arrivals are queued independently of protocol, up to the per-device quota.
All protocols use the same generated arrival schedule for a given seed.

Pure ALOHA starts immediately when ready. Slotted ALOHA starts only at
multiples of packet duration. Non-persistent CSMA uses a shared, start-of-tick
channel snapshot: simultaneous idle-channel attempts can collide. There is
no spatial propagation model, collision detection/abort, ACK loss or capture.
Random integer backoff is used, not binary exponential backoff.

The GUI plays a precomputed history; playback speed does not change results.
Run: python network_simulator.py
"""
import random
from collections import deque
import tkinter as tk
from tkinter import ttk, messagebox


class Simulator:
    def __init__(self, protocol, devices, packets, load, duration,
                 ticks, backoff_min, backoff_max, seed=42, arrivals=None):
        if protocol not in ("Pure ALOHA", "Slotted ALOHA", "CSMA"):
            raise ValueError("Unknown protocol")
        if any(not isinstance(v, int) or isinstance(v, bool) or v < 1
               for v in (devices, packets, duration, ticks, backoff_min, backoff_max)):
            raise ValueError("Device, packet, duration, tick and backoff values must be positive integers.")
        if backoff_min > backoff_max:
            raise ValueError("Backoff minimum cannot exceed maximum.")
        if not 0 <= load <= 1:
            raise ValueError("Arrival probability must be between 0 and 1.")
        self.protocol, self.n, self.packets = protocol, devices, packets
        self.load, self.duration, self.ticks = load, duration, ticks
        self.bmin, self.bmax = backoff_min, backoff_max
        self.seed = 42 if seed is None else seed
        self.retry_rng = random.Random(self.seed + 1000003)
        self.queues = [deque() for _ in range(devices)]
        self.end = [None] * devices
        self.damaged = [False] * devices
        self.eligible = [0] * devices
        self.attempts = self.success = self.collisions = self.generated = 0
        self.delay_sum = 0
        self.history = []
        self.elapsed = 0
        self.has_run = False
        # Separate RNG for arrivals: backoff decisions cannot change the workload.
        arrival_rng = random.Random(self.seed)
        self.arrivals = [[] for _ in range(ticks)]
        if arrivals is None:
            counts = [0] * devices
            for t in range(ticks):
                for i in range(devices):
                    draw = arrival_rng.random()
                    if counts[i] < packets and draw < load:
                        self.arrivals[t].append(i)
                        counts[i] += 1
        else:
            counts = [0] * devices
            for t, ids in arrivals.items():
                if not 0 <= t < ticks:
                    raise ValueError("Arrival tick outside the simulation.")
                for i in ids:
                    if not 0 <= i < devices:
                        raise ValueError("Arrival device outside the simulation.")
                    counts[i] += 1
                    if counts[i] > packets:
                        raise ValueError("Arrival schedule exceeds packet quota.")
                    self.arrivals[t].append(i)

    def run(self, save_history=True):
        if self.has_run:
            raise ValueError("Create a new Simulator for each run.")
        self.has_run = True
        for tick in range(self.ticks):
            log = []
            for i in self.arrivals[tick]:
                self.queues[i].append(tick)
                self.generated += 1
                log.append(f"Device {i}: packet generated (queue {len(self.queues[i])})")

            # Take ONE snapshot BEFORE allowing any new transmission.
            busy_at_start = any(e is not None for e in self.end)
            starters = []
            for i in range(self.n):
                if self.end[i] is not None or not self.queues[i] or tick < self.eligible[i]:
                    continue
                if self.protocol == "Slotted ALOHA" and tick % self.duration != 0:
                    continue  # Wait for the next slot, not a random backoff.
                if self.protocol == "CSMA" and busy_at_start:
                    wait = self.retry_rng.randint(self.bmin, self.bmax)
                    self.eligible[i] = tick + wait
                    log.append(f"Device {i}: channel busy; sense again at tick {self.eligible[i]}")
                    continue
                starters.append(i)
            for i in starters:
                self.end[i] = tick + self.duration
                self.damaged[i] = False
                self.attempts += 1
                log.append(f"Device {i}: started; completes at time {self.end[i]}")

            active = [i for i in range(self.n) if self.end[i] is not None]
            overlap = len(active) > 1
            if overlap:
                newly_damaged = [i for i in active if not self.damaged[i]]
                for i in active:
                    self.damaged[i] = True  # Remains true until THIS attempt finishes.
                if newly_damaged:
                    log.append("COLLISION: " + ", ".join(f"Device {i}" for i in active))

            status = {}
            for i in range(self.n):
                if self.end[i] is not None:
                    status[i] = "collision" if self.damaged[i] else "transmitting"
                    if self.end[i] == tick + 1:
                        if self.damaged[i]:
                            self.collisions += 1  # Failed attempts, not overlap ticks.
                            wait = self.retry_rng.randint(self.bmin, self.bmax)
                            self.eligible[i] = tick + 1 + wait
                            log.append(f"Device {i}: failed attempt; retry no earlier than {self.eligible[i]}")
                        else:
                            ready = self.queues[i].popleft()
                            self.success += 1
                            self.delay_sum += tick + 1 - ready
                            status[i] = "success"
                            log.append(f"Device {i}: SUCCESS; delay {tick + 1 - ready} ticks")
                        self.end[i] = None
                elif self.queues[i]:
                    status[i] = "backoff" if tick < self.eligible[i] else "waiting"
                else:
                    status[i] = "idle"

            channel = "COLLISION" if overlap else ("BUSY" if active else "IDLE")
            self.elapsed = tick + 1
            if save_history:
                self.history.append({"tick": tick, "status": status, "channel": channel,
                                     "log": log, **self.stats()})
        return self.stats()

    def stats(self):
        completed = self.success + self.collisions
        return {
            "attempts": self.attempts, "success": self.success,
            "collisions": self.collisions, "completed": completed,
            "in_flight": sum(e is not None for e in self.end),
            "generated": self.generated,
            "pending": sum(len(q) for q in self.queues),
            "collision_rate": self.collisions / completed if completed else 0,
            "throughput": self.success * self.duration / self.elapsed if self.elapsed else 0,
            "delay": self.delay_sum / self.success if self.success else None,
        }


# ============================================================
# GRAPH FUNCTIONS
# ============================================================

PROTOCOLS = ["Pure ALOHA", "Slotted ALOHA", "CSMA"]


def quick(protocol, p):
    sim = Simulator(
        protocol,
        p["devices"],
        p["packets"],
        p["probability"],
        p["duration"],
        p["ticks"],
        p["bmin"],
        p["bmax"],
        p.get("seed")
    )
    return sim.run(False)


def show_graphs(p):
    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    def mean_result(protocol, params):
        runs = []
        for offset in range(8):
            q = dict(params, seed=params.get("seed", 42) + offset)
            runs.append(quick(protocol, q))
        result = {}
        for key in ("collision_rate", "throughput", "success", "collisions", "delay"):
            values = [r[key] for r in runs if r[key] is not None]
            result[key] = sum(values) / len(values) if values else float("nan")
        return result

    fig, ax = plt.subplots(2, 2, figsize=(11, 8))
    fig.suptitle("ALOHA vs CSMA | averages over 8 fixed seeds")

    # 1. Collision rate vs number of devices
    counts = [5, 10, 20, 30, 40]
    for protocol in PROTOCOLS:
        values = []
        for n in counts:
            q = p.copy()
            q["devices"] = n
            q["probability"] = p["G"] / (n * p["duration"])
            values.append(mean_result(protocol, q)["collision_rate"] * 100)
        ax[0, 0].plot(counts, values, marker="o", label=protocol)

    ax[0, 0].set_title("Collision Rate vs Devices (fixed total load G)")
    ax[0, 0].set_xlabel("Number of Devices")
    ax[0, 0].set_ylabel("Collision Rate (%)")
    ax[0, 0].legend()
    ax[0, 0].grid(True)

    # 2. Throughput vs offered load
    loads = [0.1, 0.3, 0.5, 0.8, 1.2, 1.6, 2.0]
    for protocol in PROTOCOLS:
        values = []
        for G in loads:
            q = p.copy()
            q["G"] = G
            q["probability"] = G / (p["devices"] * p["duration"])
            values.append(mean_result(protocol, q)["throughput"])
        ax[0, 1].plot(loads, values, marker="o", label=protocol)

    ax[0, 1].set_title("Throughput vs Traffic Load")
    ax[0, 1].set_xlabel("New-packet load G (excludes retries)")
    ax[0, 1].set_ylabel("Throughput")
    ax[0, 1].legend()
    ax[0, 1].grid(True)

    # 3. Successful vs collided transmissions
    success, collision = [], []
    for protocol in PROTOCOLS:
        r = mean_result(protocol, p)
        success.append(r["success"])
        collision.append(r["collisions"])

    x = range(len(PROTOCOLS))
    width = 0.35
    ax[1, 0].bar([i - width / 2 for i in x], success, width, label="Successful")
    ax[1, 0].bar([i + width / 2 for i in x], collision, width, label="Collisions")
    ax[1, 0].set_xticks(list(x))
    ax[1, 0].set_xticklabels(PROTOCOLS)
    ax[1, 0].set_title("Successful vs Collided")
    ax[1, 0].set_ylabel("Mean completed attempts")
    ax[1, 0].legend()
    ax[1, 0].grid(True, axis="y")

    # 4. Average delay
    delays = [mean_result(protocol, p)["delay"] for protocol in PROTOCOLS]
    ax[1, 1].bar(PROTOCOLS, delays)
    ax[1, 1].set_title("Average Delay (delivered packets only)")
    ax[1, 1].set_ylabel("Delay (ticks)")
    ax[1, 1].grid(True, axis="y")

    plt.tight_layout()
    plt.show()


# ============================================================
# GUI
# ============================================================

class App:
    def __init__(self, root):
        self.root = root
        root.title("ALOHA & CSMA Network Simulator")
        root.geometry("1150x760")
        root.minsize(950, 640)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.timer = None

        self.history = []
        self.step = -1
        self.playing = False
        self.params = None
        self.final = None

        self.make_controls()
        self.make_channel()
        self.make_stats()

    def make_controls(self):
        box = ttk.LabelFrame(self.root, text="Simulation Settings")
        box.pack(fill="x", padx=8, pady=6)

        ttk.Label(box, text="Protocol").grid(row=0, column=0, padx=5, pady=5)
        self.protocol = tk.StringVar(value="Pure ALOHA")
        ttk.Combobox(
            box, textvariable=self.protocol, state="readonly",
            values=PROTOCOLS, width=15
        ).grid(row=0, column=1)

        ttk.Label(box, text="Devices").grid(row=0, column=2, padx=5)
        self.devices = tk.IntVar(value=5)
        ttk.Spinbox(box, from_=2, to=30, textvariable=self.devices,
                    width=6).grid(row=0, column=3)

        ttk.Label(box, text="Packets/device").grid(row=0, column=4, padx=5)
        self.packets = tk.IntVar(value=100)
        ttk.Spinbox(box, from_=1, to=100, textvariable=self.packets,
                    width=6).grid(row=0, column=5)

        ttk.Label(box, text="Packet duration").grid(row=1, column=0, padx=5)
        self.duration = tk.IntVar(value=5)
        ttk.Spinbox(box, from_=1, to=20, textvariable=self.duration,
                    width=6).grid(row=1, column=1)

        ttk.Label(box, text="Simulation ticks").grid(row=1, column=2, padx=5)
        self.ticks = tk.IntVar(value=300)
        ttk.Spinbox(box, from_=50, to=1000, textvariable=self.ticks,
                    width=6).grid(row=1, column=3)

        ttk.Label(box, text="Traffic load").grid(row=1, column=4, padx=5)
        self.traffic = tk.DoubleVar(value=20)
        ttk.Scale(box, from_=1, to=100, variable=self.traffic,
                  orient="horizontal", length=150).grid(row=1, column=5)

        ttk.Label(box, text="Backoff min/max").grid(row=2, column=0, padx=5)
        self.bmin = tk.IntVar(value=2)
        self.bmax = tk.IntVar(value=8)
        ttk.Spinbox(box, from_=1, to=20, textvariable=self.bmin,
                    width=5).grid(row=2, column=1)
        ttk.Spinbox(box, from_=1, to=30, textvariable=self.bmax,
                    width=5).grid(row=2, column=2)

        self.load_text = ttk.Label(box, text="G = 0.40")
        self.load_text.grid(row=1, column=6, padx=6)
        self.traffic.trace_add("write", lambda *_: self.load_text.config(
            text=f"G = {self.traffic.get()/50:.2f}"))
        ttk.Label(box, text="Seed").grid(row=2, column=3, padx=5)
        self.seed = tk.IntVar(value=42)
        ttk.Entry(box, textvariable=self.seed, width=10).grid(row=2, column=4)
        ttk.Label(box, text="Same seed = repeatable demo").grid(row=2, column=5, padx=5)
        ttk.Label(self.root, text="Model: equal packet lengths; queued arrivals; non-persistent CSMA; simultaneous tick decisions.").pack(anchor="w", padx=10)
        self.run_label = ttk.Label(self.root, text="Click Start to run. Settings apply to the next run.")
        self.run_label.pack(anchor="w", padx=10)

        buttons = ttk.Frame(self.root)
        buttons.pack(fill="x", padx=8, pady=4)

        ttk.Button(buttons, text="Start", command=self.start).pack(side="left", padx=3)
        ttk.Button(buttons, text="Pause", command=self.pause).pack(side="left", padx=3)
        ttk.Button(buttons, text="Resume", command=self.resume).pack(side="left", padx=3)
        ttk.Button(buttons, text="Next Step", command=self.next_step).pack(side="left", padx=3)
        ttk.Button(buttons, text="Reset", command=self.reset).pack(side="left", padx=3)
        ttk.Button(buttons, text="Show Graphs", command=self.graphs).pack(side="left", padx=15)
        ttk.Button(buttons, text="Compare Protocols",
                   command=self.compare).pack(side="left", padx=3)

    def make_channel(self):
        box = ttk.LabelFrame(self.root, text="Channel Visualization")
        box.pack(fill="both", expand=True, padx=8, pady=4)

        legend_frame = ttk.Frame(box)
        legend_frame.pack(fill="x", padx=8, pady=(4, 2))

        ttk.Label(legend_frame, text="Legend:").pack(side="left", padx=(0, 6))

        legend_items = [
            ("Idle", "#eeeeee", "black"),
            ("Backoff", "#f1c40f", "black"),
            ("Slot / Queue wait", "#d7bde2", "black"),
            ("Transmitting", "#5dade2", "black"),
            ("Success / Busy", "#2ecc71", "black"),
            ("Collided attempt", "#e74c3c", "white"),
        ]

        for text, bg_color, fg_color in legend_items:
            lbl = tk.Label(
                legend_frame,
                text=text,
                bg=bg_color,
                fg=fg_color,
                padx=6,
                pady=2,
                relief="groove"
            )
            lbl.pack(side="left", padx=3)

        plot = ttk.Frame(box)
        plot.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(plot, bg="white", height=270, highlightthickness=0)
        hs = ttk.Scrollbar(plot, orient="horizontal", command=self.canvas.xview)
        vs = ttk.Scrollbar(plot, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=hs.set, yscrollcommand=vs.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        plot.rowconfigure(0, weight=1)
        plot.columnconfigure(0, weight=1)

    def make_stats(self):
        box = ttk.Frame(self.root)
        box.pack(fill="x", padx=8, pady=4)

        left = ttk.LabelFrame(box, text="Statistics")
        left.pack(side="left", fill="y")

        self.labels = {}
        names = ["Tick", "Channel", "Successful", "Collisions",
                 "Collision Rate", "Throughput", "Average Delay", "Generated", "Pending", "In flight"]

        for name in names:
            row = ttk.Frame(left)
            row.pack(anchor="w")
            ttk.Label(row, text=name + ":", width=18).pack(side="left")
            label = ttk.Label(row, text="-")
            label.pack(side="left")
            self.labels[name] = label

        right = ttk.LabelFrame(box, text="Event Log")
        right.pack(side="left", fill="both", expand=True, padx=5)

        self.log = tk.Text(right, height=9, bg="#17212b", fg="#f5f7fa", insertbackground="white", font=("Courier", 11), wrap="word")
        self.log.pack(fill="both", expand=True)

    def get_params(self):
        n = self.devices.get()
        duration = self.duration.get()

        if not 2 <= n <= 30:
            raise ValueError("Devices must be between 2 and 30.")
        if not 1 <= duration <= 20:
            raise ValueError("Packet duration must be between 1 and 20.")
        if not 1 <= self.packets.get() <= 100:
            raise ValueError("Packets/device must be between 1 and 100.")
        if not 50 <= self.ticks.get() <= 1000:
            raise ValueError("Simulation ticks must be between 50 and 1000.")
        if not 1 <= self.bmin.get() <= self.bmax.get() <= 30:
            raise ValueError("Backoff must satisfy 1 <= minimum <= maximum <= 30.")
        # Nominal NEW arrival load, not attempted load including retransmissions.
        G = self.traffic.get() / 100 * 2
        probability = G / (n * duration)

        return {
            "devices": n,
            "packets": self.packets.get(),
            "duration": duration,
            "ticks": self.ticks.get(),
            "G": G,
            "probability": probability,
            "bmin": self.bmin.get(),
            "bmax": self.bmax.get(),
            "seed": self.seed.get(),
        }

    def start(self):
        try:
            p = self.get_params()
            p["protocol"] = self.protocol.get()
            self.pause()
            sim = Simulator(
                p["protocol"], p["devices"], p["packets"],
                p["probability"], p["duration"], p["ticks"],
                p["bmin"], p["bmax"], seed=p["seed"]
            )
            final = sim.run(True)

            self.log.delete("1.0", "end")
            for label in self.labels.values():
                label.config(text="-")
            self.run_label.config(text=f"Active run: {p['protocol']} | seed {p['seed']} | G={p['G']:.2f} | {p['ticks']} ticks. Change settings, then click Start for a new run.")
            self.params = p
            self.history = sim.history
            self.final = final
            self.step = -1
            self.playing = True
            self.draw_labels()
            self.animate()

        except Exception as e:
            messagebox.showerror("Error", str(e))

    def draw_labels(self):
        self.canvas.delete("all")
        for i in range(self.params["devices"]):
            y = 35 + i * 32
            self.canvas.create_text(10, y + 12, text=f"Device {i}", anchor="w", fill="black")

        self.channel_y = 35 + self.params["devices"] * 32 + 15
        self.canvas.create_text(10, self.channel_y + 10,
                               text="Channel", anchor="w", fill="black")
        self.canvas.configure(scrollregion=(0, 0, 110 + self.params["ticks"] * 3, self.channel_y + 50))
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self.canvas.create_text(5, 12, text="Tick", anchor="w", fill="black")
        for t in range(0, self.params["ticks"] + 1, 25):
            self.canvas.create_text(90 + t * 3, 12, text=str(t), fill="black")

    def draw_step(self, data):
        tick = data["tick"]
        x = 90 + tick * 3

        colors = {
            "idle": "#eeeeee",
            "backoff": "#f1c40f",
            "waiting": "#d7bde2",
            "transmitting": "#5dade2",
            "success": "#2ecc71",
            "collision": "#e74c3c"
        }

        for i, state in data["status"].items():
            y = 35 + i * 32
            self.canvas.create_rectangle(
                x, y, x + 3, y + 25,
                fill=colors[state], outline=""
            )

        channel_color = {
            "IDLE": "#eeeeee",
            "BUSY": "#2ecc71",
            "COLLISION": "#e74c3c"
        }[data["channel"]]

        self.canvas.create_rectangle(
            x, self.channel_y, x + 3, self.channel_y + 18,
            fill=channel_color, outline=""
        )

    def animate(self):
        self.timer = None
        if not self.playing:
            return
        if self.step >= len(self.history) - 1:
            self.playing = False
            return
        self.advance()
        if self.step < len(self.history) - 1:
            self.timer = self.root.after(60, self.animate)
        else:
            self.playing = False

    def advance(self):
        if self.step >= len(self.history) - 1:
            return
        self.step += 1
        data = self.history[self.step]

        self.draw_step(data)

        rate = data["collision_rate"] * 100
        throughput = data["throughput"]

        self.labels["Tick"].config(text=str(data["tick"]))
        self.labels["Channel"].config(text=data["channel"])
        self.labels["Successful"].config(text=str(data["success"]))
        self.labels["Collisions"].config(text=str(data["collisions"]))
        self.labels["Collision Rate"].config(text=f"{rate:.1f}%")
        self.labels["Throughput"].config(text=f"{throughput:.3f}")

        delay = data["delay"]
        self.labels["Average Delay"].config(text=f"{delay:.2f} ticks" if delay is not None else "N/A")
        for label, key in (("Generated", "generated"), ("Pending", "pending"), ("In flight", "in_flight")):
            self.labels[label].config(text=str(data[key]))

        if data["log"]:
            self.log.insert("end", f"--- Tick {data['tick']} ---\n")
            for line in data["log"]:
                self.log.insert("end", line + "\n")
            self.log.see("end")

    def pause(self):
        self.playing = False
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None

    def close(self):
        self.pause()
        self.root.destroy()

    def resume(self):
        if not self.playing and self.history and self.step < len(self.history) - 1:
            self.playing = True
            self.animate()

    def reset(self):
        self.pause()
        self.run_label.config(text="Click Start to run. Settings apply to the next run.")
        self.history = []
        self.params = None
        self.final = None
        self.step = -1
        self.canvas.delete("all")
        self.log.delete("1.0", "end")
        for label in self.labels.values():
            label.config(text="-")

    def next_step(self):
        self.pause()
        self.advance()

    def graphs(self):
        if not self.params or not self.history:
            messagebox.showwarning(
                "Simulation Not Run",
                "Please click 'Start' to run the simulation first."
            )
            return
        try:
            self.pause()
            show_graphs(self.params)
        except Exception as e:
            messagebox.showerror("Graph Error", str(e))

    def compare(self):
        if not self.params or not self.history:
            messagebox.showwarning(
                "Simulation Not Run",
                "Please click 'Start' to run the simulation first."
            )
            return
        try:
            self.pause()
            p = self.params
            results = {}
            for name in PROTOCOLS:
                if name == p.get("protocol") and self.final is not None:
                    results[name] = self.final
                else:
                    results[name] = quick(name, p)

            text = "PROTOCOL COMPARISON\n"
            text += "=" * 65 + "\n"
            text += f"{'Metric':<20}{'Pure ALOHA':<18}{'Slotted ALOHA':<18}CSMA\n"
            text += "-" * 65 + "\n"

            for label, key, fmt in [
                ("Attempts", "attempts", lambda x: str(x)),
                ("Successful", "success", lambda x: str(x)),
                ("Collisions", "collisions", lambda x: str(x)),
                ("Collision rate", "collision_rate", lambda x: f"{x*100:.1f}%"),
                ("Throughput", "throughput", lambda x: f"{x:.3f}"),
                ("Average delay", "delay", lambda x: f"{x:.2f}" if x is not None else "N/A"),
                ("Generated packets", "generated", str),
                ("Pending packets", "pending", str),
                ("In-flight attempts", "in_flight", str)
            ]:
                text += f"{label:<20}"
                for name in PROTOCOLS:
                    text += f"{fmt(results[name][key]):<18}"
                text += "\n"

            text += "\nCollision rate = failed / completed attempts. Pending includes in-flight packets.\n"
            text += f"Same arrivals for each protocol; seed {p['seed']}, G={p['G']:.2f}.\n"
            self.log.delete("1.0", "end")
            self.log.insert("end", text)
            window = tk.Toplevel(self.root)
            window.title("Protocol comparison")
            view = tk.Text(window, width=92, height=19, font=("Courier", 12),
                           bg="white", fg="black", wrap="none")
            view.pack(fill="both", expand=True, padx=10, pady=10)
            view.insert("1.0", text)
            view.configure(state="disabled")

        except Exception as e:
            messagebox.showerror("Comparison Error", str(e))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
