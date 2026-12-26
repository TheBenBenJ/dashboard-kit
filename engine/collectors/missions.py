#!/usr/bin/env python3
"""Freelance missions without AI: Free-Work offers (the site's public API) under 30 days old, freelance only.

Offers are ranked for the keywords of the profile: 100 % remote first, then the owner's city and its department, then
the region, with a bonus for what fits the profile (`config/owner.json`).
Writes missions.json; started by refresh.py every two hours.
"""

from __future__ import annotations

import datetime
import html
import http.client
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.owner import owner  # noqa: E402
from core.paths import cache_path, config_path, store_path  # noqa: E402

CONFIG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
ISO_DATE_CHARS = 10  # YYYY-MM-DD
ISO_SECONDS_CHARS = 19  # YYYY-MM-DDTHH:MM:SS
LATIN1_MAX_CODE = 255  # publication dates are ASCII: 255 - code reverses their order
MISSIONS_CONFIG = CONFIG.get("missions", {})
API_URL = "https://www.free-work.com/api/job_postings"
KEYWORDS = MISSIONS_CONFIG.get("mots_cles", ["php", "symfony", "laravel"])  # emptied by hand: nothing to look for
MAX_OFFERS_KEPT = MISSIONS_CONFIG.get("plafond", 8)
REMOTE_LABELS: dict[Any, str] = {"full": "100 % télétravail", "partial": "télétravail partiel", "none": "sur site"}
DURATION_UNITS: dict[Any, str] = {"month": "mois", "day": "jours", "year": "ans"}
MAX_AGE_DAYS = 30
PAGE_SIZE = 50  # the API ranks by relevance, not by date: every page is read (about a hundred offers per keyword)
MAX_PAGES = 5
API_TIMEOUT_SECONDS = 25
MIN_SCORE_KEPT = 1.5
SCORE_REMOTE_FULL = 3.0
SCORE_CITY_AREA = 2.0
SCORE_REGION = 1.5
SCORE_PROFILE_MATCH = 0.5
SCORE_FOREIGN_ON_SITE = -5.0
HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh) Dashboard perso"}
REMOTE_FULL_LABEL = REMOTE_LABELS["full"]
ERROR_TEXT_MAX_CHARS = 160
_NETWORK_ERRORS = (OSError, urllib.error.URLError, http.client.HTTPException, ValueError)
_MAIN_ERRORS = (*_NETWORK_ERRORS, KeyError, TypeError, RuntimeError)

# Company logos: local files (logos-entreprises/, served by server.py, never loaded from a third-party site by the
# page). Order: the domain from the table entreprises-logos.json (name -> domain, written by the owner or the routine)
# through Google's icon, then the logo Free-Work gives for the company; with none the page keeps the initial. A company
# without logo is only asked again after seven days.
LOGOS_DIR = cache_path("logos-entreprises", ensure=True)
LOGO_MAX_BYTES = 150_000
LOGO_MIN_BYTES = 200
LOGO_TIMEOUT_SECONDS = 15
LOGO_RETRY_DAYS = 7
LOGO_KEY_MAX_CHARS = 60
LOGO_MAGIC_TYPES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"))
DOMAIN_PATTERN = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")
FAVICON_URL = "https://www.google.com/s2/favicons?sz=128&domain="


@dataclass(slots=True)
class MissionRow:
    """One offer as the Missions tab reads it; `to_dict` writes the French wire keys of missions.json."""

    offer_id: int
    title: str
    company: str
    place: str
    remote: str
    daily_rate: str
    daily_rate_min: int | None
    daily_rate_max: int | None
    duration: str
    published_on: str
    score: float
    logo: str | None
    link: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys read by the front."""
        return {
            "id": self.offer_id,
            "titre": self.title,
            "entreprise": self.company,
            "lieu": self.place,
            "teletravail": self.remote,
            "tjm": self.daily_rate,
            "tjm_min": self.daily_rate_min,
            "tjm_max": self.daily_rate_max,
            "duree": self.duration,
            "publie_le": self.published_on,
            "note": self.score,
            "logo": self.logo,
            "lien": self.link,
        }


def _emit(*parts: object) -> None:
    """Write a line on stdout: refresh.py parses it and the journal shows it."""
    sys.stdout.write(" ".join(str(part) for part in parts) + "\n")


def fetch_page(params: dict[str, Any]) -> list[dict[str, Any]]:
    """One page of the Free-Work API (a JSON list of offers)."""
    url = API_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={**HTTP_HEADERS, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=API_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def offer_location(offer: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The place to display (locality, else county, else region) and the raw location dict."""
    raw_location = offer.get("location")
    location: dict[str, Any] = raw_location if isinstance(raw_location, dict) else {}
    place = location.get("locality") or location.get("adminLevel2") or location.get("adminLevel1") or ""
    return place, location


