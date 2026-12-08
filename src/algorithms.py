"""Алгоритмы главы 1 книги Лю Ю. (Х.) «Обучение с подкреплением на PyTorch».

Политика линейная: действие — номер максимальной компоненты W^T s.
Случайный поиск каждый эпизод берёт новую матрицу весов.
Восхождение на вершину прибавляет к лучшим весам положительный шум.
Градиент стратегии — REINFORCE для линейной softmax-политики.
Код переведён на API Gymnasium (пять значений у step, reset возвращает пару).
"""

from __future__ import annotations

import math

import torch

from common import ACROBOT_SOLVED_RETURN, CARTPOLE_CAP


# BEGIN snippet run_episode
def linear_action(state, weight: torch.Tensor) -> int:
    """Детерминированное действие линейной политики: argmax(W^T s)."""
    features = torch.as_tensor(state, dtype=torch.float32)
    return int(torch.argmax(features @ weight).item())


def run_episode(env, weight: torch.Tensor, seed: int | None = None) -> float:
    """Один эпизод. Возвращает суммарную награду."""
    state, _ = env.reset(seed=seed)
    total_reward = 0.0
    done = False
    while not done:
        action = linear_action(state, weight)
        state, reward, terminated, truncated, _ = env.step(action)
        total_reward += float(reward)
        done = terminated or truncated
    return total_reward
# END snippet run_episode


def initial_weights(n_state: int, n_action: int, kind: str) -> torch.Tensor:
    """Стратегии инициализации, которые сравнивает вариант 34.

    zeros — нулевая матрица;
    small — малые случайные значения N(0, 0.01);
    uniform — равномерные значения U(0, 1), старт из книги.
    """
    if kind == "zeros":
        return torch.zeros(n_state, n_action)
    if kind == "small":
        return 0.01 * torch.randn(n_state, n_action)
    if kind == "uniform":
        return torch.rand(n_state, n_action)
    raise ValueError(f"неизвестная инициализация: {kind}")


# BEGIN snippet random_search
def random_search(env, episodes: int, seed: int, checkpoints: set[int], success_reward: float) -> dict:
    """Случайный поиск: на каждом эпизоде новые веса U(0, 1), хранится лучший результат.

    Лучшая награда начинается с минус бесконечности. В книге стоит 0, этого
    хватает для CartPole, где награда положительная, но на Acrobot награда
    отрицательная и ноль навсегда остался бы «лучшим».
    """
    torch.manual_seed(seed)
    n_state = int(env.observation_space.shape[0])
    n_action = int(env.action_space.n)
    best_reward = -math.inf
    best_weight = None
    episode_reward: list[float] = []
    best_so_far: list[float] = []
    snapshots: dict[int, torch.Tensor] = {}
    solved_at = None

    for episode in range(1, episodes + 1):
        weight = torch.rand(n_state, n_action)
        reward = run_episode(env, weight, seed=seed * 100_003 + episode)
        if reward > best_reward:
            best_reward = reward
            best_weight = weight.clone()
            if solved_at is None and reward >= success_reward:
                solved_at = episode
        episode_reward.append(reward)
        best_so_far.append(best_reward)
        if episode in checkpoints and best_weight is not None:
            snapshots[episode] = best_weight.clone()

    return {
        "episode_reward": episode_reward,
        "best_so_far": best_so_far,
        "snapshots": snapshots,
        "final_weight": best_weight,
        "solved_at": solved_at,
        "train_best": None if best_reward == -math.inf else best_reward,
    }
# END snippet random_search


# BEGIN snippet hill_climbing
def hill_climbing(
    env,
    episodes: int,
    seed: int,
    init: str,
    noise_scale: float,
    adaptive: bool,
    checkpoints: set[int],
    success_reward: float = CARTPOLE_CAP,
) -> dict:
    """Восхождение на вершину из книги.

    Кандидат = лучшие веса + noise_scale * U(0, 1). Шум только неотрицательный,
    как в рецепте. При адаптивном режиме удачный шаг уменьшает шум вдвое
    (но не ниже 1e-4), неудачный — удваивает (но не выше 2).
    Принятие — нестрогое: награда >= лучшей, как в книге.
    """
    torch.manual_seed(seed)
    n_state = int(env.observation_space.shape[0])
    n_action = int(env.action_space.n)
    best_weight = initial_weights(n_state, n_action, init)
    best_reward = -math.inf
    scale = float(noise_scale)
    episode_reward: list[float] = []
    best_so_far: list[float] = []
    noise_trace: list[float] = []
    snapshots: dict[int, torch.Tensor] = {}
    solved_at = None
    cap_weight = None

    for episode in range(1, episodes + 1):
        noise_trace.append(scale)
        weight = best_weight + scale * torch.rand(n_state, n_action)
        reward = run_episode(env, weight, seed=seed * 100_003 + episode)
        if reward >= best_reward:
            best_reward = reward
            best_weight = weight.clone()
            if cap_weight is None and reward >= success_reward:
                cap_weight = weight.clone()
                solved_at = episode
            if adaptive:
                scale = max(scale / 2.0, 1e-4)
        elif adaptive:
            scale = min(scale * 2.0, 2.0)
        episode_reward.append(reward)
        best_so_far.append(best_reward)
        if episode in checkpoints:
            snapshots[episode] = best_weight.clone()

    return {
        "episode_reward": episode_reward,
        "best_so_far": best_so_far,
        "noise_trace": noise_trace,
        "snapshots": snapshots,
        "final_weight": best_weight,
        "cap_weight": cap_weight,
        "solved_at": solved_at,
        "train_best": best_reward,
        "final_noise": scale,
    }
