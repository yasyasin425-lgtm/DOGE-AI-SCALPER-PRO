import time
import threading
import requests

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


BASE_URL = "https://data-api.binance.vision"

LOCK = threading.Lock()

BLOCKED_UNTIL = 0.0

DEFAULT_BAN_WAIT = 3600
DEFAULT_RATE_WAIT = 120

SESSION = requests.Session()


class MarketCooldownError(RuntimeError):
    pass


def retry_after_seconds(response, default):

    value = response.headers.get("Retry-After")

    if not value:
        return default

    try:
        return max(1, float(value))

    except (ValueError, TypeError):

        try:
            retry_date = parsedate_to_datetime(value)

            seconds = (
                retry_date
                - datetime.now(timezone.utc)
            ).total_seconds()

            return max(1, seconds)

        except Exception:
            return default


def remaining_wait():

    return max(
        0,
        BLOCKED_UNTIL - time.monotonic()
    )


def market_get(path, params=None, timeout=15):

    global BLOCKED_UNTIL

    with LOCK:

        wait = remaining_wait()

        if wait > 0:

            raise MarketCooldownError(
                f"Market cooldown: {wait:.0f}s"
            )

        response = SESSION.get(
            BASE_URL + path,
            params=params,
            timeout=timeout,
            allow_redirects=False,
        )

        status = response.status_code

        if status in (418, 429):

            default = (
                DEFAULT_BAN_WAIT
                if status == 418
                else DEFAULT_RATE_WAIT
            )

            delay = retry_after_seconds(
                response,
                default
            )

            BLOCKED_UNTIL = (
                time.monotonic() + delay
            )

            print(
                f"BINANCE HTTP {status}",
                flush=True
            )

            print(
                f"COOLDOWN: {delay:.0f} seconds",
                flush=True
            )

            raise MarketCooldownError(
                f"HTTP {status}: requests paused"
            )

        if status != 200:

            raise RuntimeError(
                f"Binance HTTP {status}"
            )

        return response.json()


def connection_status():

    with LOCK:

        wait = remaining_wait()

        return {
            "provider": "Binance",
            "blocked": wait > 0,
            "remaining_seconds": round(wait),
        }
