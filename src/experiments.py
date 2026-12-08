"""Серия экспериментов варианта 34 и сохранение измеренных результатов."""

from __future__ import annotations

import json
import math
import platform
import sys
import time
from pathlib import Path

import gymnasium as gym
import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from algorithms import (  # noqa: E402
    hill_climbing,
    policy_gradient,
    random_search,
    run_episode,
    run_stochastic_episode,
)
from common import (  # noqa: E402
    ACROBOT_ID,
    CARTPOLE_ID,
    EVAL_SEED_ACROBOT,
    EVAL_SEED_CARTPOLE,
    N_EVAL_ACROBOT,
    N_EVAL_CARTPOLE,
    REPORT_DIR,
    WEIGHTS_DIR,
    ensure_dirs,
)
from plotting import plot_all  # noqa: E402

QUICK = "--quick" in sys.argv

# Порог средней награды, при котором среда считается решённой.
SOLVED_MEAN = {CARTPOLE_ID: 475.0, ACROBOT_ID: -100.0}
CAP = {CARTPOLE_ID: 500.0, ACROBOT_ID: -100.0}


def log(message: str) -> None:
    print(message, flush=True)


def seeds(count: int, group: int) -> list[int]:
    return [34_000 + group * 100 + index for index in range(count)]


def jsonable(value):
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.floating, float)):
        number = float(value)
        if not math.isfinite(number):
            return None
        return number
    if isinstance(value, (np.integer, int)):
        return int(value)
    if value is None or isinstance(value, (str, bool)):
        return value
    raise TypeError(type(value))


def numeric_attrs(env, names: list[str]) -> dict:
    raw = env.unwrapped
    found = {}
    for name in names:
        if not hasattr(raw, name):
            continue
        value = getattr(raw, name)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            found[name] = float(value)
        elif isinstance(value, np.ndarray) and value.size <= 8:
            found[name] = [float(item) for item in value.tolist()]
    return found


def environment_info(env_id: str) -> dict:
    env = gym.make(env_id)
    info = {
        "id": env_id,
        "max_episode_steps": int(env.spec.max_episode_steps),
        "reward_threshold": float(env.spec.reward_threshold),
        "n_state": int(env.observation_space.shape[0]),
        "n_action": int(env.action_space.n),
        "observation_low": [float(x) for x in np.asarray(env.observation_space.low).tolist()],
        "observation_high": [float(x) for x in np.asarray(env.observation_space.high).tolist()],
    }
    info.update(
        numeric_attrs(
            env,
            [
                "gravity",
                "masscart",
                "masspole",
                "length",
                "force_mag",
                "tau",
                "theta_threshold_radians",
                "x_threshold",
                "LINK_LENGTH_1",
                "LINK_LENGTH_2",
                "LINK_MASS_1",
                "LINK_MASS_2",
                "LINK_COM_POS_1",
                "LINK_COM_POS_2",
                "LINK_MOI",
                "MAX_VEL_1",
                "MAX_VEL_2",
                "torque_noise_max",
                "dt",
            ],
        )
    )
    torque = getattr(env.unwrapped, "AVAIL_TORQUE", None)
    if torque is not None:
        info["AVAIL_TORQUE"] = [float(item) for item in np.asarray(torque).tolist()]
    env.close()
    return info


def evaluate(env, weight: torch.Tensor | None, n_eval: int, seed: int, stochastic: bool, cap: float) -> dict | None:
    if weight is None or torch.isnan(weight).any():
        return None
    torch.manual_seed(seed)
    rewards = []
    for index in range(n_eval):
        episode_seed = seed + index + 1
        if stochastic:
            reward = run_stochastic_episode(env, weight, seed=episode_seed)
        else:
            reward = run_episode(env, weight, seed=episode_seed)
        rewards.append(reward)
    values = np.asarray(rewards, dtype=float)
    return {
        "eval_mean": float(values.mean()),
        "eval_std": float(values.std()),
        "eval_min": float(values.min()),
        "eval_max": float(values.max()),
        "n_eval": n_eval,
        "share_at_cap": float(np.mean(values >= cap)),
    }


def pack_curve(values: list[float]) -> list[float]:
    packed = []
    for value in values:
        if not math.isfinite(value):
            packed.append(None)
        else:
            number = float(value)
            packed.append(int(number) if number.is_integer() else round(number, 6))
    return packed


