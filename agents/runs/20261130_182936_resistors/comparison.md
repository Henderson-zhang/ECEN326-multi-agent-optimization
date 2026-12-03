| | spec | hand design (#0) | agent design (#15) |
|---|---|---|---|
| VDD (output stage) / VDDC (core) | <= 5 V | 5 V / 5 V | 5 V / 5 V |
| |Av| open loop (V/V) | >= 25 | 32.6 | 27.7 |
| Rin min, 100 Hz-100 kHz | >= 200 k | 340kohm | 340kohm |
| open-loop -3 dB BW | > 200 kHz | 313kHz | 276kHz |
| worst harmonic, 500 mV in | < -30 dB | -71.7 dB | -60.5 dB |
| THD, 500 mV in | - | 0.048 % | 0.135 % |
| output swing into 8 ohm | >= 2 V peak | 2.15 V | 2.09 V |
| phase margin (test loop) | - | 50 deg | 52 deg |
| hottest output BJT | <= 625 mW | 16 mW | 17 mW |
| power at full output | - | 449 mW | 437 mW |
| quiescent power (objective) | minimise | 41.35 mW | 34.02 mW |

Quiescent power reduced by 17.7 % (41.35 -> 34.02 mW).

Changed design variables:
- RB (R1): 33k -> 47k
- RSN (R3): 1.5k -> 1k
- RSP (R4): 330 -> 220
- REIN (R5, R11): 220 -> 150
