#!/usr/bin/env bash
# TaubenTurret Pi 4 — One-shot setup script for 64-bit Raspberry Pi OS Lite (Bookworm / Trixie)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BOOT_CONFIG="/boot/firmware/config.txt"
[ -f "$BOOT_CONFIG" ] || BOOT_CONFIG="/boot/config.txt"

echo "==> [1/6] Installing OS packages (picamera2, libgpiod, ffmpeg, python3-venv)..."
sudo apt-get update
sudo apt-get install -y \
    python3-venv \
    python3-pip \
    python3-picamera2 \
    python3-libgpiod \
    ffmpeg \
    libgl1 \
    libglib2.0-0

echo "==> [2/6] Enabling Raspberry Pi 4 hardware overlays (OV5647, Hardware PWM 18/19, 1-Wire DS18B20 GPIO 4)..."
add_overlay() {
    local line="$1"
    if ! grep -Fqx "$line" "$BOOT_CONFIG"; then
        echo "$line" | sudo tee -a "$BOOT_CONFIG" >/dev/null
        echo "    Added: $line"
    else
        echo "    Already present: $line"
    fi
}

add_overlay "dtoverlay=ov5647"
add_overlay "dtoverlay=pwm-2chan,pin=18,func=2,pin2=19,func2=2"
add_overlay "dtoverlay=w1-gpio,gpiopin=4"

echo "==> [3/6] Adding current user ($USER) to gpio & video groups..."
sudo usermod -aG gpio,video "$USER"

echo "==> [4/6] Creating virtual environment and installing TaubenTurret Pi 4..."
cd "$REPO_DIR"
python3 -m venv --system-site-packages .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[calibrate]"

echo "==> [5/6] Exporting YOLO nano model to ARM-optimized NCNN format (imgsz=416)..."
mkdir -p models
if .venv/bin/yolo export model=yolo26n.pt format=ncnn imgsz=416; then
    rm -rf models/yolo26n_ncnn_model
    mv yolo26n_ncnn_model models/yolo26n_ncnn_model
    echo "    Exported models/yolo26n_ncnn_model"
else
    echo "    yolo26n export unavailable on this Ultralytics version; falling back to yolo11n..."
    .venv/bin/yolo export model=yolo11n.pt format=ncnn imgsz=416
    rm -rf models/yolo11n_ncnn_model
    mv yolo11n_ncnn_model models/yolo11n_ncnn_model
    echo "    Exported models/yolo11n_ncnn_model"
fi

if [ ! -f .env ]; then
    cp .env.example .env
    echo "    Created .env from .env.example — remember to edit your coordinates & CallMeBot API key!"
fi

echo "==> [6/6] Installing systemd service (disabled until you finish --calibrate)..."
sed "s|__REPO_DIR__|$REPO_DIR|g; s|__USER__|$USER|g" deploy/taubenturret.service \
    | sudo tee /etc/systemd/system/taubenturret.service >/dev/null
sudo systemctl daemon-reload

echo ""
echo "Setup complete! Next steps:"
echo "  1. Reboot to activate camera, PWM, and 1-Wire overlays:  sudo reboot"
echo "  2. Edit .env with your CallMeBot phone/apikey & German lat/lon."
echo "  3. Run calibration UI once:  make calibrate"
echo "  4. Enable auto-start:        sudo systemctl enable --now taubenturret"
