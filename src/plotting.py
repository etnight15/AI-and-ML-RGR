"""Графики по сохранённым кривым обучения."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import FIGURES_DIR, ensure_dirs  # noqa: E402

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

INIT_COLOR = {"zeros": "#1d4e89", "small": "#d97706", "uniform": "#15803d"}
INIT_LABEL = {"zeros": "Нули", "small": "Малые N(0, 0,01)", "uniform": "U(0, 1)"}
NOISE_COLOR = {0.01: "#1d4e89", 0.1: "#d97706", 0.5: "#b91c1c"}
LR_COLOR = {0.0001: "#1d4e89", 0.001: "#d97706", 0.01: "#b91c1c"}


def runs_where(results: dict, **filters) -> list[dict]:
    found = []
    for run in results["runs"]:
        if all(run.get(key) == value for key, value in filters.items()):
            found.append(run)
    return found


def stack(runs: list[dict], key: str) -> np.ndarray:
    rows = []
    for run in runs:
        rows.append([np.nan if value is None else float(value) for value in run[key]])
    width = min(len(row) for row in rows)
    return np.vstack([row[:width] for row in rows])


def rolling(data: np.ndarray, window: int) -> np.ndarray:
    if data.shape[1] < window:
        return data.copy()
    output = np.full_like(data, np.nan)
    for index, row in enumerate(data):
        cumulative = np.cumsum(np.insert(row, 0, 0.0))
        output[index, window - 1 :] = (cumulative[window:] - cumulative[:-window]) / window
    return output


def band(axis, runs: list[dict], key: str, label: str, color: str, window: int = 1, clip_low: float | None = None) -> None:
    data = stack(runs, key)
    if window > 1:
        data = rolling(data, window)
    with np.errstate(invalid="ignore"):
        mean = np.nanmean(data, axis=0)
        std = np.nanstd(data, axis=0)
    low = mean - std
    high = mean + std
    if clip_low is not None:
        low = np.maximum(low, clip_low)
    x = np.arange(1, len(mean) + 1)
    axis.plot(x, mean, color=color, lw=2, label=label)
    axis.fill_between(x, low, high, color=color, alpha=0.16)


def finish(fig, name: str) -> Path:
    ensure_dirs()
    fig.tight_layout()
    path = FIGURES_DIR / name
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return path


def style(axis, xlabel: str, ylabel: str, title: str) -> None:
    axis.set_xlabel(xlabel)
    axis.set_ylabel(ylabel)
    axis.set_title(title)
    axis.grid(alpha=0.3)
    handles, _labels = axis.get_legend_handles_labels()
    if handles:
        axis.legend()


def draw_schemes() -> None:
    fig, axis = plt.subplots(figsize=(11, 2.3))
    axis.set_xlim(0, 12)
    axis.set_ylim(0, 2)
    axis.axis("off")
    boxes = [
        (0.15, "Состояние s"),
        (3.15, "Матрица W"),
        (6.15, "Оценки Wᵀs"),
        (9.15, "Действие\nargmax"),
    ]
    for x, text in boxes:
        axis.add_patch(plt.Rectangle((x, 0.45), 2.5, 1.1, facecolor="#e0e7ff", edgecolor="#1e3a8a", lw=1.3))
        axis.text(x + 1.25, 1.0, text, ha="center", va="center", fontsize=11)
    for x in (2.65, 5.65, 8.65):
        axis.annotate("", xy=(x + 0.5, 1.0), xytext=(x, 1.0), arrowprops=dict(arrowstyle="->", color="#1e3a8a", lw=1.4))
    finish(fig, "scheme_policy.png")

    fig, axis = plt.subplots(figsize=(11, 2.4))
    axis.set_xlim(0, 12)
    axis.set_ylim(0, 2.2)
    axis.axis("off")
    boxes = [
        (0.1, "Лучшие\nвеса"),
        (2.55, "Плюс шум"),
        (5.0, "Эпизод\nв среде"),
        (7.45, "Награда\nвыше?"),
        (9.9, "Обновить\nили оставить"),
    ]
    for x, text in boxes:
        axis.add_patch(plt.Rectangle((x, 0.5), 2.15, 1.15, facecolor="#dcfce7", edgecolor="#166534", lw=1.3))
        axis.text(x + 1.07, 1.07, text, ha="center", va="center", fontsize=10)
    for x in (2.25, 4.7, 7.15, 9.6):
        axis.annotate("", xy=(x + 0.3, 1.07), xytext=(x, 1.07), arrowprops=dict(arrowstyle="->", color="#166534", lw=1.4))
    finish(fig, "scheme_hill.png")


def plot_random_search(results: dict) -> None:
    runs = runs_where(results, group="rs_cartpole")
    if not runs:
        return
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    band(axes[0], runs, "best_so_far", "Лучшая награда", "#1d4e89")
    style(axes[0], "Эпизод", "Лучшая награда", "Случайный поиск: лучший результат")
    one = stack(runs[:1], "episode_reward")[0]
    axes[1].plot(np.arange(1, len(one) + 1), one, color="#64748b", lw=1)
    style(axes[1], "Эпизод", "Награда эпизода", f"Один прогон, зерно {runs[0]['seed']}")
    finish(fig, "rs_cartpole.png")


def plot_hill_init(results: dict) -> None:
    runs = runs_where(results, group="hc_init")
    if not runs:
        return
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for init in ("zeros", "small", "uniform"):
        group = [run for run in runs if run.get("init") == init]
        if not group:
            continue
        band(axes[0], group, "episode_reward", INIT_LABEL[init], INIT_COLOR[init], window=15)
        band(axes[1], group, "best_so_far", INIT_LABEL[init], INIT_COLOR[init])
    style(axes[0], "Эпизод", "Награда эпизода", "Скользящее среднее, окно 15")
    style(axes[1], "Эпизод", "Лучшая награда", "Лучшая награда с начала прогона")
    finish(fig, "hc_init.png")

    fig, axis = plt.subplots(figsize=(8, 4.2))
    for init in ("zeros", "small", "uniform"):
        group = [run for run in runs if run.get("init") == init and "noise_trace" in run]
        if not group:
            continue
        band(axis, group, "noise_trace", INIT_LABEL[init], INIT_COLOR[init], clip_low=1e-4)
    axis.set_yscale("log")
    style(axis, "Эпизод", "Уровень шума", "Адаптивный уровень шума")
    finish(fig, "hc_noise_scale.png")


def plot_hill_noise(results: dict) -> None:
    runs = runs_where(results, group="hc_noise")
    if not runs:
        return
    fig, axis = plt.subplots(figsize=(8, 4.4))
    for noise in (0.01, 0.1, 0.5):
        group = [run for run in runs if float(run.get("noise", -1)) == noise]
        if not group:
            continue
        band(axis, group, "best_so_far", f"шум {str(noise).replace('.', ',')}", NOISE_COLOR[noise])
    style(axis, "Эпизод", "Лучшая награда", "Фиксированный шум, малые начальные веса")
    finish(fig, "hc_noise.png")


def plot_policy(results: dict) -> None:
    runs = runs_where(results, group="pg")
    if not runs:
        return
    fig, axis = plt.subplots(figsize=(8, 4.4))
    rates = sorted({float(run["lr"]) for run in runs})
    for rate in rates:
        group = [run for run in runs if float(run["lr"]) == rate]
        label = f"lr = {str(rate).replace('.', ',')}"
        band(axis, group, "episode_reward", label, LR_COLOR.get(rate, "#334155"), window=20)
    style(axis, "Эпизод", "Награда эпизода", "Градиент стратегии, скользящее среднее")
    finish(fig, "pg_returns.png")


def plot_acrobot(results: dict) -> None:
    runs = runs_where(results, group="rs_acrobot")
    if not runs:
        return
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    band(axes[0], runs, "best_so_far", "Лучшая награда", "#7c3aed")
    style(axes[0], "Эпизод", "Лучшая награда", "Acrobot: лучший случайный поиск")
    one = stack(runs[:1], "episode_reward")[0]
    axes[1].plot(np.arange(1, len(one) + 1), one, color="#64748b", lw=1)
    style(axes[1], "Эпизод", "Награда эпизода", f"Один прогон, зерно {runs[0]['seed']}")
    finish(fig, "acrobot_rs.png")


def bar_with_error(labels: list[str], means: list[float], stds: list[float], ylabel: str, title: str, name: str, color: str) -> None:
    fig, axis = plt.subplots(figsize=(8, 4.4))
    x = np.arange(len(labels))
    axis.bar(x, means, yerr=stds, color=color, ecolor="#334155", capsize=4, width=0.62)
    axis.set_xticks(x, labels)
    style_no_legend(axis, ylabel, title)
    finish(fig, name)


def style_no_legend(axis, ylabel: str, title: str) -> None:
    axis.set_ylabel(ylabel)
    axis.set_title(title)
    axis.grid(axis="y", alpha=0.3)


def mean_std(values: list[float]) -> tuple[float, float]:
    arr = np.asarray(values, dtype=float)
    return float(arr.mean()), float(arr.std())


def checkpoint_means(runs: list[dict], episode: str) -> tuple[float, float]:
    values = [run["checkpoints"][episode]["eval_mean"] for run in runs if episode in run.get("checkpoints", {})]
    return mean_std(values)


def plot_bars(results: dict) -> None:
    init_runs = runs_where(results, group="hc_init")
    if init_runs:
        labels, means, stds = [], [], []
        last = str(max(int(key) for key in init_runs[0]["checkpoints"]))
        for init in ("zeros", "small", "uniform"):
            group = [run for run in init_runs if run.get("init") == init]
            mean, std = checkpoint_means(group, last)
            labels.append(INIT_LABEL[init])
            means.append(mean)
            stds.append(std)
        bar_with_error(labels, means, stds, "Средняя награда на контроле", "Инициализация, конец прогона", "bars_init.png", "#1d4e89")

    rs_runs = runs_where(results, group="rs_cartpole")
    if rs_runs and rs_runs[0].get("checkpoints"):
        labels, means, stds = [], [], []
        for episode in sorted(rs_runs[0]["checkpoints"], key=int):
            mean, std = checkpoint_means(rs_runs, episode)
            labels.append(f"{episode} эп.")
            means.append(mean)
            stds.append(std)
        bar_with_error(labels, means, stds, "Средняя награда на контроле", "Случайный поиск и длина поиска", "bars_rs.png", "#0f766e")

    pg_runs = runs_where(results, group="pg")
    if pg_runs:
        labels, means, stds = [], [], []
        for rate in sorted({float(run["lr"]) for run in pg_runs}):
            group = [run for run in pg_runs if float(run["lr"]) == rate and run.get("final_eval")]
            mean, std = mean_std([run["final_eval"]["eval_mean"] for run in group])
            labels.append(str(rate).replace(".", ","))
            means.append(mean)
            stds.append(std)
        bar_with_error(labels, means, stds, "Средняя награда жадной политики", "Скорость обучения градиента стратегии", "bars_pg.png", "#b45309")


def plot_drift(results: dict) -> None:
    runs = runs_where(results, group="hc_init")
    usable = [run for run in runs if run.get("final_eval") and run.get("first_full_eval")]
    if not usable:
        return
    labels, first_means, final_means = [], [], []
    for init in ("zeros", "small", "uniform"):
        group = [run for run in usable if run.get("init") == init]
        if not group:
            continue
        labels.append(INIT_LABEL[init])
        first_means.append(float(np.mean([run["first_full_eval"]["eval_mean"] for run in group])))
        final_means.append(float(np.mean([run["final_eval"]["eval_mean"] for run in group])))
    fig, axis = plt.subplots(figsize=(8, 4.4))
    x = np.arange(len(labels))
    width = 0.36
    axis.bar(x - width / 2, first_means, width, label="Веса первого полного эпизода", color="#1d4e89")
    axis.bar(x + width / 2, final_means, width, label="Итоговые веса", color="#d97706")
    axis.set_xticks(x, labels)
    style_no_legend(axis, "Средняя награда на контроле", "Что происходит с весами после первой награды 500")
    axis.legend()
    finish(fig, "hc_drift.png")


def plot_all(results: dict) -> None:
    draw_schemes()
    plot_random_search(results)
    plot_hill_init(results)
    plot_hill_noise(results)
    plot_policy(results)
    plot_acrobot(results)
    plot_bars(results)
    plot_drift(results)
