"""Thresholds, delays, caps and league names of the daily brief (units in the names)."""

from __future__ import annotations

from core.owner import owner

MODEL_TIME_MARGIN_S = 15  # a new model call needs at least this much budget left
DEFAULT_BUDGET_S = 240
LOCK_WAIT_S = 360
LOCK_POLL_S = 2
GMAIL_FRESH_HOURS = 3
SECONDS_PER_HOUR = 3600
SECONDS_PER_MINUTE = 60
TRIAGE_VERSION = 5  # bump when the triage prompt changes: mails are then triaged again
TEXT_VERSION = 4  # same for the reading prompts: cached daily texts are no longer reused
READING_MAX_TOKENS = 700
READING_TIMEOUT_S = 120
READING_ATTEMPTS = 2
TRIAGE_MAX_TOKENS = 350
TRIAGE_TIMEOUT_S = 60
TRIAGE_BODY_CHARS = 400
TRIAGE_RULE_BODY_CHARS = 300
TRIAGE_SHORT_BODY_CHARS = 160
BANK_WINDOW_HOURS = 24
MAIL_DEFAULT_WINDOW_DAYS = 3
HANDLED_DEFAULT_DAYS = 21
REMINDER_SILENCE_DEFAULT_DAYS = 2
DEFAULT_MAIL_CAP = 8
MAX_PURCHASE_ITEMS = 2
SERIES_GAP_DAYS = 4
SERIES_CERTAIN_START_DAYS = 2
SERIES_RETENTION_DAYS = 30
ITEM_TITLE_MAX_CHARS = 70
OTHER_TITLES_SHOWN = 3
PAYMENT_HORIZON_DAYS = 15
MAX_EVENTS_SHOWN = 2
URGENT_PAYMENT_DAYS = 3
MAX_TILES = 5
DEFAULT_MARKET_ALERT_PCT = 4
RAIN_THRESHOLD_PCT = 40
DRY_RAIN_PCT = 30
RAIN_HOURS = (7, 21)  # daytime window considered for rain, inclusive
MAX_FOOTBALL_ARTICLES = 5
ARTICLE_SUMMARY_CHARS = 220
TEAM_SCORE_WEIGHT = 3
MIN_TEAM_WORD_CHARS = 4
MAX_HEADLINES_DEFAULT = 5
MATCH_NEXT_DAY_CUTOFF_HOUR = 15
MAX_ANALYSIS_KEYS = 4
MAX_RIVAL_ABSENTEES = 5
MAX_PRESS_ARTICLES = 4
NOON_HOUR, EVENING_HOUR = 12, 18  # rain wording: morning before noon, afternoon until 18:00, then evening
EVENT_TITLE_CHARS = 40
ISO_DATE_CHARS = 10  # YYYY-MM-DD
ISO_MINUTE_CHARS = 16  # YYYY-MM-DDTHH:MM
CLOCK_START, CLOCK_END = 11, 16  # HH:MM inside an ISO timestamp
TIME_TEXT_CHARS = 5  # HH:MM
TITLE_MAX_WORDS = 16  # generated reading: words allowed in the title ...
POINT_TITLE_MAX_WORDS = 6  # ... in a point title ...
POINT_TEXT_MAX_WORDS = 20  # ... and in a point text
READING_MAX_POINTS = 4
MAX_PROBLEMS_FED_BACK = 6  # problems of a refused reading repeated to the model on the retry
QUOTED_TEXT_CHARS = 60  # excerpt of a refused text quoted in a problem message
MIN_GOOD_POINTS = 2  # a partly valid reading is kept when at least this many points are correct
SENDER_SLUG_CHARS = 3
ACTION_REFRESH_MIN = 20  # minutes between two model readings of the mail block
NEWS_REFRESH_MIN = 120  # ... of the news block
SPORTS_REFRESH_MIN = 60  # ... of the sports block
NEWS_TITLE_SLUG_CHARS = 40
NEWS_TOPIC_MIN_WORD_CHARS = 4  # shorter words do not identify a news topic
ARTICLE_TOPIC_SLUG_CHARS = 80
ARTICLE_DUPLICATE_SLUG_CHARS = 5
PRESS_EXCERPT_CHARS = 500
CLUB_TEAM_ID = owner().club.team_id
LEAGUE_NAMES = {
    "uefa.europa": "Ligue Europa",
    "uefa.champions": "Ligue des champions",
    "uefa.europa.conf": "Ligue Conférence",
    "fra.coupe_de_france": "Coupe de France",
    "fra.1": "Ligue 1",
    "fra.2": "Ligue 2",
}
FRENCH_LEAGUES = ("fra.1", "fra.2")  # read from the LFP, not from the line-ups
CUP_LEAGUE_NAMES = {key: value for key, value in LEAGUE_NAMES.items() if key not in FRENCH_LEAGUES}
