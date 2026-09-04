"""
=====================================================================
 ALOHA & CSMA NETWORK SIMULATOR
 Interactive Simulation and Performance Analysis of ALOHA and CSMA
=====================================================================

WHAT THIS PROJECT DOES
-----------------------
This program simulates several devices sharing ONE communication
channel (like several computers sharing one Wi-Fi frequency, or
one Ethernet cable). It shows, tick by tick, how devices try to
send packets, how collisions happen when two devices transmit at
the same time, and how different "channel access protocols" try
to avoid or reduce those collisions.

Three protocols are simulated:

1. PURE ALOHA
   - A device transmits the moment it has a packet ready.
   - It does NOT check if the channel is free.
   - If another device is transmitting at an overlapping time,
     both transmissions are destroyed -> COLLISION.
   - After a collision, the device waits a random "backoff" time
     and tries again.

2. SLOTTED ALOHA
   - Same idea as Pure ALOHA, but time is divided into fixed-size
     SLOTS. A device may only START a transmission at the
     beginning of a slot.
   - This reduces the "danger window" for collisions (in Pure
     ALOHA a collision can happen if another device starts
     anywhere within one full packet-time before or after you;
     in Slotted ALOHA it can only happen if someone else starts
     in the SAME slot), so Slotted ALOHA usually has fewer
     collisions than Pure ALOHA.

3. CSMA (Carrier Sense Multiple Access)
   - Before transmitting, a device "listens" to the channel.
   - If the channel is IDLE, it transmits.
   - If the channel is BUSY, it waits (backoff) instead of
     transmitting blindly.
   - Collisions can still happen (e.g. two devices sense an idle
     channel at almost the same instant and both transmit), but
     they are much rarer than in ALOHA because devices avoid
     transmitting into an already-busy channel.

KEY TERMS (also explained inline in the code where they are used)
-------------------------------------------------------------------
- COLLISION: when two or more devices' transmissions overlap in
  time on the shared channel, the channel output is garbled and
  BOTH transmissions are considered failed.
- BACKOFF: a random waiting time a device pauses for before trying
  to send a failed/blocked packet again. Randomness prevents two
  devices that collided from immediately colliding again in lock-step.
- THROUGHPUT: the fraction of total simulation time during which the
  channel was successfully carrying data (i.e. useful channel
  utilisation). Throughput = (successful transmissions * packet
  duration) / total simulation ticks.
- COLLISION RATE: Collisions / Total Transmission Attempts.
- AVERAGE DELAY: average time between "packet became ready to send"
  and "packet was successfully delivered" (across all successful
  packets).

HOW THE SIMULATION IS ORGANISED (read this before the code)
-------------------------------------------------------------------
The simulation runs as a simple TICK LOOP: `for tick in range(total_ticks)`.
One "tick" is the smallest unit of simulated time. A packet takes
several ticks to transmit (packet_duration).

For every tick, every device goes through simple rules such as:

    if channel_is_idle:
        transmit_packet()
    else:
        wait()

The WHOLE simulation is computed first, tick by tick, and stored in
a list called `history` (one entry per tick). The GUI does NOT
re-run the simulation while animating — it simply "plays back" the
already-computed `history`, one tick at a time. This is why
Play / Pause / Resume / Next Step / Reset are all easy to implement:
they just move a "playhead" index through the `history` list.

FILE STRUCTURE
-------------------------------------------------------------------
This single file contains, in order:
  1. Small helper classes: Packet, Device
  2. NetworkSimulator  -> the simulation engine (no GUI code at all)
  3. Graph functions    -> build Matplotlib comparison graphs
  4. SimulatorGUI        -> the Tkinter GUI (visualization + controls)
  5. main()              -> starts the program
"""

import random
import tkinter as tk
from tkinter import ttk, messagebox
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt


# =====================================================================
# 1. BASIC DATA CLASSES
# =====================================================================

class Packet:
    """
    Represents one packet that a device wants to send.

    generated_time : the tick at which this packet became ready to send
    attempts       : how many times we have TRIED to send this packet
    collided       : set to True during a transmission attempt if
                     another device's transmission overlapped with ours
    """
    def __init__(self, device_id, generated_time):
        self.device_id = device_id
        self.generated_time = generated_time
        self.attempts = 0
        self.collided = False


class Device:
    """
    Represents one network device (computer / node) trying to use the
    shared channel.

    state can be one of:
        "idle"         - has nothing to send, or waiting to generate a packet
        "transmitting" - currently sending a packet on the channel
        "backoff"      - waiting (after a collision or a busy channel)
                         before trying again
    """
    def __init__(self, device_id, packets_to_send):
        self.device_id = device_id
        self.state = "idle"
        self.packets_remaining = packets_to_send   # how many packets left to generate
        self.current_packet = None                 # Packet object currently being handled
        self.transmission_start = None
        self.transmission_end_tick = None
        self.backoff_end_tick = None

        # Simple per-device counters (useful for debugging / explaining)
        self.success_count = 0
        self.collision_count = 0


