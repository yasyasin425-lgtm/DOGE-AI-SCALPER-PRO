
"""
DOGE AI SCALPER PRO
Market Probe V2.0
Offline Safety Preparation
"""

import math

from dataclasses import dataclass
from unittest.mock import Mock

import config

from market_connection import (
    retry_after_seconds,
    DEFAULT_BAN_WAIT,
    DEFAULT_RATE_WAIT,
)


# =====================================
# 1. SAFETY CONFIGURATION
# =====================================

VERSION = "2.0"

REAL_MARKET_ENABLED = False

REAL_DATABASE_ENABLED = False

MAX_PROBE_REQUESTS = 1

MAX_RETRY_SECONDS = 315360000

AUTOMATIC_RETRIES = False

MARKET_LOCK_REQUIRED = True


class ProbeSafetyError(RuntimeError):
    pass


# =====================================
# 2. VALIDATE CONFIGURATION
# =====================================

def validate_configuration():

    if config.PAPER_TRADING is not True:

        raise ProbeSafetyError(
            "Paper trading required."
        )

    if config.LIVE_TRADING is not False:

        raise ProbeSafetyError(
            "Live trading forbidden."
        )

    if config.ENGINE_ENABLED is not False:

        raise ProbeSafetyError(
            "Engine must remain disabled."
        )

    if config.ENABLE_DATABASE_WRITES is not False:

        raise ProbeSafetyError(
            "Financial writes forbidden."
        )

    if REAL_MARKET_ENABLED is not False:

        raise ProbeSafetyError(
            "Real market access forbidden."
        )

    if REAL_DATABASE_ENABLED is not False:

        raise ProbeSafetyError(
            "Real database access forbidden."
        )

    if AUTOMATIC_RETRIES is not False:

        raise ProbeSafetyError(
            "Automatic retries forbidden."
        )

    if MARKET_LOCK_REQUIRED is not True:

        raise ProbeSafetyError(
            "Market lock required."
        )

    if (
        type(MAX_PROBE_REQUESTS) is not int
        or MAX_PROBE_REQUESTS != 1
    ):

        raise ProbeSafetyError(
            "Only one request allowed."
        )

    return True


# =====================================
# 3. PROBE RESULT
# =====================================

@dataclass(frozen=True)
class ProbeResult:

    result: str

    http_status: int | None = None

    retry_after_seconds: int | None = None

    requests: int = 1

    mode: str = "OFFLINE_SIMULATION"

    automatic_retry: bool = False

    market_lock_required: bool = True

    financial_writes: bool = False


# =====================================
# 4. VALIDATE RETRY DELAY
# =====================================

def calculate_retry_delay(response):

    status = response.status_code

    if status not in (418, 429):

        raise ProbeSafetyError(
            "Unsupported block status."
        )

    default = (
        DEFAULT_BAN_WAIT
        if status == 418
        else DEFAULT_RATE_WAIT
    )

    try:

        delay = retry_after_seconds(
            response,
            default,
        )

        if isinstance(delay, bool):

            raise ValueError(
                "Invalid retry delay."
            )

        delay = float(delay)

        if not math.isfinite(delay):

            raise ValueError(
                "Non-finite retry delay."
            )

        delay = max(
            default,
            math.ceil(delay),
        )

    except Exception:

        delay = default

    if delay > MAX_RETRY_SECONDS:

        raise ProbeSafetyError(
            "Cooldown requires manual review."
        )

    return delay


# =====================================
# 5. CLASSIFY MOCK RESPONSE
# =====================================

def classify_response(response):

    validate_configuration()

    if not isinstance(response, Mock):

        raise ProbeSafetyError(
            "Only mock responses allowed."
        )

    status = response.status_code

    if (
        type(status) is not int
        or not 100 <= status <= 599
    ):

        return ProbeResult(
            result="REQUEST_UNCERTAIN",
        )

    if status in (418, 429):

        delay = calculate_retry_delay(
            response
        )

        return ProbeResult(

            result="MARKET_BLOCKED",

            http_status=status,

            retry_after_seconds=delay,

        )

    if status != 200:

        return ProbeResult(

            result="UNEXPECTED_HTTP_STATUS",

            http_status=status,

        )

    try:

        payload = response.json()

    except Exception:

        return ProbeResult(

            result="INVALID_RESPONSE",

            http_status=200,

        )

    if type(payload) is not dict or payload:

        return ProbeResult(

            result="INVALID_RESPONSE",

            http_status=200,

        )

    return ProbeResult(

        result="CONNECTION_OK",

        http_status=200,

    )


# =====================================
# 6. SINGLE MOCK REQUEST
# =====================================

class OfflineMarketProbe:

    def __init__(self):

        validate_configuration()

        self._consumed = False

        self._requests = 0

    @property
    def consumed(self):

        return self._consumed

    @property
    def requests(self):

        return self._requests

    def run(
        self,
        response=None,
        error=None,
    ):

        validate_configuration()

        if self._consumed:

            raise ProbeSafetyError(
                "Probe already consumed."
            )

        if (
            (response is None)
            == (error is None)
        ):

            raise ProbeSafetyError(
                "Provide one mock outcome."
            )

        if (
            response is not None
            and not isinstance(response, Mock)
        ):

            raise ProbeSafetyError(
                "Real response forbidden."
            )

        if (
            error is not None
            and not isinstance(error, Exception)
        ):

            raise ProbeSafetyError(
                "Invalid mock exception."
            )

        # Consume before simulated request.

        self._consumed = True

        self._requests += 1

        if self._requests != 1:

            raise ProbeSafetyError(
                "Request limit exceeded."
            )

        transport = Mock()

        if error is not None:

            transport.side_effect = error

        else:

            transport.return_value = response

        try:

            received = transport()

        except Exception:

            return ProbeResult(
                result="REQUEST_UNCERTAIN",
            )

        finally:

            if transport.call_count != 1:

                raise ProbeSafetyError(
                    "Invalid request count."
                )

        return classify_response(
            received
        )


# =====================================
# 7. REAL ACCESS DISABLED
# =====================================

def run_real_probe(*args, **kwargs):

    raise ProbeSafetyError(
        "Real probe disabled. "
        "Manual safety review required."
    )


# =====================================
# 8. OFFLINE STATUS
# =====================================

def probe_status():

    validate_configuration()

    return {

        "version": VERSION,

        "mode": "OFFLINE_ONLY",

        "real_market_enabled": False,

        "real_database_enabled": False,

        "engine_enabled": False,

        "live_trading": False,

        "financial_writes": False,

        "automatic_retries": False,

        "max_requests": 1,

        "market_lock_required": True,

        "authorization_required": True,

        "real_probe_ready": False,

    }


# =====================================
# 9. SAFE MAIN
# =====================================

def main():

    status = probe_status()

    print("=" * 45)

    print("DOGE AI SCALPER PRO")

    print("MARKET PROBE V2.0")

    print("=" * 45)

    for key, value in status.items():

        print(f"{key}: {value}")

    print("=" * 45)

    print("REAL MARKET ACCESS: DISABLED")

    print("REAL DATABASE ACCESS: DISABLED")

    print("KEEP MARKET LOCK ACTIVE")

    print("KEEP ENGINE DISABLED")


if __name__ == "__main__":

    main()