def base_record(result: dict, **fields) -> dict:
    rewards = result["episode_reward"]
    record = {
        "episode_reward": pack_curve(rewards),
        "best_so_far": pack_curve(result["best_so_far"]),
        "solved_at": result["solved_at"],
        "train_best": None if result["train_best"] is None else float(result["train_best"]),
        "train_mean": float(np.mean(rewards)),
        "checkpoints": {},
    }
    record.update(fields)
    if "noise_trace" in result:
        record["noise_trace"] = [round(float(value), 6) for value in result["noise_trace"]]
        record["final_noise"] = float(result["final_noise"])
    if result.get("weight_abs_mean") is not None:
        record["weight_abs_mean"] = float(result["weight_abs_mean"])
    return record


def attach_checkpoint_evals(record, env, snapshots, n_eval, seed, cap, threshold) -> None:
    for episode, weight in sorted(snapshots.items()):
        stats = evaluate(env, weight, n_eval, seed, stochastic=False, cap=cap)
        if stats is None:
            continue
        stats["success"] = bool(stats["eval_mean"] >= threshold)
        record["checkpoints"][str(episode)] = stats


def better(left: dict | None, right: dict | None) -> bool:
    if left is None:
        return False
    if right is None:
        return True
    return left["eval_mean"] > right["eval_mean"]


def choose_weight(result: dict, final_eval: dict | None, cap_eval: dict | None):
    if better(cap_eval, final_eval) and result.get("cap_weight") is not None:
        return result["cap_weight"], cap_eval, "first_full"
    return result.get("final_weight"), final_eval, "final"


def run_cartpole(quick: bool) -> tuple[list[dict], list[dict]]:
    env = gym.make(CARTPOLE_ID)
    runs: list[dict] = []
    payloads: list[dict] = []
    n_eval = 4 if quick else N_EVAL_CARTPOLE
    n_seeds = 1 if quick else 5
    cap = CAP[CARTPOLE_ID]
    threshold = SOLVED_MEAN[CARTPOLE_ID]

    rs_episodes = 40 if quick else 1000
    rs_checks = {20, 40} if quick else {100, 500, 1000}
    for seed in seeds(n_seeds, 1):
        log(f"CartPole, случайный поиск, зерно {seed}, эпизодов {rs_episodes}")
        started = time.perf_counter()
        result = random_search(env, rs_episodes, seed, rs_checks, cap)
        spent = time.perf_counter() - started
        record = base_record(
            result,
            env=CARTPOLE_ID,
            algorithm="random_search",
            group="rs_cartpole",
            seed=seed,
            episodes=rs_episodes,
            time_sec=round(spent, 3),
        )
        attach_checkpoint_evals(record, env, result["snapshots"], n_eval, EVAL_SEED_CARTPOLE, cap, threshold)
        final_eval = evaluate(env, result["final_weight"], n_eval, EVAL_SEED_CARTPOLE, False, cap)
        if final_eval is not None:
            final_eval["success"] = bool(final_eval["eval_mean"] >= threshold)
        record["final_eval"] = final_eval
        record["selected"] = "final"
        runs.append(record)
        payloads.append(payload(record, result["final_weight"], "cartpole_rs", "CartPole: случайный поиск"))

    hc_episodes = 30 if quick else 300
    hc_checks = {15, 30} if quick else {100, 300}
    for init in ("zeros", "small", "uniform"):
        for seed in seeds(n_seeds, 2):
            log(f"CartPole, восхождение, init={init}, зерно {seed}")
            started = time.perf_counter()
            result = hill_climbing(
                env, hc_episodes, seed, init, 0.01, True, hc_checks, cap
            )
            spent = time.perf_counter() - started
            record = base_record(
                result,
                env=CARTPOLE_ID,
                algorithm="hill_climbing",
                group="hc_init",
                seed=seed,
                episodes=hc_episodes,
                init=init,
                noise=0.01,
                adaptive=True,
                time_sec=round(spent, 3),
            )
            attach_checkpoint_evals(record, env, result["snapshots"], n_eval, EVAL_SEED_CARTPOLE, cap, threshold)
            final_eval = evaluate(env, result["final_weight"], n_eval, EVAL_SEED_CARTPOLE, False, cap)
            cap_eval = evaluate(env, result["cap_weight"], n_eval, EVAL_SEED_CARTPOLE, False, cap)
            for stats in (final_eval, cap_eval):
                if stats is not None:
                    stats["success"] = bool(stats["eval_mean"] >= threshold)
            chosen, chosen_eval, chosen_name = choose_weight(result, final_eval, cap_eval)
            record["final_eval"] = final_eval
            record["first_full_eval"] = cap_eval
            record["selected"] = chosen_name
            runs.append(record)
            titles = {
                "zeros": "CartPole: восхождение, нулевые веса",
                "small": "CartPole: восхождение, малые случайные веса",
                "uniform": "CartPole: восхождение, веса U(0, 1)",
            }
            payloads.append(payload(record, chosen, f"cartpole_hc_{init}", titles[init], chosen_eval))

    noise_episodes = 20 if quick else 250
    noise_checks = {20} if quick else {100, 250}
    noises = (0.1,) if quick else (0.01, 0.1, 0.5)
    for noise in noises:
        for seed in seeds(n_seeds, 3):
            log(f"CartPole, восхождение, фиксированный шум {noise}, зерно {seed}")
            started = time.perf_counter()
            result = hill_climbing(
                env, noise_episodes, seed, "small", noise, False, noise_checks, cap
            )
            spent = time.perf_counter() - started
            record = base_record(
                result,
                env=CARTPOLE_ID,
                algorithm="hill_climbing",
                group="hc_noise",
                seed=seed,
                episodes=noise_episodes,
                init="small",
                noise=noise,
                adaptive=False,
                time_sec=round(spent, 3),
            )
            attach_checkpoint_evals(record, env, result["snapshots"], n_eval, EVAL_SEED_CARTPOLE, cap, threshold)
            final_eval = evaluate(env, result["final_weight"], n_eval, EVAL_SEED_CARTPOLE, False, cap)
            if final_eval is not None:
                final_eval["success"] = bool(final_eval["eval_mean"] >= threshold)
            record["final_eval"] = final_eval
            record["selected"] = "final"
            runs.append(record)

    pg_episodes = 40 if quick else 500
    pg_checks = {40} if quick else {200, 500}
    learning_rates = (0.001,) if quick else (0.0001, 0.001, 0.01)
    for learning_rate in learning_rates:
        for seed in seeds(n_seeds, 4):
            log(f"CartPole, градиент стратегии, lr={learning_rate}, зерно {seed}")
            started = time.perf_counter()
            result = policy_gradient(env, pg_episodes, seed, learning_rate, pg_checks, cap)
            spent = time.perf_counter() - started
            record = base_record(
                result,
                env=CARTPOLE_ID,
                algorithm="policy_gradient",
                group="pg",
                seed=seed,
                episodes=pg_episodes,
                lr=learning_rate,
                time_sec=round(spent, 3),
            )
            attach_checkpoint_evals(record, env, result["snapshots"], n_eval, EVAL_SEED_CARTPOLE, cap, threshold)
            final_eval = evaluate(env, result["final_weight"], n_eval, EVAL_SEED_CARTPOLE, False, cap)
            stochastic = evaluate(env, result["final_weight"], n_eval, EVAL_SEED_CARTPOLE + 5000, True, cap)
            for stats in (final_eval, stochastic):
                if stats is not None:
                    stats["success"] = bool(stats["eval_mean"] >= threshold)
            record["final_eval"] = final_eval
            record["stochastic_eval"] = stochastic
            record["selected"] = "final"
            runs.append(record)
            payloads.append(
                payload(
                    record,
                    result["final_weight"],
                    f"cartpole_pg_{learning_rate}",
                    f"CartPole: градиент стратегии, lr={learning_rate}",
                    final_eval,
                    stochastic=True,
                )
            )

    env.close()
    return runs, payloads


