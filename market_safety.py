"""
DOGE AI SCALPER PRO
Persistent Market Safety V1.0
PAPER TRADING ONLY
"""

import math

from datetime import datetime, timezone

from storage import request_db


class PersistentMarketSafetyError(RuntimeError):
    pass


# ==========================================
# 1. LOAD PERSISTENT SAFETY
# ==========================================

def load_market_safety():

    try:

        rows = request_db(
            "GET",
            "market_safety",
            params={
                "id": "eq.1",
                "select": "*",
            },
        )

    except Exception as error:

        raise PersistentMarketSafetyError(
            "Market safety unavailable."
        ) from error

    if not isinstance(rows, list):

        raise PersistentMarketSafetyError(
            "Invalid market safety response."
        )

    if len(rows) != 1:

        raise PersistentMarketSafetyError(
            "Market safety record missing."
        )

    safety = rows[0]

    if safety.get("provider") != "Binance":

        raise PersistentMarketSafetyError(
            "Unexpected market provider."
        )

    return safety


# ==========================================
# 2. VERIFY MARKET ACCESS
# ==========================================

def verify_market_access():

    safety = load_market_safety()

    if safety.get("blocked") is not False:

        raise PersistentMarketSafetyError(
            "Persistent market lock active."
        )

    if safety.get(
        "manual_review_required"
    ) is not False:

        raise PersistentMarketSafetyError(
            "Manual market review required."
        )

    blocked_until = safety.get(
        "blocked_until"
    )

    if blocked_until is not None:

        try:

            deadline = datetime.fromisoformat(
                blocked_until.replace(
                    "Z",
                    "+00:00",
                )
            )

            if deadline.tzinfo is None:

                raise ValueError(
                    "Missing timezone."
                )

        except Exception as error:

            raise PersistentMarketSafetyError(
                "Invalid market cooldown."
            ) from error

        if datetime.now(timezone.utc) < deadline:

            raise PersistentMarketSafetyError(
                "Market cooldown still active."
            )

    return safety


# ==========================================
# 3. REGISTER MARKET BLOCK
# ==========================================

def register_market_block(
    http_status,
    retry_seconds,
):

    if http_status not in (418, 429):

        raise ValueError(
            "Invalid market HTTP status."
        )

    seconds = float(retry_seconds)

    if not math.isfinite(seconds):

        raise ValueError(
            "Invalid cooldown duration."
        )

    if seconds <= 0:

        raise ValueError(
            "Invalid cooldown duration."
        )

    seconds = math.ceil(seconds)

    if seconds > 315360000:

        raise PersistentMarketSafetyError(
            "Cooldown exceeds supported range."
        )

    try:

        result = request_db(
            "POST",
            "rpc/register_market_block",
            payload={
                "p_http_status": http_status,
                "p_retry_seconds": seconds,
            },
        )

    except Exception as error:

        raise PersistentMarketSafetyError(
            "Unable to persist market block."
        ) from error

    if result is not True:

        raise PersistentMarketSafetyError(
            "Market block not confirmed."
        )

    safety = load_market_safety()

    if (
        safety.get("blocked") is not True
        or safety.get(
            "manual_review_required"
        ) is not True
    ):

        raise PersistentMarketSafetyError(
            "Persistent market lock not verified."
        )

    print(
        "PERSISTENT MARKET BLOCK SAVED",
        flush=True,
    )

    return safety


# ==========================================
# 4. READ-ONLY TEST
# ==========================================

def main():

    print("DOGE AI SCALPER PRO")

    print("Persistent Market Safety V1.0")

    safety = load_market_safety()

    print("Supabase connection: OK")

    print("Market safety record: OK")

    print(
        "Provider:",
        safety["provider"],
    )

    print(
        "Blocked:",
        safety["blocked"],
    )

    print(
        "Manual review:",
        safety["manual_review_required"],
    )

    print(
        "Reason:",
        safety["reason"],
    )

    print("Binance requests: NONE")

    print("Database writes: NONE")

    print("Live trading: DISABLED")

    print("MARKET SAFETY TEST: SUCCESS")


if __name__ == "__main__":

    main()
