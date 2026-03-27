"""State and business logic for Kids Chores integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DEFAULT_DUE_TIME, DOMAIN

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}_state"

DAY_NAME_MAP = {
    0: "mon",
    1: "tue",
    2: "wed",
    3: "thu",
    4: "fri",
    5: "sat",
    6: "sun",
}


@dataclass
class Kid:
    """Kid config."""

    kid_id: str
    name: str


@dataclass
class Task:
    """Task config."""

    task_id: str
    name: str
    points: int
    assignments: dict[str, dict[str, Any]]


@dataclass
class Reward:
    """Reward config."""

    reward_id: str
    name: str
    cost: int


class KidsChoresManager:
    """Handles points and task scoring state."""

    def __init__(self, hass: HomeAssistant, cfg: dict[str, Any]) -> None:
        self.hass = hass
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._listeners: list = []

        self.kids: dict[str, Kid] = {
            kid["id"]: Kid(kid_id=kid["id"], name=kid["name"]) for kid in cfg["kids"]
        }

        self.holiday_mode_entity: str | None = cfg.get("holiday_mode_entity")

        self.tasks: dict[str, Task] = {}
        for task in cfg["tasks"]:
            assignments: dict[str, dict[str, Any]] = {}

            if task.get("assignments"):
                for assignment in task["assignments"]:
                    kid_id = assignment["kid_id"]
                    assignments[kid_id] = self._normalize_schedule(assignment.get("schedule", {}))
            else:
                base_schedule = self._normalize_schedule(task.get("schedule", {}))
                for kid_id in task.get("assigned_to", []):
                    assignments[kid_id] = dict(base_schedule)

            self.tasks[task["id"]] = Task(
                task_id=task["id"],
                name=task["name"],
                points=int(task["points"]),
                assignments=assignments,
            )

        self.rewards: dict[str, Reward] = {
            reward["id"]: Reward(
                reward_id=reward["id"], name=reward["name"], cost=int(reward["cost"])
            )
            for reward in cfg.get("rewards", [])
        }

        self.state: dict[str, Any] = {"kids": {}, "tasks_by_date": {}, "ledger": []}

    def _normalize_time(self, raw: Any, fallback: str = DEFAULT_DUE_TIME) -> time:
        """Return a time object from HA schema output or string."""
        if raw is None:
            raw = fallback
        if isinstance(raw, time):
            return raw
        return datetime.strptime(str(raw), "%H:%M:%S").time()

    def _normalize_schedule(self, schedule: dict[str, Any]) -> dict[str, Any]:
        """Normalize schedule values and make day names lowercase."""
        days = [d.lower() for d in schedule.get("days", [])]
        holiday_days = [d.lower() for d in schedule.get("holiday_days", days)]
        due_time_by_day_raw = schedule.get("due_time_by_day", {}) or {}
        due_time_by_day = {
            str(day).lower(): self._normalize_time(value)
            for day, value in due_time_by_day_raw.items()
        }
        return {
            "days": days,
            "due_time": self._normalize_time(schedule.get("due_time", DEFAULT_DUE_TIME)),
            "due_time_by_day": due_time_by_day,
            "weekend_due_time": self._normalize_time(schedule.get("weekend_due_time"))
            if schedule.get("weekend_due_time")
            else None,
            "holiday_due_time": self._normalize_time(schedule.get("holiday_due_time"))
            if schedule.get("holiday_due_time")
            else None,
            "holiday_days": holiday_days,
            "week_pattern": str(schedule.get("week_pattern", "all")).lower(),
        }

    def _matches_week_pattern(self, run_date: date, pattern: str) -> bool:
        """Return True when date matches configured week pattern."""
        if pattern == "all":
            return True
        week_number = run_date.isocalendar().week
        if pattern == "odd":
            return week_number % 2 == 1
        if pattern == "even":
            return week_number % 2 == 0
        return True

    def _is_holiday_mode(self) -> bool:
        """Return True when holiday mode entity is on."""
        if not self.holiday_mode_entity:
            return False
        state = self.hass.states.get(self.holiday_mode_entity)
        return state is not None and state.state == "on"

    def _due_time_for(self, schedule: dict[str, Any], day_name: str, holiday_mode: bool) -> time:
        """Resolve due time with day/weekend/holiday overrides."""
        if holiday_mode and schedule.get("holiday_due_time"):
            return schedule["holiday_due_time"]
        if day_name in schedule.get("due_time_by_day", {}):
            return schedule["due_time_by_day"][day_name]
        if day_name in {"sat", "sun"} and schedule.get("weekend_due_time"):
            return schedule["weekend_due_time"]
        return schedule["due_time"]

    async def async_load(self) -> None:
        """Load stored state."""
        saved = await self._store.async_load()
        if saved:
            self.state = saved
        for kid_id in self.kids:
            self.state["kids"].setdefault(
                kid_id, {"points": 0, "completed": 0, "missed": 0, "redeemed": 0}
            )

    async def async_save(self) -> None:
        """Persist state."""
        await self._store.async_save(self.state)

    def register_listener(self, cb) -> None:
        """Register callback for state changes."""
        self._listeners.append(cb)

    def notify(self) -> None:
        """Notify all entities."""
        for cb in self._listeners:
            cb()

    async def async_prepare_today(self) -> None:
        """Ensure today's scheduled task entries exist."""
        today = dt_util.now().date()
        await self.async_prepare_date(today)

    async def async_prepare_date(self, run_date: date) -> None:
        """Create daily task slots from schedule."""
        date_key = run_date.isoformat()
        day_name = DAY_NAME_MAP[run_date.weekday()]
        holiday_mode = self._is_holiday_mode()
        tasks_by_date = self.state["tasks_by_date"]
        tasks_by_date.setdefault(date_key, {})

        for task in self.tasks.values():
            for kid_id, schedule in task.assignments.items():
                active_days = schedule["holiday_days"] if holiday_mode else schedule["days"]
                if day_name not in active_days:
                    continue
                if not self._matches_week_pattern(run_date, schedule.get("week_pattern", "all")):
                    continue
                instance_key = f"{kid_id}:{task.task_id}"
                if instance_key in tasks_by_date[date_key]:
                    continue
                due_time = self._due_time_for(schedule, day_name, holiday_mode)
                tasks_by_date[date_key][instance_key] = {
                    "kid_id": kid_id,
                    "task_id": task.task_id,
                    "status": "pending",
                    "scored": False,
                    "points_awarded": 0,
                    "due_time": due_time.isoformat(),
                }

        await self.async_save()
        self.notify()

    async def async_complete_task(
        self, kid_id: str, task_id: str, run_date: date | None = None
    ) -> None:
        """Mark task complete and award points."""
        run_date = run_date or dt_util.now().date()
        await self.async_prepare_date(run_date)
        date_key = run_date.isoformat()
        key = f"{kid_id}:{task_id}"
        slot = self.state["tasks_by_date"][date_key].get(key)
        if slot is None:
            raise ValueError("Task is not scheduled for this kid on this date")
        if slot["scored"]:
            raise ValueError("Task already scored")

        points = self.tasks[task_id].points
        slot["status"] = "done"
        slot["scored"] = True
        slot["points_awarded"] = points

        self.state["kids"][kid_id]["points"] += points
        self.state["kids"][kid_id]["completed"] += 1
        self.state["ledger"].append(
            {
                "timestamp": dt_util.now().isoformat(),
                "kid_id": kid_id,
                "type": "task_complete",
                "task_id": task_id,
                "points_delta": points,
                "date": date_key,
            }
        )
        await self.async_save()
        self.notify()

    async def async_mark_not_done(
        self, kid_id: str, task_id: str, run_date: date | None = None
    ) -> None:
        """Mark task as not done and deduct points."""
        run_date = run_date or dt_util.now().date()
        await self.async_prepare_date(run_date)
        date_key = run_date.isoformat()
        key = f"{kid_id}:{task_id}"
        slot = self.state["tasks_by_date"][date_key].get(key)
        if slot is None:
            raise ValueError("Task is not scheduled for this kid on this date")
        if slot["scored"]:
            raise ValueError("Task already scored")

        points = self.tasks[task_id].points
        slot["status"] = "missed"
        slot["scored"] = True
        slot["points_awarded"] = -points

        self.state["kids"][kid_id]["points"] -= points
        self.state["kids"][kid_id]["missed"] += 1
        self.state["ledger"].append(
            {
                "timestamp": dt_util.now().isoformat(),
                "kid_id": kid_id,
                "type": "task_missed",
                "task_id": task_id,
                "points_delta": -points,
                "date": date_key,
            }
        )
        await self.async_save()
        self.notify()

    async def async_redeem_reward(self, kid_id: str, reward_id: str) -> None:
        """Redeem reward using points."""
        reward = self.rewards.get(reward_id)
        if reward is None:
            raise ValueError("Unknown reward")
        points = self.state["kids"][kid_id]["points"]
        if points < reward.cost:
            raise ValueError("Not enough points")

        self.state["kids"][kid_id]["points"] -= reward.cost
        self.state["kids"][kid_id]["redeemed"] += 1
        self.state["ledger"].append(
            {
                "timestamp": dt_util.now().isoformat(),
                "kid_id": kid_id,
                "type": "reward_redeem",
                "reward_id": reward_id,
                "points_delta": -reward.cost,
            }
        )
        await self.async_save()
        self.notify()

    async def async_process_overdue(self) -> None:
        """Deduct points for overdue, unfinished tasks."""
        now = dt_util.now()
        date_key = now.date().isoformat()
        tasks_today = self.state["tasks_by_date"].get(date_key, {})
        for slot in list(tasks_today.values()):
            if slot["scored"]:
                continue
            task = self.tasks.get(slot["task_id"])
            if task is None:
                continue
            due_time_raw = slot.get("due_time", DEFAULT_DUE_TIME)
            due_time = self._normalize_time(due_time_raw)
            due_dt = dt_util.as_local(
                datetime.combine(now.date(), due_time, tzinfo=now.tzinfo)
            )
            if now >= due_dt:
                await self.async_mark_not_done(slot["kid_id"], slot["task_id"], now.date())

    def kid_stats(self, kid_id: str) -> dict[str, Any]:
        """Return current kid stats."""
        return self.state["kids"][kid_id]

    def today_tasks_for_kid(self, kid_id: str) -> list[dict[str, Any]]:
        """Return today's task slots for kid."""
        today = dt_util.now().date().isoformat()
        tasks_today = self.state["tasks_by_date"].get(today, {})
        result: list[dict[str, Any]] = []
        for slot in tasks_today.values():
            if slot["kid_id"] != kid_id:
                continue
            task_cfg = self.tasks[slot["task_id"]]
            result.append(
                {
                    "task_id": slot["task_id"],
                    "name": task_cfg.name,
                    "status": slot["status"],
                    "points": task_cfg.points,
                    "points_awarded": slot["points_awarded"],
                    "due_time": slot.get("due_time", DEFAULT_DUE_TIME),
                }
            )
        return sorted(result, key=lambda x: x["name"])
