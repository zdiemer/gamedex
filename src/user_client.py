"""The shared shape of the platform-account clients (steam/psn/xbox/epic/gog/itch/nintendo).

platform_sync.PlatformSync drives every linked account through the same duck
type: validate, fetch_library, fetch_achievements, fetch_screenshots,
fetch_wishlist, fetch_reviews and download. Most platforms expose only some of
those, so the stages a platform has no API for answer "nothing" here and a
client overrides only what it really fetches.

Deliberately NOT defined here, because the engine probes for them and a
default would change behaviour for the clients that leave them out:

  * ach_per_sync / hot_drain — read with getattr() and an engine default
    (ACH_BACKFILL_PER_SYNC, hot); Steam and PSN rely on those defaults.
  * account_name — the display-name backfill runs only when hasattr() says the
    client can do it; Steam has no such call.

Helpers for the parts that really are shared: the rate-limited JSON call, and
the OAuth access-token cache kept on the credentials dict (the engine persists
that dict after every pass, so the key names are part of the stored data).
"""

from __future__ import annotations

import time

import requests

from constants import HTTP_TIMEOUT
from ratelimiter import RateLimiter

# Screenshots and captures are full-size images, often several MB from a slow
# CDN, so their downloads get longer than an API call.
DOWNLOAD_TIMEOUT = 60


class BaseUserClient:
    """Base for one platform account client.

    `rate` is requests per second for the platform's RateLimiter; it may be
    fractional (1 / 26 keeps OpenXBL under its hourly ceiling).
    """

    name: str
    # The UA download() sends, for CDNs that want the platform's own client.
    # None sends requests' default, as most platforms' CDNs accept.
    download_user_agent: str | None = None

    def __init__(self, rate: float):
        self._limiter = RateLimiter(rate)

    # ---- shared request shape ----------------------------------------------------
    def _check_response(self, r: requests.Response) -> None:
        """Hook run before raise_for_status (e.g. to name a platform's 429)."""

    def _request_json(self, method: str, url: str, *, timeout=HTTP_TIMEOUT, **kwargs):
        """One rate-limited call: wait for a slot, raise on an HTTP error, parse JSON."""
        self._limiter.wait()
        r = requests.request(method, url, timeout=timeout, **kwargs)
        self._check_response(r)
        r.raise_for_status()
        return r.json()

    # ---- OAuth token cache on the credentials dict -------------------------------
    @staticmethod
    def _cached_token(creds: dict, key: str = "accessToken",
                      expires_key: str = "accessExpires") -> str | None:
        """The cached access token while it has more than a minute left, else None."""
        if creds.get(key) and time.time() < (creds.get(expires_key) or 0) - 60:
            return creds[key]
        return None

    @staticmethod
    def _store_token(creds: dict, j: dict) -> None:
        """Write an OAuth token response back onto `creds`. A refresh that returns
        no new refresh token keeps the old one."""
        creds["accessToken"] = j["access_token"]
        creds["refreshToken"] = j.get("refresh_token") or creds.get("refreshToken")
        creds["accessExpires"] = time.time() + int(j.get("expires_in") or 3600)

    # ---- stages a platform may not have --------------------------------------------
    def fetch_achievements(self, creds, app_id):
        """None means "this game has no achievements"; the engine records that."""
        return None

    def fetch_screenshots(self, creds, cursor):
        return [], cursor

    def fetch_wishlist(self, creds):
        return []

    def fetch_reviews(self, creds):
        return []

    # ---- bytes -----------------------------------------------------------------------
    def download(self, url: str) -> bytes:
        self._limiter.wait()
        headers = {"User-Agent": self.download_user_agent} if self.download_user_agent else None
        r = requests.get(url, headers=headers, timeout=DOWNLOAD_TIMEOUT)
        r.raise_for_status()
        return r.content