def fits_profile(title: str) -> bool:
    """Whether a title holds one of the words the owner told as their profile's, as a whole word."""
    words = "|".join(re.escape(word) for word in owner().job_words)
    return bool(words) and re.search(rf"\b(?:{words})\b", title, re.I) is not None


def score_offer(offer: dict[str, Any]) -> float:
    """Ranking score: remote and nearby first, a bonus for the profile, a penalty for on-site abroad."""
    _, location = offer_location(offer)
    text = " ".join(str(location.get(key) or "") for key in ("locality", "adminLevel2", "adminLevel1")).lower()
    country = (location.get("countryCode") or "FR").upper()
    is_remote = offer.get("remoteMode") == "full"
    score = 0.0
    if is_remote:
        score += SCORE_REMOTE_FULL
    region = owner().region.lower()
    if owner().lives_near(text):
        score += SCORE_CITY_AREA
    elif region and region in text:
        score += SCORE_REGION
    if fits_profile(offer.get("title", "")):
        score += SCORE_PROFILE_MATCH
    if country != "FR" and not is_remote:
        score += SCORE_FOREIGN_ON_SITE
    return score


def company_key(name: str | None) -> str:
    """File-name key of a company: lower-case ASCII words joined by dashes."""
    ascii_name = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")[:LOGO_KEY_MAX_CHARS]


def download_logo(url: str) -> tuple[bytes | None, str | None]:
    """The logo bytes and extension, or (None, None) when the download fails or is not a PNG/JPEG of sane size."""
    try:
        request = urllib.request.Request(url, headers=HTTP_HEADERS)
        with urllib.request.urlopen(request, timeout=LOGO_TIMEOUT_SECONDS) as response:
            body = response.read(LOGO_MAX_BYTES + 1)
    except _NETWORK_ERRORS:
        return None, None
    if len(body) > LOGO_MAX_BYTES or len(body) < LOGO_MIN_BYTES:
        return None, None
    return next(((body, ext) for magic, ext in LOGO_MAGIC_TYPES if body.startswith(magic)), (None, None))


def company_logo(company: dict[str, Any] | None, domains: dict[str, str], refused: dict[str, str]) -> str | None:
    """Served path (/company-logos/<key>.<ext>) of a company's logo, or None; records refusals in `refused`."""
    name = (company or {}).get("name") or ""
    key = company_key(name)
    if not key:
        return None
    for cached in LOGOS_DIR.glob(key + ".*"):
        return f"/company-logos/{cached.name}"
    last_refusal = datetime.date.fromisoformat(refused.get(key, "2000-01-01"))
    if (datetime.date.today() - last_refusal).days < LOGO_RETRY_DAYS:
        return None
    sources: list[Any] = []
    domain = domains.get(name.lower().strip())
    if domain and DOMAIN_PATTERN.fullmatch(domain):
        sources.append(FAVICON_URL + domain)
    sources.append(((company or {}).get("logo") or {}).get("medium"))
    for url in filter(None, sources):
        body, extension = download_logo(url)
        if body:
            LOGOS_DIR.mkdir(parents=True, exist_ok=True)
            (LOGOS_DIR / f"{key}.{extension}").write_bytes(body)
            return f"/company-logos/{key}.{extension}"
    refused[key] = datetime.date.today().isoformat()
    return None


def collect_offers() -> dict[Any, dict[str, Any]]:
    """Recent freelance offers of every keyword, by id; a failing page is reported and counts as empty."""
    limit = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=MAX_AGE_DAYS)).isoformat()
    seen: dict[Any, dict[str, Any]] = {}
    for keyword in KEYWORDS:
        for page in range(1, MAX_PAGES + 1):
            params = {"page": page, "itemsPerPage": PAGE_SIZE, "searchKeywords": keyword, "contracts": "contractor"}
            try:
                batch = fetch_page(params)
            except _NETWORK_ERRORS as error:
                _emit(f"missions : échec {keyword} p{page} : {error}")
                batch = []
            for offer in batch:
                if (
                    isinstance(offer, dict)
                    and offer.get("id")
                    and (offer.get("publishedAt") or "") >= limit[:ISO_SECONDS_CHARS]
                    and "contractor" in (offer.get("contracts") or [])
                ):
                    seen[offer["id"]] = offer
            if len(batch) < PAGE_SIZE:
                break
    return seen


