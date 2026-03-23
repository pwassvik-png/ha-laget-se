"""Data update coordinator for laget.se."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import LagetSeApiClient, LagetSeAuthError, LagetSeConnectionError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class LagetSeDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator to manage data updates from laget.se."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: LagetSeApiClient,
        team_ids: list[str] | None = None,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.client = client
        self._team_ids = team_ids
        self.teams: list[dict[str, Any]] = []

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from laget.se."""
        try:
            # Ensure authentication
            if not self.client._authenticated:
                await self.client.authenticate()

            # Fetch teams if not yet loaded
            if not self.teams:
                all_teams = await self.client.get_user_teams()
                if self._team_ids:
                    self.teams = [
                        t
                        for t in all_teams
                        if t["id"] in self._team_ids
                    ]
                else:
                    self.teams = all_teams

            data: dict[str, Any] = {"teams": {}}

            for team in self.teams:
                team_id = team["id"]
                team_data: dict[str, Any] = {
                    "info": team,
                    "activities": [],
                    "matches": [],
                    "invitations": [],
                }

                try:
                    activities = await self.client.get_team_activities(
                        team_id
                    )
                    team_data["activities"] = activities
                except Exception as err:
                    _LOGGER.warning(
                        "Error fetching activities for %s: %s",
                        team["name"],
                        err,
                    )

                try:
                    matches = await self.client.get_team_matches(team_id)
                    team_data["matches"] = matches
                except Exception as err:
                    _LOGGER.warning(
                        "Error fetching matches for %s: %s",
                        team["name"],
                        err,
                    )

                try:
                    invitations = await self.client.get_team_invitations(
                        team_id
                    )
                    team_data["invitations"] = invitations
                except Exception as err:
                    _LOGGER.warning(
                        "Error fetching invitations for %s: %s",
                        team["name"],
                        err,
                    )

                data["teams"][team_id] = team_data

            return data

        except LagetSeAuthError as err:
            # Reset auth state so next update tries to re-authenticate
            self.client._authenticated = False
            raise UpdateFailed(
                f"Authentication failed: {err}"
            ) from err
        except LagetSeConnectionError as err:
            raise UpdateFailed(
                f"Connection error: {err}"
            ) from err
        except Exception as err:
            raise UpdateFailed(
                f"Unexpected error fetching laget.se data: {err}"
            ) from err
