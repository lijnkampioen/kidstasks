"""Kids chores custom integration."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import voluptuous as vol
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.discovery import async_load_platform
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval

from .const import (
    ATTR_DATE,
    ATTR_KID_ID,
    ATTR_REWARD_ID,
    ATTR_TASK_ID,
    CONF_ASSIGNMENTS,
    CONF_ASSIGNED_TO,
    CONF_COST,
    CONF_DAYS,
    CONF_DUE_TIME,
    CONF_DUE_TIME_BY_DAY,
    CONF_HOLIDAY_DAYS,
    CONF_HOLIDAY_DUE_TIME,
    CONF_HOLIDAY_MODE_ENTITY,
    CONF_ID,
    CONF_KID_ID,
    CONF_KIDS,
    CONF_NAME,
    CONF_POINTS,
    CONF_REWARDS,
    CONF_SCHEDULE,
    CONF_TASKS,
    CONF_WEEK_PATTERN,
    CONF_WEEKEND_DUE_TIME,
    DOMAIN,
    MISS_CHECK_INTERVAL_MINUTES,
    SERVICE_COMPLETE_TASK,
    SERVICE_MARK_TASK_NOT_DONE,
    SERVICE_REDEEM_REWARD,
    SERVICE_RESET_DAY,
)
from .manager import KidsChoresManager

PLATFORMS = [Platform.SENSOR]

KID_SCHEMA = vol.Schema({vol.Required(CONF_ID): cv.string, vol.Required(CONF_NAME): cv.string})

SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DAYS): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(CONF_DUE_TIME, default="18:00:00"): cv.time,
        vol.Optional(CONF_DUE_TIME_BY_DAY, default={}): dict,
        vol.Optional(CONF_WEEKEND_DUE_TIME): cv.time,
        vol.Optional(CONF_HOLIDAY_DUE_TIME): cv.time,
        vol.Optional(CONF_HOLIDAY_DAYS): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(CONF_WEEK_PATTERN, default="all"): vol.In(["all", "odd", "even"]),
    }
)

ASSIGNMENT_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_KID_ID): cv.string,
        vol.Required(CONF_SCHEDULE): SCHEDULE_SCHEMA,
    }
)

TASK_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ID): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_POINTS): cv.positive_int,
        vol.Optional(CONF_ASSIGNED_TO): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(CONF_SCHEDULE): SCHEDULE_SCHEMA,
        vol.Optional(CONF_ASSIGNMENTS): vol.All(cv.ensure_list, [ASSIGNMENT_SCHEMA]),
    }
)
REWARD_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ID): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_COST): cv.positive_int,
    }
)

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: {
            vol.Required(CONF_KIDS): vol.All(cv.ensure_list, [KID_SCHEMA]),
            vol.Required(CONF_TASKS): vol.All(cv.ensure_list, [TASK_SCHEMA]),
            vol.Optional(CONF_REWARDS, default=[]): vol.All(cv.ensure_list, [REWARD_SCHEMA]),
            vol.Optional(CONF_HOLIDAY_MODE_ENTITY): cv.entity_id,
        }
    },
    extra=vol.ALLOW_EXTRA,
)


def _parse_date(raw: str | None) -> datetime.date | None:
    if not raw:
        return None
    return datetime.strptime(raw, "%Y-%m-%d").date()


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up integration via YAML."""
    cfg = config.get(DOMAIN)
    if cfg is None:
        return True

    manager = KidsChoresManager(hass, cfg)
    await manager.async_load()
    await manager.async_prepare_today()
    hass.data.setdefault(DOMAIN, {})["manager"] = manager

    async def _complete_task(call: ServiceCall) -> None:
        await manager.async_complete_task(
            call.data[ATTR_KID_ID],
            call.data[ATTR_TASK_ID],
            _parse_date(call.data.get(ATTR_DATE)),
        )

    async def _mark_not_done(call: ServiceCall) -> None:
        await manager.async_mark_not_done(
            call.data[ATTR_KID_ID],
            call.data[ATTR_TASK_ID],
            _parse_date(call.data.get(ATTR_DATE)),
        )

    async def _redeem_reward(call: ServiceCall) -> None:
        await manager.async_redeem_reward(call.data[ATTR_KID_ID], call.data[ATTR_REWARD_ID])

    async def _reset_day(call: ServiceCall) -> None:
        await manager.async_prepare_date(_parse_date(call.data.get(ATTR_DATE)) or datetime.now().date())

    hass.services.async_register(
        DOMAIN,
        SERVICE_COMPLETE_TASK,
        _complete_task,
        schema=vol.Schema(
            {
                vol.Required(ATTR_KID_ID): cv.string,
                vol.Required(ATTR_TASK_ID): cv.string,
                vol.Optional(ATTR_DATE): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_MARK_TASK_NOT_DONE,
        _mark_not_done,
        schema=vol.Schema(
            {
                vol.Required(ATTR_KID_ID): cv.string,
                vol.Required(ATTR_TASK_ID): cv.string,
                vol.Optional(ATTR_DATE): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REDEEM_REWARD,
        _redeem_reward,
        schema=vol.Schema(
            {
                vol.Required(ATTR_KID_ID): cv.string,
                vol.Required(ATTR_REWARD_ID): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESET_DAY,
        _reset_day,
        schema=vol.Schema({vol.Optional(ATTR_DATE): cv.string}),
    )

    async def _periodic_miss_check(now):
        await manager.async_prepare_today()
        await manager.async_process_overdue()

    async_track_time_interval(
        hass, _periodic_miss_check, timedelta_minutes(MISS_CHECK_INTERVAL_MINUTES)
    )
    async_track_time_change(hass, _periodic_miss_check, hour=0, minute=1, second=0)

    await async_load_platform(hass, Platform.SENSOR, DOMAIN, {}, config)
    return True


def timedelta_minutes(minutes: int):
    """Simple helper to avoid importing datetime.timedelta repeatedly."""
    from datetime import timedelta

    return timedelta(minutes=minutes)