# END snippet hill_climbing


def stochastic_action(state, weight: torch.Tensor) -> int:
    """Действие из линейной softmax-политики."""
    features = torch.as_tensor(state, dtype=torch.float32)
    probs = torch.softmax(features @ weight, dim=0)
    probs = probs.clamp(min=1e-8)
    probs = probs / probs.sum()
    return int(torch.multinomial(probs, 1).item())


def run_stochastic_episode(env, weight: torch.Tensor, seed: int | None = None) -> float:
    """Эпизод, в котором действие каждый раз разыгрывается из softmax."""
    state, _ = env.reset(seed=seed)
    total_reward = 0.0
    done = False
    while not done:
        action = stochastic_action(state, weight)
        state, reward, terminated, truncated, _ = env.step(action)
        total_reward += float(reward)
        done = terminated or truncated
    return total_reward


# BEGIN snippet policy_gradient
def policy_gradient(
    env,
    episodes: int,
    seed: int,
    learning_rate: float,
    checkpoints: set[int],
    success_reward: float = CARTPOLE_CAP,
) -> dict:
    """REINFORCE с линейной политикой, как в рецепте градиента стратегии.

    На шаге i оставшаяся награда равна (полная награда − i): каждый шаг CartPole
    даёт +1, дисконтирования в рецепте нет. Градиент логарифма softmax-политики:
    d log pi(a|s) / dW = s (e_a − pi)^T.
    """
    torch.manual_seed(seed)
    n_state = int(env.observation_space.shape[0])
    n_action = int(env.action_space.n)
    weight = torch.rand(n_state, n_action)
    episode_reward: list[float] = []
    best_so_far: list[float] = []
    snapshots: dict[int, torch.Tensor] = {}
    best_reward = -math.inf
    solved_at = None
    cap_weight = None

    for episode in range(1, episodes + 1):
        state, _ = env.reset(seed=seed * 100_003 + episode)
        grads: list[torch.Tensor] = []
        total_reward = 0.0
        done = False
        while not done:
            features = torch.as_tensor(state, dtype=torch.float32)
            probs = torch.softmax(features @ weight, dim=0)
            probs = probs.clamp(min=1e-8)
            probs = probs / probs.sum()
            action = int(torch.multinomial(probs, 1).item())
            direction = -probs
            direction[action] = direction[action] + 1.0
            grads.append(torch.outer(features, direction))
            state, reward, terminated, truncated, _ = env.step(action)
            total_reward += float(reward)
            done = terminated or truncated

        for index, grad in enumerate(grads):
            weight = weight + learning_rate * grad * (total_reward - index)

        if total_reward > best_reward:
            best_reward = total_reward
        if cap_weight is None and total_reward >= success_reward:
            cap_weight = weight.clone()
            solved_at = episode
        episode_reward.append(total_reward)
        best_so_far.append(best_reward)
        if episode in checkpoints:
            snapshots[episode] = weight.clone()

    return {
        "episode_reward": episode_reward,
        "best_so_far": best_so_far,
        "snapshots": snapshots,
        "final_weight": None if torch.isnan(weight).any() else weight.detach().clone(),
        "cap_weight": cap_weight,
        "solved_at": solved_at,
        "train_best": best_reward,
        "weight_abs_mean": float(weight.abs().mean()) if not torch.isnan(weight).any() else None,
    }
# END snippet policy_gradient


def success_reward_for(env_id: str) -> float:
    if env_id == "CartPole-v1":
        return CARTPOLE_CAP
    if env_id == "Acrobot-v1":
        return ACROBOT_SOLVED_RETURN
    raise ValueError(env_id)
