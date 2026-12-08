"""Окно просмотра обученных политик CartPole и Acrobot."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from PIL import Image, ImageTk

sys.path.insert(0, str(Path(__file__).resolve().parent))

from algorithms import linear_action, stochastic_action  # noqa: E402
from common import WEIGHTS_DIR  # noqa: E402


class Player:
    def __init__(self, root, manifest: list[dict], screenshot: Path | None = None) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.root = root
        self.manifest = manifest
        self.screenshot = screenshot
        self.env = None
        self.weight = None
        self.state = None
        self.total = 0.0
        self.step = 0
        self.playing = False
        self.photo = None

        root.title("Вариант 34 — обучение с подкреплением")
        root.geometry("980x640")
        root.minsize(860, 560)
        root.configure(bg="#f8fafc")

        self.side = tk.Frame(root, bg="#f8fafc", width=300)
        self.side.pack(side=tk.LEFT, fill=tk.Y, padx=16, pady=16)
        self.side.pack_propagate(False)
        tk.Label(
            self.side,
            text="Демонстрация агентов",
            bg="#f8fafc",
            fg="#0f172a",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w")
        tk.Label(
            self.side,
            text="Линейные политики после экспериментов\nварианта 34.",
            bg="#f8fafc",
            fg="#475569",
            font=("Segoe UI", 10),
            justify="left",
        ).pack(anchor="w", pady=(4, 12))

        tk.Label(self.side, text="Политика", bg="#f8fafc", fg="#0f172a", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.choice = tk.StringVar(value=manifest[0]["title"])
        self.box = ttk.Combobox(
            self.side,
            textvariable=self.choice,
            values=[item["title"] for item in manifest],
            state="readonly",
            font=("Segoe UI", 10),
        )
        self.box.pack(fill=tk.X, pady=(4, 10))
        self.box.bind("<<ComboboxSelected>>", lambda _event: self.show_about())

        self.greedy = tk.BooleanVar(value=True)
        tk.Checkbutton(
            self.side,
            text="Жадное действие (argmax)",
            variable=self.greedy,
            bg="#f8fafc",
            fg="#0f172a",
            font=("Segoe UI", 10),
            activebackground="#f8fafc",
        ).pack(anchor="w", pady=(0, 8))

        tk.Label(self.side, text="Кадров в секунду", bg="#f8fafc", fg="#0f172a", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.fps = tk.IntVar(value=30)
        tk.Scale(
            self.side,
            from_=5,
            to=60,
            orient=tk.HORIZONTAL,
            variable=self.fps,
            bg="#f8fafc",
            fg="#0f172a",
            highlightthickness=0,
            font=("Segoe UI", 9),
        ).pack(fill=tk.X)

        self.start_btn = tk.Button(
            self.side,
            text="Запустить эпизод",
            command=self.start,
            bg="#1d4e89",
            fg="white",
            activebackground="#163a66",
            activeforeground="white",
            font=("Segoe UI", 11, "bold"),
            relief=tk.FLAT,
            padx=8,
            pady=8,
        )
        self.start_btn.pack(fill=tk.X, pady=(12, 6))
        tk.Button(
            self.side,
            text="Остановить",
            command=self.stop,
            bg="#e2e8f0",
            fg="#0f172a",
            font=("Segoe UI", 10),
            relief=tk.FLAT,
            padx=8,
            pady=6,
        ).pack(fill=tk.X)

        self.about = tk.Label(
            self.side,
            text="",
            bg="#f8fafc",
            fg="#334155",
            font=("Segoe UI", 10),
            justify="left",
            wraplength=270,
        )
        self.about.pack(anchor="w", pady=(16, 6))
        self.status = tk.Label(
            self.side,
            text="Эпизод не запущен",
            bg="#f8fafc",
            fg="#0f172a",
            font=("Segoe UI", 11, "bold"),
            justify="left",
            wraplength=270,
        )
        self.status.pack(anchor="w")

        self.stage = tk.Frame(root, bg="#e2e8f0")
        self.stage.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(0, 16), pady=16)
        self.canvas = tk.Label(self.stage, bg="#0f172a")
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        self.show_about()
        if screenshot is not None:
            root.after(200, self.capture)

    def current(self) -> dict:
        title = self.choice.get()
        for item in self.manifest:
            if item["title"] == title:
                return item
        return self.manifest[0]

    def show_about(self) -> None:
        item = self.current()
        mean = item.get("eval_mean")
        mean_text = "—" if mean is None else f"{mean:.1f}".replace(".", ",")
        self.about.configure(text=f"{item.get('about', '')}\nКонтрольная средняя награда: {mean_text}.")

    def stop(self) -> None:
        self.playing = False

    def close_env(self) -> None:
        if self.env is not None:
            self.env.close()
            self.env = None

    def start(self) -> None:
        self.stop()
        self.close_env()
        item = self.current()
        self.env = gym.make(item["env"], render_mode="rgb_array")
        array = np.load(WEIGHTS_DIR / item["file"])["weight"]
        self.weight = torch.tensor(array, dtype=torch.float32)
        self.state, _ = self.env.reset()
        self.total = 0.0
        self.step = 0
        self.playing = True
        self.tick()

    def tick(self) -> None:
        if not self.playing or self.env is None:
            return
        greedy = self.greedy.get() or not self.current().get("stochastic")
        action = linear_action(self.state, self.weight) if greedy else stochastic_action(self.state, self.weight)
        self.state, reward, terminated, truncated, _ = self.env.step(int(action))
        self.total += float(reward)
        self.step += 1
        frame = Image.fromarray(self.env.render())
        self.draw(frame)
        names = self.action_name(self.current()["env"], action)
        self.status.configure(text=f"Шаг {self.step}\nНаграда {self.total:.0f}\nДействие: {names}")
        if terminated or truncated:
            self.playing = False
            self.status.configure(text=f"Эпизод завершён\nШагов {self.step}\nНаграда {self.total:.0f}")
            return
        delay = max(1, int(1000 / max(1, self.fps.get())))
        self.root.after(delay, self.tick)

    def draw(self, frame: Image.Image) -> None:
        self.photo = ImageTk.PhotoImage(frame)
        self.canvas.configure(image=self.photo)

    @staticmethod
    def action_name(env_id: str, action: int) -> str:
        if env_id == "CartPole-v1":
            return "влево" if action == 0 else "вправо"
        return ("момент −1", "момент 0", "момент +1")[action]

    def capture(self) -> None:
        self.start()
        for _ in range(25):
            if not self.playing:
                break
            self.root.update()
            self.tick()
            self.root.update()
        self.root.update_idletasks()
        x = self.root.winfo_rootx()
        y = self.root.winfo_rooty()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        from PIL import ImageGrab

        image = ImageGrab.grab(bbox=(x, y, x + width, y + height))
        self.screenshot.parent.mkdir(parents=True, exist_ok=True)
        image.save(self.screenshot)
        self.root.destroy()


def load_manifest() -> list[dict]:
    path = WEIGHTS_DIR / "manifest.json"
    if not path.exists():
        raise SystemExit("Нет обученных политик. Сначала выполните: python src/experiments.py")
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    import tkinter as tk

    screenshot = None
    if "--screenshot" in sys.argv:
        index = sys.argv.index("--screenshot")
        screenshot = Path(sys.argv[index + 1])
    manifest = load_manifest()
    root = tk.Tk()
    Player(root, manifest, screenshot)
    root.mainloop()


if __name__ == "__main__":
    main()
