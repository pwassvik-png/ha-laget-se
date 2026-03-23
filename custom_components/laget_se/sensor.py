"""Sensor platform for laget.se integration."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)

from .const import (
    ATTR_ATTENDEES_MAYBE,
    ATTR_ATTENDEES_NO,
    ATTR_ATTENDEES_UNANSWERED,
    ATTR_ATTENDEES_YES,
    ATTR_AWAY_SCORE,
    ATTR_DEADLINE,
    ATTR_DESCRIPTION,
    ATTR_HOME_SCORE,
    ATTR_LOCATION,
    ATTR_MATCH_STATUS,
    ATTR_MY_RESPONSE,
    ATTR_OPPONENT,
    ATTR_START_TIME,
    ATTR_TEAM_NAME,
    ATTR_TEAM_URL,
    DOMAIN,
)
from .coordinator import LagetSeDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up laget.se sensors from a config entry."""
    coordinator: LagetSeDataUpdateCoordinator = hass.data[DOMAIN][
        entry.entry_id
    ]

    # Wait for first update
    await coordinator.async_config_entry_first_refresh()

    entities: list[SensorEntity] = []

    if coordinator.data and "teams" in coordinator.data:
        for team_id, team_data in coordinator.data["teams"].items():
            team_info = team_data["info"]
            team_name = team_info.get("name", team_id)

            # Next activity sensor
            entities.append(
                LagetSeNextActivitySensor(
                    coordinator, team_id, team_name
                )
            )

            # Next match sensor
            entities.append(
                LagetSeNextMatchSensor(
                    coordinator, team_id, team_name
                )
            )

            # Activities count sensor
            entities.append(
                LagetSeActivitiesCountSensor(
                    coordinator, team_id, team_name
                )
            )

            # Last match result sensor
            entities.append(
                LagetSeLastMatchResultSensor(
                    coordinator, team_id, team_name
                )
            )

            # Unanswered invitations count sensor
            entities.append(
                LagetSeUnansweredInvitationsSensor(
                    coordinator, team_id, team_name
                )
            )

            # Next invitation sensor
            entities.append(
                LagetSeNextInvitationSensor(
                    coordinator, team_id, team_name
                )
            )

    async_add_entities(entities, True)


def _slugify(text: str) -> str:
    """Create a slug from text."""
    import re

    text = text.lower().strip()
    text = re.sub(r"[åä]", "a", text)
    text = re.sub(r"[ö]", "o", text)
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


