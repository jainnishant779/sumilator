# LPSim Validation Report
Generated: 2026-04-02 16:56:19
Version: simulator2

## Summary
| Test | Status | Details |
|------|--------|---------|
| Semtech Airtime | ✅ PASS (8/8) | Max deviation: 0.01% |
| Path Loss Sanity | ✅ PASS (5/5) | All models monotonic |
| Energy Lifetime | ✅ PASS (4/4) | Typical SF7: 1.02yr, SF12: 0.07yr, Stress SF12: 0.01yr, RV gain: 19.5% |
| PDR Sanity | ✅ PASS (5/5) | PDR=1.000, sent=50, received=50 |

## Overall: PASS (22/22 checks)

## Detailed Results
### Test 1: Semtech Airtime Match
| Config | Expected (ms) | LPSim (ms) | Error (%) | Status |
|--------|---------------|------------|-----------|--------|
| SF7/BW125/CR5/10B | 41.22 | 41.22 | 0.01 | ✅ |
| SF7/BW125/CR5/50B | 97.54 | 97.54 | 0.00 | ✅ |
| SF7/BW250/CR5/50B | 48.77 | 48.77 | 0.00 | ✅ |
| SF9/BW125/CR5/10B | 144.38 | 144.38 | 0.00 | ✅ |
| SF9/BW125/CR5/50B | 328.70 | 328.70 | 0.00 | ✅ |
| SF12/BW125/CR5/10B | 991.23 | 991.23 | 0.00 | ✅ |
| SF12/BW125/CR5/50B | 2301.95 | 2301.95 | 0.00 | ✅ |
| SF12/BW125/CR8/50B | 3284.99 | 3284.99 | 0.00 | ✅ |

### Test 2: Path Loss Sanity
- FSPL@1km/868MHz: 91.22 dB
- Log-distance mean/std @100m: 85.45 dB / 3.51 dB
- Monotonic values by model: `{'FREE_SPACE': (71.22039450352983, 85.1997945902502, 91.22039450352983), 'LOG_DISTANCE': (85.22039450352983, 104.09258462060234, 112.22039450352983), 'TWO_RAY': (72.95634963777275, 100.9151498112135, 112.95634963777275), 'INDOOR': (105.18569657484505, 120.86199950965461, 127.63904945730232), 'URBAN': (90.78392353575958, 115.40504113415054, 126.0087793173458), 'SUBURBAN': (80.93560413208712, 105.55672173047807, 116.16045991367334)}`
- Zero-distance behavior: `{'free_space': 0.0, 'log_distance': 0.0, 'two_ray': 0.0}`

### Test 3: Energy Lifetime
- Typical SF7 lifetime: 1.02 years
- Typical SF7 RV-adjusted lifetime: 1.21 years
- SF12 lifetime (same traffic): 0.07 years
- Stress SF12 lifetime: 0.01 years
- RV/Linear ratio: 1.195

### Test 4: PDR Sanity
- PDR: 1.0000
- Sent/Received: 50 / 50
- Total energy (mJ): 4194.9450
- Per-device entries: 6

