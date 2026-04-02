# IoT Network Simulator - Architecture Documentation

**Full documentation available in memory at:**
/memories/session/ARCHITECTURE_complete.md

## Quick Summary

This simulator implements discrete event simulation for IoT networks with:

- **5 Path Loss Models**: Free Space, Log Distance, Indoor, Urban, Suburban
- **LoRa Physics**: Spreading Factors 7-12, airtime calculation, SNR-based PER
- **Energy Modeling**: State-based battery drain for TX/RX/IDLE/SLEEP
- **Real Devices**: SX1276 LoRa module, CR2032/AA/Li-Ion batteries
- **Network Metrics**: PDR, latency, energy consumption, throughput

## Components

1. **Data Models** - DeviceConfig, Position, Packet, Event, SimulationMetrics
2. **RadioModel** - Path loss, RSSI, SNR, PER calculations
3. **EnergyModel** - Battery drain, lifetime estimation
4. **SimulationEngine** - Discrete event processing
5. **EventQueue** - Priority queue for time-ordered events

## Physics Models

**Path Loss (Log Distance):**
`
PL(dB) = 35 + 10(2.5)·log₁₀(distance_m)
`

**RSSI (Received Signal Strength Indicator):**
`
RSSI(dBm) = TX_Power(dBm) - Path_Loss(dB)
`

**SNR (Signal-to-Noise Ratio):**
`
SNR(dB) = RSSI(dBm) - Noise_Floor(dBm)
`

**Energy Consumption:**
`
Energy_mAh = Current_mA × Time_hours
`

## Running the Simulator

`ash
# Run with default 1-hour simulation
python simulator.py

# Run for 2 hours
python simulator.py --duration 7200

# Use urban path loss model
python simulator.py --model urban
`

## Output

The simulator generates:
- Console output with detailed network metrics
- 
esults.json file with numerical results

## Key Specifications

- **LoRa Module**: SX1276 (868MHz, SF7-12, 0-20dBm)
- **Battery Options**: CR2032 (225mAh), AA Alkaline (2500mAh), 18650 Li-Ion (3000mAh)
- **ISM Bands**: EU 868MHz, US 915MHz, CN 470MHz
- **Simulation Pattern**: 3-device network (1 gateway + 3 sensors)

## Next Steps

1. Run python simulator.py to see the simulation in action
2. Examine 
esults.json for detailed metrics
3. Check /memories/session/ARCHITECTURE_complete.md for full documentation
