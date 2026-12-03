| | spec | hand design (#0) | agent design (#16) |
|---|---|---|---|
| VDD (output stage) / VDDC (core) | <= 5 V | 5 V / 5 V | 4.73 V / 4.73 V |
| |Av| open loop (V/V) | >= 25 | 32.6 | 28.6 |
| Rin min, 100 Hz-100 kHz | >= 200 k | 340kohm | 340kohm |
| open-loop -3 dB BW | > 200 kHz | 313kHz | 273kHz |
| worst harmonic, 500 mV in | < -30 dB | -71.7 dB | -50.1 dB |
| THD, 500 mV in | - | 0.048 % | 0.790 % |
| output swing into 8 ohm | >= 2 V peak | 2.15 V | 2.06 V |
| phase margin (test loop) | - | 50 deg | 50 deg |
| hottest output BJT | <= 625 mW | 16 mW | 14 mW |
| power at full output | - | 449 mW | 419 mW |
| quiescent power (objective) | minimise | 41.35 mW | 26.64 mW |

Quiescent power reduced by 35.6 % (41.35 -> 26.64 mW).

Changed design variables:
- VDD (V1): 5 -> 4.73
- VDDC (-): 5 -> 4.73
- RB (R1): 33k -> 39k
- RSN (R3): 1.5k -> 1.6k
- RSP (R4): 330 -> 360
- REIN (R5, R11): 220 -> 240
