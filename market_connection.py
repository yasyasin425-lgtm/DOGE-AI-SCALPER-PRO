"""
DOGE AI SCALPER PRO
Market Connection V2.0
Persistent Market Protection
PAPER TRADING ONLY
"""

import time
import math
import threading
import requests

from uuid import uuid4
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from storage import request_db

from market_safety import (
    load_market_safety,
    verify_market_access,
    register_market_block,
)


# =====================================
# CONFIGURATION
# =====================================

BASE_URL = "https://data-api.binance.vision"

LOCK = threading.Lock()

BLOCKED_UNTIL = 0.0

LOCAL_HALT = False

DEFAULT_BAN_WAIT = 3600

DEFAULT_RATE_WAIT = 120

SESSION = requests.Session()

ALLOWED_PATHS = {
    "/api/v3/klines",
    "/api/v3/ticker/bookTicker",
}


class MarketCooldownError(RuntimeError):
    pass


# =====================================
# COOLDOWN CALCULATION
# =====================================

def retry_after_seconds(response, default):

    delays = [1.0]

    known_deadline = False

    value = response.headers.get("Retry-After")

    if value:

        try:

            seconds = float(value)

            if math.isfinite(seconds):

                delays.append(seconds)

                known_deadline = True

        except (ValueError, TypeError):

            try:

                retry_date = parsedate_to_datetime(
                    value
                )

                seconds = (
                    retry_date
                    - datetime.now(timezone.utc)
                ).total_seconds()

                delays.append(seconds)

                known_deadline = True

            except Exception:

                pass

    # Binance may include an IP ban
    # deadline in its response body.

    try:

        import re

        data = response.json()

        if isinstance(data, dict):

            message = str(
                data.get("msg", "")
            )

            match = re.search(
                r"banned until\s+(\d{13})",
                message,
                re.IGNORECASE,
            )

            if match:

                deadline = (
                    int(match.group(1)) / 1000
                )

                seconds = deadline - time.time()

                delays.append(seconds)

                known_deadline = True

    except Exception:

        pass

    if not known_deadline:

        delays.append(default)

    return max(delays)


def remaining_wait():

    return max(
        0,
        BLOCKED_UNTIL - time.monotonic(),
    )


# =====================================
# PERSISTENT REQUEST LOCK
# =====================================

def acquire_request(token):

    try:

        verify_market_access()

        result = request_db(
            "POST",
            "rpc/acquire_market_request",
            payload={
                "p_token": token,
            },
        )

    except Exception as error:

        raise MarketCooldownError(
            "Persistent safety unavailable."
        ) from error

    if result is not True:

        raise MarketCooldownError(
            "Persistent request lock denied."
        )


def release_request(token):

    try:

        result = request_db(
            "POST",
            "rpc/release_market_request",
            payload={
                "p_token": token,
            },
        )

    except Exception as error:

        raise MarketCooldownError(
            "Request release not confirmed."
        ) from error

    if result is not True:

        raise MarketCooldownError(
            "Persistent request lock retained."
        )


# =====================================
# PROTECTED MARKET REQUEST
# =====================================

