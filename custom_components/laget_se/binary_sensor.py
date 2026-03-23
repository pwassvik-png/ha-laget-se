"""Binary sensor platform for laget.se integration."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)

from .const import (
    ATTR_ATTENDEES_NO,
    ATTR_ATTENDEES_UNANSWERED,
    ATTR_ATTENDEES_YES,
    ATTR_DEADLINE,
    ATTR_LOCATION,
    ATTR_START_TIME,
    ATTR_TEAM_NAME,
    DOMAIN,
)
from .coordinator import LagetSeDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)


def _slugify(text: str) -> str:
    """Create a slug from text."""
    import re

    text = text.lower().strip()
    text = re.sub(r"[åä]", "a", text)
    text = re.sub(r"[ö]", "o", text)
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up laget.se binary sensors from a config entry."""
    coordinator: LagetSeDataUpdateCoordinator = hass.data[DOMAIN][
        entry.entry_id
    ]

    await coordinator.async_config_entry_first_refresh()

    entities: list[BinarySensorEntity] = []

    if coordinator.data and "teams" in coordinator.data:
        for team_id, team_data in coordinator.data["teams"].items():
            team_info = team_data["info"]
            team_name = team_info.get("name", team_id)

            # Pending invitation binary sensor
            entities.append(
                LagetSePendingInvitationBinarySensor(
                    coordinator, team_id, team_name
                )
            )

    async_add_entities(entities, True)


class LagetSePendingInvitationBinarySensor(
    CoordinatorEntity[LagetSeDataUpdateCoordinator],
    BinarySensorEntity,
):
    """Binary sensor: ON when there are unanswered invitations."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator)
        self._team_id = team_id
        self._team_name = team_name
        slug = _slugify(team_name)
        self._attr_unique_id = f"{DOMAIN}_{slug}_pending_invitation"
        self._attr_name = f"{team_name} - Kallelse väntar svar"
        self._attr_icon = "mdi:bell-ring"
        self._attr_device_class = BinarySensorDeviceClass.PROBLEM
        self._attr_has_entity_name = True

    @property
    def _team_data(self) -> dict[str, Any] | None:
        """Get team data from coordinator."""
        if (
            self.coordinator.data
            and "teams" in self.coordinator.data
        ):
            return self.coordinator.data["teams"].get(self._team_id)
        return None

    @property
    def is_on(self) -> bool:
        """Return True if there are unanswered invitations."""
        team_data = self._team_data
        if not team_data:
            return False

        invitations = team_data.get("invitations", [])
        now = datetime.now().isoformat()

        unanswered = [
            i
            for i in invitations
            if i.get("my_response") == "unanswered"
            and i.get("start_time", "") >= now
        ]

        return len(unanswered) > 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra attributes."""
        attrs: dict[str, Any] = {
            ATTR_TEAM_NAME: self._team_name,
        }

        team_data = self._team_data
        if not team_data:
            return attrs

        invitations = team_data.get("invitations", [])
        now = datetime.now().isoformat()

        unanswered = [
            i
            for i in invitations
            if i.get("my_response") == "unanswered"
            and i.get("start_time", "") >= now
        ]

        attrs["unanswered_count"] = len(unanswered)

        if unanswered:
            # Show the most urgent (soonest) unanswered invitation
            next_inv = unanswered[0]
            attrs["next_unanswered_title"] = next_inv.get("title", "")
            attrs[ATTR_START_TIME] = next_inv.get("start_time", "")
            attrs[ATTR_LOCATION] = next_inv.get("location", "")
            attrs[ATTR_DEADLINE] = next_inv.get("deadline", "")
            attrs[ATTR_ATTENDEES_YES] = next_inv.get(
                "attendees_yes", 0
            )
            attrs[ATTR_ATTENDEES_NO] = next_inv.get(
                "attendees_no", 0
            )
            attrs[ATTR_ATTENDEES_UNANSWERED] = next_inv.get(
                "attendees_unanswered", 0
            )

            # All unanswered titles for easy overview
            attrs["unanswered_titles"] = [
                {
                    "title": i.get("title", ""),
                    "start_time": i.get("start_time", ""),
                    "deadline": i.get("deadline", ""),
                }
                for i in unanswered[:10]
            ]

        return attrs
