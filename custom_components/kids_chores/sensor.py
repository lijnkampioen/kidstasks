"""Sensors for kids points and daily status."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN


async def async_setup_platform(
    hass: HomeAssistant, config, async_add_entities: AddEntitiesCallback, discovery_info=None
) -> None:
    """Set up sensor entities from manager state."""
    manager = hass.data[DOMAIN]["manager"]
    entities = [KidPointsSensor(manager, kid_id) for kid_id in manager.kids]
    async_add_entities(entities, True)


class KidPointsSensor(SensorEntity):
    """Expose one kid's points."""

    _attr_should_poll = False
    _attr_native_unit_of_measurement = "pts"
    _attr_icon = "mdi:star-circle"

    def __init__(self, manager, kid_id: str) -> None:
        self._manager = manager
        self._kid_id = kid_id
        kid = manager.kids[kid_id]
        self._attr_name = f"{kid.name} chore points"
        self._attr_unique_id = f"{DOMAIN}_{kid_id}_points"

    async def async_added_to_hass(self) -> None:
        """Register callback when manager changes."""
        self._manager.register_listener(self.async_write_ha_state)

    @property
    def native_value(self):
        """Return current score."""
        return self._manager.kid_stats(self._kid_id)["points"]

    @property
    def extra_state_attributes(self):
        """Return useful stats and today's tasks."""
        stats = self._manager.kid_stats(self._kid_id)
        return {
            "kid_id": self._kid_id,
            "completed_tasks": stats["completed"],
            "missed_tasks": stats["missed"],
            "rewards_redeemed": stats["redeemed"],
            "today_tasks": self._manager.today_tasks_for_kid(self._kid_id),
        }