def market_get(
    path,
    params=None,
    timeout=15,
):

    global BLOCKED_UNTIL
    global LOCAL_HALT

    if path not in ALLOWED_PATHS:

        raise ValueError(
            "Unsupported market endpoint."
        )

    with LOCK:

        if LOCAL_HALT:

            raise MarketCooldownError(
                "Local safety halt active."
            )

        wait = remaining_wait()

        if wait > 0:

            raise MarketCooldownError(
                f"Market cooldown: {wait:.0f}s"
            )

        token = str(uuid4())

        # Save the lock before contacting
        # Binance.

        try:

            acquire_request(token)

        except Exception as error:

            LOCAL_HALT = True

            raise MarketCooldownError(
                "Market access denied."
            ) from error

        # Never release the lock automatically
        # when the request outcome is uncertain.

        try:

            response = SESSION.get(
                BASE_URL + path,
                params=params,
                timeout=timeout,
                allow_redirects=False,
            )

        except Exception as error:

            LOCAL_HALT = True

            print(
                "MARKET REQUEST UNCERTAIN",
                flush=True,
            )

            raise MarketCooldownError(
                "Request lock retained."
            ) from error

        status = response.status_code

        # =================================
        # RATE LIMIT OR IP BAN
        # =================================

        if status in (418, 429):

            LOCAL_HALT = True

            default = (
                DEFAULT_BAN_WAIT
                if status == 418
                else DEFAULT_RATE_WAIT
            )

            delay = retry_after_seconds(
                response,
                default,
            )

            BLOCKED_UNTIL = (
                time.monotonic() + delay
            )

            print(
                f"BINANCE HTTP {status}",
                flush=True,
            )

            print(
                f"COOLDOWN: {delay:.0f} seconds",
                flush=True,
            )

            try:

                register_market_block(
                    status,
                    delay,
                )

            except Exception as error:

                print(
                    "BLOCK REGISTRATION FAILED",
                    flush=True,
                )

                print(
                    "PERSISTENT LOCK RETAINED",
                    flush=True,
                )

                raise MarketCooldownError(
                    "Market block requires review."
                ) from error

            raise MarketCooldownError(
                f"HTTP {status}: market blocked."
            )

        # =================================
        # UNEXPECTED HTTP RESPONSE
        # =================================

        if status != 200:

            LOCAL_HALT = True

            raise MarketCooldownError(
                f"Unexpected market HTTP {status}."
            )

        # =================================
        # VALIDATE RESPONSE
        # =================================

        try:

            data = response.json()

            if path == "/api/v3/klines":

                if not isinstance(data, list):

                    raise ValueError(
                        "Invalid candle response."
                    )

                if not data:

                    raise ValueError(
                        "Empty candle response."
                    )

            elif path == "/api/v3/ticker/bookTicker":

                if not isinstance(data, dict):

                    raise ValueError(
                        "Invalid ticker response."
                    )

                required = {
                    "symbol",
                    "bidPrice",
                    "askPrice",
                }

                if not required.issubset(data):

                    raise ValueError(
                        "Incomplete ticker response."
                    )

        except Exception as error:

            LOCAL_HALT = True

            raise MarketCooldownError(
                "Invalid market response."
            ) from error

        # =================================
        # SUCCESSFUL REQUEST
        # =================================

        try:

            release_request(token)

        except Exception as error:

            LOCAL_HALT = True

            raise MarketCooldownError(
                "Market lock release failed."
            ) from error

        return data


# =====================================
# CONNECTION STATUS
# =====================================

def connection_status():

    with LOCK:

        wait = remaining_wait()

        try:

            safety = load_market_safety()

            persistent_block = (
                safety.get("blocked") is not False

                or safety.get(
                    "manual_review_required"
                ) is not False

                or safety.get(
                    "request_in_progress"
                ) is not False

                or safety.get(
                    "request_token"
                ) is not None
            )

            blocked_until = safety.get(
                "blocked_until"
            )

            if blocked_until is not None:

                deadline = datetime.fromisoformat(
                    blocked_until.replace(
                        "Z",
                        "+00:00",
                    )
                )

                if deadline.tzinfo is None:

                    raise ValueError(
                        "Invalid cooldown timezone."
                    )

                persistent_wait = (
                    deadline
                    - datetime.now(timezone.utc)
                ).total_seconds()

                wait = max(
                    wait,
                    persistent_wait,
                    0,
                )

            return {
                "provider": "Binance",

                "blocked": (
                    LOCAL_HALT
                    or persistent_block
                    or wait > 0
                ),

                "remaining_seconds": math.ceil(wait),

                "persistent_safety": True,

                "local_halt": LOCAL_HALT,

                "reason": safety.get("reason"),
            }

        except Exception:

            return {
                "provider": "Binance",

                "blocked": True,

                "remaining_seconds": math.ceil(wait),

                "persistent_safety": False,

                "local_halt": LOCAL_HALT,

                "reason": "SAFETY_UNAVAILABLE",
            }