def select_offers(seen: dict[Any, dict[str, Any]]) -> list[dict[str, Any]]:
    """Offers worth showing: best score first, the most recent first among equals, capped."""
    kept = [offer for offer in seen.values() if score_offer(offer) >= MIN_SCORE_KEPT]

    def sort_key(offer: dict[str, Any]) -> tuple[float, str]:
        """Sort key putting the newest publication first."""
        newest_first = "".join(chr(LATIN1_MAX_CODE - ord(char)) for char in (offer.get("publishedAt") or ""))
        return -score_offer(offer), newest_first

    return sorted(kept, key=sort_key)[:MAX_OFFERS_KEPT]


def read_json_or(path: Path, default: Any) -> Any:
    """A JSON file, or `default` when it is missing or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def format_daily_rate(offer: dict[str, Any]) -> str:
    """Format the daily rate range of an offer for display."""
    low, high = offer.get("minDailySalary"), offer.get("maxDailySalary")
    if low and high and low != high:
        return f"{low} à {high} €/j"
    if high or low:
        return f"{high or low} €/j"
    return "TJM non précisé"


def format_duration(offer: dict[str, Any]) -> str:
    """Format the mission duration of an offer for display."""
    if not offer.get("durationValue"):
        return "durée non précisée"
    unit = DURATION_UNITS.get(offer.get("durationPeriod"), "")
    return f"{offer['durationValue']} {unit}".strip()


def build_row(offer: dict[str, Any], domains: dict[str, str], refused: dict[str, str]) -> MissionRow:
    """The displayed row of one offer (downloads its company logo when it has none yet)."""
    place, _ = offer_location(offer)
    job = (offer.get("job") or {}).get("nameForUserSlug") or "developpeur"
    return MissionRow(
        offer_id=offer["id"],
        title=html.unescape(offer.get("title", "")).strip(),
        company=(offer.get("company") or {}).get("name") or "entreprise non précisée",
        place=place or "lieu non précisé",
        remote=REMOTE_LABELS.get(offer.get("remoteMode"), "télétravail non précisé"),
        daily_rate=format_daily_rate(offer),
        daily_rate_min=offer.get("minDailySalary"),
        daily_rate_max=offer.get("maxDailySalary"),
        duration=format_duration(offer),
        published_on=(offer.get("publishedAt") or "")[:ISO_DATE_CHARS],
        score=score_offer(offer),
        logo=company_logo(offer.get("company"), domains, refused),
        link=f"https://www.free-work.com/fr/tech-it/{job}/job-mission/{offer.get('slug')}",
    )


def load_logo_domains() -> dict[str, str]:
    """Company name (lower case) -> website domain from config/entreprises-logos.json (keys starting with _ skipped)."""
    table = read_json_or(config_path("entreprises-logos.json"), {})
    return {key.lower().strip(): value for key, value in table.items() if not key.startswith("_")}


def main() -> int:
    """Entry point: fetch, rank, write missions.json and print the summary line parsed by refresh.py."""
    if not KEYWORDS:
        _emit("missions : aucun mot clé dans les réglages, rien à chercher")
        return 0
    seen = collect_offers()
    selected = select_offers(seen)
    LOGOS_DIR.mkdir(parents=True, exist_ok=True)
    domains = load_logo_domains()
    refused_file = cache_path("logos-entreprises-refus.json", ensure=True)
    refused = read_json_or(refused_file, {})
    rows = [build_row(offer, domains, refused) for offer in selected]
    refused_file.write_text(json.dumps(refused, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    payload = {
        "releve_a": datetime.datetime.now().isoformat(timespec="minutes"),
        "source": "Free-Work (API publique), offres freelance de moins de 30 jours",
        "mots_cles": KEYWORDS,
        "lues": len(seen),
        "offres": [row.to_dict() for row in rows],
    }
    store_path("missions.json", ensure=True).write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    remote_count = sum(1 for row in rows if row.remote == REMOTE_FULL_LABEL)
    _emit(
        f"missions : {len(seen)} offres freelance lues sur 30 jours, "
        f"{len(rows)} retenues ({remote_count} en 100 % télétravail)"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except _MAIN_ERRORS as error:
        _emit(f"missions : échec {type(error).__name__} {str(error)[:ERROR_TEXT_MAX_CHARS]}")
        sys.exit(1)
