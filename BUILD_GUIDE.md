# TaubenTurret Pi 4 — Complete Build, BOM & Wiring Guide (No 3D Printing, < €100)

This guide covers building the complete outdoor, year-round Raspberry Pi 4 pigeon deterrent using **off-the-shelf hardware** (no 3D printer) tailored to your **Raspberry Pi 4** and **42 cm electric water gun (AJT108)**.

---

## 1. Bill of Materials (German Sources — ~€75–96 Total)

### Already Owned
- **Raspberry Pi 4 Model B** (2 GB / 4 GB / 8 GB recommended; 1 GB supported with `AI_IMGSZ=320` + swapfile) + 32 GB endurance microSD card
- **42 cm Electric Water Gun** (AJT108 / AliExpress `1005007513355968`, ~0.6 kg dry / ~1.2 kg filled, internal Li-ion battery)

### Parts to Buy

| # | Component | Exact Spec / Search Keywords (Amazon.de / AliExpress / BerryBase / Baumarkt) | Qty | Est. Price |
| :- | :--- | :--- | :-: | --: |
| 1 | **Camera Module** | OV5647 5 MP Raspberry Pi Camera (v1 clone) + **50 cm 15-pin CSI ribbon cable** | 1 | ~€10 |
| 2 | **25 kg Waterproof Servos** | **DS3225** or **DS3218** 20–25 kg·cm 180° waterproof metal-gear digital servo (with 25T aluminum servo horn) | 2 | ~€22 |
| 3 | **Aluminum Pan-Tilt Bracket** | Heavy-duty 2-DOF aluminum servo pan-tilt kit for standard-size servos (MG996R / DS3218 size, with bottom bearing) | 1 | ~€10 |
| 4 | **Gun & Balcony Rail Hardware** | 2× stainless steel hose clamps (Schlauchschellen 50–70 mm) + rubber strip/bicycle inner tube + 1× aluminum flat bar (Alu-Flachprofil 25×3 mm, ~25 cm, Obi/Bauhaus) + 2× M6 U-bolts (Bügelschellen) for your balcony rail diameter | 1 set | ~€10 |
| 5 | **Weatherproof Electronics Box** | IP65/IP66 outdoor junction box (~150×110×70 mm, e.g. Spelsberg / Hensel / Amazon IP65 Abzweigdose) + 3× PG9/PG11 cable glands + small 40×40 mm clear acrylic/polycarbonate piece + outdoor neutral-cure silicone | 1 | ~€12 |
| 6 | **12 V Indoor Power + Feed-Through** | **12 V 5 A (60 W)** indoor DC power supply (5.5×2.1 mm) + **flat window feed-through DC cable** (Fensterdurchführung 2-polig / flaches Stromkabel) + 2-core outdoor cable (2×0.75 mm² or 2×1.0 mm²) | 1 set | ~€14 |
| 7 | **Dual DC-DC Buck Converters** | 1× **12 V → 5 V 3–5 A** USB-C/wired buck converter (for Pi 4) + 1× **12 V → 6.5 V 5 A+** adjustable buck converter (e.g. XL4015 / LM2596-HV 5A for servos) | 2 | ~€8 |
| 8 | **Trigger Relay** | 1-channel 5 V optocoupled relay module (3.3 V GPIO trigger compatible, high/low jumper) | 1 | ~€2 |
| 9 | **Frost Sensor** | Waterproof **DS18B20** stainless probe (1 m cable) + **1× 4.7 kΩ** resistor | 1 | ~€2 |
| 10 | **Frost Fallback Buzzer** | Active 3.3 V / 5 V piezo buzzer module (3-pin with built-in transistor, e.g. KY-012 active / MH-FMD) | 1 | ~€2 |
| 11 | **Pi 4 Cooling + Wiring** | Aluminum heatsink set for Pi 4 + Dupont female-to-female jumper wires + Wago 221 lever connectors | 1 set | ~€4 |
| | **Estimated Total** | | | **~€96 (Amazon.de) / ~€75–82 (AliExpress)** |

