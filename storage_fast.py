
"""
DOGE AI SCALPER PRO
Optimized Cloud Storage V1.0
PAPER TRADING ONLY
"""

from storage import (
    request_db,
    load_state_exact,
    load_last_engine_candle,
)


# ==========================================
# 1. CHECK EXISTING SIGNAL
# ==========================================

def signal_exists(candle_time):

    candle_time = int(candle_time)

    if candle_time <= 0:

        raise ValueError(
            "Invalid candle time."
        )

    rows = request_db(

        method="GET",

        table="signal_history",

        params={

            "candle_time": f"eq.{candle_time}",

            "select": "candle_time",

            "limit": 1,

        },

        exact=True,

    )

    if not isinstance(rows, list):

        raise RuntimeError(
            "Invalid signal response."
        )

    return bool(rows)


# ==========================================
# 2. LOAD RECENT SIGNALS
# ==========================================

def load_recent_signals(limit=200):

    limit = int(limit)

    if not 1 <= limit <= 500:

        raise ValueError(
            "Signal limit must be 1-500."
        )

    rows = request_db(

        method="GET",

        table="signal_history",

        params={

            "select": "payload",

            "order": "candle_time.desc",

            "limit": limit,

        },

        exact=True,

    )

    if not isinstance(rows, list):

        raise RuntimeError(
            "Invalid signal history."
        )

    return [

        row["payload"]

        for row in reversed(rows)

    ]


# ==========================================
# 3. LOAD LIGHTWEIGHT SAFETY STATUS
# ==========================================

def load_safety_status():

    rows = request_db(

        method="GET",

        table="engine_safety",

        params={

            "id": "eq.1",

            "select": (
                "halted,"
                "halt_reason,"
                "pending_event_id,"
                "updated_at"
            ),

            "limit": 1,

        },

        exact=True,

    )

    if not isinstance(rows, list):

        raise RuntimeError(
            "Invalid safety response."
        )

    if len(rows) != 1:

        raise RuntimeError(
            "Safety lock missing."
        )

    state = rows[0]

    if not isinstance(
        state.get("halted"), bool
    ):

        raise RuntimeError(
            "Invalid safety status."
        )

    return state


# ==========================================
# 4. LOAD ESSENTIAL ENGINE DATA
# ==========================================

def load_engine_context():

    safety = load_safety_status()

    wallet = load_state_exact()

    if wallet.get("position") is not None:

        return {

            "wallet": wallet,

            "safety": safety,

            "checkpoint": None,

            "cycle_type": "EXIT_MONITOR",

        }

    checkpoint = load_last_engine_candle()

    return {

        "wallet": wallet,

        "safety": safety,

        "checkpoint": checkpoint,

        "cycle_type": "ENTRY_ANALYSIS",

    }


# ==========================================
# 5. READ-ONLY CONNECTION TEST
# ==========================================

def main():

    import config

    if not config.PAPER_TRADING:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING:

        raise RuntimeError(
            "Live trading forbidden."
        )

    print("OPTIMIZED STORAGE V1.0")

    context = load_engine_context()

    print("Cloud wallet: LOADED")

    print("Safety status: LOADED")

    print(
        "Engine halted:",
        context["safety"]["halted"],
    )

    print(
        "Cycle type:",
        context["cycle_type"],
    )

    signals = load_recent_signals(
        limit=10
    )

    if signals:

        candle_time = int(
            signals[-1]["candle_time"]
        )

        if not signal_exists(candle_time):

            raise RuntimeError(
                "Signal lookup failed."
            )

    print("Recent signal query: PASSED")

    print("Database writes: NONE")

    print("OPTIMIZED STORAGE TEST PASSED")


if __name__ == "__main__":

    main()
