# LPSim Project Report & Development Log

This document serves as the official development report and feature log for the **LPSim (Low-Power IoT Network Simulator)**. It documents everything that has been successfully implemented so far and will be continuously updated as new features are added in the future.

---

## 🏗️ 1. Architecture & Core Engine
* **Language & Frameworks**: Pure Python 3.9+, built using `PyQt5` for the frontend and `matplotlib` for graphing.
* **DES Engine (`core/engine.py`)**: A true, event-driven Discrete Event Simulation engine. It uses strict min-heap priority queues (`heapq`) to process events chronologically, ensuring precision down to the microsecond level without wasting idle CPU cycles.
* **Data Models (`core/models.py`)**: Strongly typed `@dataclass`-based data structures representing entire network states, including `DeviceConfig`, `Packet`, and `SimulationEvent`. It holds specifications for 10 hardware wireless protocols and multiple battery types.

## 📡 2. Physical & MAC Layers
* **Radio Propagation (`core/radio.py`)**: Incorporates 6 path-loss models (Free Space, Log-Distance, Two-Ray, Indoor, Urban, Suburban). Includes Semtech-compliant airtime formulas and highly precise SNR/RSSI and PER (Packet Error Rate) estimations.
* **MAC & Collision Engine (`protocols/mac.py`)**: Uses a complex `CollisionEngine` that simulates physical radio overlap in airtime and evaluates the "Capture Effect" (strongest signal wins). Supports:
  * Pure ALOHA & Slotted ALOHA
  * CSMA/CA (Carrier Sense Multiple Access)
  * TDMA (Time Division Multiple Access)
* **LoRaWAN & ADR (`protocols/lorawan.py`)**: Features a dedicated LoRaWAN MAC (Class A) layer along with a Network Server implementation capable of performing active ADR (Adaptive Data Rate) logic to dynamically adjust Spreading Factors and TX Powers. 
* **Zigbee & BLE (`protocols/zigbee_ble.py`)**: Features an IEEE 802.15.4 physical/MAC stack, full BLE 5.x 40-Channel jumping model, and BLE Advertising/Connection simulations.
* **Regulatory Compliance (`protocols/regulatory.py`)**: Tracks European and US regional duty cycles (e.g., EU868 1% rules) dynamically blocking TX requests if they violate dwell times.

## 🔋 3. Energy & Life Modeling
* **3-Tier Modeling (`core/energy.py`)**:
  * *Linear Model:* Drops capacity based purely on `C = C - (I * t)`.
  * *State-Aware Model:* Incorporates transitions between SLEEP, IDLE, TX, and RX.
  * *R-V Non-Linear Model:* Uses Rakhmatov-Vrudhula principles taking into account battery recovery and high-discharge rate penalty (Peukert Effect).

## 🔀 4. Network & Routing Layers
* **Routing Protocols (`protocols/routing.py`)**:
  * **RPL**: Simulates IPv6 routing (RFC6550) by constructing an upward/downward DODAG tree using the ETX link-quality metric.
  * **LEACH**: Introduces hierarchical, rotating cluster-head election to minimize overall global energy drain in Wireless Sensor Networks.
  * **AODV**: Reactive, on-demand meshing with `RREQ` / `RREP` route-discovery propagation.

## 🖥️ 5. Graphical User Interface (GUI)
* **Main UI Layout (`main.py`)**: Sleek, cyberpunk-inspired dark CSS layout. Built using `QSplitter` architectures dividing the UI into functional workspaces.
* **Interactive Canvas (`gui/canvas.py`)**: QGraphicsScene supporting panning, zooming, and drag-and-drop of devices. Supports drawing lines between devices for explicit meshing and animates packet flights dynamically.
* **Property Editors (`gui/panels.py`)**: Form panels dynamically updating configuration properties. Includes a left-hand palette showcasing real-world hardware profiles (*e.g., Semtech SX1262, TI CC2530*).
* **Transport Controls (`gui/controls.py`)**: Bottom dock for Start, Stop, Pause, Step-by-Step running, and accelerating simulation speed (Run in fast-forward vs Real-time).
* **Scientific Dashboard (`gui/dashboard.py`)**: Real-time analytical dashboard plotting performance KPIs (`matplotlib`), such as Battery Drain limits, Delay Distributions, Network Lifetime Hours, and live Packet Logs.

## 💾 6. Utilities & Lab Scenarios
* **Project Serializer (`utils/project.py`)**: The ability to export complete node layouts utilizing standard `*.lpsim.json` architectures.
* **Results Exporter**: Dumps simulation metric pipelines and packet tracking event logs straight to `.csv`.
* **Guided Education Labs**: 8 pre-built scenario tests hardcoded into the software—such as *ALOHA vs CSMA*, *Duty Cycle Effects*, or *Direct vs Cluster Routing (LEACH)* to help teach network topologies.

---
> [!NOTE]
> This represents Version 1.0 of the software. As we build more integrations, update models, fix bugs, or expand features via user requests, it will be catalogued explicitly within this living report.
