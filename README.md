# ALOHA & CSMA Network Simulator

An interactive, tick-by-tick simulator that shows how devices share one communication channel, collide and retry under three channel-access rules: **Pure ALOHA**, **Slotted ALOHA** and **non-persistent CSMA**. It has a Tkinter GUI for watching a run unfold and Matplotlib graphs for comparing the protocols.

> Course project for **Computer Networks** by Shubhansh Singh (I060) and Armaan Shaikh (I072).

---

## Contents

- [Why this project](#why-this-project)
- [The three protocols](#the-three-protocols)
- [Quick start](#quick-start)
- [Using the app](#using-the-app)
- [Settings](#settings)
- [Reading the timeline](#reading-the-timeline)
- [Metrics](#metrics)
- [Default results](#default-results)
- [How the code works](#how-the-code-works)
- [Using the engine as a library](#using-the-engine-as-a-library)
- [Tests](#tests)
- [Model assumptions and limits](#model-assumptions-and-limits)
- [Project structure](#project-structure)

---

## Why this project

Channel-access protocols are usually taught through equations and vulnerable-window diagrams, which makes collisions hard to picture. This simulator makes them visible: you can see which device started when, which attempts overlapped, how random backoff spreads out retries, and how throughput, collision rate and delay change as a result.

It is an **educational model**, not a live network traffic generator.

---

## The three protocols

| Protocol | Rule | Why a collision can still happen |
| :--- | :--- | :--- |
| **Pure ALOHA** | Send as soon as a packet is ready. After a failure, retry after a random backoff. | A new attempt can overlap one that is already running. |
| **Slotted ALOHA** | Start only at slot boundaries (multiples of the packet duration: 0, 5, 10, ... by default). | Several devices may choose the same slot. |
| **CSMA** (non-persistent) | Listen first. If the channel is busy, wait a random backoff and sense again. If idle, start. | Several devices may sense an idle channel at the same tick and start together. |

**Key terms:** a *device* is a sender; a *packet* is a unit of data; a *tick* is one simulation time step (not necessarily one real second); *backoff* is a random waiting time before trying again.

---

## Quick start

### Requirements

- Python 3.8 or newer
- **Tkinter** (the GUI). It ships with the standard Python installers on Windows and macOS; on some Linux distributions install it separately (for example `sudo apt install python3-tk`). Tkinter is not installed with `pip`.
- **Matplotlib**, needed only for **Show Graphs**

### Install and run

```bash
# 1. (Optional) create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .\.venv\Scripts\Activate.ps1

# 2. Install the only third-party dependency
python -m pip install matplotlib

# 3. Launch the simulator
python network_simulator.py
```

To check that Tkinter works on your machine, run `python -m tkinter`; a small test window should open.

---

## Using the app

1. Leave the defaults unchanged (see [Settings](#settings)), pick **Pure ALOHA** and click **Start**. The whole simulation is computed immediately, then the timeline plays back (about one tick every 60 ms, roughly 18 seconds for 300 ticks).
2. Watch blue transmissions, red collided attempts and yellow backoff on the timeline.
3. Click **Pause**, then **Next Step** to inspect a single tick. **Resume** continues playback.
4. Click **Compare Protocols** for a side-by-side table of all three protocols on identical arrivals.
5. Click **Show Graphs** for four plots averaged over eight seeds.
6. Move the **Traffic load** slider and click **Start** again to see more retries and backlog under heavier traffic. Reopen the program to restore the exact default demo.

| Button | What it does |
| :--- | :--- |
| **Start** | Runs a new simulation with the current settings and begins playback. |
| **Pause / Resume** | Stops or continues playback. |
| **Next Step** | Advances exactly one tick. |
| **Reset** | Clears the timeline, log and statistics. |
| **Compare Protocols** | Shows a full-run comparison of all three protocols (same arrivals, same seed). Pauses playback. |
| **Show Graphs** | Opens the four-panel Matplotlib figure. Pauses playback. |

> Settings take effect on the **next Start**. **Compare Protocols** and **Show Graphs** use the settings of the *active* run, and both require a run to have been started first.

---

## Settings

| Setting | Default | Allowed range | Meaning |
| :--- | :---: | :---: | :--- |
| Protocol | Pure ALOHA | 3 protocols | Channel-access rule to simulate. |
| Devices | 5 | 2 - 30 | Number of senders sharing the channel. |
| Packets / device | 100 | 1 - 100 | Maximum new packets each device may generate. This is a quota, not a promise that all arrive or finish. |
| Packet duration | 5 ticks | 1 - 20 | Length of every transmission attempt. |
| Simulation ticks | 300 | 50 - 1000 | Run length. Pending packets are not drained afterwards. |
| Traffic load | slider 20 | slider 1 - 100 | Maps to **G = slider / 50** (default G = 0.40, range 0.02 - 2.00). |
| Backoff min / max | 2 / 8 ticks | 1 <= min <= max <= 30 | Inclusive range of the random wait before retrying or re-sensing. |
| Seed | 42 | any integer | Makes arrivals and retry decisions repeatable. |

**Traffic load G** is the expected number of *new* arrivals per packet-duration interval across all devices. It excludes retransmissions. Each device generates a packet at each tick with probability

```
p = G / (devices x packet duration)
```

For the defaults this is `0.40 / (5 x 5) = 0.016` (1.6% per device per tick). The expected total over 300 ticks is 24 packets before quotas apply; seed 42 happens to produce **21**.

---

## Reading the timeline

Time runs left to right, each device has its own row, and the bottom row is the shared channel. The statistics panel and event log sit below.

| Colour | Device row | Channel row |
| :--- | :--- | :--- |
| Light grey `#eeeeee` | Idle, no packet waiting | No transmission |
| Blue `#5dade2` | Transmitting, no collision so far | - |
| Red `#e74c3c` | Attempt has been damaged by a collision | Two or more simultaneous transmissions |
| Yellow `#f1c40f` | Waiting out a random backoff | - |
| Purple `#d7bde2` | Waiting for a slot boundary or its turn in the queue | - |
| Green `#2ecc71` | Attempt completed successfully at this tick | Exactly one active transmission |

Two details worth knowing:

- **A collided attempt stays red until it finishes.** Even one tick of overlap damages the whole attempt, so a partial overlap can never turn into a success.
- **A green channel can still carry a damaged attempt.** Red in the channel row only means several transmitters are active *right now*; the device row is what tells you whether a given attempt is already doomed.

---

## Metrics

| Metric | Formula | Notes |
| :--- | :--- | :--- |
| **Throughput** | `successes x packet duration / elapsed ticks` | Fraction of channel time spent delivering packets. Idle time stays in the denominator, so delivering every packet does not mean 100%. |
| **Collision rate** | `failed attempts / completed attempts` (x 100 for %) | *Completed* = successes + failures. In-flight attempts are excluded. It counts failed **attempts**, not collision ticks or lost packets. |
| **Average delay** | `total (delivery time - arrival time) / delivered packets` | Includes queueing and retries. Only delivered packets count; shows `N/A` if none were delivered. |

Supporting counts: **generated** (packets that arrived), **pending** (queued plus in-flight packets), **in flight** (attempts started but not finished).

Handy consistency checks (also enforced by the tests):

- `generated = successful + pending`
- `attempts = successful + failed + in-flight`

---

## Default results

Defaults with **seed 42**: 5 devices, 100 packets/device, duration 5, 300 ticks, G = 0.40, backoff 2-8. All three protocols receive the same 21 packet arrivals.

| Metric | Pure ALOHA | Slotted ALOHA | CSMA |
| :--- | ---: | ---: | ---: |
| Attempts | 119 | 71 | 21 |
| Successful packets | 4 | 15 | 21 |
| Failed attempts | 113 | 56 | 0 |
| Collision rate | 96.6% | 78.9% | 0.0% |
| Throughput | 0.067 | 0.250 | 0.350 |
| Average delay (ticks) | 10.75 | 49.33 | 6.10 |
| Generated packets | 21 | 21 | 21 |
| Pending packets | 17 | 6 | 0 |
| In-flight attempts | 2 | 0 | 0 |

Show Graphs averages the same default settings over **eight seeds (42-49)**:

| Protocol | Successful attempts | Failed attempts | Collision rate (5 devices) | Peak throughput | Mean delay (ticks) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Pure ALOHA | 5.1 | 87.1 | 83.0% | 0.104 | 11.46 |
| Slotted ALOHA | 16.5 | 34.5 | 51.6% | 0.302 | 33.80 |
| CSMA | 21.3 | 3.1 | 9.4% | 0.600 | 8.51 |

### How to read these honestly

- CSMA performs best in this run, but **zero collisions here is specific to seed 42**. Across eight seeds CSMA still averages about 3.1 failed attempts, because simultaneous idle-channel decisions can collide.
- Pure ALOHA's low delay describes only its **4 delivered packets**; its 17 pending packets are excluded. Do not conclude it beats Slotted ALOHA on delay.
- Throughput for CSMA is `21 x 5 / 300 = 0.35`: 105 useful ticks out of 300.
- The single-run table and the averaged graphs answer different questions, so their numbers will not match exactly.

### The four graphs

| Graph | What is varied | Takeaway |
| :--- | :--- | :--- |
| Collision rate vs devices | 5, 10, 20, 30, 40 devices with total G held at the active value | ALOHA collision rates climb toward saturation (Pure about 83% to 98%, Slotted about 52% to 81%); CSMA stays lowest (about 9% to 18%). Dips are random variation, not errors. |
| Throughput vs load G | G = 0.1, 0.3, 0.5, 0.8, 1.2, 1.6, 2.0 with the active device count | All three are similar at light load. CSMA peaks near 0.60 at G = 0.8 and settles near 0.52; Slotted ALOHA peaks near 0.30; Pure ALOHA collapses toward 0 at heavy load. |
| Successful vs collided | Active settings, mean completed attempts | Pure ALOHA averages about 87 failed attempts against about 5 successes; CSMA about 3 failures against about 21 successes. |
| Average delay | Active settings, delivered packets only | Read it together with delivery counts: a low delay means little if many packets never arrive. |

These curves come from a finite, queued, discrete-tick model with G counting new arrivals only. They are **not** the textbook ALOHA formulas (those assume different traffic and an attempted load that includes retries).

---

## How the code works

Everything lives in [`network_simulator.py`](network_simulator.py).

| Component | Role |
| :--- | :--- |
| `Simulator` | The model. Validates inputs, builds the arrival schedule, then `run()` steps through every tick: generate arrivals, decide who may start, mark overlaps, complete attempts, and record a snapshot. |
| `Simulator.stats()` | Computes throughput, collision rate, average delay and packet counts. |
| `quick(protocol, params)` | Headless run with no history, used by comparisons and graphs. |
| `show_graphs(params)` | Runs the sweeps over eight seeds and draws the four Matplotlib plots. |
| `App` | Tkinter interface. It only **plays back** the saved history with a playhead and `after()` callbacks, so playback speed never changes results. |
| `main()` | Creates the window and starts the GUI loop. |

Design points that make results trustworthy and repeatable:

- **Precompute, then replay.** The simulation finishes first and stores one snapshot per tick; the GUI replays it. This runs synchronously before playback, so very large runs can briefly block the window.
- **Same workload for every protocol.** Arrivals use their own random generator (`seed`), separate from the retry generator (`seed + 1000003`). Protocol decisions can never change the generated traffic.
- **Per-device state:** a `deque` queue (packets leave in arrival order), the attempt's finish time, a collision-damage flag and the next eligible tick.
- **One channel snapshot per tick.** CSMA devices all sense the channel as it was at the start of the tick, which is why simultaneous starts can collide.
- **Attempts occupy `[start, end)` ticks.** A failure is counted when its attempt finishes, not while the overlap is happening.
- **Slotted ALOHA retries also align** to slot boundaries instead of adding an arbitrary extra wait.

---

## Using the engine as a library

The simulator does not need the GUI to run. Tkinter is only imported at module load, so make sure it is available, then:

```python
from network_simulator import Simulator

G, devices, duration = 0.40, 5, 5
sim = Simulator(
    "CSMA",                          # "Pure ALOHA", "Slotted ALOHA" or "CSMA"
    devices=devices,
    packets=100,
    load=G / (devices * duration),   # per-device arrival probability per tick
    duration=duration,
    ticks=300,
    backoff_min=2,
    backoff_max=8,
    seed=42,
)
stats = sim.run(save_history=False)
print(stats["success"], stats["throughput"], stats["delay"])
# 21 0.35 6.095...
```

Create a new `Simulator` for each run; calling `run()` twice on one instance raises `ValueError`. You can also pass an explicit `arrivals={tick: [device_ids]}` schedule for deterministic experiments.

---

## Tests

```bash
python -m unittest -v test_simulator.py
```

Twelve automated tests cover:

- partial overlaps corrupting the whole attempt, and adjacent packets not colliding
- CSMA simultaneous starts (collision) and CSMA deferral on a busy channel
- Slotted ALOHA start and retry alignment to slot boundaries
- identical arrivals across protocols, and repeatable results for a given seed
- unfinished attempts not being counted as failures, and zero-traffic runs
- packet conservation and metric bounds at every tick
- input validation
- the playback timer (repeated Resume keeps one timer; Pause cancels it)

The tests import the module, so Tkinter must be installed, but no window is opened.

---

## Model assumptions and limits

This is a teaching model for a **single shared channel**:

- Equal packet durations and discrete ticks; uniform random backoff (not binary exponential backoff).
- Failed attempts occupy the channel for their full duration.
- No physical propagation delay, hidden terminals, collision detection or early abort, acknowledgement loss, or capture effect.
- CSMA here is **non-persistent**. It is not a full Ethernet CSMA/CD or Wi-Fi CSMA/CA implementation.
- Graph points average only eight seeds and carry no confidence intervals, so they reduce, but do not remove, dependence on one random experiment.
- The timeline canvas is comfortable up to about 30 devices.

**Possible extensions:** propagation delay and hidden-terminal scenarios, full CSMA/CD and CSMA/CA with exponential backoff, variable packet sizes, more seeds with confidence intervals, and CSV export of event logs.

---

## Project structure

```text
.
├── network_simulator.py   # Simulator engine, Tkinter GUI and Matplotlib graphs
├── test_simulator.py      # 12 unit tests for the engine and playback timer
└── README.md              # This file
```
