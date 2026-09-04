import random
import tkinter as tk
from tkinter import ttk, messagebox
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt


# ============================================================
# SIMULATION
# ============================================================

class Simulator:
    def __init__(self, protocol, devices, packets, load, duration,
                 ticks, backoff_min, backoff_max, seed=None):
        self.protocol = protocol
        self.n = devices
        self.packets = packets
        self.load = load
        self.duration = duration
        self.ticks = ticks
        self.bmin = backoff_min
        self.bmax = backoff_max

        if seed is not None:
            random.seed(seed)

        # One dictionary per device
        self.state = ["idle"] * devices
        self.packet = [None] * devices
        self.ready = [None] * devices
        self.end = [0] * devices
        self.backoff = [0] * devices
        self.left = [packets] * devices

        self.attempts = 0
        self.success = 0
        self.collisions = 0
        self.delay_sum = 0
        self.history = []

    def start(self, i, tick):
        self.state[i] = "tx"
        self.end[i] = tick + self.duration
        self.attempts += 1

    def wait(self, i, tick):
        self.state[i] = "backoff"
        self.backoff[i] = tick + random.randint(self.bmin, self.bmax)

    def can_start(self, i, tick):
        if self.protocol == "Pure ALOHA":
            return True

        if self.protocol == "Slotted ALOHA":
            return tick % self.duration == 0

        # CSMA
        return not any(self.state[j] == "tx" for j in range(self.n))

    def run(self, save_history=True):
        for tick in range(self.ticks):
            log = []

            # Finish backoffs
            for i in range(self.n):
                if self.state[i] == "backoff" and tick >= self.backoff[i]:
                    self.state[i] = "idle"

            # Generate packets and try to transmit
            for i in range(self.n):
                if self.state[i] != "idle":
                    continue

                if self.packet[i] is None and self.left[i] > 0:
                    if random.random() < self.load:
                        self.packet[i] = True
                        self.ready[i] = tick
                        self.left[i] -= 1

                if self.packet[i]:
                    if self.can_start(i, tick):
                        self.start(i, tick)
                        log.append(f"Device {i}: started transmission")
                    elif self.protocol == "CSMA":
                        self.wait(i, tick)
                        log.append(f"Device {i}: channel busy -> waits")
                    else:
                        self.wait(i, tick)

            # Devices transmitting during this tick
            tx = [i for i in range(self.n)
                  if self.state[i] == "tx" and self.end[i] > tick]

            # Collision if two or more transmit together
            collision = len(tx) > 1
            if collision:
                log.append("COLLISION: " + ", ".join(f"Device {i}" for i in tx))

            status = {}
            for i in range(self.n):
                if self.state[i] == "tx":
                    if self.end[i] == tick + 1:
                        if collision:
                            self.collisions += 1
                            status[i] = "collision"
                            self.wait(i, tick)
                        else:
                            self.success += 1
                            self.delay_sum += tick + 1 - self.ready[i]
                            status[i] = "success"
                            self.packet[i] = None
                            self.ready[i] = None
                            self.state[i] = "idle"
                            log.append(f"Device {i}: SUCCESS")
                    else:
                        status[i] = "transmitting"
                elif self.state[i] == "backoff":
                    status[i] = "backoff"
                else:
                    status[i] = "idle"

            channel = "COLLISION" if collision else (
                "BUSY" if tx else "IDLE"
            )

            if save_history:
                self.history.append({
                    "tick": tick,
                    "status": status,
                    "channel": channel,
                    "log": log,
                    "success": self.success,
                    "collisions": self.collisions,
                    "attempts": self.attempts
                })

        return self.stats()

    def stats(self):
        return {
            "attempts": self.attempts,
            "success": self.success,
            "collisions": self.collisions,
            "collision_rate": self.collisions / self.attempts if self.attempts else 0,
            "throughput": self.success * self.duration / self.ticks,
            "delay": self.delay_sum / self.success if self.success else 0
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
    fig, ax = plt.subplots(2, 2, figsize=(11, 8))
    fig.suptitle("ALOHA vs CSMA Performance")

    # 1. Collision rate vs number of devices
    counts = [5, 10, 20, 30, 40]
    for protocol in PROTOCOLS:
        values = []
        for n in counts:
            q = p.copy()
            q["devices"] = n
            q["probability"] = p["G"] / (n * p["duration"])
            values.append(quick(protocol, q)["collision_rate"] * 100)
        ax[0, 0].plot(counts, values, marker="o", label=protocol)

    ax[0, 0].set_title("Collision Rate vs Devices")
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
            values.append(quick(protocol, q)["throughput"])
        ax[0, 1].plot(loads, values, marker="o", label=protocol)

    ax[0, 1].set_title("Throughput vs Traffic Load")
    ax[0, 1].set_xlabel("Offered Load G")
    ax[0, 1].set_ylabel("Throughput")
    ax[0, 1].legend()
    ax[0, 1].grid(True)

    # 3. Successful vs collided transmissions
    success, collision = [], []
    for protocol in PROTOCOLS:
        r = quick(protocol, p)
        success.append(r["success"])
        collision.append(r["collisions"])

    x = range(len(PROTOCOLS))
    width = 0.35
    ax[1, 0].bar([i - width / 2 for i in x], success, width, label="Successful")
    ax[1, 0].bar([i + width / 2 for i in x], collision, width, label="Collisions")
    ax[1, 0].set_xticks(list(x))
    ax[1, 0].set_xticklabels(PROTOCOLS)
    ax[1, 0].set_title("Successful vs Collided")
    ax[1, 0].set_ylabel("Transmissions")
    ax[1, 0].legend()
    ax[1, 0].grid(True, axis="y")

    # 4. Average delay
    delays = [quick(protocol, p)["delay"] for protocol in PROTOCOLS]
    ax[1, 1].bar(PROTOCOLS, delays)
    ax[1, 1].set_title("Average Delay")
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
        root.geometry("1050x700")

        self.history = []
        self.step = -1
        self.playing = False
        self.params = None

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
        self.packets = tk.IntVar(value=10)
        ttk.Spinbox(box, from_=1, to=100, textvariable=self.packets,
                    width=6).grid(row=0, column=5)

        ttk.Label(box, text="Packet duration").grid(row=1, column=0, padx=5)
        self.duration = tk.IntVar(value=5)
        ttk.Spinbox(box, from_=1, to=20, textvariable=self.duration,
                    width=6).grid(row=1, column=1)

        ttk.Label(box, text="Simulation ticks").grid(row=1, column=2, padx=5)
        self.ticks = tk.IntVar(value=200)
        ttk.Spinbox(box, from_=50, to=1000, textvariable=self.ticks,
                    width=6).grid(row=1, column=3)

        ttk.Label(box, text="Traffic load").grid(row=1, column=4, padx=5)
        self.traffic = tk.IntVar(value=20)
        ttk.Scale(box, from_=1, to=100, variable=self.traffic,
                  orient="horizontal", length=150).grid(row=1, column=5)

        ttk.Label(box, text="Backoff min/max").grid(row=2, column=0, padx=5)
        self.bmin = tk.IntVar(value=2)
        self.bmax = tk.IntVar(value=8)
        ttk.Spinbox(box, from_=1, to=20, textvariable=self.bmin,
                    width=5).grid(row=2, column=1)
        ttk.Spinbox(box, from_=1, to=30, textvariable=self.bmax,
                    width=5).grid(row=2, column=2)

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

        self.canvas = tk.Canvas(box, bg="white", height=270)
        self.canvas.pack(fill="both", expand=True)

    def make_stats(self):
        box = ttk.Frame(self.root)
        box.pack(fill="x", padx=8, pady=4)

        left = ttk.LabelFrame(box, text="Statistics")
        left.pack(side="left", fill="y")

        self.labels = {}
        names = ["Tick", "Channel", "Successful", "Collisions",
                 "Collision Rate", "Throughput", "Average Delay"]

        for name in names:
            row = ttk.Frame(left)
            row.pack(anchor="w")
            ttk.Label(row, text=name + ":", width=18).pack(side="left")
            label = ttk.Label(row, text="-")
            label.pack(side="left")
            self.labels[name] = label

        right = ttk.LabelFrame(box, text="Event Log")
        right.pack(side="left", fill="both", expand=True, padx=5)

        self.log = tk.Text(right, height=7)
        self.log.pack(fill="both", expand=True)

    def get_params(self):
        n = self.devices.get()
        duration = self.duration.get()

        # Convert slider into standard offered load G.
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
        }

    def start(self):
        try:
            p = self.get_params()
            sim = Simulator(
                self.protocol.get(), p["devices"], p["packets"],
                p["probability"], p["duration"], p["ticks"],
                p["bmin"], p["bmax"]
            )
            final = sim.run(True)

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
            y = 20 + i * 32
            self.canvas.create_text(10, y + 12, text=f"Device {i}", anchor="w")

        self.channel_y = 20 + self.params["devices"] * 32 + 15
        self.canvas.create_text(10, self.channel_y + 10,
                               text="Channel", anchor="w")

    def draw_step(self, data):
        tick = data["tick"]
        x = 90 + tick * 3

        colors = {
            "idle": "#eeeeee",
            "backoff": "#f1c40f",
            "transmitting": "#5dade2",
            "success": "#2ecc71",
            "collision": "#e74c3c"
        }

        for i, state in data["status"].items():
            y = 20 + i * 32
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
        if not self.playing:
            return
        if self.step >= len(self.history) - 1:
            self.playing = False
            return
        self.advance()
        if self.step < len(self.history) - 1:
            self.root.after(100, self.animate)
        else:
            self.playing = False

    def advance(self):
        if self.step >= len(self.history) - 1:
            return
        self.step += 1
        data = self.history[self.step]

        self.draw_step(data)

        attempts = data["attempts"]
        rate = data["collisions"] / attempts * 100 if attempts else 0
        throughput = data["success"] * self.params["duration"] / (data["tick"] + 1)

        self.labels["Tick"].config(text=str(data["tick"]))
        self.labels["Channel"].config(text=data["channel"])
        self.labels["Successful"].config(text=str(data["success"]))
        self.labels["Collisions"].config(text=str(data["collisions"]))
        self.labels["Collision Rate"].config(text=f"{rate:.1f}%")
        self.labels["Throughput"].config(text=f"{throughput:.3f}")

        if self.step == len(self.history) - 1:
            self.labels["Average Delay"].config(
                text=f"{self.final['delay']:.2f} ticks"
            )

        if data["log"]:
            self.log.insert("end", f"--- Tick {data['tick']} ---\n")
            for line in data["log"]:
                self.log.insert("end", line + "\n")
            self.log.see("end")

    def pause(self):
        self.playing = False

    def resume(self):
        if self.history and self.step < len(self.history) - 1:
            self.playing = True
            self.animate()

    def reset(self):
        self.playing = False
        self.history = []
        self.step = -1
        self.canvas.delete("all")
        self.log.delete("1.0", "end")
        for label in self.labels.values():
            label.config(text="-")

    def next_step(self):
        self.playing = False
        self.advance()

    def graphs(self):
        try:
            p = self.params or self.get_params()
            show_graphs(p)
        except Exception as e:
            messagebox.showerror("Graph Error", str(e))

    def compare(self):
        try:
            p = self.params or self.get_params()
            results = {name: quick(name, p) for name in PROTOCOLS}

            text = "PROTOCOL COMPARISON\n"
            text += "=" * 65 + "\n"
            text += f"{'Metric':<20}{'Pure ALOHA':<15}{'Slotted ALOHA':<18}CSMA\n"
            text += "-" * 65 + "\n"

            for label, key, fmt in [
                ("Attempts", "attempts", lambda x: str(x)),
                ("Successful", "success", lambda x: str(x)),
                ("Collisions", "collisions", lambda x: str(x)),
                ("Collision rate", "collision_rate", lambda x: f"{x*100:.1f}%"),
                ("Throughput", "throughput", lambda x: f"{x:.3f}"),
                ("Average delay", "delay", lambda x: f"{x:.2f}")
            ]:
                text += f"{label:<20}"
                for name in PROTOCOLS:
                    text += f"{fmt(results[name][key]):<18}"
                text += "\n"

            self.log.delete("1.0", "end")
            self.log.insert("end", text)

        except Exception as e:
            messagebox.showerror("Comparison Error", str(e))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
