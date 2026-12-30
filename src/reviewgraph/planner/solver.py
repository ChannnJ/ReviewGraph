"""Algorithm 4: Weighted Set Cover dual solvers (Greedy, Exact Branch & Bound, Brute Force).

Supports two optimization modes (Spec §5.4):
  1. Min-Cost Full Cover (budget is None): minimize total cost to cover all target findings.
  2. Budgeted Max-Weight Coverage (budget is not None): maximize covered severity weight
     subject to total cost <= budget (tie-breaking on lower cost).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import time

from reviewgraph.graph import ArgumentGraph
from reviewgraph.models import CheckResult, Finding
from reviewgraph.planner.candidates import RepairAction, generate_candidates


@dataclass
class PlanResult:
    """Result returned by a repair planning solver."""

    solver_used: str  # "greedy" | "exact_bnb" | "brute_force"
    mode: str  # "min_cost_cover" | "budgeted_max_weight"
    selected_actions: list[RepairAction]
    total_cost: float
    covered_keys: frozenset[tuple[str, str, str]]
    covered_weight: int
    total_target_weight: int
    manual_refactor_items: list[Finding]
    nodes_explored: int
    elapsed_ms: float
    fell_back_to_greedy: bool = False
    fallback_reason: str = ""  # "" | "max_candidates" | "max_search_nodes" | "time_limit"
    note: str = ""


class _SearchLimitReached(RuntimeError):
    """Raised internally when exact search exceeds its node budget."""


class _SearchTimeLimitReached(RuntimeError):
    """Raised internally when exact search exceeds its optional wall-clock time limit."""


def _build_bitmasks(
    target_weights: dict[tuple[str, str, str], int],
    actions: list[RepairAction],
) -> tuple[list[tuple[str, str, str]], list[int], list[int], int]:
    keys = sorted(target_weights.keys())
    key_to_idx = {k: i for i, k in enumerate(keys)}
    weights = [target_weights[k] for k in keys]
    masks: list[int] = []
    for act in actions:
        m = 0
        for k in act.covers:
            idx = key_to_idx.get(k)
            if idx is not None:
                m |= 1 << idx
        masks.append(m)
    full_mask = (1 << len(keys)) - 1
    return keys, weights, masks, full_mask


def _mask_weight(mask: int, weights: list[int]) -> int:
    total = 0
    m = mask
    while m:
        lsb = m & -m
        idx = lsb.bit_length() - 1
        total += weights[idx]
        m ^= lsb
    return total


def _mask_to_keys(mask: int, keys: list[tuple[str, str, str]]) -> frozenset[tuple[str, str, str]]:
    res: list[tuple[str, str, str]] = []
    m = mask
    while m:
        lsb = m & -m
        res.append(keys[lsb.bit_length() - 1])
        m ^= lsb
    return frozenset(res)


def _dominance_prune(
    actions: list[RepairAction],
    masks: list[int],
) -> tuple[list[RepairAction], list[int]]:
    """Remove dominated actions: if S_a <= S_b and cost_a >= cost_b, prune a."""
    n = len(actions)
    keep = [True] * n
    for i in range(n):
        if masks[i] == 0:
            keep[i] = False
            continue
    for i in range(n):
        if not keep[i]:
            continue
        for j in range(n):
            if i == j or not keep[j]:
                continue
            # Does j dominate i?
            if (masks[i] & masks[j]) == masks[i] and actions[j].cost <= actions[i].cost:
                if masks[i] == masks[j] and actions[j].cost == actions[i].cost:
                    # Tie-break deterministically by action id
                    if actions[j].id < actions[i].id:
                        keep[i] = False
                        break
                else:
                    keep[i] = False
                    break
    pruned_actions = [actions[i] for i in range(n) if keep[i]]
    pruned_masks = [masks[i] for i in range(n) if keep[i]]
    return pruned_actions, pruned_masks


def _validate_actions(actions: list[RepairAction]) -> None:
    for act in actions:
        if not math.isfinite(act.cost) or act.cost <= 0:
            raise ValueError(f"RepairAction '{act.id}' cost must be a finite positive number, got {act.cost}.")


def _validate_budget(budget: float | None) -> None:
    if budget is None:
        return
    if (
        not isinstance(budget, (int, float))
        or isinstance(budget, bool)
        or not math.isfinite(budget)
        or budget < 0
    ):
        raise ValueError(f"Repair budget must be a finite non-negative number, got {budget}.")


def _validate_search_node_limit(max_search_nodes: int) -> None:
    if (
        not isinstance(max_search_nodes, int)
        or isinstance(max_search_nodes, bool)
        or max_search_nodes <= 0
    ):
        raise ValueError(
            f"Exact solver max_search_nodes must be a positive integer, got {max_search_nodes}."
        )


def _validate_time_limit_ms(time_limit_ms: float | None) -> None:
    if time_limit_ms is None:
        return
    if (
        not isinstance(time_limit_ms, (int, float))
        or isinstance(time_limit_ms, bool)
        or not math.isfinite(time_limit_ms)
        or time_limit_ms <= 0
    ):
        raise ValueError(
            f"Exact solver time_limit_ms must be a finite positive number, got {time_limit_ms}."
        )


def solve_greedy(
    target_weights: dict[tuple[str, str, str], int],
    actions: list[RepairAction],
    budget: float | None = None,
    manual_refactor_items: list[Finding] | None = None,
) -> PlanResult:
    """Weighted Greedy Set Cover (Min-Cost) or Budgeted Max-Weight Coverage."""
    t0 = time.perf_counter()
    _validate_budget(budget)
    manual = list(manual_refactor_items or [])
    mode = "min_cost_cover" if budget is None else "budgeted_max_weight"
    total_target_weight = sum(target_weights.values())

    if not target_weights or not actions:
        return PlanResult(
            solver_used="greedy",
            mode=mode,
            selected_actions=[],
            total_cost=0.0,
            covered_keys=frozenset(),
            covered_weight=0,
            total_target_weight=total_target_weight,
            manual_refactor_items=manual,
            nodes_explored=0,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )

    _validate_actions(actions)
    keys, weights, masks, full_mask = _build_bitmasks(target_weights, actions)
    steps = 0

    if budget is None:
        # Min-Cost Full Cover: repeatedly pick min cost / newly_covered_weight
        cur_mask = 0
        chosen_indices: list[int] = []
        used = [False] * len(actions)

        while cur_mask != full_mask:
            best_idx = -1
            best_ratio = float("inf")
            for i, act in enumerate(actions):
                if used[i]:
                    continue
                gain_mask = masks[i] & ~cur_mask
                if gain_mask == 0:
                    continue
                steps += 1
                gain_w = _mask_weight(gain_mask, weights)
                ratio = act.cost / gain_w
                if ratio < best_ratio - 1e-12 or (
                    abs(ratio - best_ratio) <= 1e-12
                    and best_idx != -1
                    and act.id < actions[best_idx].id
                ):
                    best_ratio = ratio
                    best_idx = i
            if best_idx == -1:
                break
            used[best_idx] = True
            chosen_indices.append(best_idx)
            cur_mask |= masks[best_idx]

        selected = [actions[i] for i in chosen_indices]
        total_cost = round(sum(a.cost for a in selected), 6)
        cov_w = _mask_weight(cur_mask, weights)
        return PlanResult(
            solver_used="greedy",
            mode=mode,
            selected_actions=selected,
            total_cost=total_cost,
            covered_keys=_mask_to_keys(cur_mask, keys),
            covered_weight=cov_w,
            total_target_weight=total_target_weight,
            manual_refactor_items=manual,
            nodes_explored=steps,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )

    # Budgeted Max-Weight Coverage: compare density-greedy vs best single feasible action
    cur_mask = 0
    rem_budget = budget
    chosen_indices = []
    used = [False] * len(actions)

    while True:
        best_idx = -1
        best_density = -1.0
        for i, act in enumerate(actions):
            if used[i] or act.cost > rem_budget + 1e-12:
                continue
            gain_mask = masks[i] & ~cur_mask
            if gain_mask == 0:
                continue
            steps += 1
            gain_w = _mask_weight(gain_mask, weights)
            density = gain_w / act.cost
            if density > best_density + 1e-12 or (
                abs(density - best_density) <= 1e-12
                and best_idx != -1
                and act.cost < actions[best_idx].cost
            ):
                best_density = density
                best_idx = i
        if best_idx == -1:
            break
        used[best_idx] = True
        chosen_indices.append(best_idx)
        rem_budget -= actions[best_idx].cost
        cur_mask |= masks[best_idx]

    greedy_w = _mask_weight(cur_mask, weights)
    greedy_cost = sum(actions[i].cost for i in chosen_indices)

    # Also check best single feasible action for (1 - 1/sqrt(e)) guarantee
    best_single_idx = -1
    best_single_w = -1
    best_single_cost = float("inf")
    for i, act in enumerate(actions):
        if act.cost <= budget + 1e-12 and masks[i] != 0:
            w = _mask_weight(masks[i], weights)
            if w > best_single_w or (w == best_single_w and act.cost < best_single_cost):
                best_single_w = w
                best_single_cost = act.cost
                best_single_idx = i

    if best_single_idx != -1 and (
        best_single_w > greedy_w
        or (best_single_w == greedy_w and best_single_cost < greedy_cost - 1e-12)
    ):
        selected = [actions[best_single_idx]]
        final_mask = masks[best_single_idx]
        total_cost = round(best_single_cost, 6)
        cov_w = best_single_w
    else:
        selected = [actions[i] for i in chosen_indices]
        final_mask = cur_mask
        total_cost = round(greedy_cost, 6)
        cov_w = greedy_w

    return PlanResult(
        solver_used="greedy",
        mode=mode,
        selected_actions=selected,
        total_cost=total_cost,
        covered_keys=_mask_to_keys(final_mask, keys),
        covered_weight=cov_w,
        total_target_weight=total_target_weight,
        manual_refactor_items=manual,
        nodes_explored=steps,
        elapsed_ms=(time.perf_counter() - t0) * 1000.0,
    )


def solve_exact_bnb(
    target_weights: dict[tuple[str, str, str], int],
    actions: list[RepairAction],
    budget: float | None = None,
    max_candidates: int = 25,
    manual_refactor_items: list[Finding] | None = None,
    max_search_nodes: int = 100_000,
    time_limit_ms: float | None = None,
) -> PlanResult:
    """Exact Branch & Bound solver with dominance pruning, unique-cover locking, and admissible bounds.

    Worst-case complexity remains exponential O(2^k). Both `max_search_nodes` and optional
    `time_limit_ms` are runtime safety guards that explicitly fall back to greedy approximation
    without guaranteeing global optimality.
    """
    t0 = time.perf_counter()
    _validate_budget(budget)
    _validate_search_node_limit(max_search_nodes)
    _validate_time_limit_ms(time_limit_ms)
    manual = list(manual_refactor_items or [])
    mode = "min_cost_cover" if budget is None else "budgeted_max_weight"
    total_target_weight = sum(target_weights.values())

    if not target_weights or not actions:
        return PlanResult(
            solver_used="exact_bnb",
            mode=mode,
            selected_actions=[],
            total_cost=0.0,
            covered_keys=frozenset(),
            covered_weight=0,
            total_target_weight=total_target_weight,
            manual_refactor_items=manual,
            nodes_explored=0,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )

    _validate_actions(actions)
    if len(actions) > max_candidates:
        fallback = solve_greedy(target_weights, actions, budget=budget, manual_refactor_items=manual)
        fallback.fell_back_to_greedy = True
        fallback.fallback_reason = "max_candidates"
        fallback.elapsed_ms = (time.perf_counter() - t0) * 1000.0
        fallback.note = (
            f"候选动作数 k={len(actions)} 超过精确求解上限 ({max_candidates})，自动回退至贪心近似求解；"
            "该结果不保证全局最优。"
        )
        return fallback

    keys, weights, raw_masks, full_mask = _build_bitmasks(target_weights, actions)
    if budget is not None:
        filtered = [(a, m) for a, m in zip(actions, raw_masks) if a.cost <= budget + 1e-12 and m != 0]
        if not filtered:
            return PlanResult(
                solver_used="exact_bnb",
                mode=mode,
                selected_actions=[],
                total_cost=0.0,
                covered_keys=frozenset(),
                covered_weight=0,
                total_target_weight=total_target_weight,
                manual_refactor_items=manual,
                nodes_explored=0,
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                note="预算不足以执行任何候选修复动作",
            )
        f_actions, f_masks = [x[0] for x in filtered], [x[1] for x in filtered]
    else:
        f_actions, f_masks = list(actions), list(raw_masks)

    pruned_actions, pruned_masks = _dominance_prune(f_actions, f_masks)
    nodes_explored = 0
    deadline = (t0 + time_limit_ms / 1000.0) if time_limit_ms is not None else None

    def fallback_after_guard(reason: str) -> PlanResult:
        fallback = solve_greedy(
            target_weights,
            actions,
            budget=budget,
            manual_refactor_items=manual,
        )
        fallback.fell_back_to_greedy = True
        fallback.fallback_reason = reason
        fallback.nodes_explored += nodes_explored
        fallback.elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if reason == "time_limit":
            fallback.note = (
                f"精确搜索达到墙钟时限 ({time_limit_ms:g}ms)，已回退至贪心近似结果；"
                "该结果不保证全局最优。"
            )
        else:
            fallback.note = (
                f"精确搜索达到节点上限 ({max_search_nodes})，已回退至贪心近似结果；"
                "该结果不保证全局最优。"
            )
        return fallback

    def count_search_node() -> None:
        nonlocal nodes_explored
        if nodes_explored >= max_search_nodes:
            raise _SearchLimitReached
        if deadline is not None and time.perf_counter() >= deadline:
            raise _SearchTimeLimitReached
        nodes_explored += 1

    if budget is None:
        # Min-Cost Full Cover
        # Lock mandatory actions that uniquely cover any uncovered element (iteratively)
        locked_actions: list[RepairAction] = []
        locked_mask = 0
        locked_cost = 0.0
        rem_actions = list(pruned_actions)
        rem_masks = list(pruned_masks)

        changed = True
        while changed and locked_mask != full_mask:
            changed = False
            uncovered = full_mask & ~locked_mask
            m = uncovered
            forced_idx = -1
            while m:
                lsb = m & -m
                coverers = [idx for idx, am in enumerate(rem_masks) if am & lsb]
                if len(coverers) == 1:
                    forced_idx = coverers[0]
                    break
                m ^= lsb
            if forced_idx != -1:
                locked_actions.append(rem_actions[forced_idx])
                locked_mask |= rem_masks[forced_idx]
                locked_cost += rem_actions[forced_idx].cost
                new_rem_a: list[RepairAction] = []
                new_rem_m: list[int] = []
                for idx, (a, am) in enumerate(zip(rem_actions, rem_masks)):
                    if idx == forced_idx:
                        continue
                    reduced = am & ~locked_mask
                    if reduced != 0:
                        new_rem_a.append(a)
                        new_rem_m.append(reduced)
                rem_actions, rem_masks = _dominance_prune(new_rem_a, new_rem_m)
                changed = True

        # Initialize incumbent with Greedy upper bound
        greedy_seed = solve_greedy(target_weights, pruned_actions, budget=None)
        if greedy_seed.covered_keys == frozenset(keys):
            best_cost = greedy_seed.total_cost
            best_actions = list(greedy_seed.selected_actions)
            best_mask = full_mask
        else:
            best_cost = float("inf")
            best_actions = []
            best_mask = 0

        if locked_mask == full_mask:
            if locked_cost < best_cost - 1e-12:
                best_cost = locked_cost
                best_actions = locked_actions
                best_mask = full_mask
        else:
            # Sort remaining actions by ascending cost / weight(mask) to hit strong incumbents early
            order = sorted(
                range(len(rem_actions)),
                key=lambda i: (rem_actions[i].cost / _mask_weight(rem_masks[i], weights), rem_actions[i].id),
            )
            rem_actions = [rem_actions[i] for i in order]
            rem_masks = [rem_masks[i] for i in order]
            k = len(rem_actions)

            suffix_union = [0] * (k + 1)
            for i in range(k - 1, -1, -1):
                suffix_union[i] = suffix_union[i + 1] | rem_masks[i]

            cur_pick: list[RepairAction] = list(locked_actions)

            def dfs_min_cost(idx: int, cur_mask: int, cur_cost: float) -> None:
                nonlocal best_cost, best_actions, best_mask, nodes_explored
                count_search_node()

                if cur_cost >= best_cost - 1e-12:
                    return
                if cur_mask == full_mask:
                    best_cost = cur_cost
                    best_actions = list(cur_pick)
                    best_mask = cur_mask
                    return
                if idx == k:
                    return
                if (cur_mask | suffix_union[idx]) != full_mask:
                    return

                # Admissible lower bound: rem_weight * min_{j>=idx} (cost_j / gain_weight_j)
                rem_mask = full_mask & ~cur_mask
                rem_w = _mask_weight(rem_mask, weights)
                min_unit_cost = float("inf")
                for j in range(idx, k):
                    gain = rem_masks[j] & rem_mask
                    if gain:
                        gw = _mask_weight(gain, weights)
                        unit = rem_actions[j].cost / gw
                        if unit < min_unit_cost:
                            min_unit_cost = unit
                if min_unit_cost == float("inf") or cur_cost + rem_w * min_unit_cost >= best_cost - 1e-12:
                    return

                # Branch 1: take rem_actions[idx] if it adds new coverage
                if rem_masks[idx] & rem_mask:
                    cur_pick.append(rem_actions[idx])
                    dfs_min_cost(idx + 1, cur_mask | rem_masks[idx], cur_cost + rem_actions[idx].cost)
                    cur_pick.pop()

                # Branch 2: skip rem_actions[idx]
                dfs_min_cost(idx + 1, cur_mask, cur_cost)

            try:
                dfs_min_cost(0, locked_mask, locked_cost)
            except _SearchLimitReached:
                return fallback_after_guard("max_search_nodes")
            except _SearchTimeLimitReached:
                return fallback_after_guard("time_limit")

        uncovered_note = ""
        if best_mask != full_mask:
            uncovered_note = "候选动作并集无法完全覆盖全部目标漏洞，返回空覆盖结果。"

        return PlanResult(
            solver_used="exact_bnb",
            mode=mode,
            selected_actions=best_actions,
            total_cost=round(best_cost, 6) if best_cost < float("inf") else 0.0,
            covered_keys=_mask_to_keys(best_mask, keys),
            covered_weight=_mask_weight(best_mask, weights),
            total_target_weight=total_target_weight,
            manual_refactor_items=manual,
            nodes_explored=nodes_explored,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            note=uncovered_note,
        )

    # Budgeted Max-Weight Coverage (budget is not None)
    order = sorted(
        range(len(pruned_actions)),
        key=lambda i: (-_mask_weight(pruned_masks[i], weights) / pruned_actions[i].cost, pruned_actions[i].cost),
    )
    rem_actions = [pruned_actions[i] for i in order]
    rem_masks = [pruned_masks[i] for i in order]
    k = len(rem_actions)

    suffix_union = [0] * (k + 1)
    for i in range(k - 1, -1, -1):
        suffix_union[i] = suffix_union[i + 1] | rem_masks[i]

    greedy_seed = solve_greedy(target_weights, rem_actions, budget=budget)
    best_weight = greedy_seed.covered_weight
    best_cost = greedy_seed.total_cost
    best_actions = list(greedy_seed.selected_actions)
    key_to_idx = {k: i for i, k in enumerate(keys)}
    best_mask = 0
    for cov_key in greedy_seed.covered_keys:
        k_idx = key_to_idx.get(cov_key)
        if k_idx is not None:
            best_mask |= 1 << k_idx

    cur_pick = []

    def dfs_budgeted(idx: int, cur_mask: int, cur_cost: float, cur_w: int) -> None:
        nonlocal best_weight, best_cost, best_actions, best_mask, nodes_explored
        count_search_node()

        if cur_w > best_weight or (cur_w == best_weight and cur_cost < best_cost - 1e-12):
            best_weight = cur_w
            best_cost = cur_cost
            best_actions = list(cur_pick)
            best_mask = cur_mask

        if idx == k:
            return

        rem_budget = budget - cur_cost
        reachable_new = suffix_union[idx] & ~cur_mask
        if reachable_new == 0:
            return

        max_possible_new_w = _mask_weight(reachable_new, weights)
        max_density = 0.0
        for j in range(idx, k):
            if rem_actions[j].cost <= rem_budget + 1e-12:
                gain = rem_masks[j] & ~cur_mask
                if gain:
                    d = _mask_weight(gain, weights) / rem_actions[j].cost
                    if d > max_density:
                        max_density = d

        if max_density <= 0.0:
            return

        ub_gain = min(float(max_possible_new_w), rem_budget * max_density)
        if cur_w + ub_gain < best_weight - 1e-9:
            return
        if abs((cur_w + ub_gain) - best_weight) <= 1e-9 and cur_cost >= best_cost - 1e-12:
            return

        # Branch 1: take rem_actions[idx]
        act = rem_actions[idx]
        if act.cost <= rem_budget + 1e-12:
            gain_mask = rem_masks[idx] & ~cur_mask
            if gain_mask:
                cur_pick.append(act)
                dfs_budgeted(
                    idx + 1,
                    cur_mask | gain_mask,
                    cur_cost + act.cost,
                    cur_w + _mask_weight(gain_mask, weights),
                )
                cur_pick.pop()

        # Branch 2: skip rem_actions[idx]
        dfs_budgeted(idx + 1, cur_mask, cur_cost, cur_w)

    try:
        dfs_budgeted(0, 0, 0.0, 0)
    except _SearchLimitReached:
        return fallback_after_guard("max_search_nodes")
    except _SearchTimeLimitReached:
        return fallback_after_guard("time_limit")

    return PlanResult(
        solver_used="exact_bnb",
        mode=mode,
        selected_actions=best_actions,
        total_cost=round(best_cost, 6),
        covered_keys=_mask_to_keys(best_mask, keys),
        covered_weight=best_weight,
        total_target_weight=total_target_weight,
        manual_refactor_items=manual,
        nodes_explored=nodes_explored,
        elapsed_ms=(time.perf_counter() - t0) * 1000.0,
    )


def solve_brute_force(
    target_weights: dict[tuple[str, str, str], int],
    actions: list[RepairAction],
    budget: float | None = None,
    manual_refactor_items: list[Finding] | None = None,
) -> PlanResult:
    """Unpruned exhaustive backtracking baseline used in Experiment 3B to quantify B&B pruning."""
    t0 = time.perf_counter()
    _validate_budget(budget)
    manual = list(manual_refactor_items or [])
    mode = "min_cost_cover" if budget is None else "budgeted_max_weight"
    total_target_weight = sum(target_weights.values())

    if not target_weights or not actions:
        return PlanResult(
            solver_used="brute_force",
            mode=mode,
            selected_actions=[],
            total_cost=0.0,
            covered_keys=frozenset(),
            covered_weight=0,
            total_target_weight=total_target_weight,
            manual_refactor_items=manual,
            nodes_explored=0,
            elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )

    _validate_actions(actions)
    keys, weights, masks, full_mask = _build_bitmasks(target_weights, actions)
    k = len(actions)
    nodes_explored = 0

    best_cost = float("inf") if budget is None else 0.0
    best_weight = -1
    best_actions: list[RepairAction] = []
    best_mask = 0
    cur_pick: list[RepairAction] = []

    def dfs(idx: int, cur_mask: int, cur_cost: float) -> None:
        nonlocal best_cost, best_weight, best_actions, best_mask, nodes_explored
        nodes_explored += 1
        if idx == k:
            if budget is None:
                if cur_mask == full_mask and cur_cost < best_cost - 1e-12:
                    best_cost = cur_cost
                    best_actions = list(cur_pick)
                    best_mask = cur_mask
            else:
                if cur_cost <= budget + 1e-12:
                    w = _mask_weight(cur_mask, weights)
                    if w > best_weight or (w == best_weight and cur_cost < best_cost - 1e-12):
                        best_weight = w
                        best_cost = cur_cost
                        best_actions = list(cur_pick)
                        best_mask = cur_mask
            return

        # Branch 1: include actions[idx]
        cur_pick.append(actions[idx])
        dfs(idx + 1, cur_mask | masks[idx], cur_cost + actions[idx].cost)
        cur_pick.pop()

        # Branch 2: exclude actions[idx]
        dfs(idx + 1, cur_mask, cur_cost)

    dfs(0, 0, 0.0)
    cov_w = _mask_weight(best_mask, weights)

    return PlanResult(
        solver_used="brute_force",
        mode=mode,
        selected_actions=best_actions,
        total_cost=round(best_cost, 6) if best_cost < float("inf") else 0.0,
        covered_keys=_mask_to_keys(best_mask, keys),
        covered_weight=cov_w,
        total_target_weight=total_target_weight,
        manual_refactor_items=manual,
        nodes_explored=nodes_explored,
        elapsed_ms=(time.perf_counter() - t0) * 1000.0,
    )


def plan_repairs(
    graph: ArgumentGraph,
    check_result: CheckResult,
    solver: str = "exact",
    target: str = "all",
    budget: float | None = None,
    max_candidates: int = 25,
    max_search_nodes: int = 100_000,
    time_limit_ms: float | None = None,
) -> dict[str, PlanResult]:
    """Generate repair candidates and solve via greedy, exact, or compare (both)."""
    if solver not in ("greedy", "exact", "compare"):
        raise ValueError(f"Unsupported solver '{solver}'. Use 'greedy', 'exact', or 'compare'.")

    target_weights, candidates, manual = generate_candidates(graph, check_result, target=target)
    results: dict[str, PlanResult] = {}

    if solver in ("greedy", "compare"):
        results["greedy"] = solve_greedy(
            target_weights, candidates, budget=budget, manual_refactor_items=manual
        )
    if solver in ("exact", "compare"):
        results["exact"] = solve_exact_bnb(
            target_weights,
            candidates,
            budget=budget,
            max_candidates=max_candidates,
            manual_refactor_items=manual,
            max_search_nodes=max_search_nodes,
            time_limit_ms=time_limit_ms,
        )
    return results
