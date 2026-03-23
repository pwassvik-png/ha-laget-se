"""Config flow for laget.se integration."""
from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import LagetSeApiClient, LagetSeAuthError, LagetSeConnectionError
from .const import CONF_TEAM_IDS, DOMAIN

_LOGGER = logging.getLogger(__name__)


class LagetSeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for laget.se."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._email: str = ""
        self._password: str = ""
        self._teams: list[dict[str, Any]] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial step - credential entry."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._email = user_input[CONF_EMAIL]
            self._password = user_input[CONF_PASSWORD]

            try:
                session = async_get_clientsession(self.hass)
                client = LagetSeApiClient(
                    session, self._email, self._password
                )
                await client.authenticate()

                # Fetch teams for selection
                self._teams = await client.get_user_teams()

                if self._teams:
                    return await self.async_step_teams()

                # No teams found, create entry anyway
                return self.async_create_entry(
                    title=f"laget.se ({self._email})",
                    data={
                        CONF_EMAIL: self._email,
                        CONF_PASSWORD: self._password,
                        CONF_TEAM_IDS: [],
                    },
                )

            except LagetSeAuthError:
                errors["base"] = "invalid_auth"
            except LagetSeConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during config flow")
                errors["base"] = "unknown"

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            errors=errors,
            description_placeholders={
                "docs_url": "https://www.laget.se",
            },
        )

    async def async_step_teams(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle team selection step."""
        if user_input is not None:
            selected = user_input.get(CONF_TEAM_IDS, [])
            return self.async_create_entry(
                title=f"laget.se ({self._email})",
                data={
                    CONF_EMAIL: self._email,
                    CONF_PASSWORD: self._password,
                    CONF_TEAM_IDS: selected,
                },
            )

        team_options = {
            team["id"]: team["name"] for team in self._teams
        }

        return self.async_show_form(
            step_id="teams",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_TEAM_IDS,
                        default=list(team_options.keys()),
                    ): vol.All(
                        [vol.In(team_options)],
                    ),
                }
            ),
            description_placeholders={
                "team_count": str(len(self._teams)),
            },
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Handle reauth if credentials become invalid."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle reauth confirmation."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                session = async_get_clientsession(self.hass)
                client = LagetSeApiClient(
                    session,
                    user_input[CONF_EMAIL],
                    user_input[CONF_PASSWORD],
                )
                await client.authenticate()

                entry = self.hass.config_entries.async_get_entry(
                    self.context["entry_id"]
                )
                if entry:
                    self.hass.config_entries.async_update_entry(
                        entry,
                        data={
                            **entry.data,
                            CONF_EMAIL: user_input[CONF_EMAIL],
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                        },
                    )
                    await self.hass.config_entries.async_reload(
                        entry.entry_id
                    )
                    return self.async_abort(reason="reauth_successful")

            except LagetSeAuthError:
                errors["base"] = "invalid_auth"
            except LagetSeConnectionError:
                errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            errors=errors,
        )