class LagetSeBaseSensor(
    CoordinatorEntity[LagetSeDataUpdateCoordinator], SensorEntity
):
    """Base sensor for laget.se."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
        sensor_type: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._team_id = team_id
        self._team_name = team_name
        self._sensor_type = sensor_type
        slug = _slugify(team_name)
        self._attr_unique_id = f"{DOMAIN}_{slug}_{sensor_type}"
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


class LagetSeNextActivitySensor(LagetSeBaseSensor):
    """Sensor showing the next upcoming activity."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
    ) -> None:
        """Initialize."""
        super().__init__(
            coordinator, team_id, team_name, "next_activity"
        )
        self._attr_name = f"{team_name} - Nästa aktivitet"
        self._attr_icon = "mdi:calendar-clock"

    @property
    def native_value(self) -> str | None:
        """Return the next activity title."""
        team_data = self._team_data
        if not team_data:
            return None

        activities = team_data.get("activities", [])
        now = datetime.now().isoformat()

        upcoming = [
            a
            for a in activities
            if a.get("start_time", "") >= now
        ]

        if upcoming:
            return upcoming[0].get("title", "Okänd aktivitet")
        return "Inga kommande aktiviteter"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra attributes."""
        attrs: dict[str, Any] = {
            ATTR_TEAM_NAME: self._team_name,
        }

        team_data = self._team_data
        if not team_data:
            return attrs

        activities = team_data.get("activities", [])
        now = datetime.now().isoformat()
        upcoming = [
            a
            for a in activities
            if a.get("start_time", "") >= now
        ]

        if upcoming:
            next_act = upcoming[0]
            attrs[ATTR_START_TIME] = next_act.get("start_time", "")
            attrs[ATTR_LOCATION] = next_act.get("location", "")
            attrs[ATTR_DESCRIPTION] = next_act.get("description", "")
            attrs["activity_type"] = next_act.get(
                "activity_type", ""
            )
            attrs[ATTR_ATTENDEES_YES] = next_act.get(
                "attendees_yes", 0
            )
            attrs[ATTR_ATTENDEES_NO] = next_act.get(
                "attendees_no", 0
            )
            attrs[ATTR_ATTENDEES_MAYBE] = next_act.get(
                "attendees_maybe", 0
            )
            # Include list of next 5 activities
            attrs["upcoming_activities"] = [
                {
                    "title": a.get("title", ""),
                    "start_time": a.get("start_time", ""),
                    "location": a.get("location", ""),
                }
                for a in upcoming[:5]
            ]

        return attrs


class LagetSeNextMatchSensor(LagetSeBaseSensor):
    """Sensor showing the next upcoming match."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
    ) -> None:
        """Initialize."""
        super().__init__(
            coordinator, team_id, team_name, "next_match"
        )
        self._attr_name = f"{team_name} - Nästa match"
        self._attr_icon = "mdi:soccer"

    @property
    def native_value(self) -> str | None:
        """Return the next match description."""
        team_data = self._team_data
        if not team_data:
            return None

        matches = team_data.get("matches", [])
        now = datetime.now().isoformat()

        upcoming = [
            m
            for m in matches
            if m.get("start_time", "") >= now
            and m.get("status") == "upcoming"
        ]

        if upcoming:
            match = upcoming[0]
            opponent = match.get("opponent", "Okänd")
            return f"vs {opponent}"
        return "Inga kommande matcher"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra attributes."""
        attrs: dict[str, Any] = {
            ATTR_TEAM_NAME: self._team_name,
        }

        team_data = self._team_data
        if not team_data:
            return attrs

        matches = team_data.get("matches", [])
        now = datetime.now().isoformat()
        upcoming = [
            m
            for m in matches
            if m.get("start_time", "") >= now
            and m.get("status") == "upcoming"
        ]

        if upcoming:
            match = upcoming[0]
            attrs[ATTR_OPPONENT] = match.get("opponent", "")
            attrs[ATTR_START_TIME] = match.get("start_time", "")
            attrs[ATTR_LOCATION] = match.get("location", "")
            attrs[ATTR_MATCH_STATUS] = match.get("status", "")
            # List of upcoming matches
            attrs["upcoming_matches"] = [
                {
                    "opponent": m.get("opponent", ""),
                    "start_time": m.get("start_time", ""),
                    "location": m.get("location", ""),
                }
                for m in upcoming[:5]
            ]

        return attrs


class LagetSeActivitiesCountSensor(LagetSeBaseSensor):
    """Sensor showing count of upcoming activities."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
    ) -> None:
        """Initialize."""
        super().__init__(
            coordinator, team_id, team_name, "activities_count"
        )
        self._attr_name = f"{team_name} - Kommande aktiviteter"
        self._attr_icon = "mdi:counter"
        self._attr_native_unit_of_measurement = "st"

    @property
    def native_value(self) -> int:
        """Return count of upcoming activities."""
        team_data = self._team_data
        if not team_data:
            return 0

        activities = team_data.get("activities", [])
        now = datetime.now().isoformat()
        return len(
            [a for a in activities if a.get("start_time", "") >= now]
        )


class LagetSeLastMatchResultSensor(LagetSeBaseSensor):
    """Sensor showing the last match result."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
    ) -> None:
        """Initialize."""
        super().__init__(
            coordinator, team_id, team_name, "last_match"
        )
        self._attr_name = f"{team_name} - Senaste resultat"
        self._attr_icon = "mdi:scoreboard"

    @property
    def native_value(self) -> str | None:
        """Return the last match result."""
        team_data = self._team_data
        if not team_data:
            return None

        matches = team_data.get("matches", [])
        finished = [
            m for m in matches if m.get("status") == "finished"
        ]

        if finished:
            match = finished[-1]
            opponent = match.get("opponent", "Okänd")
            home = match.get("home_score", "?")
            away = match.get("away_score", "?")
            return f"vs {opponent}: {home}-{away}"
        return "Inga resultat"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra attributes."""
        attrs: dict[str, Any] = {
            ATTR_TEAM_NAME: self._team_name,
        }

        team_data = self._team_data
        if not team_data:
            return attrs

        matches = team_data.get("matches", [])
        finished = [
            m for m in matches if m.get("status") == "finished"
        ]

        if finished:
            match = finished[-1]
            attrs[ATTR_OPPONENT] = match.get("opponent", "")
            attrs[ATTR_HOME_SCORE] = match.get("home_score")
            attrs[ATTR_AWAY_SCORE] = match.get("away_score")
            attrs[ATTR_START_TIME] = match.get("start_time", "")
            attrs[ATTR_LOCATION] = match.get("location", "")
            # Recent results
            attrs["recent_results"] = [
                {
                    "opponent": m.get("opponent", ""),
                    "home_score": m.get("home_score"),
                    "away_score": m.get("away_score"),
                    "date": m.get("start_time", ""),
                }
                for m in finished[-5:]
            ]

        return attrs


