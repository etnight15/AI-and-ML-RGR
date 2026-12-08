"""Пути проекта и общие константы варианта 34."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
REPORT_DIR = PROJECT_ROOT / "report"
FIGURES_DIR = REPORT_DIR / "figures"
WEIGHTS_DIR = PROJECT_ROOT / "weights"
DEMO_DIR = PROJECT_ROOT / "demo"

VARIANT = 34
SEED_BASE = 34

# Одинаковые начальные состояния при итоговой оценке всех политик.
EVAL_SEED_CARTPOLE = 34_000_000
EVAL_SEED_ACROBOT = 44_000_000
N_EVAL_CARTPOLE = 30
N_EVAL_ACROBOT = 20

CARTPOLE_ID = "CartPole-v1"
ACROBOT_ID = "Acrobot-v1"

# Порог «эпизод решён» по награде одного прогона: потолок CartPole и порог Gymnasium для Acrobot.
CARTPOLE_CAP = 500.0
ACROBOT_SOLVED_RETURN = -100.0


def ensure_dirs() -> None:
    for path in (REPORT_DIR, FIGURES_DIR, WEIGHTS_DIR, DEMO_DIR):
        path.mkdir(parents=True, exist_ok=True)
