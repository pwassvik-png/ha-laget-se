"""API client for laget.se."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

import aiohttp
from bs4 import BeautifulSoup

from .const import BASE_URL, LOGIN_URL

_LOGGER = logging.getLogger(__name__)


class LagetSeAuthError(Exception):
    """Authentication error."""


class LagetSeConnectionError(Exception):
    """Connection error."""


class LagetSeApiClient:
    """API client for laget.se using web scraping."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
    ) -> None:
        """Initialize the API client."""
        self._session = session
        self._email = email
        self._password = password
        self._cookies: dict[str, str] = {}
        self._authenticated = False
        self._auth_cookie_jar = aiohttp.CookieJar()

    async def authenticate(self) -> bool:
        """Authenticate with laget.se and obtain session cookies."""
        try:
            # Step 1: GET the login page to obtain any CSRF tokens
            async with self._session.get(
                LOGIN_URL,
                allow_redirects=True,
            ) as resp:
                if resp.status != 200:
                    raise LagetSeConnectionError(
                        f"Failed to load login page: HTTP {resp.status}"
                    )
                html = await resp.text()
                soup = BeautifulSoup(html, "html.parser")

                # Extract verification token if present
                token_input = soup.find(
                    "input", {"name": "__RequestVerificationToken"}
                )
                token = token_input.get("value", "") if token_input else ""

            # Step 2: POST login credentials
            login_data = {
                "Email": self._email,
                "Password": self._password,
            }
            if token:
                login_data["__RequestVerificationToken"] = token

            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": LOGIN_URL,
                "Origin": BASE_URL,
            }

            async with self._session.post(
                LOGIN_URL,
                data=login_data,
                headers=headers,
                allow_redirects=True,
            ) as resp:
                # After successful login, laget.se redirects
                # Check if we got redirected to a dashboard or team page
                response_url = str(resp.url)
                html = await resp.text()

                # Check if login was successful
                if (
                    "logga in" in html.lower()
                    and "felaktigt" in html.lower()
                ):
                    raise LagetSeAuthError("Invalid email or password")

                # Verify we can reach user's page
                if resp.status == 200:
                    self._authenticated = True
                    _LOGGER.debug("Successfully authenticated with laget.se")
                    return True

                raise LagetSeAuthError(
                    f"Login failed with status {resp.status}"
                )

        except aiohttp.ClientError as err:
            raise LagetSeConnectionError(
                f"Connection error during authentication: {err}"
            ) from err

    async def get_user_teams(self) -> list[dict[str, Any]]:
        """Fetch all teams associated with the logged-in user."""
        if not self._authenticated:
            await self.authenticate()

        teams = []

        try:
            # Try the user's "Mitt flöde" / my pages
            async with self._session.get(
                f"{BASE_URL}/MyPages",
                allow_redirects=True,
            ) as resp:
                html = await resp.text()
                soup = BeautifulSoup(html, "html.parser")

                # Look for team links in the sidebar/navigation
                team_links = soup.select(
                    "a[href*='/']"
                )

                seen_urls = set()
                for link in team_links:
                    href = link.get("href", "")
                    # Team pages typically have a pattern like /teamname
                    if (
                        href
                        and not href.startswith("http")
                        and not href.startswith("#")
                        and "/" in href
                        and len(href.split("/")) <= 3
                        and href not in seen_urls
                        and not any(
                            x in href.lower()
                            for x in [
                                "login",
                                "mypages",
                                "settings",
                                "admin",
                                "support",
                                "price",
                                "about",
                                "press",
                                "blog",
                                "cupguide",
                                "earnmoney",
                                "work",
                                "fortheteam",
                                "fortheclub",
                                "termsofservice",
                                ".html",
                                "javascript",
                                "mailto",
                            ]
                        )
                    ):
                        name = link.get_text(strip=True)
                        if name and len(name) > 1:
                            seen_urls.add(href)
                            teams.append(
                                {
                                    "id": href.strip("/"),
                                    "name": name,
                                    "url": f"{BASE_URL}{href}",
                                }
                            )

            # Alternative: Try to find teams from the user feed/API
            try:
                async with self._session.get(
                    f"{BASE_URL}/api/user/teams",
                    allow_redirects=True,
                ) as resp:
                    if resp.status == 200:
                        content_type = resp.headers.get("Content-Type", "")
                        if "json" in content_type:
                            data = await resp.json()
                            if isinstance(data, list):
                                for team in data:
                                    team_id = (
                                        team.get("id")
                                        or team.get("url")
                                        or team.get("slug")
                                    )
                                    team_name = (
                                        team.get("name")
                                        or team.get("title")
                                        or str(team_id)
                                    )
                                    if team_id:
                                        teams.append(
                                            {
                                                "id": str(team_id),
                                                "name": team_name,
                                                "url": team.get(
                                                    "url",
                                                    f"{BASE_URL}/{team_id}",
                                                ),
                                            }
                                        )
            except Exception:
                pass  # API endpoint may not exist

            # Alternative: Try app API
            try:
                async with self._session.get(
                    f"{BASE_URL}/api/mypages/pages",
                    allow_redirects=True,
                    headers={"Accept": "application/json"},
                ) as resp:
                    if resp.status == 200:
                        content_type = resp.headers.get("Content-Type", "")
                        if "json" in content_type:
                            data = await resp.json()
                            if isinstance(data, list):
                                for page in data:
                                    page_id = page.get("url") or page.get("id")
                                    page_name = page.get("name") or page.get("title")
                                    if page_id and page_name:
                                        # Avoid duplicates
                                        if not any(
                                            t["name"] == page_name for t in teams
                                        ):
                                            teams.append(
                                                {
                                                    "id": str(page_id),
                                                    "name": page_name,
                                                    "url": f"{BASE_URL}/{page_id}",
                                                }
                                            )
            except Exception:
                pass

        except aiohttp.ClientError as err:
            raise LagetSeConnectionError(
                f"Error fetching teams: {err}"
            ) from err

        _LOGGER.debug("Found %d teams for user", len(teams))
        return teams

    async def get_team_activities(
        self,
        team_id: str,
        days_ahead: int = 30,
    ) -> list[dict[str, Any]]:
        """Fetch activities/events for a specific team."""
        if not self._authenticated:
            await self.authenticate()

        activities = []
        team_url = (
            team_id if team_id.startswith("http") else f"{BASE_URL}/{team_id}"
        )

        try:
            # Try calendar/activities page
            for path in [
                f"{team_url}/Calendar",
                f"{team_url}/Activities",
                f"{team_url}/Schedule",
            ]:
                try:
                    async with self._session.get(
                        path,
                        allow_redirects=True,
                    ) as resp:
                        if resp.status == 200:
                            html = await resp.text()
                            parsed = self._parse_activities_page(
                                html, team_id
                            )
                            if parsed:
                                activities.extend(parsed)
                                break
                except Exception as err:
                    _LOGGER.debug(
                        "Could not fetch %s: %s", path, err
                    )

            # Also try to fetch via any API endpoint
            try:
                today = datetime.now().strftime("%Y-%m-%d")
                end_date = (
                    datetime.now() + timedelta(days=days_ahead)
                ).strftime("%Y-%m-%d")
                async with self._session.get(
                    f"{team_url}/api/activities",
                    params={
                        "from": today,
                        "to": end_date,
                    },
                    headers={"Accept": "application/json"},
                    allow_redirects=True,
                ) as resp:
                    if resp.status == 200:
                        content_type = resp.headers.get("Content-Type", "")
                        if "json" in content_type:
                            data = await resp.json()
                            if isinstance(data, list):
                                for item in data:
                                    activity = self._normalize_activity(
                                        item, team_id
                                    )
                                    if activity:
                                        activities.append(activity)
            except Exception:
                pass

        except aiohttp.ClientError as err:
            raise LagetSeConnectionError(
                f"Error fetching activities for {team_id}: {err}"
            ) from err

        # Deduplicate by date + title
        seen = set()
        unique = []
        for act in activities:
            key = (
                act.get("title", ""),
                act.get("start_time", ""),
            )
            if key not in seen:
                seen.add(key)
                unique.append(act)

        return sorted(unique, key=lambda x: x.get("start_time", ""))

    async def get_team_matches(
        self, team_id: str
    ) -> list[dict[str, Any]]:
        """Fetch match results and upcoming matches for a team."""
        if not self._authenticated:
            await self.authenticate()

        matches = []
        team_url = (
            team_id if team_id.startswith("http") else f"{BASE_URL}/{team_id}"
        )

        try:
            # Try match/game pages
            for path in [
                f"{team_url}/Matches",
                f"{team_url}/Games",
                f"{team_url}/Schedule",
            ]:
                try:
                    async with self._session.get(
                        path, allow_redirects=True
                    ) as resp:
                        if resp.status == 200:
                            html = await resp.text()
                            parsed = self._parse_matches_page(
                                html, team_id
                            )
                            if parsed:
                                matches.extend(parsed)
                                break
                except Exception as err:
                    _LOGGER.debug(
                        "Could not fetch matches from %s: %s",
                        path,
                        err,
                    )

            # Try API endpoint
            try:
                async with self._session.get(
                    f"{team_url}/api/games",
                    headers={"Accept": "application/json"},
                    allow_redirects=True,
                ) as resp:
                    if resp.status == 200:
                        content_type = resp.headers.get("Content-Type", "")
                        if "json" in content_type:
                            data = await resp.json()
                            if isinstance(data, list):
                                for item in data:
                                    match = self._normalize_match(
                                        item, team_id
                                    )
                                    if match:
                                        matches.append(match)
            except Exception:
                pass

        except aiohttp.ClientError as err:
            raise LagetSeConnectionError(
                f"Error fetching matches for {team_id}: {err}"
            ) from err

        return sorted(matches, key=lambda x: x.get("start_time", ""))

    async def get_team_invitations(
        self,
        team_id: str,
    ) -> list[dict[str, Any]]:
        """Fetch kallelser (invitations/attendance requests) for a team."""
        if not self._authenticated:
            await self.authenticate()

        invitations: list[dict[str, Any]] = []
        team_url = (
            team_id if team_id.startswith("http") else f"{BASE_URL}/{team_id}"
        )

        try:
            # Try multiple possible paths for invitations/kallelser
            for path in [
                f"{team_url}/Invitations",
                f"{team_url}/Kallelser",
                f"{team_url}/Attendance",
                f"{team_url}/Activities",
            ]:
                try:
                    async with self._session.get(
                        path,
                        allow_redirects=True,
                    ) as resp:
                        if resp.status == 200:
                            html = await resp.text()
                            parsed = self._parse_invitations_page(
                                html, team_id
                            )
                            if parsed:
                                invitations.extend(parsed)
                                break
                except Exception as err:
                    _LOGGER.debug(
                        "Could not fetch invitations from %s: %s",
                        path,
                        err,
                    )

            # Try API endpoints
            for api_path in [
                f"{team_url}/api/invitations",
                f"{team_url}/api/activities?type=invitation",
                f"{team_url}/api/attendance",
            ]:
                try:
                    async with self._session.get(
                        api_path,
                        headers={"Accept": "application/json"},
                        allow_redirects=True,
                    ) as resp:
                        if resp.status == 200:
                            content_type = resp.headers.get(
                                "Content-Type", ""
                            )
                            if "json" in content_type:
                                data = await resp.json()
                                if isinstance(data, list):
                                    for item in data:
                                        inv = self._normalize_invitation(
                                            item, team_id
                                        )
                                        if inv:
                                            invitations.append(inv)
                                    if invitations:
                                        break
                except Exception:
                    pass

        except aiohttp.ClientError as err:
            raise LagetSeConnectionError(
                f"Error fetching invitations for {team_id}: {err}"
            ) from err

        # Deduplicate
        seen = set()
        unique = []
        for inv in invitations:
            key = (inv.get("title", ""), inv.get("start_time", ""))
            if key not in seen:
                seen.add(key)
                unique.append(inv)

        return sorted(unique, key=lambda x: x.get("start_time", ""))

    def _parse_invitations_page(
        self, html: str, team_id: str
    ) -> list[dict[str, Any]]:
        """Parse kallelser (invitations) from an HTML page."""
        invitations = []
        soup = BeautifulSoup(html, "html.parser")

        # Look for invitation-specific containers
        inv_containers = (
            soup.select(".invitation-item")
            or soup.select(".kallelse-item")
            or soup.select("[class*='invitation']")
            or soup.select("[class*='kallelse']")
            or soup.select("[class*='attendance']")
            or soup.select(".activity-item")
            or soup.select("[class*='activity']")
        )

        for container in inv_containers:
            try:
                inv = self._extract_invitation_from_element(
                    container, team_id
                )
                if inv:
                    invitations.append(inv)
            except Exception as err:
                _LOGGER.debug(
                    "Error parsing invitation element: %s", err
                )

        # Fallback: table rows
        if not invitations:
            tables = soup.select("table")
            for table in tables:
                rows = table.select("tr")
                for row in rows:
                    cells = row.select("td")
                    if len(cells) >= 2:
                        inv = self._extract_invitation_from_table_row(
                            cells, team_id
                        )
                        if inv:
                            invitations.append(inv)

        return invitations

    def _extract_invitation_from_element(
        self, element: Any, team_id: str
    ) -> dict[str, Any] | None:
        """Extract invitation data from an HTML element."""
        title_el = (
            element.select_one(".title")
            or element.select_one("h3")
            or element.select_one("h4")
            or element.select_one("[class*='title']")
            or element.select_one("[class*='name']")
        )
        title = title_el.get_text(strip=True) if title_el else ""

        date_el = (
            element.select_one(".date")
            or element.select_one("[class*='date']")
            or element.select_one("time")
        )
        date_str = ""
        if date_el:
            date_str = (
                date_el.get("datetime")
                or date_el.get_text(strip=True)
            )

        location_el = (
            element.select_one(".location")
            or element.select_one("[class*='location']")
            or element.select_one("[class*='place']")
        )
        location = (
            location_el.get_text(strip=True) if location_el else ""
        )

        # Response status (my answer)
        my_response = "unanswered"
        response_el = (
            element.select_one(".my-response")
            or element.select_one("[class*='response']")
            or element.select_one("[class*='status']")
            or element.select_one("[class*='answer']")
        )
        if response_el:
            resp_text = response_el.get_text(strip=True).lower()
            if any(w in resp_text for w in ["ja", "yes", "kommer"]):
                my_response = "yes"
            elif any(w in resp_text for w in ["nej", "no", "kan inte"]):
                my_response = "no"
            elif any(w in resp_text for w in ["kanske", "maybe", "osäker"]):
                my_response = "maybe"

        # Check for active/selected CSS classes
        for cls_check in ["active", "selected", "checked"]:
            yes_el = element.select_one(
                f"[class*='yes'].{cls_check}, "
                f"[class*='ja'].{cls_check}, "
                f"[class*='attend'].{cls_check}"
            )
            if yes_el:
                my_response = "yes"
                break
            no_el = element.select_one(
                f"[class*='no'].{cls_check}, "
                f"[class*='nej'].{cls_check}, "
                f"[class*='decline'].{cls_check}"
            )
            if no_el:
                my_response = "no"
                break

        # Attendance counts
        attendees = self._extract_attendance_counts(element)

        # Deadline
        deadline_el = (
            element.select_one("[class*='deadline']")
            or element.select_one("[class*='sista']")
        )
        deadline = ""
        if deadline_el:
            deadline = (
                deadline_el.get("datetime")
                or deadline_el.get_text(strip=True)
            )

        # Description/message from leader
        desc_el = (
            element.select_one(".description")
            or element.select_one("[class*='description']")
            or element.select_one("[class*='message']")
            or element.select_one("[class*='comment']")
        )
        description = desc_el.get_text(strip=True) if desc_el else ""

        if not title and not date_str:
            return None

        start_time = self._parse_datetime(date_str) if date_str else ""

        return {
            "title": title or "Kallelse",
            "start_time": start_time,
            "end_time": "",
            "location": location,
            "my_response": my_response,
            "attendees_yes": attendees.get("yes", 0),
            "attendees_no": attendees.get("no", 0),
            "attendees_maybe": attendees.get("maybe", 0),
            "attendees_unanswered": attendees.get("unanswered", 0),
            "deadline": deadline,
            "description": description,
            "team_id": team_id,
            "is_invitation": True,
        }

    def _extract_invitation_from_table_row(
        self, cells: list, team_id: str
    ) -> dict[str, Any] | None:
        """Extract invitation from a table row."""
        texts = [c.get_text(strip=True) for c in cells]
        date_str = ""
        title = ""

        for text in texts:
            if re.search(r"\d{4}-\d{2}-\d{2}", text) or re.search(
                r"\d{1,2}\s+\w+\s+\d{4}", text
            ):
                date_str = text
            elif not title and len(text) > 2:
                title = text

        if not date_str or not title:
            return None

        return {
            "title": title,
            "start_time": self._parse_datetime(date_str),
            "end_time": "",
            "location": "",
            "my_response": "unanswered",
            "attendees_yes": 0,
            "attendees_no": 0,
            "attendees_maybe": 0,
            "attendees_unanswered": 0,
            "deadline": "",
            "description": " | ".join(texts),
            "team_id": team_id,
            "is_invitation": True,
        }

    def _extract_attendance_counts(
        self, element: Any
    ) -> dict[str, int]:
        """Extract attendance/response counts from an element."""
        counts = {"yes": 0, "no": 0, "maybe": 0, "unanswered": 0}

        # Try specific attendance count elements
        for label, keys in [
            ("yes", ["yes", "ja", "kommer", "attending", "närvarande"]),
            ("no", ["no", "nej", "kan-inte", "declined", "frånvarande"]),
            ("maybe", ["maybe", "kanske", "osäker", "tentative"]),
            ("unanswered", ["unanswered", "ej-svarat", "no-answer", "obesvarad"]),
        ]:
            for key in keys:
                el = element.select_one(
                    f"[class*='{key}'] .count, "
                    f"[class*='{key}'] .number, "
                    f"[class*='{key}'] span"
                )
                if el:
                    try:
                        text = el.get_text(strip=True)
                        num = int(re.search(r"\d+", text).group())
                        counts[label] = num
                        break
                    except (ValueError, AttributeError):
                        pass

        # Alternative: look for summary text like "12 Ja | 3 Nej | 2 Kanske"
        summary_el = (
            element.select_one("[class*='summary']")
            or element.select_one("[class*='attendance']")
            or element.select_one("[class*='response-count']")
        )
        if summary_el:
            text = summary_el.get_text(strip=True).lower()
            ja_match = re.search(r"(\d+)\s*(?:ja|yes|kommer)", text)
            nej_match = re.search(r"(\d+)\s*(?:nej|no|kan inte)", text)
            kanske_match = re.search(r"(\d+)\s*(?:kanske|maybe)", text)
            ej_match = re.search(
                r"(\d+)\s*(?:ej svarat|obesvarad|unanswered)", text
            )
            if ja_match:
                counts["yes"] = int(ja_match.group(1))
            if nej_match:
                counts["no"] = int(nej_match.group(1))
            if kanske_match:
                counts["maybe"] = int(kanske_match.group(1))
            if ej_match:
                counts["unanswered"] = int(ej_match.group(1))

        return counts

    def _normalize_invitation(
        self, data: dict, team_id: str
    ) -> dict[str, Any] | None:
        """Normalize an invitation from JSON API data."""
        title = (
            data.get("title")
            or data.get("name")
            or data.get("summary")
            or ""
        )
        start = (
            data.get("startDate")
            or data.get("start")
            or data.get("date")
            or ""
        )
        end = data.get("endDate") or data.get("end") or ""
        location = (
            data.get("location")
            or data.get("place")
            or data.get("venue")
            or ""
        )

        # Response data
        my_response = (
            data.get("myResponse")
            or data.get("response")
            or data.get("myAnswer")
            or data.get("status")
            or "unanswered"
        )
        # Normalize response
        if my_response:
            resp_lower = str(my_response).lower()
            if resp_lower in ("ja", "yes", "accepted", "attending", "1"):
                my_response = "yes"
            elif resp_lower in ("nej", "no", "declined", "2"):
                my_response = "no"
            elif resp_lower in ("kanske", "maybe", "tentative", "3"):
                my_response = "maybe"
            elif resp_lower in (
                "ej svarat",
                "unanswered",
                "none",
                "0",
                "pending",
            ):
                my_response = "unanswered"

        attendees_yes = (
            data.get("attendeesYes")
            or data.get("yesCount")
            or data.get("attending")
            or 0
        )
        attendees_no = (
            data.get("attendeesNo")
            or data.get("noCount")
            or data.get("declined")
            or 0
        )
        attendees_maybe = (
            data.get("attendeesMaybe")
            or data.get("maybeCount")
            or data.get("tentative")
            or 0
        )
        attendees_unanswered = (
            data.get("attendeesUnanswered")
            or data.get("unansweredCount")
            or data.get("noAnswer")
            or 0
        )

        deadline = (
            data.get("deadline")
            or data.get("responseDeadline")
            or data.get("lastResponseDate")
            or ""
        )

        if not title:
            return None

        return {
            "title": title,
            "start_time": str(start),
            "end_time": str(end),
            "location": str(location),
            "my_response": my_response,
            "attendees_yes": attendees_yes,
            "attendees_no": attendees_no,
            "attendees_maybe": attendees_maybe,
            "attendees_unanswered": attendees_unanswered,
            "deadline": str(deadline),
            "description": data.get("description", ""),
            "team_id": team_id,
            "is_invitation": True,
        }

    def _parse_activities_page(
        self, html: str, team_id: str
    ) -> list[dict[str, Any]]:
        """Parse activities from an HTML page."""
        activities = []
        soup = BeautifulSoup(html, "html.parser")

        # Common patterns for activity/event containers
        event_containers = (
            soup.select(".activity-item")
            or soup.select(".event-item")
            or soup.select(".calendar-item")
            or soup.select("[class*='activity']")
            or soup.select("[class*='event']")
            or soup.select("tr[class*='row']")
        )

        for container in event_containers:
            try:
                activity = self._extract_activity_from_element(
                    container, team_id
                )
                if activity:
                    activities.append(activity)
            except Exception as err:
                _LOGGER.debug(
                    "Error parsing activity element: %s", err
                )

        # Fallback: parse table-based schedules
        if not activities:
            tables = soup.select("table")
            for table in tables:
                rows = table.select("tr")
                for row in rows:
                    cells = row.select("td")
                    if len(cells) >= 2:
                        activity = self._extract_activity_from_table_row(
                            cells, team_id
                        )
                        if activity:
                            activities.append(activity)

        return activities

    def _parse_matches_page(
        self, html: str, team_id: str
    ) -> list[dict[str, Any]]:
        """Parse matches from an HTML page."""
        matches = []
        soup = BeautifulSoup(html, "html.parser")

        # Match containers
        match_containers = (
            soup.select(".match-item")
            or soup.select(".game-item")
            or soup.select("[class*='match']")
            or soup.select("[class*='game']")
        )

        for container in match_containers:
            try:
                match = self._extract_match_from_element(
                    container, team_id
                )
                if match:
                    matches.append(match)
            except Exception as err:
                _LOGGER.debug("Error parsing match element: %s", err)

        # Fallback: parse table rows
        if not matches:
            tables = soup.select("table")
            for table in tables:
                rows = table.select("tr")
                for row in rows:
                    cells = row.select("td")
                    if len(cells) >= 3:
                        match = self._extract_match_from_table_row(
                            cells, team_id
                        )
                        if match:
                            matches.append(match)

        return matches

    def _extract_activity_from_element(
        self, element: Any, team_id: str
    ) -> dict[str, Any] | None:
        """Extract activity data from an HTML element."""
        title_el = (
            element.select_one(".title")
            or element.select_one("h3")
            or element.select_one("h4")
            or element.select_one(".activity-name")
            or element.select_one("[class*='title']")
        )
        title = title_el.get_text(strip=True) if title_el else ""

        date_el = (
            element.select_one(".date")
            or element.select_one("[class*='date']")
            or element.select_one("time")
        )
        date_str = ""
        if date_el:
            date_str = (
                date_el.get("datetime")
                or date_el.get_text(strip=True)
            )

        location_el = (
            element.select_one(".location")
            or element.select_one("[class*='location']")
            or element.select_one("[class*='place']")
        )
        location = (
            location_el.get_text(strip=True) if location_el else ""
        )

        type_el = (
            element.select_one(".type")
            or element.select_one("[class*='type']")
            or element.select_one("[class*='category']")
        )
        activity_type = (
            type_el.get_text(strip=True) if type_el else "Aktivitet"
        )

        if not title and not date_str:
            return None

        start_time = self._parse_datetime(date_str) if date_str else ""

        return {
            "title": title or "Aktivitet",
            "start_time": start_time,
            "end_time": "",
            "location": location,
            "activity_type": activity_type,
            "team_id": team_id,
            "description": element.get_text(strip=True)[:200],
        }

    def _extract_activity_from_table_row(
        self, cells: list, team_id: str
    ) -> dict[str, Any] | None:
        """Extract activity from a table row."""
        texts = [c.get_text(strip=True) for c in cells]

        # Try to find date-like and title-like cells
        date_str = ""
        title = ""
        location = ""

        for text in texts:
            if re.search(r"\d{4}-\d{2}-\d{2}", text) or re.search(
                r"\d{1,2}\s+\w+\s+\d{4}", text
            ):
                date_str = text
            elif not title and len(text) > 2:
                title = text
            elif not location and len(text) > 2 and title:
                location = text

        if not date_str or not title:
            return None

        return {
            "title": title,
            "start_time": self._parse_datetime(date_str),
            "end_time": "",
            "location": location,
            "activity_type": "Aktivitet",
            "team_id": team_id,
            "description": " | ".join(texts),
        }

    def _extract_match_from_element(
        self, element: Any, team_id: str
    ) -> dict[str, Any] | None:
        """Extract match data from an HTML element."""
        teams_el = element.select("[class*='team']")
        opponent = ""
        if len(teams_el) >= 2:
            opponent = teams_el[1].get_text(strip=True)
        elif teams_el:
            opponent = teams_el[0].get_text(strip=True)

        score_el = (
            element.select_one(".score")
            or element.select_one("[class*='score']")
            or element.select_one("[class*='result']")
        )
        score = score_el.get_text(strip=True) if score_el else ""

        date_el = (
            element.select_one(".date")
            or element.select_one("[class*='date']")
            or element.select_one("time")
        )
        date_str = ""
        if date_el:
            date_str = (
                date_el.get("datetime")
                or date_el.get_text(strip=True)
            )

        location_el = (
            element.select_one(".location")
            or element.select_one("[class*='location']")
            or element.select_one("[class*='venue']")
        )
        location = (
            location_el.get_text(strip=True) if location_el else ""
        )

        if not date_str and not opponent:
            return None

        home_score = None
        away_score = None
        if score and "-" in score:
            parts = score.split("-")
            try:
                home_score = int(parts[0].strip())
                away_score = int(parts[1].strip())
            except (ValueError, IndexError):
                pass

        status = "upcoming"
        if home_score is not None:
            status = "finished"

        return {
            "title": f"Match: {opponent}" if opponent else "Match",
            "opponent": opponent,
            "start_time": self._parse_datetime(date_str) if date_str else "",
            "location": location,
            "home_score": home_score,
            "away_score": away_score,
            "status": status,
            "team_id": team_id,
        }

    def _extract_match_from_table_row(
        self, cells: list, team_id: str
    ) -> dict[str, Any] | None:
        """Extract match from a table row."""
        texts = [c.get_text(strip=True) for c in cells]

        date_str = ""
        opponent = ""
        score = ""

        for text in texts:
            if re.search(r"\d{4}-\d{2}-\d{2}", text) or re.search(
                r"\d{1,2}:\d{2}", text
            ):
                if not date_str:
                    date_str = text
            elif re.match(r"^\d+\s*-\s*\d+$", text):
                score = text
            elif len(text) > 2 and not opponent:
                opponent = text

        if not date_str:
            return None

        home_score = None
        away_score = None
        if score and "-" in score:
            parts = score.split("-")
            try:
                home_score = int(parts[0].strip())
                away_score = int(parts[1].strip())
            except (ValueError, IndexError):
                pass

        status = "upcoming" if home_score is None else "finished"

        return {
            "title": f"Match: {opponent}" if opponent else "Match",
            "opponent": opponent,
            "start_time": self._parse_datetime(date_str),
            "location": "",
            "home_score": home_score,
            "away_score": away_score,
            "status": status,
            "team_id": team_id,
        }

    def _normalize_activity(
        self, data: dict, team_id: str
    ) -> dict[str, Any] | None:
        """Normalize an activity from JSON API data."""
        title = (
            data.get("title")
            or data.get("name")
            or data.get("summary")
            or ""
        )
        start = (
            data.get("startDate")
            or data.get("start")
            or data.get("date")
            or ""
        )
        end = data.get("endDate") or data.get("end") or ""
        location = (
            data.get("location")
            or data.get("place")
            or data.get("venue")
            or ""
        )
        activity_type = (
            data.get("type")
            or data.get("activityType")
            or data.get("category")
            or "Aktivitet"
        )

        if not title:
            return None

        return {
            "title": title,
            "start_time": str(start),
            "end_time": str(end),
            "location": str(location),
            "activity_type": str(activity_type),
            "team_id": team_id,
            "description": data.get("description", ""),
            "attendees_yes": data.get("attendeesYes", 0),
            "attendees_no": data.get("attendeesNo", 0),
            "attendees_maybe": data.get("attendeesMaybe", 0),
        }

    def _normalize_match(
        self, data: dict, team_id: str
    ) -> dict[str, Any] | None:
        """Normalize a match from JSON API data."""
        opponent = (
            data.get("opponent")
            or data.get("awayTeam")
            or data.get("opponentName")
            or ""
        )
        start = (
            data.get("startDate")
            or data.get("date")
            or data.get("start")
            or ""
        )
        location = (
            data.get("location")
            or data.get("venue")
            or data.get("place")
            or ""
        )

        home_score = data.get("homeScore") or data.get("homeGoals")
        away_score = data.get("awayScore") or data.get("awayGoals")

        status = data.get("status", "upcoming")
        if home_score is not None and away_score is not None:
            status = "finished"

        return {
            "title": f"Match: {opponent}" if opponent else "Match",
            "opponent": str(opponent),
            "start_time": str(start),
            "location": str(location),
            "home_score": home_score,
            "away_score": away_score,
            "status": status,
            "team_id": team_id,
        }

    def _parse_datetime(self, date_str: str) -> str:
        """Parse various date formats to ISO format string."""
        if not date_str:
            return ""

        # Already ISO format
        if re.match(r"\d{4}-\d{2}-\d{2}T", date_str):
            return date_str

        # Swedish date formats
        swedish_months = {
            "januari": "01",
            "februari": "02",
            "mars": "03",
            "april": "04",
            "maj": "05",
            "juni": "06",
            "juli": "07",
            "augusti": "08",
            "september": "09",
            "oktober": "10",
            "november": "11",
            "december": "12",
            "jan": "01",
            "feb": "02",
            "mar": "03",
            "apr": "04",
            "jun": "06",
            "jul": "07",
            "aug": "08",
            "sep": "09",
            "okt": "10",
            "nov": "11",
            "dec": "12",
        }

        formats = [
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y",
            "%d %b %Y %H:%M",
            "%d %b %Y",
        ]

        # Replace Swedish month names
        normalized = date_str.lower().strip()
        for sv_month, num in swedish_months.items():
            if sv_month in normalized:
                normalized = normalized.replace(sv_month, num)

        for fmt in formats:
            try:
                dt = datetime.strptime(normalized, fmt)
                return dt.isoformat()
            except ValueError:
                continue

        # Last resort: return as-is
        return date_str
