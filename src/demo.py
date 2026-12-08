"""Кадры и короткие ролики работы сохранённых политик."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))

from algorithms import linear_action, stochastic_action  # noqa: E402
from common import DEMO_DIR, FIGURES_DIR, WEIGHTS_DIR, ensure_dirs  # noqa: E402


def load_manifest() -> list[dict]:
    path = WEIGHTS_DIR / "manifest.json"
    if not path.exists():
        raise SystemExit("Нет weights/manifest.json. Сначала запустите src/experiments.py")
    return json.loads(path.read_text(encoding="utf-8"))


def load_weight(item: dict) -> torch.Tensor:
    array = np.load(WEIGHTS_DIR / item["file"])["weight"]
    return torch.tensor(array, dtype=torch.float32)


def caption(image: Image.Image, text: str) -> Image.Image:
    frame = image.convert("RGB")
    draw = ImageDraw.Draw(frame)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    box = draw.textbbox((0, 0), text, font=font)
    width = box[2] - box[0] + 16
    height = box[3] - box[1] + 12
    draw.rectangle((8, 8, 8 + width, 8 + height), fill=(15, 23, 42))
    draw.text((16, 12), text, fill=(255, 255, 255), font=font)
    return frame


def rollout_frames(item: dict, seed: int, stochastic: bool = False) -> tuple[list[Image.Image], float]:
    env = gym.make(item["env"], render_mode="rgb_array")
    weight = load_weight(item)
    state, _ = env.reset(seed=seed)
    frames = []
    total = 0.0
    done = False
    step = 0
    while not done:
        action = stochastic_action(state, weight) if stochastic else linear_action(state, weight)
        state, reward, terminated, truncated, _ = env.step(int(action))
        total += float(reward)
        step += 1
        frame = caption(Image.fromarray(env.render()), f"шаг {step}   награда {int(total)}")
        frames.append(frame)
        done = terminated or truncated
    env.close()
    return frames, total


def save_strip(frames: list[Image.Image], path: Path) -> None:
    picks = []
    if len(frames) == 1:
        picks = frames
    else:
        for fraction in (0.08, 0.35, 0.65, 0.95):
            picks.append(frames[min(len(frames) - 1, int(fraction * (len(frames) - 1)))])
    width = sum(frame.width for frame in picks)
    height = max(frame.height for frame in picks)
    sheet = Image.new("RGB", (width, height), (255, 255, 255))
    x = 0
    for frame in picks:
        sheet.paste(frame, (x, 0))
        x += frame.width
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def save_gif(frames: list[Image.Image], path: Path) -> None:
    step = max(1, len(frames) // 160)
    selected = frames[::step]
    path.parent.mkdir(parents=True, exist_ok=True)
    selected[0].save(path, save_all=True, append_images=selected[1:], duration=45, loop=0)


def main() -> None:
    ensure_dirs()
    manifest = load_manifest()
    by_id = {item["id"]: item for item in manifest}
    jobs = [
        ("cartpole_hc_small", FIGURES_DIR / "frames_cartpole_hc.png", DEMO_DIR / "cartpole_hc.gif", False),
        ("cartpole_pg", FIGURES_DIR / "frames_cartpole_pg.png", DEMO_DIR / "cartpole_pg.gif", False),
        ("cartpole_rs", FIGURES_DIR / "frames_cartpole_rs.png", DEMO_DIR / "cartpole_rs.gif", False),
        ("acrobot_rs", FIGURES_DIR / "frames_acrobot.png", DEMO_DIR / "acrobot_rs.gif", False),
    ]
    for policy_id, strip, gif, stochastic in jobs:
        item = by_id.get(policy_id)
        if item is None:
            print(f"Нет политики {policy_id}, кадр пропущен")
            continue
        print(f"Ролик: {item['title']}")
        frames, reward = rollout_frames(item, seed=34_500 + len(policy_id), stochastic=stochastic)
        save_strip(frames, strip)
        save_gif(frames, gif)
        print(f"  награда эпизода {reward:.0f}, кадров {len(frames)}")


if __name__ == "__main__":
    main()
