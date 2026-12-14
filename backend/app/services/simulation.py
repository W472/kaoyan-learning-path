"""策略对照仿真：统一顺序 / 纯考频贪心 / 本文方法（同一随机种子）。

验收指标：知识点覆盖率、计划完成率、掌握度提升（相对当前融合掌握度）。
统一计划按教材拓扑顺序平均推进，贪心顺序只看考频，本文方法按画像得分 + 先修就绪择优。
"""
from __future__ import annotations

import math

from .mastery import LearnerSnapshot, clamp


class Lcg:
    """与原型一致的线性同余随机数，保证实验可复现。"""

    def __init__(self, seed: int = 20261213):
        self.seed = seed

    def next(self) -> float:
        self.seed = (self.seed * 1103515245 + 12345) % 2147483648
        return self.seed / 2147483648


def simulate(snap: LearnerSnapshot) -> dict:
    days = min(max(snap.days_left(), 20), 60)
    cap = snap.profile.daily_min
    target = snap.profile.target_mastery
    bar60 = 0.60
    weights = snap.weights
    total_weight = sum(weights.values()) or 1

    rng = Lcg(20261213)
    truth: dict[str, float] = {}
    for kp in snap.kps_ordered:
        prior = snap.prior_map.get(snap.subject_of[kp.id], 0.45)
        truth[kp.id] = clamp(prior + 0.30 + (rng.next() - 0.5) * 0.26, 0.1, 0.94)

    def score_est(kp_id: str, est: dict[str, float]) -> float:
        kp = snap.kp_map[kp_id]
        m = est[kp_id]
        gap = 1 - m
        fit = 1 - min(1, abs(kp.difficulty - clamp(m + 0.15, 0.05, 0.95)))
        pre = 1.0 if all(est[p] >= 0.55 for p in snap.pre.get(kp_id, [])) else 0.0
        return (
            weights["gap"] * gap / total_weight
            + weights["freq"] * kp.frequency / total_weight
            + weights["fit"] * fit / total_weight
            + weights["pre"] * pre / total_weight
        )

    def run(key: str) -> dict:
        est = {kp.id: snap.mastery_of(kp.id) for kp in snap.kps_ordered}
        initial_avg = sum(est.values()) / max(1, len(est))
        rec = {kp.id: {"s": 0.0, "sd": 0.0} for kp in snap.kps_ordered}
        last = {kp.id: -9 for kp in snap.kps_ordered}
        touched: set[str] = set()
        order_u = [kp.id for kp in snap.kps_ordered]
        order_g = [
            kp.id for kp in sorted(
                snap.kps_ordered, key=lambda k: (-k.frequency, k.order_index)
            )
        ]
        u_ptr = g_ptr = 0
        planned = done = minutes = 0
        t50 = -1

        for d in range(days):
            load = 0
            used: dict[str, int] = {}
            guard = 0
            while load < cap and guard < 200:
                guard += 1
                pick = None
                if key in ("greedy", "uniform"):
                    arr = order_g if key == "greedy" else order_u
                    ptr = g_ptr if key == "greedy" else u_ptr
                    for k in range(len(arr)):
                        kp_id = arr[(ptr + k) % len(arr)]
                        if est[kp_id] < target and last[kp_id] <= d - 2:
                            pick = kp_id
                            ptr = (ptr + k + 1) % len(arr)
                            break
                    if key == "greedy":
                        g_ptr = ptr
                    else:
                        u_ptr = ptr
                else:
                    candidates = [
                        kp_id for kp_id in [x.id for x in snap.kps_ordered]
                        if est[kp_id] < target and last[kp_id] <= d - 2
                    ]
                    strict = [
                        kp_id for kp_id in candidates
                        if all(est[p] >= 0.55 for p in snap.pre.get(kp_id, []))
                    ]
                    if strict:
                        candidates = strict
                    candidates.sort(key=lambda kp_id: score_est(kp_id, est), reverse=True)
                    for kp_id in candidates:
                        kp = snap.kp_map[kp_id]
                        minutes_need = 25 + 20 * kp.difficulty
                        if load + minutes_need > cap:
                            continue
                        subject_id = snap.subject_of[kp_id]
                        if (
                            used.get(subject_id)
                            and used[subject_id] + minutes_need > cap * 0.55
                            and len(used) >= 2
                        ):
                            continue
                        pick = kp_id
                        break
                if pick is None:
                    break

                kp = snap.kp_map[pick]
                minutes_need = 25 + 20 * kp.difficulty
                if load + minutes_need > cap:
                    break
                load += minutes_need
                subject_id = snap.subject_of[pick]
                used[subject_id] = used.get(subject_id, 0) + minutes_need
                minutes += minutes_need
                planned += 1
                last[pick] = d

                if rng.next() < 0.13:
                    continue  # 执行偏差：13% 任务未完成
                done += 1
                touched.add(pick)
                pre_list = snap.pre.get(pick, [])
                miss = (
                    len([p for p in pre_list if est[p] < 0.55]) / len(pre_list)
                    if pre_list else 0
                )
                p = 1 / (1 + math.exp(-3.6 * (truth[pick] - kp.difficulty - 0.85 * miss)))
                x = 1.0 if rng.next() < p else 0.15
                weight = kp.difficulty * 1.5
                prior = snap.prior_map.get(subject_id, 0.45)
                est[pick] = clamp(
                    (1.4 * prior + rec[pick]["s"] + weight * x)
                    / (1.4 + rec[pick]["sd"] + weight),
                    0.02, 0.98,
                )
                rec[pick]["s"] += weight * x
                rec[pick]["sd"] += weight

            if t50 < 0 and len(
                [1 for kp in snap.kps_ordered if est[kp.id] >= bar60]
            ) / max(1, len(snap.kps_ordered)) >= 0.45:
                t50 = d + 1

        n = max(1, len(snap.kps_ordered))
        cover = len([1 for kp in snap.kps_ordered if est[kp.id] >= bar60]) / n
        avg = sum(est.values()) / n
        freq_total = sum(kp.frequency for kp in snap.kps_ordered) or 1
        weighted = sum(est[kp.id] * kp.frequency for kp in snap.kps_ordered) / freq_total
        return {
            "key": key,
            "cover": cover,
            "kpcov": len(touched) / n,
            "gain": avg - initial_avg,
            "avg": avg,
            "wf": weighted,
            "t50": t50,
            "completion": (done / planned) if planned else 0.0,
            "minutes": minutes,
        }

    rows = [
        {"name": "统一计划（按教材顺序）", "tone": "#8b98ad", **run("uniform")},
        {"name": "贪心顺序（只看考频）", "tone": "#dd9526", **run("greedy")},
        {"name": "本文方法（画像＋图谱＋约束）", "tone": "#2b5ce6", **run("ours")},
    ]
    return {"days": days, "rows": rows}
