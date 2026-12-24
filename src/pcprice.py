"""pcprice.watch: what used PC parts sell for on eBay (#149, researched in #144).

pcprice.watch publishes the median and p25-p75 of eBay **sold** prices, over 30 and
90 days, for about 250 tracked models: recent GPUs and CPUs, motherboards by chipset,
RAM by generation and size, a few PSUs and monitors. It is reached through a public
JSON-RPC (MCP "streamable HTTP") endpoint that needs no key, and the data is licensed
CC BY-NC 4.0: free for a non-commercial site like this one, as long as every value
shown credits it with a visible, clickable link (ATTRIBUTION, and the model's page).

A PC part is linked to a model by the owner picking it, never by matching names: "RTX
3080" covers the 10 GB and 12 GB cards, and free-text part names are messy. Prices are
in EUR, so they are converted at the ECB's daily reference rate; the rate is stored
with each price so a converted number can be traced.

These are market estimates for a model, not a valuation of the owner's card, so they
are shown on the part and in its build's sum but never added to the hardware total or
the value history (hardware.py keeps every PC part out of both).
"""

from __future__ import annotations

import json
import logging
import re
import time
from urllib.parse import urlsplit, urlunsplit

import requests

from constants import BOT_UA, HTTP_TIMEOUT
from ratelimiter import RateLimiter

log = logging.getLogger("gamedex.pcprice")

ENDPOINT = "https://www.pcprice.watch/check/mcp"
SITE = "https://www.pcprice.watch/"
ATTRIBUTION = "Price data: pcprice.watch (CC BY-NC 4.0)"
_ECB = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"

# The part kinds (hardware.PART_KINDS) the catalogue covers, and its part types for each.
PART_TYPES = {
    "cpu": ("CPU",), "gpu": ("GPU", "AIGPU"), "motherboard": ("MOTHERBOARD",),
    "ram": ("RAM",), "psu": ("PSU",), "monitor": ("MONITOR",),
}
# Fewer 30-day sales than this and the 90-day figure is used instead.
MIN_SALES = 5
MARKET = "US"

_MODEL_ID = re.compile(r"^[a-z0-9_]{1,64}$")


def model_record(m) -> dict | None:
    """One tracked model as stored: {id, name, partType}, or None if it isn't one."""
    if not isinstance(m, dict):
        return None
    mid, name, ptype = m.get("id"), m.get("name"), m.get("part_type")
    if not (isinstance(mid, str) and _MODEL_ID.match(mid) and isinstance(name, str) and name.strip()
            and isinstance(ptype, str) and ptype):
        return None
    return {"id": mid, "name": name.strip()[:200], "partType": ptype[:40]}


def page_url(url) -> str | None:
    """The model's page on pcprice.watch without tracking parameters, or None if the
    link points anywhere else."""
    if not isinstance(url, str):
        return None
    p = urlsplit(url)
    if p.scheme != "https" or p.netloc != "www.pcprice.watch":
        return None
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def price_record(d, usd_per_eur: float) -> dict | None:
    """A get_used_price answer as the prices stored on a part, in USD. The 30-day used
    figure, or the 90-day one when 30 days has fewer than MIN_SALES sales; None when
    neither has a median (too few sales to say)."""
    if not isinstance(d, dict) or not usd_per_eur:
        return None
    for window, key in ((30, "used_30d"), (90, "used_90d")):
        w = d.get(key) or {}
        sales = w.get("sales") if isinstance(w.get("sales"), int) else 0
        median = _num(w.get("median_eur"))
        if median is None or sales < (MIN_SALES if window == 30 else 1):
            continue
        usd = lambda eur: round(eur * usd_per_eur, 2) if eur is not None else None
        p25, p75 = _num(w.get("p25_eur")), _num(w.get("p75_eur"))
        return {
            "window": window, "sales": sales, "market": MARKET,
            "median": usd(median), "p25": usd(p25), "p75": usd(p75),
            "medianEur": median, "p25Eur": p25, "p75Eur": p75, "usdPerEur": usd_per_eur,
            "asOf": d.get("data_as_of") if isinstance(d.get("data_as_of"), str) else None,
            "url": page_url(d.get("page_url")),
        }
    return None


def parse_ecb(xml: str) -> float | None:
    """US dollars per euro from the ECB's daily reference rates."""
    m = re.search(r"currency=['\"]USD['\"]\s+rate=['\"]([0-9.]+)['\"]", xml or "")
    rate = float(m.group(1)) if m else None
    return rate if rate and 0.2 < rate < 5 else None


class PcPriceError(Exception):
    """pcprice.watch answered, but with an error (an unknown model, say)."""


class PcPriceClient:
    def __init__(self, session=None):
        self._http = session or requests.Session()
        # Nothing published; a few dozen calls a week, one every 3 seconds at most.
        self._limiter = RateLimiter(1 / 3)
        self._fx = None          # (rate, fetched at)
        self._id = 0

    def _call(self, tool: str, arguments: dict) -> dict:
        self._limiter.wait()
        self._id += 1
        r = self._http.post(ENDPOINT, timeout=HTTP_TIMEOUT, headers={
            "User-Agent": BOT_UA, "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream"},
            json={"jsonrpc": "2.0", "id": self._id, "method": "tools/call",
                  "params": {"name": tool, "arguments": arguments}})
        r.raise_for_status()
        body = r.text
        if "text/event-stream" in r.headers.get("content-type", ""):
            # A streamed answer: the JSON-RPC message is the last data line.
            body = [ln[5:].strip() for ln in body.splitlines() if ln.startswith("data:")][-1]
        msg = json.loads(body)
        if "error" in msg:
            raise PcPriceError(str(msg["error"].get("message", msg["error"]))[:200])
        res = msg.get("result") or {}
        text = next((c.get("text") for c in res.get("content") or [] if c.get("type") == "text"), "")
        if res.get("isError"):
            raise PcPriceError((text or "pcprice.watch error")[:200])
        data = res.get("structuredContent")
        if not isinstance(data, dict):
            data = json.loads(text)
        return data

    def models(self) -> list[dict]:
        """Every tracked model, as model_record()s."""
        data = self._call("list_tracked_models", {})
        return [m for m in map(model_record, data.get("models") or []) if m]

    def usd_per_eur(self) -> float:
        """Today's ECB rate, fetched at most every 12 hours."""
        if self._fx and time.monotonic() - self._fx[1] < 12 * 3600:
            return self._fx[0]
        r = self._http.get(_ECB, timeout=HTTP_TIMEOUT, headers={"User-Agent": BOT_UA})
        r.raise_for_status()
        rate = parse_ecb(r.text)
        if rate is None:
            raise PcPriceError("no USD rate in the ECB feed")
        self._fx = (rate, time.monotonic())
        return rate

    def price(self, model_id: str) -> dict | None:
        """The stored prices for a model in the US market, or None if it has too few
        sales. Raises when either service can't be reached or the model is unknown."""
        if not _MODEL_ID.match(model_id or ""):
            raise PcPriceError("not a model id")
        rate = self.usd_per_eur()
        return price_record(self._call("get_used_price", {"model": model_id, "country": MARKET}), rate)