> **Important Servo Note:** Do **not** buy cheap plastic SG90 or standard 10 kg MG996R servos. Your 42 cm AJT108 gun weighs ~1.2 kg filled—DS3218/DS3225 (20–25 kg·cm, IP66 waterproof seals, metal gears) handle it smoothly and survive rain/splashes.

---

## 2. Electrical & GPIO Wiring Diagram

```mermaid
flowchart LR
    PSU["Indoor 12V 5A PSU"] -->|Flat Window Feed-Through| JBOX["IP65 Box: 12V Distribution (Wago 221)"]

    JBOX --> BUCK5["Buck #1: 12V -> 5.0V (3-5A)"]
    JBOX --> BUCK65["Buck #2: 12V -> 6.5V (5A)"]

    BUCK5 -->|USB-C or 5V/GND| PI["Raspberry Pi 4"]
    BUCK65 -->|6.5V + GND| PAN["Pan Servo DS3225"]
    BUCK65 -->|6.5V + GND| TILT["Tilt Servo DS3225"]
    BUCK65 -.->|COMMON GND!| PI

    PI -->|CSI Ribbon| CAM["OV5647 Camera (behind clear window)"]
    PI -->|GPIO 18 PWM0| PAN
    PI -->|GPIO 19 PWM1| TILT
    PI -->|GPIO 2 + 5V + GND| RELAY["5V Optocoupled Relay"]
    RELAY -->|COM & NO contacts| GUN["AJT108 Trigger Switch (internal Li-ion battery)"]
    PI -->|GPIO 4 + 3.3V + GND + 4.7k pull-up| TEMP["DS18B20 Waterproof Probe"]
    PI -->|GPIO 27 + 3.3V/5V + GND| BUZZ["Active Piezo Buzzer"]
```

### Exact Raspberry Pi 4 Pinout Table

| Function | BCM GPIO | Physical Pin | Connection |
| :--- | :---: | :---: | :--- |
| **Pan Servo Signal** | GPIO 18 (PWM0) | Pin 12 | Orange/Yellow signal wire of Pan DS3225 |
| **Tilt Servo Signal** | GPIO 19 (PWM1) | Pin 35 | Orange/Yellow signal wire of Tilt DS3225 |
| **Watergun Relay IN** | GPIO 2 | Pin 3 | Relay `IN` pin (+ Relay `VCC`→Pin 2 `5V`, `GND`→Pin 6) |
| **DS18B20 Data (1-Wire)** | GPIO 4 | Pin 7 | Yellow DS18B20 wire + **4.7 kΩ resistor between Pin 7 and Pin 1 (3.3 V)**; Red→Pin 1 (`3.3V`), Black→Pin 9 (`GND`) |
| **Frost Buzzer Signal** | GPIO 27 | Pin 13 | Active buzzer module `I/O` pin (`VCC`→Pin 4 `5V` or Pin 17 `3.3V`, `GND`→Pin 14) |
| **Common Servo Ground** | — | Pin 39 (`GND`) | Connect directly to Buck #2 output `GND` (`-`) |

> **Critical Safety Rules:**
> 1. **Never power the servos from the Pi's 5 V pins.** A stalled 25 kg servo pulls 2–3 A and will immediately brown-out/reboot the Pi 4.
> 2. **Common Ground is mandatory:** Connect Buck #2's negative (`GND`) output to a Pi 4 `GND` pin (e.g. Pin 39). Without a shared ground, PWM servos will twitch uncontrollably.
> 3. **Set Buck #2 to 6.5 V with a multimeter BEFORE connecting the servos** (DS3218/DS3225 are rated 4.8–6.8 V).

---

## 3. Modifying the AJT108 Electric Water Gun (Trigger Relay Only)

1. Unscrew the shell screws of the AJT108 carefully (keep track of screw lengths).
2. Locate the microswitch behind the trigger finger lever—it has **two wires** going to the pump/control board.
3. Solder two thin extension wires (e.g. 22 AWG silicone wire, ~60 cm long) **in parallel** across the two terminals of the trigger microswitch.
   - *(Tip: Test by momentarily touching the two extension wires together—the gun should fire while they touch and stop when released. Your normal manual trigger keeps working too!)*
