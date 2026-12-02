# PestPulse trap node – hardware

![Circuit](circuits/PestPulse_3v7_circuit.png)

PDF for printing: [`circuits/PestPulse_3v7_circuit.pdf`](circuits/PestPulse_3v7_circuit.pdf)

## Parts (one trap)

| Part | Notes |
|---|---|
| ESP32-CAM AI-Thinker | GC2145 camera (no hardware JPEG – firmware converts RGB565 → JPEG q95) |
| DHT11 module (3-pin) | Temperature + humidity, pull-up on the module |
| WS2812 8-LED ring | Lights the card for each photo |
| 18650 Li-ion 3.7 V 2000 mAh + holder | |
| TP4056 Type-C (HW-373, protected) | Charges from solar or USB-C |
| MT3608 boost | 3.7 V → **5.0 V** (set with a multimeter first). An XL6019 will NOT run from 3.7 V |
| 6 V solar panel (1–3 W) | Into TP4056 IN+/IN− |
| Slide switch | Between TP4056 OUT+ and MT3608 VIN+ |
| 680 µF ≥16 V capacitor | Across 5 V/GND at the ESP32-CAM (stops brown-out resets) |
| 330 Ω, 10 kΩ resistors | LED ring data line, IO12 boot pull-down |
| CP2102 USB-TTL | Programming only |

## Connections

| From | To |
|---|---|
| Solar + / − | TP4056 IN+ / IN− |
| 18650 + / − | TP4056 B+ / B− |
| TP4056 OUT+ | Slide switch → MT3608 VIN+ |
| TP4056 OUT− | MT3608 VIN− |
| MT3608 VOUT+ (5.0 V) | ESP32-CAM 5V, LED ring 5V, capacitor + |
| MT3608 VOUT− | GND rail: ESP32-CAM GND, ring GND, DHT11 GND, capacitor − |
| ESP32-CAM 3V3 | DHT11 VCC |
| ESP32-CAM IO13 | DHT11 DATA |
| ESP32-CAM IO12 | 330 Ω → ring DIN; 10 kΩ → GND |

## Programming (CP2102)

![Programming](circuits/ESP32CAM_CP2102_programming.png)

CP2102 TX → U0R, RX → U0T, GND → GND, 5V → 5V; IO0 → GND while uploading, then remove it and press RESET.

## Regenerating the diagrams

`circuits/source/*.py` draw the diagrams as SVG and render them with headless Chromium:
```bash
pip install playwright && playwright install chromium
python circuits/source/trap_3v7.py
```
The images are written back into `hardware/circuits/`.
