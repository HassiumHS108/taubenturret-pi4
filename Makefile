-include .env
export

PYTHON ?= python3
VENV ?= .venv
MODEL ?= yolo26n.pt
IMGSZ ?= 416

.PHONY: help venv install export-model run calibrate test-whatsapp test lint

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-18s\033[0m %s\n", $$1, $$2}'

venv: ## Create virtual environment with access to Pi OS system packages (picamera2, gpiod)
	$(PYTHON) -m venv --system-site-packages $(VENV)

install: venv ## Install TaubenTurret Pi 4 and optional calibration UI dependencies
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -e ".[calibrate]"

export-model: ## Export YOLO nano model to ARM-optimized NCNN format (e.g. make export-model MODEL=yolo26n.pt IMGSZ=416)
	mkdir -p models
	$(VENV)/bin/yolo export model=$(MODEL) format=ncnn imgsz=$(IMGSZ)
	@NAME=$$(basename $(MODEL) .pt); \
	rm -rf models/$${NAME}_ncnn_model; \
	mv $${NAME}_ncnn_model models/$${NAME}_ncnn_model; \
	echo "Exported NCNN model to models/$${NAME}_ncnn_model"

run: ## Start TaubenTurret in headless mode (no livestream)
	$(VENV)/bin/taubenturret

calibrate: ## Start temporary on-demand web UI for zone mask & servo calibration
	$(VENV)/bin/taubenturret --calibrate

test-whatsapp: ## Send a test CallMeBot WhatsApp message
	$(VENV)/bin/taubenturret --test-whatsapp

test: ## Run unit test suite
	$(VENV)/bin/pytest -v

lint: ## Run ruff linter
	$(VENV)/bin/ruff check taubenturret tests
