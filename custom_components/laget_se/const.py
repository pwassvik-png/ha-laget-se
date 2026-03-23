"""Constants for the laget.se integration."""

DOMAIN = "laget_se"

# Configuration keys
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_TEAM_IDS = "team_ids"

# API URLs
BASE_URL = "https://www.laget.se"
API_URL = "https://api.laget.se"
LOGIN_URL = f"{BASE_URL}/login"

# Update intervals (seconds)
DEFAULT_SCAN_INTERVAL = 900  # 15 minutes

# Platforms
PLATFORMS = ["sensor", "binary_sensor", "calendar"]

# Attributes
ATTR_TEAM_NAME = "team_name"
ATTR_TEAM_URL = "team_url"
ATTR_ACTIVITY_TYPE = "activity_type"
ATTR_LOCATION = "location"
ATTR_START_TIME = "start_time"
ATTR_END_TIME = "end_time"
ATTR_DESCRIPTION = "description"
ATTR_ATTENDEES_YES = "attendees_yes"
ATTR_ATTENDEES_NO = "attendees_no"
ATTR_ATTENDEES_MAYBE = "attendees_maybe"
ATTR_OPPONENT = "opponent"
ATTR_HOME_SCORE = "home_score"
ATTR_AWAY_SCORE = "away_score"
ATTR_MATCH_STATUS = "match_status"
ATTR_MY_RESPONSE = "my_response"
ATTR_DEADLINE = "deadline"
ATTR_ATTENDEES_UNANSWERED = "attendees_unanswered"
ATTR_IS_INVITATION = "is_invitation"
