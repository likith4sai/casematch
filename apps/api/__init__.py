"""Opt out before any CaseMatch submodule imports ONNX Runtime or FastEmbed."""
import os

os.environ["ORT_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