4. Drill a small 4 mm notch at the bottom of the handle, route the 2-wire trigger cable out, seal the notch with hot glue/silicone, and reassemble the gun.
5. Connect those two wires to the relay's **`COM`** and **`NO`** (Normally Open) screw terminals.
   - Because the relay contacts are completely isolated, the AJT108's internal Li-ion battery remains electrically isolated from the Pi 4.
   - **Winter Battery Tip:** In freezing weather (`< 0 °C`), drain the water gun (frost guard will alert you via WhatsApp) and always bring the gun/battery indoors to recharge above `5 °C`.

---

## 4. No-3D-Print Mechanical Assembly (Balcony Rail + IP65 Box)

### Step A — IP65 Electronics Box & Camera Window
1. Mount the **IP65 box** rigidly underneath or beside the pan-tilt base so the Pi 4 stays stationary (zero extra weight on the servos!).
2. Cut a small **25×25 mm** hole on the front face of the IP65 box for the OV5647 lens.
3. Glue a clean **40×40 mm clear acrylic/polycarbonate piece** over the outside with clear neutral-cure silicone (press flat to avoid optical distortion).
4. Mount the OV5647 PCB right behind the window using nylon standoffs/double-sided foam tape so the lens sits ~2–3 mm behind the glass (minimizes internal reflections).
5. Install **PG cable glands** on the **bottom** face of the IP65 box (drip-loop orientation so rain can never follow cables inside!) for:
   - Gland 1: 12 V power cable from indoor window feed-through
   - Gland 2: Servo power + PWM wires (Pan + Tilt)
   - Gland 3: Relay trigger cable (to gun) + DS18B20 probe + external buzzer
6. Stick the aluminum heatsinks onto the Pi 4 SoC/RAM/USB chips and mount the Pi 4 + both buck converters + relay inside the box on plastic standoffs. Put the DS18B20 probe outside in the shade (not touching the warm Pi box!).

### Step B — Mounting the 42 cm AJT108 Balanced on the Pan-Tilt Kit
1. Bolt the bottom of the **aluminum pan-tilt kit** onto a sturdy base plate (e.g. aluminum plate or weatherproof birch/HDPE board) clamped to your balcony railing with **two M6 U-bolts** + rubber padding.
2. **Find the gun's center of gravity (CoG) when FULL of water**: balance the filled AJT108 on one finger and mark that balance point on the bottom rail of the gun with tape.
3. Bolt a ~20 cm piece of **25×3 mm aluminum flat bar** across the top U-bracket of the tilt servo.
4. Place a strip of **rubber/inner tube** on the flat bar (stops slipping & vibration) and strap the AJT108 onto the bar directly over its marked **center of gravity** using **two stainless steel hose clamps** (one ahead of the grip, one behind/around the body).
   - Balancing the gun at its CoG means the tilt servo barely has to fight gravity, extending servo life dramatically!
5. Leave generous slack in the 2-wire trigger cable from the gun down to the IP65 box so full `-60°..+60°` pan and `-30°..+35°` tilt never tug the wires.

---

## 5. Setting Up CallMeBot WhatsApp Alerts (2 Minutes)

> **Note:** CallMeBot's free WhatsApp API sends **text messages only** (no direct MP4 uploads). To watch the saved shooting clips in 1 tap from WhatsApp, enable the built-in zero-CPU static clip server (`CLIP_SERVER_ENABLED=True`) below.

1. Check the latest official CallMeBot WhatsApp bot phone number at <https://www.callmebot.com/blog/free-api-whatsapp-messages/> and save it in your phone's contacts (e.g. "CallMeBot").
2. Send this exact WhatsApp message to that contact:
   ```
   I allow callmebot to send me messages
   ```
3. Within 1–2 minutes, the bot replies with your personal **`apikey`**.
4. Add your phone number (with country code, e.g. `+49...`) and key to `.env`:
   ```dotenv
   CALLMEBOT_ENABLED=True
   CALLMEBOT_PHONE=+491701234567
   CALLMEBOT_APIKEY=123456
   ```