# =====================================================================
# 2. THE SIMULATION ENGINE (no GUI code here at all)
# =====================================================================

class NetworkSimulator:
    """
    Runs a tick-by-tick simulation of Pure ALOHA, Slotted ALOHA or CSMA
    for a shared communication channel.

    Call run() to execute the whole simulation. It returns a dictionary
    with the final statistics and (optionally) a full tick-by-tick
    history used by the GUI for animation.
    """

    def __init__(self, protocol, num_devices, packets_per_device,
                 traffic_load, packet_duration, total_ticks,
                 backoff_min, backoff_max, seed=None):
        """
        protocol          : "Pure ALOHA", "Slotted ALOHA" or "CSMA"
        num_devices       : how many devices share the channel
        packets_per_device: how many packets each device wants to send
        traffic_load      : probability (0.0 - 1.0) that an idle device
                             (with packets left) generates a new packet
                             on any given tick. Higher = busier network.
        packet_duration   : how many ticks one transmission takes
        total_ticks       : how long the simulation runs for
        backoff_min/max   : random backoff range (in ticks)
        seed              : optional random seed for reproducible runs
        """
        self.protocol = protocol
        self.num_devices = num_devices
        self.packets_per_device = packets_per_device
        self.traffic_load = traffic_load
        self.packet_duration = packet_duration
        self.total_ticks = total_ticks
        self.backoff_min = backoff_min
        self.backoff_max = backoff_max
        self.slot_size = packet_duration  # Slotted ALOHA: slots = one packet long

        if seed is not None:
            random.seed(seed)

        self.devices = [Device(i, packets_per_device) for i in range(num_devices)]

        # Running totals (final statistics)
        self.total_attempts = 0
        self.total_success = 0
        self.total_collisions = 0
        self.total_delay_ticks = 0   # sum of delays of successful packets

    # -----------------------------------------------------------------
    # Helper: is the channel currently busy? (used only by CSMA)
    # -----------------------------------------------------------------
    def channel_is_busy(self):
        """
        CSMA 'listens' to the channel: busy if any device is transmitting.

        NOTE (simplification, worth mentioning in a viva): this simulation
        checks devices one at a time within the same tick, so sensing is
        effectively instantaneous. In a real network, signals take a
        small amount of time to travel (propagation delay), which is WHY
        real CSMA networks still experience occasional collisions (two
        devices can sense an idle channel at "the same moment" if the
        first device's signal hasn't reached the second one yet). Because
        we don't model propagation delay, CSMA in this simulation should
        show very few or zero collisions - which is still a fair and
        useful illustration of why CSMA performs much better than ALOHA.
        """
        for d in self.devices:
            if d.state == "transmitting":
                return True
        return False

    # -----------------------------------------------------------------
    # Helper: start a transmission for a device
    # -----------------------------------------------------------------
    def start_transmission(self, device, tick):
        device.state = "transmitting"
        device.transmission_start = tick
        device.transmission_end_tick = tick + self.packet_duration
        device.current_packet.collided = False
        device.current_packet.attempts += 1
        self.total_attempts += 1

    # -----------------------------------------------------------------
    # Helper: start a backoff wait for a device
    # -----------------------------------------------------------------
    def start_backoff(self, device, tick):
        """
        Chooses a random waiting time before the device tries again.

        We use EXPONENTIAL BACKOFF: every time the SAME packet collides
        again, we widen the random range (double it, up to a cap). This
        is the same idea real networks (e.g. classic Ethernet/CSMA-CD)
        use, and it matters a lot here: if the backoff range were always
        the same small size, two devices that just collided would have
        a high chance of picking overlapping retry times again and
        colliding over and over ("thundering herd"). Growing the range
        after each failed attempt spreads devices out and lets them
        eventually succeed.
        """
        attempts_so_far = device.current_packet.attempts if device.current_packet else 1
        growth = 2 ** max(0, attempts_so_far - 1)   # 1, 2, 4, 8, ... after repeated collisions
        growth = min(growth, 16)                     # cap so waits don't get absurdly long
        low = self.backoff_min
        high = self.backoff_max * growth
        wait_time = random.randint(low, high)
        device.state = "backoff"
        device.backoff_end_tick = tick + 1 + wait_time

    # -----------------------------------------------------------------
    # Decide whether/how a device (that has a packet ready) may
    # transmit on this tick. This is where the three protocols differ.
    # -----------------------------------------------------------------
    def decide_transmission(self, device, tick, log_lines):
        if self.protocol == "CSMA":
            # --- Carrier Sense Multiple Access ---
            if self.channel_is_busy():
                # Channel busy -> do NOT transmit, wait and try later
                self.start_backoff(device, tick)
                log_lines.append(
                    f"Device {device.device_id}: channel sensed BUSY -> waiting (backoff)."
                )
            else:
                # Channel idle -> safe (mostly) to transmit
                self.start_transmission(device, tick)
                log_lines.append(
                    f"Device {device.device_id}: channel sensed IDLE -> starts transmitting."
                )

        elif self.protocol == "Slotted ALOHA":
            # --- Slotted ALOHA: may only start at a slot boundary ---
            if tick % self.slot_size == 0:
                self.start_transmission(device, tick)
                log_lines.append(
                    f"Device {device.device_id}: start of a new slot -> starts transmitting."
                )
            else:
                next_slot = ((tick // self.slot_size) + 1) * self.slot_size
                device.state = "backoff"
                device.backoff_end_tick = next_slot
                log_lines.append(
                    f"Device {device.device_id}: not a slot boundary -> waits for next slot."
                )

        else:
            # --- Pure ALOHA: transmit immediately, no checking at all ---
            self.start_transmission(device, tick)
            log_lines.append(
                f"Device {device.device_id}: has a packet -> transmits immediately (Pure ALOHA)."
            )

    # -----------------------------------------------------------------
    # MAIN SIMULATION LOOP
    # -----------------------------------------------------------------
    def run(self, track_history=True):
        """
        Runs the whole tick-by-tick simulation.

        track_history=True  -> also builds a full per-tick history list
                                 (needed for the animated GUI).
        track_history=False -> only computes final numbers, much faster,
                                 used when running many repeated
                                 simulations for the comparison graphs.
        Returns a dictionary with 'stats' and 'history'.
        """
        history = [] if track_history else None

        for tick in range(self.total_ticks):
            log_lines = []

            # STEP 1: move devices out of backoff if their wait is over
            for device in self.devices:
                if device.state == "backoff" and tick >= device.backoff_end_tick:
                    device.state = "idle"

            # STEP 2: idle devices may generate a new packet, then try to send
            for device in self.devices:
                if device.state == "idle":
                    if device.current_packet is None and device.packets_remaining > 0:
                        # Randomly decide if a new packet becomes ready this tick.
                        # A higher traffic_load means packets appear more often.
                        if random.random() < self.traffic_load:
                            device.current_packet = Packet(device.device_id, tick)
                            device.packets_remaining -= 1

                    if device.current_packet is not None:
                        self.decide_transmission(device, tick, log_lines)

            # STEP 3: figure out who is transmitting RIGHT NOW on this tick
            transmitting_now = [d for d in self.devices if d.state == "transmitting"
                                 and d.transmission_start <= tick < d.transmission_end_tick]

            # STEP 4: detect collisions - more than one transmitter at once
            if len(transmitting_now) > 1:
                ids = [d.device_id for d in transmitting_now]
                for d in transmitting_now:
                    d.current_packet.collided = True
                log_lines.append(f"COLLISION between devices {ids} !")

            # STEP 5: handle transmissions that FINISH on this tick
            tick_device_status = {}
            for device in self.devices:
                if device.state == "transmitting":
                    if device.transmission_end_tick == tick + 1:
                        # this transmission just completed
                        if device.current_packet.collided:
                            self.total_collisions += 1
                            device.collision_count += 1
                            tick_device_status[device.device_id] = "collision"
                            log_lines.append(
                                f"Device {device.device_id}: transmission FAILED (collision)."
                            )
                            # Retry the SAME packet after a backoff wait
                            self.start_backoff(device, tick)
                        else:
                            self.total_success += 1
                            device.success_count += 1
                            delay = (tick + 1) - device.current_packet.generated_time
                            self.total_delay_ticks += delay
                            tick_device_status[device.device_id] = "success"
                            log_lines.append(
                                f"Device {device.device_id}: transmission SUCCESSFUL."
                            )
                            device.current_packet = None
                            device.state = "idle"
                    else:
                        tick_device_status[device.device_id] = "transmitting"
                elif device.state == "backoff":
                    tick_device_status[device.device_id] = "backoff"
                else:
                    tick_device_status[device.device_id] = "idle"

            # STEP 6: work out the overall channel state for this tick
            if len(transmitting_now) == 0:
                channel_state = "IDLE"
            elif len(transmitting_now) == 1:
                channel_state = "BUSY"
            else:
                channel_state = "COLLISION"

            if track_history:
                history.append({
                    "tick": tick,
                    "device_status": tick_device_status,
                    "channel_state": channel_state,
                    "log": log_lines,
                    "cum_success": self.total_success,
                    "cum_collisions": self.total_collisions,
                    "cum_attempts": self.total_attempts,
                })

        stats = self.get_stats()
        return {"stats": stats, "history": history}

    # -----------------------------------------------------------------
    # Compute final summary statistics
    # -----------------------------------------------------------------
    def get_stats(self):
        attempts = self.total_attempts
        collision_rate = (self.total_collisions / attempts) if attempts > 0 else 0.0
        throughput = (self.total_success * self.packet_duration) / self.total_ticks
        avg_delay = (self.total_delay_ticks / self.total_success) if self.total_success > 0 else 0.0

        return {
            "protocol": self.protocol,
            "total_attempts": attempts,
            "successful": self.total_success,
            "collisions": self.total_collisions,
            "failed": self.total_collisions,   # every failure here is a collision
            "collision_rate": collision_rate,
            "throughput": throughput,
            "avg_delay": avg_delay,
        }


# =====================================================================
# 3. GRAPH GENERATION (uses real simulation data, no fake numbers)
# =====================================================================

def run_quick_stats(protocol, num_devices, packets_per_device, traffic_load,
                     packet_duration, total_ticks, backoff_min, backoff_max, seed=None):
    """Runs one simulation WITHOUT building the history list (fast) and
    returns just the final stats dictionary. Used for the graphs, where
    we need to run many simulations."""
    sim = NetworkSimulator(protocol, num_devices, packets_per_device, traffic_load,
                            packet_duration, total_ticks, backoff_min, backoff_max, seed)
    result = sim.run(track_history=False)
    return result["stats"]


def generate_comparison_graphs(base_params, protocols):
    """
    Builds a 2x2 Matplotlib figure with the four required graphs:
      1. Collision Rate vs Number of Devices
      2. Throughput vs Traffic Load
      3. Successful vs Collided Transmissions (bar chart)
      4. Average Delay Comparison (bar chart)

    base_params: dict with the current GUI settings (used as the
                 starting point / fixed values for each graph).
    protocols  : list of protocol names to compare, e.g.
                 ["Pure ALOHA", "CSMA", "Slotted ALOHA"]

    Every number plotted here comes from actually running
    NetworkSimulator - nothing is hardcoded.
    """
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    fig.suptitle("ALOHA vs CSMA - Performance Comparison (from real simulation data)")

    # ---------- Graph 1: Collision Rate vs Number of Devices ----------
    # We keep the OFFERED LOAD G constant while varying the device count,
    # so the per-device probability is recalculated for every device count
    # (see the note on Graph 2 above for why).
    device_counts = [5, 10, 20, 30, 40, 50]
    ax1 = axes[0][0]
    dur = base_params["packet_duration"]
    G = base_params["G"]
    for protocol in protocols:
        rates = []
        for n in device_counts:
            per_device_prob = G / (n * dur)
            stats = run_quick_stats(
                protocol, n, base_params["packets_per_device"], per_device_prob,
                dur, base_params["total_ticks"],
                base_params["backoff_min"], base_params["backoff_max"], seed=1
            )
            rates.append(stats["collision_rate"] * 100)
        ax1.plot(device_counts, rates, marker="o", label=protocol)
    ax1.set_xlabel("Number of Devices")
    ax1.set_ylabel("Collision Rate (%)")
    ax1.set_title("Collision Rate vs Number of Devices")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # ---------- Graph 2: Throughput vs Traffic Load ----------
    # "Traffic load" here is G = total OFFERED LOAD on the whole network,
    # expressed in packets per packet-duration (the standard way ALOHA
    # performance is described in textbooks). We convert G into a
    # per-device, per-tick probability so the simulator can use it:
    #     per_device_probability = G / (num_devices * packet_duration)
    offered_loads = [0.1, 0.3, 0.5, 0.8, 1.2, 1.6, 2.0]
    trials_per_point = 3   # average a few random runs so the line is meaningful
    ax2 = axes[0][1]
    n = base_params["num_devices"]
    dur = base_params["packet_duration"]
    for protocol in protocols:
        throughputs = []
        for G in offered_loads:
            per_device_prob = G / (n * dur)
            total = 0.0
            for trial in range(trials_per_point):
                stats = run_quick_stats(
                    protocol, n, base_params["packets_per_device"],
                    per_device_prob, dur, base_params["total_ticks"],
                    base_params["backoff_min"], base_params["backoff_max"], seed=100 + trial
                )
                total += stats["throughput"]
            throughputs.append(total / trials_per_point)
        ax2.plot(offered_loads, throughputs, marker="s", label=protocol)
    ax2.set_xlabel("Offered Load G (packets per packet-duration, whole network)")
    ax2.set_ylabel("Throughput (fraction of channel used)")
    ax2.set_title("Throughput vs Traffic Load")
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # ---------- Graph 3: Successful vs Collided Transmissions ----------
    ax3 = axes[1][0]
    success_vals, collision_vals = [], []
    for protocol in protocols:
        stats = run_quick_stats(
            protocol, base_params["num_devices"], base_params["packets_per_device"],
            base_params["traffic_load"], base_params["packet_duration"],
            base_params["total_ticks"], base_params["backoff_min"],
            base_params["backoff_max"], seed=base_params.get("seed")
        )
        success_vals.append(stats["successful"])
        collision_vals.append(stats["collisions"])
    x_pos = range(len(protocols))
    width = 0.35
    ax3.bar([x - width / 2 for x in x_pos], success_vals, width, label="Successful", color="#2ecc71")
    ax3.bar([x + width / 2 for x in x_pos], collision_vals, width, label="Collisions", color="#e74c3c")
    ax3.set_xticks(list(x_pos))
    ax3.set_xticklabels(protocols)
    ax3.set_ylabel("Number of Transmissions")
    ax3.set_title("Successful vs Collided Transmissions")
    ax3.legend()
    ax3.grid(True, alpha=0.3, axis="y")

    # ---------- Graph 4: Average Delay Comparison ----------
    ax4 = axes[1][1]
    delay_vals = []
    for protocol in protocols:
        stats = run_quick_stats(
            protocol, base_params["num_devices"], base_params["packets_per_device"],
            base_params["traffic_load"], base_params["packet_duration"],
            base_params["total_ticks"], base_params["backoff_min"],
            base_params["backoff_max"], seed=base_params.get("seed")
        )
        delay_vals.append(stats["avg_delay"])
    ax4.bar(protocols, delay_vals, color="#3498db")
    ax4.set_ylabel("Average Delay (ticks)")
    ax4.set_title("Average Delay Comparison")
    ax4.grid(True, alpha=0.3, axis="y")

    plt.tight_layout()
    plt.show()


# =====================================================================
# 4. THE GRAPHICAL USER INTERFACE (Tkinter)
# =====================================================================

COLOR_IDLE = "#ecf0f1"
COLOR_TRANSMIT = "#5dade2"     # light blue: transmission still in progress
COLOR_SUCCESS = "#2ecc71"      # green: transmission finished successfully
COLOR_COLLISION = "#e74c3c"    # red: transmission finished as a collision
COLOR_BACKOFF = "#f1c40f"      # yellow: device is waiting (backoff)


class SimulatorGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("ALOHA & CSMA Network Simulator")
        self.root.geometry("1050x720")

        # Simulation state
        self.history = []
        self.playhead = -1
        self.is_playing = False
        self.play_speed_ms = 120     # animation speed (ms per tick)
        self.row_height = 34
        self.px_per_tick = 3

        self.build_control_panel()
        self.build_canvas()
        self.build_stats_panel()

    # -----------------------------------------------------------------
    # CONTROL PANEL (top of window)
    # -----------------------------------------------------------------
    def build_control_panel(self):
        frame = ttk.LabelFrame(self.root, text="Simulation Settings")
        frame.pack(fill="x", padx=8, pady=6)

        # Protocol selector
        ttk.Label(frame, text="Protocol:").grid(row=0, column=0, padx=4, pady=4, sticky="w")
        self.protocol_var = tk.StringVar(value="Pure ALOHA")
        ttk.Combobox(frame, textvariable=self.protocol_var, width=15, state="readonly",
                     values=["Pure ALOHA", "Slotted ALOHA", "CSMA"]).grid(row=0, column=1, padx=4)

        # Number of devices
        ttk.Label(frame, text="Devices:").grid(row=0, column=2, padx=4, sticky="w")
        self.devices_var = tk.IntVar(value=5)
        ttk.Spinbox(frame, from_=2, to=50, textvariable=self.devices_var, width=6).grid(row=0, column=3, padx=4)

        # Total packets (spread across devices)
        ttk.Label(frame, text="Total Packets:").grid(row=0, column=4, padx=4, sticky="w")
        self.packets_var = tk.IntVar(value=25)
        ttk.Spinbox(frame, from_=1, to=500, textvariable=self.packets_var, width=6).grid(row=0, column=5, padx=4)

        # Packet duration
        ttk.Label(frame, text="Packet Duration (ticks):").grid(row=1, column=0, padx=4, pady=4, sticky="w")
        self.duration_var = tk.IntVar(value=5)
        ttk.Spinbox(frame, from_=1, to=20, textvariable=self.duration_var, width=6).grid(row=1, column=1, padx=4)

        # Simulation length
        ttk.Label(frame, text="Simulation Length (ticks):").grid(row=1, column=2, padx=4, sticky="w")
        self.simlen_var = tk.IntVar(value=200)
        ttk.Spinbox(frame, from_=50, to=1000, textvariable=self.simlen_var, width=6).grid(row=1, column=3, padx=4)

        # Backoff range
        ttk.Label(frame, text="Backoff min/max:").grid(row=1, column=4, padx=4, sticky="w")
        backoff_frame = ttk.Frame(frame)
        backoff_frame.grid(row=1, column=5, padx=4)
        self.backoff_min_var = tk.IntVar(value=2)
        self.backoff_max_var = tk.IntVar(value=8)
        ttk.Spinbox(backoff_frame, from_=1, to=20, textvariable=self.backoff_min_var, width=4).pack(side="left")
        ttk.Spinbox(backoff_frame, from_=1, to=30, textvariable=self.backoff_max_var, width=4).pack(side="left")

        # Traffic load slider (Low -----o----- High)
        ttk.Label(frame, text="Traffic Load (LOW - HIGH):").grid(row=2, column=0, padx=4, pady=4, sticky="w")
        self.traffic_var = tk.IntVar(value=20)  # percent, mapped to probability later
        ttk.Scale(frame, from_=1, to=100, variable=self.traffic_var,
                  orient="horizontal", length=180).grid(row=2, column=1, columnspan=2, padx=4, sticky="w")

        # Random seed (optional)
        ttk.Label(frame, text="Random Seed (optional):").grid(row=2, column=3, padx=4, sticky="w")
        self.seed_var = tk.StringVar(value="")
        ttk.Entry(frame, textvariable=self.seed_var, width=8).grid(row=2, column=4, padx=4, sticky="w")

        # Buttons
        button_frame = ttk.Frame(self.root)
        button_frame.pack(fill="x", padx=8, pady=4)
        ttk.Button(button_frame, text="Start Simulation", command=self.start_simulation).pack(side="left", padx=3)
        ttk.Button(button_frame, text="Pause", command=self.pause).pack(side="left", padx=3)
        ttk.Button(button_frame, text="Resume", command=self.resume).pack(side="left", padx=3)
        ttk.Button(button_frame, text="Next Step", command=self.next_step).pack(side="left", padx=3)
        ttk.Button(button_frame, text="Reset", command=self.reset).pack(side="left", padx=3)
        ttk.Button(button_frame, text="Show Graphs", command=self.show_graphs).pack(side="left", padx=12)
        ttk.Button(button_frame, text="Run Comparison (all protocols)",
                   command=self.run_comparison).pack(side="left", padx=3)

    # -----------------------------------------------------------------
    # CANVAS (the live channel visualization)
    # -----------------------------------------------------------------
    def build_canvas(self):
        outer = ttk.LabelFrame(self.root, text="Channel Visualization  (TIME -->)")
        outer.pack(fill="both", expand=True, padx=8, pady=4)

        self.canvas = tk.Canvas(outer, bg="white", height=260)
        hbar = ttk.Scrollbar(outer, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=hbar.set)
        self.canvas.pack(side="top", fill="both", expand=True)
        hbar.pack(side="bottom", fill="x")

    def draw_static_labels(self, num_devices, total_ticks):
        """Draws the device name labels and channel row label once, at the
        start of a run, and sets up the scroll region."""
        self.canvas.delete("all")
        for i in range(num_devices):
            y = 20 + i * self.row_height
            self.canvas.create_text(45, y + self.row_height / 2, text=f"Device {i}", anchor="w")
        channel_y = 20 + num_devices * self.row_height + 15
        self.canvas.create_text(45, channel_y + 10, text="Channel", anchor="w")
        self.canvas.config(scrollregion=(0, 0, 100 + total_ticks * self.px_per_tick, channel_y + 40))
        self.channel_row_y = channel_y

    def draw_tick(self, snapshot, num_devices):
        """Draws ONE tick's worth of visualization (called once per
        animation step, so previously drawn ticks are left on screen)."""
        tick = snapshot["tick"]
        x1 = 100 + tick * self.px_per_tick
        x2 = x1 + self.px_per_tick

        status_color = {
            "idle": COLOR_IDLE,
            "backoff": COLOR_BACKOFF,
            "transmitting": COLOR_TRANSMIT,
            "success": COLOR_SUCCESS,
            "collision": COLOR_COLLISION,
        }

        for device_id, status in snapshot["device_status"].items():
            y1 = 20 + device_id * self.row_height
            y2 = y1 + self.row_height - 6
            color = status_color.get(status, COLOR_IDLE)
            self.canvas.create_rectangle(x1, y1, x2, y2, fill=color, outline="")

        # Channel summary row
        channel_color = {
            "IDLE": COLOR_IDLE, "BUSY": COLOR_SUCCESS, "COLLISION": COLOR_COLLISION
        }[snapshot["channel_state"]]
        self.canvas.create_rectangle(x1, self.channel_row_y, x2, self.channel_row_y + 20,
                                      fill=channel_color, outline="")

    # -----------------------------------------------------------------
    # STATS / LOG PANEL (bottom of window)
    # -----------------------------------------------------------------
    def build_stats_panel(self):
        frame = ttk.Frame(self.root)
        frame.pack(fill="x", padx=8, pady=4)

        left = ttk.LabelFrame(frame, text="Live Statistics")
        left.pack(side="left", fill="y", padx=4)
        self.stat_labels = {}
        for key in ["Tick", "Channel State", "Successful transmissions",
                    "Collisions", "Failed packets", "Collision rate",
                    "Throughput", "Average delay"]:
            row = ttk.Frame(left)
            row.pack(fill="x", anchor="w")
            ttk.Label(row, text=key + ":", width=24).pack(side="left")
            val = ttk.Label(row, text="-")
            val.pack(side="left")
            self.stat_labels[key] = val

        right = ttk.LabelFrame(frame, text="Step-by-Step Event Log")
        right.pack(side="left", fill="both", expand=True, padx=4)
        self.log_text = tk.Text(right, height=9, wrap="word")
        self.log_text.pack(fill="both", expand=True)

    # -----------------------------------------------------------------
    # SIMULATION CONTROL (Start / Pause / Resume / Next Step / Reset)
    # -----------------------------------------------------------------
    def read_params(self):
        """
        Reads all settings from the GUI controls.

        The "Traffic Load" slider represents the OFFERED LOAD G of the
        whole network - the classic way network textbooks describe how
        busy an ALOHA/CSMA network is, measured in "packets attempted
        per packet-duration, across ALL devices combined". The slider
        goes from G=0.02 (very light traffic) to G=2.0 (heavily
        overloaded network, several devices trying to send at once).

        Because the simulation works in individual ticks, we convert G
        into a probability that ANY ONE device generates a new packet
        on any given tick:

            per_device_probability = G / (num_devices * packet_duration)

        This keeps the traffic load comparable even when the number of
        devices is changed - otherwise adding devices would silently
        multiply the total traffic and make comparisons meaningless.
        """
        seed_text = self.seed_var.get().strip()
        seed = int(seed_text) if seed_text else None
        num_devices = self.devices_var.get()
        total_packets = self.packets_var.get()
        packets_per_device = max(1, total_packets // num_devices)
        packet_duration = self.duration_var.get()

        G = self.traffic_var.get() / 100.0 * 2.0   # slider 1-100 -> G in [0.02, 2.0]
        traffic_load = G / (num_devices * packet_duration)

        return {
            "protocol": self.protocol_var.get(),
            "num_devices": num_devices,
            "packets_per_device": packets_per_device,
            "G": G,
            "traffic_load": traffic_load,
            "packet_duration": packet_duration,
            "total_ticks": self.simlen_var.get(),
            "backoff_min": self.backoff_min_var.get(),
            "backoff_max": self.backoff_max_var.get(),
            "seed": seed,
        }

    def start_simulation(self):
        self.reset(clear_only=True)
        params = self.read_params()
        self.current_params = params

        sim = NetworkSimulator(
            params["protocol"], params["num_devices"], params["packets_per_device"],
            params["traffic_load"], params["packet_duration"], params["total_ticks"],
            params["backoff_min"], params["backoff_max"], params["seed"]
        )
        result = sim.run(track_history=True)
        self.history = result["history"]
        self.final_stats = result["stats"]
        self.playhead = -1

        self.draw_static_labels(params["num_devices"], params["total_ticks"])
        self.is_playing = True
        self.schedule_next_frame()

    def schedule_next_frame(self):
        if not self.is_playing:
            return
        self.advance_one_tick()
        if self.playhead < len(self.history) - 1:
            self.root.after(self.play_speed_ms, self.schedule_next_frame)
        else:
            self.is_playing = False

    def advance_one_tick(self):
        if self.playhead >= len(self.history) - 1:
            return
        self.playhead += 1
        snapshot = self.history[self.playhead]
        self.draw_tick(snapshot, self.current_params["num_devices"])
        self.update_stats(snapshot)
        self.canvas.xview_moveto(1.0)  # auto-scroll to the latest tick

    def pause(self):
        self.is_playing = False

    def resume(self):
        if self.history and self.playhead < len(self.history) - 1:
            self.is_playing = True
            self.schedule_next_frame()

    def next_step(self):
        self.is_playing = False
        self.advance_one_tick()

    def reset(self, clear_only=False):
        self.is_playing = False
        self.history = []
        self.playhead = -1
        self.canvas.delete("all")
        self.log_text.delete("1.0", "end")
        for key, label in self.stat_labels.items():
            label.config(text="-")
        if not clear_only:
            self.current_params = None

    # -----------------------------------------------------------------
    # Update the statistics + log panel for the current tick
    # -----------------------------------------------------------------
    def update_stats(self, snapshot):
        attempts = snapshot["cum_attempts"]
        collisions = snapshot["cum_collisions"]
        success = snapshot["cum_success"]
        collision_rate = (collisions / attempts * 100) if attempts > 0 else 0.0

        self.stat_labels["Tick"].config(text=str(snapshot["tick"]))
        self.stat_labels["Channel State"].config(text=snapshot["channel_state"])
        self.stat_labels["Successful transmissions"].config(text=str(success))
        self.stat_labels["Collisions"].config(text=str(collisions))
        self.stat_labels["Failed packets"].config(text=str(collisions))
        self.stat_labels["Collision rate"].config(text=f"{collision_rate:.1f}%")

        # Throughput / average delay are shown as running estimates while
        # playing, and as final accurate numbers once the run completes.
        params = self.current_params
        throughput = (success * params["packet_duration"]) / (snapshot["tick"] + 1)
        self.stat_labels["Throughput"].config(text=f"{throughput:.3f}")

        if hasattr(self, "final_stats") and snapshot["tick"] == len(self.history) - 1:
            self.stat_labels["Average delay"].config(text=f"{self.final_stats['avg_delay']:.2f} ticks")
        else:
            self.stat_labels["Average delay"].config(text="(computing...)")

        if snapshot["log"]:
            self.log_text.insert("end", f"--- Tick {snapshot['tick']} ---\n")
            for line in snapshot["log"]:
                self.log_text.insert("end", "  " + line + "\n")
            self.log_text.see("end")

    # -----------------------------------------------------------------
    # GRAPHS
    # -----------------------------------------------------------------
    def show_graphs(self):
        params = self.current_params if self.current_params else self.read_params()
        try:
            generate_comparison_graphs(params, ["Pure ALOHA", "Slotted ALOHA", "CSMA"])
        except Exception as e:
            messagebox.showerror("Graph Error", str(e))

    # -----------------------------------------------------------------
    # AUTOMATIC COMPARISON DASHBOARD (runs all 3 protocols and reports)
    # -----------------------------------------------------------------
    def run_comparison(self):
        params = self.read_params()
        results = {}
        for protocol in ["Pure ALOHA", "Slotted ALOHA", "CSMA"]:
            results[protocol] = run_quick_stats(
                protocol, params["num_devices"], params["packets_per_device"],
                params["traffic_load"], params["packet_duration"], params["total_ticks"],
                params["backoff_min"], params["backoff_max"], params["seed"]
            )

        lines = []
        lines.append("=" * 60)
        lines.append("             SIMULATION COMPARISON RESULTS")
        lines.append("=" * 60)
        header = f"{'Metric':<24}" + "".join(f"{p:<15}" for p in results)
        lines.append(header)
        lines.append("-" * 60)

        def row(label, key, fmt):
            vals = "".join(f"{fmt(results[p][key]):<15}" for p in results)
            lines.append(f"{label:<24}{vals}")

        row("Total attempts", "total_attempts", lambda v: str(v))
        row("Successful packets", "successful", lambda v: str(v))
        row("Collisions", "collisions", lambda v: str(v))
        row("Collision rate", "collision_rate", lambda v: f"{v*100:.1f}%")
        row("Throughput", "throughput", lambda v: f"{v:.3f}")
        row("Average delay", "avg_delay", lambda v: f"{v:.2f}")
        lines.append("-" * 60)

        # Automatically generated explanation based on the ACTUAL numbers
        best_protocol = min(results, key=lambda p: results[p]["collision_rate"])
        worst_protocol = max(results, key=lambda p: results[p]["collision_rate"])
        if results[best_protocol]["collision_rate"] < results[worst_protocol]["collision_rate"]:
            explanation = (
                f"\nUnder the selected settings, {best_protocol} achieved the lowest "
                f"collision rate ({results[best_protocol]['collision_rate']*100:.1f}%), while "
                f"{worst_protocol} had the highest ({results[worst_protocol]['collision_rate']*100:.1f}%). "
                "This is generally expected when devices that sense the channel (CSMA) or that are "
                "restricted to slot boundaries (Slotted ALOHA) avoid overlapping less often than devices "
                "that transmit without any coordination (Pure ALOHA). Results depend on the chosen traffic "
                "load, number of devices and randomness of this specific run."
            )
        else:
            explanation = "\nAll protocols performed similarly under these settings."
        lines.append(explanation)

        self.log_text.delete("1.0", "end")
        self.log_text.insert("end", "\n".join(lines))


def main():
    root = tk.Tk()
    app = SimulatorGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