def run_acrobot(quick: bool) -> tuple[list[dict], list[dict]]:
    env = gym.make(ACROBOT_ID)
    runs: list[dict] = []
    payloads: list[dict] = []
    n_eval = 3 if quick else N_EVAL_ACROBOT
    n_seeds = 1 if quick else 5
    episodes = 30 if quick else 1000
    checks = {30} if quick else {100, 500, 1000}
    cap = CAP[ACROBOT_ID]
    threshold = SOLVED_MEAN[ACROBOT_ID]
    for seed in seeds(n_seeds, 5):
        log(f"Acrobot, случайный поиск, зерно {seed}, эпизодов {episodes}")
        started = time.perf_counter()
        result = random_search(env, episodes, seed, checks, cap)
        spent = time.perf_counter() - started
        record = base_record(
            result,
            env=ACROBOT_ID,
            algorithm="random_search",
            group="rs_acrobot",
            seed=seed,
            episodes=episodes,
            time_sec=round(spent, 3),
        )
        attach_checkpoint_evals(record, env, result["snapshots"], n_eval, EVAL_SEED_ACROBOT, cap, threshold)
        final_eval = evaluate(env, result["final_weight"], n_eval, EVAL_SEED_ACROBOT, False, cap)
        if final_eval is not None:
            final_eval["success"] = bool(final_eval["eval_mean"] >= threshold)
        record["final_eval"] = final_eval
        record["selected"] = "final"
        runs.append(record)
        payloads.append(payload(record, result["final_weight"], "acrobot_rs", "Acrobot: случайный поиск"))
    env.close()
    return runs, payloads


