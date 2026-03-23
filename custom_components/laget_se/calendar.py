"""Calendar platform for laget.se integration."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEvent,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)
from homeassistant.util.dt import now as ha_now

from .const import DOMAIN
from .coordinator import LagetSeDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up laget.se calendar entities from a config entry."""
    coordinator: LagetSeDataUpdateCoordinator = hass.data[DOMAIN][
        entry.entry_id
    ]

    await coordinator.async_config_entry_first_refresh()

    entities: list[CalendarEntity] = []

    if coordinator.data and "teams" in coordinator.data:
        for team_id, team_data in coordinator.data["teams"].items():
            team_info = team_data["info"]
            team_name = team_info.get("name", team_id)

            # One calendar per team (all activities + matches)
            entities.append(
                LagetSeTeamCalendar(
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


def _parse_iso_datetime(dt_str: str) -> datetime | None:
    """Parse an ISO datetime string, return None on failure."""
    if not dt_str:
        return None
    try:
        # Handle various ISO formats
        if "T" in dt_str:
            return datetime.fromisoformat(
                dt_str.replace("Z", "+00:00")
            )
        else:
            return datetime.fromisoformat(dt_str)
    except (ValueError, TypeError):
        return None


class LagetSeTeamCalendar(
    CoordinatorEntity[LagetSeDataUpdateCoordinator], CalendarEntity
):
    """Calendar entity for a laget.se team."""

    def __init__(
        self,
        coordinator: LagetSeDataUpdateCoordinator,
        team_id: str,
        team_name: str,
    ) -> None:
        """Initialize the calendar."""
        super().__init__(coordinator)
        self._team_id = team_id
        self._team_name = team_name
        slug = _slugify(team_name)
        self._attr_unique_id = f"{DOMAIN}_{slug}_calendar"
        self._attr_name = f"{team_name}"
        self._attr_has_entity_name = True

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming event."""
        events = self._get_all_events()
        now = ha_now()

        upcoming = [
            e for e in events if e.start and e.start >= now
        ]

        if upcoming:
            return upcoming[0]
        return None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return calendar events within a date range."""
        events = self._get_all_events()

        return [
            e
            for e in events
            if e.start
            and e.end
            and e.start < end_date
            and e.end > start_date
        ]

    def _get_all_events(self) -> list[CalendarEvent]:
        """Get all events (activities + matches) as CalendarEvents."""
        events: list[CalendarEvent] = []

        if (
            not self.coordinator.data
            or "teams" not in self.coordinator.data
        ):
            return events

        team_data = self.coordinator.data["teams"].get(
            self._team_id
        )
        if not team_data:
            return events

        # Convert activities to calendar events
        for activity in team_data.get("activities", []):
            event = self._activity_to_event(activity)
            if event:
                events.append(event)

        # Convert matches to calendar events
        for match in team_data.get("matches", []):
            event = self._match_to_event(match)
            if event:
                events.append(event)

        # Convert invitations to calendar events
        for invitation in team_data.get("invitations", []):
            event = self._invitation_to_event(invitation)
            if event:
                events.append(event)

        # Sort by start time
        events.sort(key=lambda e: e.start or datetime.min)
        return events

    def _activity_to_event(
        self, activity: dict[str, Any]
    ) -> CalendarEvent | None:
        """Convert an activity dict to a CalendarEvent."""
        start = _parse_iso_datetime(
            activity.get("start_time", "")
        )
        if not start:
            return None

        end_str = activity.get("end_time", "")
        end = _parse_iso_datetime(end_str)
        if not end:
            # Default to 1.5 hours duration
            end = start + timedelta(hours=1, minutes=30)

        title = activity.get("title", "Aktivitet")
        location = activity.get("location", "")
        description_parts = []

        act_type = activity.get("activity_type", "")
        if act_type and act_type != title:
            description_parts.append(f"Typ: {act_type}")

        desc = activity.get("description", "")
        if desc:
            description_parts.append(desc)

        attendees_yes = activity.get("attendees_yes", 0)
        attendees_no = activity.get("attendees_no", 0)
        if attendees_yes or attendees_no:
            description_parts.append(
                f"Närvarande: {attendees_yes} | "
                f"Frånvarande: {attendees_no}"
            )

        return CalendarEvent(
            summary=f"📋 {title}",
            start=start,
            end=end,
            location=location,
            description="\n".join(description_parts) if description_parts else None,
        )

    def _match_to_event(
        self, match: dict[str, Any]
    ) -> CalendarEvent | None:
        """Convert a match dict to a CalendarEvent."""
        start = _parse_iso_datetime(match.get("start_time", ""))
        if not start:
            return None

        # Matches typically last ~2 hours
        end = start + timedelta(hours=2)

        opponent = match.get("opponent", "Okänd")
        location = match.get("location", "")
        status = match.get("status", "upcoming")

        if status == "finished":
            home = match.get("home_score", "?")
            away = match.get("away_score", "?")
            title = f"⚽ vs {opponent} ({home}-{away})"
        else:
            title = f"⚽ vs {opponent}"

        description = f"Match mot {opponent}"
        if location:
            description += f"\nPlats: {location}"
        if status == "finished":
            description += (
                f"\nResultat: {match.get('home_score', '?')}"
                f"-{match.get('away_score', '?')}"
            )

        return CalendarEvent(
            summary=title,
            start=start,
            end=end,
            location=location,
            description=description,
        )

    def _invitation_to_event(
        self, invitation: dict[str, Any]
    ) -> CalendarEvent | None:
        """Convert an invitation/kallelse to a CalendarEvent."""
        start = _parse_iso_datetime(
            invitation.get("start_time", "")
        )
        if not start:
            return None

        end_str = invitation.get("end_time", "")
        end = _parse_iso_datetime(end_str)
        if not end:
            end = start + timedelta(hours=1, minutes=30)

        title = invitation.get("title", "Kallelse")
        location = invitation.get("location", "")

        # Response status emoji in title
        my_response = invitation.get("my_response", "unanswered")
        response_indicator = {
            "yes": "✅",
            "no": "❌",
            "maybe": "❓",
            "unanswered": "⏳",
        }.get(my_response, "⏳")

        summary = f"📨 {response_indicator} {title}"

        # Build rich description
        description_parts = []

        if my_response == "unanswered":
            description_parts.append("⚠️ DU HAR INTE SVARAT PÅ DENNA KALLELSE")
        else:
            response_text = {
                "yes": "Ja - du har tackat ja",
                "no": "Nej - du har tackat nej",
                "maybe": "Kanske - du har svarat kanske",
            }.get(my_response, my_response)
            description_parts.append(f"Ditt svar: {response_text}")

        # Deadline
        deadline = invitation.get("deadline", "")
        if deadline:
            description_parts.append(f"Sista svarsdag: {deadline}")

        # Attendance summary
        yes_count = invitation.get("attendees_yes", 0)
        no_count = invitation.get("attendees_no", 0)
        maybe_count = invitation.get("attendees_maybe", 0)
        unanswered_count = invitation.get("attendees_unanswered", 0)

        if yes_count or no_count or maybe_count or unanswered_count:
            attendance = (
                f"Närvaro: ✅ {yes_count} Ja | "
                f"❌ {no_count} Nej | "
                f"❓ {maybe_count} Kanske | "
                f"⏳ {unanswered_count} Ej svarat"
            )
            description_parts.append(attendance)

        # Leader's message
        desc = invitation.get("description", "")
        if desc:
            description_parts.append(f"Meddelande: {desc}")

        return CalendarEvent(
            summary=summary,
            start=start,
            end=end,
            location=location,
            description="\n".join(description_parts) if description_parts else None,
        )