class LagetSeUnansweredInvitationsSensor(LagetSeBaseSensor):
    """Sensor showing count of unanswered invitations (kallelser)."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
    ) -> None:
        """Initialize."""
        super().__init__(
            coordinator, team_id, team_name, "unanswered_invitations"
        )
        self._attr_name = f"{team_name} - Obesvarade kallelser"
        self._attr_icon = "mdi:email-alert"
        self._attr_native_unit_of_measurement = "st"

    @property
    def native_value(self) -> int:
        """Return count of unanswered invitations."""
        team_data = self._team_data
        if not team_data:
            return 0

        invitations = team_data.get("invitations", [])
        now = datetime.now().isoformat()
        return len(
            [
                i
                for i in invitations
                if i.get("my_response") == "unanswered"
                and i.get("start_time", "") >= now
            ]
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra attributes with details of unanswered invitations."""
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

        attrs["unanswered_list"] = [
            {
                "title": i.get("title", ""),
                "start_time": i.get("start_time", ""),
                "location": i.get("location", ""),
                "deadline": i.get("deadline", ""),
                "attendees_yes": i.get("attendees_yes", 0),
                "attendees_no": i.get("attendees_no", 0),
            }
            for i in unanswered[:10]
        ]

        # Summary of all invitations
        all_upcoming = [
            i for i in invitations if i.get("start_time", "") >= now
        ]
        attrs["total_upcoming_invitations"] = len(all_upcoming)
        attrs["answered_yes"] = len(
            [i for i in all_upcoming if i.get("my_response") == "yes"]
        )
        attrs["answered_no"] = len(
            [i for i in all_upcoming if i.get("my_response") == "no"]
        )
        attrs["answered_maybe"] = len(
            [i for i in all_upcoming if i.get("my_response") == "maybe"]
        )

        return attrs


class LagetSeNextInvitationSensor(LagetSeBaseSensor):
    """Sensor showing the next upcoming invitation with full details."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
    ) -> None:
        """Initialize."""
        super().__init__(
            coordinator, team_id, team_name, "next_invitation"
        )
        self._attr_name = f"{team_name} - Nästa kallelse"
        self._attr_icon = "mdi:clipboard-check-outline"

    @property
    def native_value(self) -> str | None:
        """Return the next invitation title."""
        team_data = self._team_data
        if not team_data:
            return None

        invitations = team_data.get("invitations", [])
        now = datetime.now().isoformat()

        upcoming = [
            i
            for i in invitations
            if i.get("start_time", "") >= now
        ]

        if upcoming:
            inv = upcoming[0]
            response = inv.get("my_response", "unanswered")
            response_emoji = {
                "yes": "✅",
                "no": "❌",
                "maybe": "❓",
                "unanswered": "⏳",
            }.get(response, "⏳")
            return f"{response_emoji} {inv.get('title', 'Kallelse')}"
        return "Inga kommande kallelser"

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
        upcoming = [
            i for i in invitations if i.get("start_time", "") >= now
        ]

        if upcoming:
            inv = upcoming[0]
            attrs[ATTR_START_TIME] = inv.get("start_time", "")
            attrs[ATTR_LOCATION] = inv.get("location", "")
            attrs[ATTR_DESCRIPTION] = inv.get("description", "")
            attrs[ATTR_MY_RESPONSE] = inv.get("my_response", "unanswered")
            attrs[ATTR_DEADLINE] = inv.get("deadline", "")
            attrs[ATTR_ATTENDEES_YES] = inv.get("attendees_yes", 0)
            attrs[ATTR_ATTENDEES_NO] = inv.get("attendees_no", 0)
            attrs[ATTR_ATTENDEES_MAYBE] = inv.get("attendees_maybe", 0)
            attrs[ATTR_ATTENDEES_UNANSWERED] = inv.get(
                "attendees_unanswered", 0
            )
            # Upcoming invitations list
            attrs["upcoming_invitations"] = [
                {
                    "title": i.get("title", ""),
                    "start_time": i.get("start_time", ""),
                    "location": i.get("location", ""),
                    "my_response": i.get("my_response", "unanswered"),
                    "deadline": i.get("deadline", ""),
                    "attendees_yes": i.get("attendees_yes", 0),
                    "attendees_no": i.get("attendees_no", 0),
                }
                for i in upcoming[:10]
            ]

        return attrs