5. Test it from the Pi 4:
   ```bash
   make test-whatsapp
   ```

### Optional: 1-Tap Video Clip Playback Links inside WhatsApp
If you want each WhatsApp shot alert to include a clickable link to watch the recorded MP4 clip on your phone:
1. *(Optional for away-from-home access)* Install [Tailscale](https://tailscale.com/) (free for personal use) on both your Pi 4 and your phone.
2. In `.env`, enable the ultra-lean static file server (uses Python's built-in `http.server`, zero CPU when idle, serves **only** `recordings/*.mp4`):
   ```dotenv
   CLIP_SERVER_ENABLED=True
   CLIP_SERVER_PORT=8082
   CLIP_SERVER_TOKEN=pick-a-random-secret-word
   # Use your Pi's local hostname/IP (works on home Wi-Fi) OR Tailscale IP (works anywhere):
   CLIP_BASE_URL=http://taubenturret.local:8082
   ```
Now every CallMeBot shot notification looks like:
```text
TaubenTurret: Water fired!
Target: bird (86% conf)
Outdoor temp: 18.4 C
Saved clip: shot_2026-06-14_07-42-11.mp4
Watch clip: http://taubenturret.local:8082/clips/shot_2026-06-14_07-42-11.mp4?token=...
```

---

## 6. Software Setup & Day-1 Calibration

1. Flash **Raspberry Pi OS Lite (64-bit)** (Bookworm or Trixie) with Raspberry Pi Imager (pre-configure Wi-Fi, SSH, and timezone `Europe/Berlin`).
2. SSH into the Pi 4 and run the one-shot installer:
   ```bash
   git clone https://github.com/HassiumHS108/taubenturret-pi4.git
   cd taubenturret-pi4
   ./deploy/install.sh
   sudo reboot
   ```
3. Verify hardware after reboot:
   ```bash
   rpicam-hello --list-cameras          # Should show ov5647
   ls /sys/bus/w1/devices/28-*          # Should show your DS18B20 sensor ID
   ```
4. Edit `.env` (`LOCATION_LAT`, `LOCATION_LON`, `CALLMEBOT_*`, `CAM_HFLIP`/`CAM_VFLIP` if image is upside-down).
5. Launch the temporary calibration UI:
   ```bash
   make calibrate
   ```
   Open `http://<pi-ip>:8080` in your browser:
   - **Draw Balcony Zone**: Click vertices around your balcony area and press **Save Zone (`zone.json`)**. Anything outside this green polygon (neighbors, sidewalk, sky) is ignored.
   - **Click to Aim Servos**: Switch to Aim mode and click several points (center, left, right, up, down). If pan or tilt moves the wrong direction, swap `SERVO_PAN_MIN_ANGLE`/`MAX_ANGLE` (or tilt) in `.env`. Adjust `SERVO_PAN_MIDPOINT`, `SERVO_TILT_MIDPOINT`, and `CAM_TILT` until the water nozzle points straight where you click!
   - **Test Water / Buzzer / WhatsApp**: Verify each button works cleanly.
   - Press `Ctrl+C` in SSH to exit calibration mode.
6. Enable headless auto-start:
   ```bash
   sudo systemctl enable --now taubenturret
   journalctl -u taubenturret -f
   ```

---

## 7. Performance Tuning (If You Have a 1 GB vs 2–8 GB Pi 4)

On startup, `taubenturret` checks `/proc/meminfo` and logs your Pi 4's RAM:
- **2 GB / 4 GB / 8 GB Pi 4 (default)**: Runs `yolo26n` NCNN at `AI_IMGSZ=416` (~150–200 ms/inference) + 4 s hardware H.264 pre-roll buffer smoothly at `TARGET_DETECTION_RATE=2.5`.
- **1 GB Pi 4**: Set `AI_IMGSZ=320`, `TARGET_DETECTION_RATE=2.0`, `RECORD_PREROLL_SECONDS=3` in `.env`, and add a 1 GB swapfile (`sudo dphys-swapfile` or `zram-generator`).
