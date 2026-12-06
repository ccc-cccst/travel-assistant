"""Incremental delivery and per-request reuse for validated Fusion candidates."""

import ast
from copy import deepcopy
from functools import lru_cache, wraps
import json
import re

from .scoring import duration, numeric_sum


# Changes smaller than these values do not distinguish the choices.
THRESHOLDS = {"cost": 100, "walk_minutes": 10, "access_minutes": 20, "visit_minutes": 30}


def plan_metrics(plan):
    activities = [activity for day in plan["itinerary"] for activity in day["activities"]]
    trip_legs = [leg for activity in activities for leg in activity.get("transports", ())]
    first_ticket = next((a for a in activities if a["type"] in {"train", "airplane"}), None)
    access = [leg for activity in activities if activity is not first_ticket
              for leg in activity.get("transports", ())]
    costs = numeric_sum(a.get("cost") for a in [*activities, *trip_legs])
    return {
        "cost": round(costs, 2) if costs is not None else None,
        "walk_minutes": numeric_sum(duration(leg) for leg in access if leg["mode"] == "walk"),
        "access_minutes": numeric_sum(duration(leg) for leg in access),
        "visit_minutes": numeric_sum(duration(a) for a in activities if a["type"] == "attraction"),
    }


def tradeoff(primary, alternative):
    delta = {key: round(alternative[key] - value, 2) if None not in (value, alternative[key]) else None
             for key, value in primary.items()}
    signed = [change / THRESHOLDS[key] * (-1 if key == "visit_minutes" else 1)
              for key, change in delta.items() if change is not None]
    return delta if any(v >= 1 for v in signed) and any(v <= -1 for v in signed) else None


class CandidateDelivery:
    """Receive only candidates which have passed the fused planner's checks."""

    def __init__(self, emit):
        self.emit = emit
        self.candidates = []

    def accept(self, candidate):
        if "metrics" not in candidate:
            candidate = {**candidate, "metrics": plan_metrics(candidate["plan"])}
        self.candidates.append(candidate)
        if len(self.candidates) == 1:
            self.emit({"kind": "first_available", "selected": candidate})

    def choose(self):
        ranks = sorted(self.candidates, key=lambda c: (c["score"]["total_penalty"], c["ordinal"]))
        selected = ranks[0] if ranks else None
        alternative, difference = None, None
        if selected:
            for option in ranks[1:]:
                difference = tradeoff(selected["metrics"], option["metrics"])
                if difference is not None:
                    alternative = option
                    break
        return selected, alternative, difference

    def finish(self, stop_reason):
        selected, alternative, difference = self.choose()
        count = len(self.candidates)
        if alternative:
            reason, message = "material_tradeoff", "已找到两份合格且有明确取舍的行程。"
        elif count == 1:
            reason, message = "only_one_legal_candidate", "本轮只找到一份通过审核的行程。"
        elif count:
            reason = "no_material_tradeoff"
            message = f"{count} 份行程通过审核，当前候选之间没有达到展示门槛的取舍。"
        else:
            reason, message = "no_legal_candidate", "本轮没有找到通过审核的行程。"
        if stop_reason == "budget_exhausted":
            message += "搜索已达到时间上限。"
        result = {"kind": "final", "selected": selected, "alternative": alternative, "difference": difference,
                  "legal_count": count, "stop_reason": stop_reason, "reason": reason, "message": message}
        self.emit(result)
        return result


class SearchReuse:
    """Reuse only identical inputs within one planner request and data profile."""

    def __init__(self):
        self.route_hits = 0
        self.forced_choices = 0
        self.activity_hits = 0
        self.activity_responses = {}

    def routes(self, lookup):
        @lru_cache(maxsize=8192)
        def cached(args):
            return deepcopy(lookup(*args))

        @wraps(lookup)
        def route(*args):
            hits = cached.cache_info().hits
            result = cached(args)
            self.route_hits += cached.cache_info().hits - hits
            return deepcopy(result)

        return route

    def activity(self, messages, options, send):
        menus = re.findall(r"^当前可选类型 POI_type_list：([^\n]*)", messages[-1]["content"], re.M)
        if not menus:
            return send()
        try:
            menu = ast.literal_eval(menus[-1])
        except (SyntaxError, ValueError):
            return send()
        if not isinstance(menu, list) or not menu or any(not isinstance(item, str) for item in menu):
            return send()
        if len(menu) == 1:
            self.forced_choices += 1
            return {"role": "assistant", "content": f"Type: {menu[0]}"}
        key = json.dumps([messages, {k: v for k, v in options.items() if k != "timeout"}],
                         ensure_ascii=False, sort_keys=True)
        if key in self.activity_responses:
            self.activity_hits += 1
            return self.activity_responses[key]
        response = send()
        selected = re.search(r"Type:\s*(\w+)", response.get("content") or "")
        if selected and selected[1] in menu:
            self.activity_responses[key] = response
        return response

    def counts(self):
        return {"route_cache_hits": self.route_hits, "forced_activity_choices": self.forced_choices,
                "activity_cache_hits": self.activity_hits}



class AdvanceBranch(BaseException):
    """Resume the fused planner at the next city-transport/hotel combination."""


class AlternativeSearch:
    """Spend unused search time on other roots after the initial candidate pass."""

    VISITS = ("restaurants_visiting", "food_type_visiting", "attractions_visiting",
              "spot_type_visiting", "attraction_names_visiting", "restaurant_names_visiting")

    def __init__(self, agent, delivery, per_root=5):
        self.agent = agent
        self.delivery = delivery
        self.per_root = per_root
        self.at_root = False
        self.root_start = 0
        self.extended = False
        self.switches = 0
        original = agent.dfs_poi

        @wraps(original)
        def visit(query, poi_plan, plan, current_time, current_position, current_day=0):
            if plan or current_time or current_day:
                return original(query, poi_plan, plan, current_time, current_position, current_day)
            self.root_start = len(agent.pool.items)
            self.at_root = True
            visits = {name: list(getattr(agent, name)) for name in self.VISITS if hasattr(agent, name)}
            try:
                return original(query, poi_plan, plan, current_time, current_position, current_day)
            except AdvanceBranch:
                for name, value in visits.items():
                    getattr(agent, name)[:] = value
                self.switches += 1
                return False, []
            finally:
                self.at_root = False

        agent.dfs_poi = visit

    def after_candidate(self, pool):
        if not pool.full:
            return
        _, alternative, _ = self.delivery.choose()
        if alternative is not None:
            return
        pool.limit += self.per_root
        self.extended = True
        if self.at_root and len(pool.items) - self.root_start >= self.per_root:
            raise AdvanceBranch()

