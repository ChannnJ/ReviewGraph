"""Independent checks for the 2026-12-20 draft. Does not run ReviewGraph.

Run with Python 3.10+ and PyYAML, without a network connection.
"""
from itertools import combinations
from math import isclose
from pathlib import Path
from random import Random
from statistics import median
import sys

import yaml


def draft_example():
    spec = Path(__file__).with_name("2026-12-20-reviewgraph-design-v0.1.md")
    sample = spec.read_text(encoding="utf-8").split("```yaml", 1)[1].split("```", 1)[0]
    graph = yaml.safe_load(sample)
    nodes = {n["id"]: n for n in graph["nodes"]}
    edges = {(e["source"], e["type"], e["target"]): e for e in graph["edges"]}
    assert len(nodes) == 6 and len(graph["edges"]) == 5
    assert set(edges) == {
        ("C1", "DEPENDS_ON", "M1"), ("M1", "DEPENDS_ON", "A1"),
        ("E1", "SUPPORTS", "C1"), ("E1", "MEASURED_BY", "MT1"),
        ("E1", "COMPARES_WITH", "B1"),
    }
    assert nodes["M1"]["is_core_module"] and not nodes["A1"]["verified"]
    assert nodes["B1"]["strength"] == "sota" and nodes["MT1"]["metric_types"] == ["accuracy"]
    assert set(nodes["C1"]["claim_types"]) == {"accuracy", "efficiency"}
    weight = edges["E1", "SUPPORTS", "C1"]["weight"]
    score = (1 - (1 - 0.85 * weight)) * 0.5
    assert isclose(score, 0.3825)
    # Only the two tags in section 4.2. R5 and R8 are Minor, R7 is Major.
    mapping = {"accuracy": {"accuracy"}, "efficiency": {"latency", "memory", "flops"}}
    for extra in (set(), {"memory"}, {"latency"}):
        observed = set(nodes["MT1"]["metric_types"]) | extra
        missing = [tag for tag, allowed in mapping.items() if not allowed & observed]
        penalty = 2 + 2 + 7 + 15 * len(missing)
        print("metrics", sorted(observed), "missing", missing, "score", score,
              "penalty", penalty, "final", round(100 * score - penalty, 1))
    print("copy original graph twice, disjoint IDs", max(0, round(100 * score - 2 * 26, 1)))
    print("one path, diamond, five methods", 0.85**2, 1 - (1 - 0.85**2)**2, 1 - 0.83**5)
    print("three/four hops", 0.85**3, 0.85**4)


def planner_example():
    actions = {"A": {1, 2, 3, 4}, "B": {1, 2, 5}, "C": {3, 4, 6}}
    target = set(range(1, 7))
    # Equal unit costs and equal severity. Break ties by action ID.
    chosen, covered = [], set()
    while covered != target:
        best = min(set(actions) - set(chosen), key=lambda a: (-len(actions[a] - covered), a))
        chosen.append(best)
        covered |= actions[best]
    options = [(ids, set().union(*(actions[i] for i in ids)))
               for k in range(4) for ids in combinations(actions, k)]
    exact = min((ids for ids, union in options if union == target), key=len)
    budget_opt = max(len(union) for ids, union in options if len(ids) <= 2)
    greedy_value = len(set.union(*(actions[i] for i in chosen[:2])))
    assert (len(chosen), len(exact), greedy_value, budget_opt) == (3, 2, 5, 6)
    print("cover greedy/opt", chosen, exact, "budget=2 greedy/opt", greedy_value, budget_opt)


def reachable(adj, start):
    seen, stack = {start}, [start]
    while stack:
        for v in adj[stack.pop()]:
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return seen


def component_size(seed, density, ordered):
    # Probe the inference subgraph only. 4,000 Claims, 1,000 Experiment sources.
    # One outgoing edge per source. Other edges are unique Claim -> Claim pairs.
    rng = Random(seed)
    n, claims = 5000, 4000
    edges = {(i, rng.randrange(claims)) for i in range(claims, n)}
    while len(edges) < density * n:
        u, v = rng.sample(range(claims), 2)
        if ordered and u > v:
            u, v = v, u
        edges.add((u, v))
    out, rev = [[] for _ in range(n)], [[] for _ in range(n)]
    for u, v in edges:
        out[u].append(v)
        rev[v].append(u)
    # Membership in C0's SCC is equivalent to mutual reachability with C0.
    return len(reachable(out, 0) & reachable(rev, 0))


def path(i):
    if i < 4999:
        path(i + 1)


if __name__ == "__main__":
    print("Python", sys.version.split()[0], "PyYAML", yaml.__version__)
    draft_example()
    planner_example()
    print("recursion limit", sys.getrecursionlimit())
    try:
        path(0)
        print("5000 recursive visits completed")
    except RecursionError:
        print("5000 recursive visits: RecursionError")
    for density in (2, 8):
        for ordered in (False, True):
            sizes = [component_size(s, density, ordered) for s in range(5)]
            print("E/V", density, "ordered", ordered, "C0 SCC sizes", sizes, "median", median(sizes))
