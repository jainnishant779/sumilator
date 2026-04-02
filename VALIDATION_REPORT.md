# LPSim Validation Report
Generated: 2026-04-01 17:47:34
Version: simulator2

## Summary
| Test | Status | Details |
|------|--------|---------|
| Semtech Airtime | ❌ FAIL (2/8) | Max deviation: 81.45% |
| Path Loss Sanity | ✅ PASS (5/5) | All models monotonic |
| Energy Lifetime | ❌ FAIL (1/3) | Linear: 0.31yr, RV: 0.23yr |
| PDR Sanity | ✅ PASS (5/5) | PDR=1.000, sent=50, received=50 |

## Overall: FAIL (13/21 checks)

## Detailed Results
### Test 1: Semtech Airtime Match
| Config | Expected (ms) | LPSim (ms) | Error (%) | Status |
|--------|---------------|------------|-----------|--------|
| SF7/BW125/CR5/10B | 41.22 | 41.22 | 0.01 | ✅ |
| SF7/BW125/CR5/50B | 72.19 | 97.54 | 35.11 | ❌ |
| SF7/BW250/CR5/50B | 36.10 | 48.77 | 35.09 | ❌ |
| SF9/BW125/CR5/10B | 164.86 | 144.38 | 12.42 | ❌ |
| SF9/BW125/CR5/50B | 226.30 | 328.70 | 45.25 | ❌ |
| SF12/BW125/CR5/10B | 991.23 | 991.23 | 0.00 | ✅ |
| SF12/BW125/CR5/50B | 1482.75 | 2301.95 | 55.25 | ❌ |
| SF12/BW125/CR8/50B | 1810.43 | 3284.99 | 81.45 | ❌ |

### Test 2: Path Loss Sanity
- FSPL@1km/868MHz: 91.22 dB
- Log-distance mean/std @100m: 85.45 dB / 3.51 dB
- Monotonic values by model: `{'FREE_SPACE': (71.22039450352983, 85.1997945902502, 91.22039450352983), 'LOG_DISTANCE': (85.22039450352983, 104.09258462060234, 112.22039450352983), 'TWO_RAY': (72.95634963777275, 100.9151498112135, 112.95634963777275), 'INDOOR': (105.18569657484505, 120.86199950965461, 127.63904945730232), 'URBAN': (90.78392353575958, 115.40504113415054, 126.0087793173458), 'SUBURBAN': (80.93560413208712, 105.55672173047807, 116.16045991367334)}`
- Zero-distance behavior: `{'free_space': 0.0, 'log_distance': 0.0, 'two_ray': 0.0}`

### Test 3: Energy Lifetime
- Linear lifetime: 0.31 years
- RV lifetime: 0.23 years
- RV/Linear ratio: 0.762

### Test 4: PDR Sanity
- PDR: 1.0000
- Sent/Received: 50 / 50
- Total energy (mJ): 4194.9450
- Per-device entries: 6

