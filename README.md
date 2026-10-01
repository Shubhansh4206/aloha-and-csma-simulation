# ALOHA & CSMA Network Simulator

An interactive Python simulation and performance analysis tool for Medium Access Control (MAC) protocols, featuring **Pure ALOHA**, **Slotted ALOHA**, and **CSMA (Carrier Sense Multiple Access)** with a real-time Tkinter GUI and Matplotlib analytical graphs.

---

## Overview

In shared-medium communication networks (such as shared Wi-Fi channels or Ethernet buses), multiple devices compete for transmission over a single shared channel. This simulator models packet generation, carrier sensing, channel collisions, backoff mechanisms, and throughput performance tick by tick.

### Supported Protocols

| Protocol | Strategy | Vulnerable Window | Key Characteristics |
| :--- | :--- | :--- | :--- |
| **Pure ALOHA** | Transmit immediately when a packet is ready | 2 * T_packet | Simplest design, high collision rate under load, peak theoretical throughput ~18.4% (1/2e). |
| **Slotted ALOHA** | Transmit only at discrete slot boundaries | 1 * T_packet | Synchronized time slots reduce collision probability; peak theoretical throughput ~36.8% (1/e). |
| **CSMA** | Sense carrier (Listen Before Talk) before transmitting | Propagation delay / instant sense | Avoids transmitting into a busy medium; significantly higher throughput and lower collision rates. |

---

## Features

- **Interactive GUI (Tkinter)**:
  - **Dynamic Timeline Visualization**: Visual color-coded grid representing each device's state (Idle, Backoff, Transmitting, Success, Collision) and channel state per tick.
  - **Simulation Controls**: Start, Pause, Resume, Next Step (single-tick step-through), and Reset.
  - **Live Telemetry**: Real-time updates for Current Tick, Channel Status, Success Count, Collision Count, Collision Rate (%), Throughput, and Average Delay.
  - **Real-Time Event Logger**: Text log capturing packet generation, transmission attempts, collisions, and completions.
- **Analytical Graph Suite (Matplotlib)**:
  - **Collision Rate vs. Number of Devices**
  - **Throughput vs. Offered Traffic Load (G)**
  - **Successful vs. Collided Transmissions** (Comparative bar chart)
  - **Average Packet Delay** (Comparative bar chart)
- **Protocol Comparison Table**: Instant side-by-side benchmark comparing all three protocols under identical configurations.

---

## Color Legend

| State | Color | Description |
| :--- | :---: | :--- |
| **Idle** | Gray (#eeeeee) | Device is waiting for packet generation / channel is free. |
| **Backoff** | Yellow (#f1c40f) | Device paused for random backoff interval after a collision or busy sense. |
| **Transmitting** | Light Blue (#5dade2) | Device is actively transmitting a packet onto the channel. |
| **Success / Busy** | Green (#2ecc71) | Successful packet transmission completed / channel successfully carrying data. |
| **Collision** | Red (#e74c3c) | Overlapping transmissions detected on the shared channel. |

---

## Getting Started

### Prerequisites

- Python 3.8+
- Tkinter (included with standard Python on Windows/macOS)
- Matplotlib

### Installation

1. **Clone or navigate to the repository directory**:
   ```bash
   cd aloha_and_csma_simulation
   ```

2. **Set up a virtual environment (optional)**:
   ```bash
   python -m venv .venv
   # Windows (PowerShell):
   .\.venv\Scripts\Activate.ps1
   # Linux/macOS:
   source .venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install matplotlib
   ```

---

## Usage

Run the main application script:

```bash
python final.py
```

### Simulation Parameters

| Parameter | Default | Range | Description |
| :--- | :---: | :---: | :--- |
| **Protocol** | Pure ALOHA | Pure ALOHA, Slotted ALOHA, CSMA | MAC protocol to simulate. |
| **Devices** | 5 | 2 – 30 | Number of competing network nodes. |
| **Packets/device** | 10 | 1 – 100 | Total packet quota per device. |
| **Packet duration** | 5 | 1 – 20 | Transmission duration of each packet in ticks. |
| **Simulation ticks** | 200 | 50 – 1000 | Total time duration of the simulation run. |
| **Traffic load (G)** | 20% | 1% – 100% | Offered load intensity affecting packet arrival probability. |
| **Backoff min/max** | [2, 8] | 1 – 30 | Range of random waiting ticks before retry after collision/busy sense. |

### GUI Controls

- **Start**: Executes the simulation engine and begins playback on the timeline canvas.
- **Pause / Resume**: Halts or resumes animation playback.
- **Next Step**: Advances playback by a single tick for detailed frame-by-frame analysis.
- **Reset**: Clears the canvas, logs, and statistics for a fresh simulation run.
- **Show Graphs**: Opens a 4-panel Matplotlib figure comparing performance curves across protocols.
- **Compare Protocols**: Computes and displays a side-by-side performance comparison matrix directly in the event log.

---

## Performance Metrics & Formulas

- **Throughput (S)**:
  `Throughput = (Successful Transmissions * Packet Duration) / Elapsed Simulation Ticks`
- **Collision Rate**:
  `Collision Rate = (Collisions / Total Transmission Attempts) * 100%`
- **Average Delay**:
  `Average Delay = Sum(Delivery Tick - Packet Ready Tick) / Total Successful Transmissions`

---

## Project Structure

```text
aloha_and_csma_simulation/
├── final.py          # Main application containing Simulator engine, Tkinter GUI & Matplotlib plots
├── README.md         # Project documentation and guide
└── .venv/            # Python virtual environment
```

---

## License

This project is licensed under the MIT License.