def payload(record: dict, weight, tag: str, title: str, stats: dict | None = None, stochastic: bool = False) -> dict:
    stats = stats if stats is not None else record.get("final_eval")
    return {
        "tag": tag,
        "title": title,
        "env": record["env"],
        "algorithm": record["algorithm"],
        "seed": record["seed"],
        "stochastic": stochastic,
        "eval_mean": None if stats is None else stats["eval_mean"],
        "weight": None if weight is None else weight.detach().cpu().numpy(),
        "about": about_text(record),
    }


def about_text(record: dict) -> str:
    if record["algorithm"] == "hill_climbing":
        mode = "адаптивный шум" if record.get("adaptive") else "фиксированный шум"
        return f"Восхождение на вершину, старт «{record.get('init')}», {mode} {record.get('noise')}."
    if record["algorithm"] == "policy_gradient":
        return f"Градиент стратегии, линейная softmax-политика, скорость обучения {record.get('lr')}."
    if record["env"] == ACROBOT_ID:
        return "Случайный поиск линейной политики в среде Acrobot-v1."
    return "Случайный поиск линейной политики в среде CartPole-v1."


def save_champions(payloads: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for item in payloads:
        if item["weight"] is None or item["eval_mean"] is None:
            continue
        grouped.setdefault(item["tag"], []).append(item)
    manifest = []
    for tag, items in grouped.items():
        best = max(items, key=lambda item: item["eval_mean"])
        filename = f"{tag}.npz"
        np.savez(WEIGHTS_DIR / filename, weight=best["weight"])
        manifest.append(
            {
                "id": tag,
                "file": filename,
                "title": best["title"],
                "env": best["env"],
                "algorithm": best["algorithm"],
                "seed": best["seed"],
                "stochastic": best["stochastic"],
                "eval_mean": best["eval_mean"],
                "about": best["about"],
            }
        )
    # В список демонстрации попадает одна политика градиента — с лучшей оценкой.
    gradients = [item for item in manifest if item["id"].startswith("cartpole_pg_")]
    if gradients:
        winner = max(gradients, key=lambda item: item["eval_mean"])
        manifest = [item for item in manifest if not item["id"].startswith("cartpole_pg_")]
        winner = dict(winner)
        winner["id"] = "cartpole_pg"
        winner["title"] = "CartPole: градиент стратегии"
        np.savez(WEIGHTS_DIR / "cartpole_pg.npz", weight=np.load(WEIGHTS_DIR / winner["file"])["weight"])
        winner["file"] = "cartpole_pg.npz"
        manifest.append(winner)
    order = [
        "cartpole_rs",
        "cartpole_hc_zeros",
        "cartpole_hc_small",
        "cartpole_hc_uniform",
        "cartpole_pg",
        "acrobot_rs",
    ]
    manifest.sort(key=lambda item: order.index(item["id"]) if item["id"] in order else 99)
    (WEIGHTS_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


def build_summary(results: dict) -> dict:
    summary_runs = []
    for run in results["runs"]:
        brief = {key: value for key, value in run.items() if key not in {"episode_reward", "best_so_far", "noise_trace"}}
        summary_runs.append(brief)
    return {"meta": results["meta"], "runs": summary_runs}


def main() -> None:
    ensure_dirs()
    log("Сбор сведений о средах")
    meta = {
        "variant": 34,
        "quick": QUICK,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "numpy": np.__version__,
        "torch": torch.__version__,
        "gymnasium": gym.__version__,
        "n_eval_cartpole": 4 if QUICK else N_EVAL_CARTPOLE,
        "n_eval_acrobot": 3 if QUICK else N_EVAL_ACROBOT,
        "cartpole": environment_info(CARTPOLE_ID),
        "acrobot": environment_info(ACROBOT_ID),
        "init": {
            "zeros": "нулевая матрица",
            "small": "независимые N(0, 0.01)",
            "uniform": "независимые U(0, 1)",
        },
        "noise": "noise_scale * U(0, 1), шум неотрицательный",
        "adaptive_rule": "успех: noise = max(noise/2, 1e-4); неудача: noise = min(noise*2, 2)",
    }
    cart_runs, cart_payloads = run_cartpole(QUICK)
    acro_runs, acro_payloads = run_acrobot(QUICK)
    results = {"meta": meta, "runs": cart_runs + acro_runs}
    results_path = REPORT_DIR / "results.json"
    results_path.write_text(json.dumps(jsonable(results), ensure_ascii=False), encoding="utf-8")
    summary = build_summary(json.loads(results_path.read_text(encoding="utf-8")))
    (REPORT_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    save_champions(cart_payloads + acro_payloads)
    plot_all(results)
    log(f"Готово. Результаты: {results_path}")


if __name__ == "__main__":
    main()
