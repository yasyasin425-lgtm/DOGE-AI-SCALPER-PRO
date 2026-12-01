"""
DOGE AI SCALPER PRO V9.1
Persistent Safety Engine
Legacy Engine Lock
V10 Compatibility
Market Safety Integration
PAPER TRADING ONLY
LIVE TRADING FORBIDDEN
"""

import config

from engine_v7 import validate_mode

from engine_safety import (
    load_safety,
    verify_engine_ready,
    recover_pending_event,
)

from market_connection import (
    MarketCooldownError,
    connection_status,
)


# ==========================================
# 1. SETTINGS
# ==========================================

VERSION = "9.1"

LEGACY_ENGINE_ENABLED = False


# ==========================================
# 2. MARKET SAFETY
# ==========================================

def verify_market_safety():

    try:

        status = connection_status()

    except Exception as error:

        raise MarketCooldownError(
            "Market safety status unavailable."
        ) from error

    if not isinstance(status, dict):

        raise MarketCooldownError(
            "Invalid market safety response."
        )

    if status.get("provider") != "Binance":

        raise MarketCooldownError(
            "Unexpected market provider."
        )

    if status.get("persistent_safety") is not True:

        raise MarketCooldownError(
            "Persistent market safety unavailable."
        )

    if status.get("blocked") is not False:

        raise MarketCooldownError(
            "Persistent market lock active."
        )

    if status.get("local_halt") is not False:

        raise MarketCooldownError(
            "Local market halt active."
        )

    remaining = status.get(
        "remaining_seconds"
    )

    if (
        type(remaining) is not int
        or remaining != 0
    ):

        raise MarketCooldownError(
            "Market cooldown active or uncertain."
        )

    return True


# ==========================================
# 3. VALIDATE CLOUD SAFETY
# ==========================================

def validate_safety_record(safety):

    if not isinstance(safety, dict):

        raise RuntimeError(
            "Invalid cloud safety record."
        )

    required = {

        "halted",

        "halt_reason",

        "pending_event_id",

        "pending_event",

    }

    if not required.issubset(safety):

        raise RuntimeError(
            "Incomplete cloud safety record."
        )

    if type(safety["halted"]) is not bool:

        raise RuntimeError(
            "Invalid cloud halt status."
        )

    pending_id = safety.get(
        "pending_event_id"
    )

    pending_event = safety.get(
        "pending_event"
    )

    if safety["halted"] is False:

        if pending_id is not None:

            raise RuntimeError(
                "Unexpected pending event."
            )

        if pending_event is not None:

            raise RuntimeError(
                "Unexpected pending commit."
            )

    elif safety.get("halt_reason") == "PENDING_COMMIT":

        if not pending_id:

            raise RuntimeError(
                "Pending event ID missing."
            )

        if not isinstance(pending_event, dict):

            raise RuntimeError(
                "Pending event payload missing."
            )

    return safety


# ==========================================
# 4. STARTUP SAFETY
# REQUIRED BY ENGINE V10
# ==========================================

def startup_safety(*, enable_write=False):

    validate_mode()

    if type(enable_write) is not bool:

        raise RuntimeError(
            "Invalid write permission."
        )

    if config.PAPER_TRADING is not True:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING is not False:

        raise RuntimeError(
            "Live trading forbidden."
        )

    if config.ENGINE_ENABLED is not enable_write:

        raise RuntimeError(
            "Engine permission mismatch."
        )

    if config.ENABLE_DATABASE_WRITES is not enable_write:

        raise RuntimeError(
            "Database write permission mismatch."
        )

    # Verify persistent market protection
    # before any engine cycle.

    verify_market_safety()

    safety = load_safety()

    validate_safety_record(safety)


    # ======================================
    # 5. DRY RUN MODE
    # ======================================

    if not config.ENGINE_ENABLED:

        print(
            "Startup mode: DRY RUN",
            flush=True,
        )

        print(
            "Persistent lock:",
            safety["halted"],
            flush=True,
        )

        print(
            "Market safety: VERIFIED",
            flush=True,
        )

        print(
            "Database writes: DISABLED",
            flush=True,
        )

        return safety


    # ======================================
    # 6. PROTECTED PAPER MODE
    # ======================================

    if enable_write is not True:

        raise RuntimeError(
            "Explicit write permission required."
        )

    if safety["halted"]:

        if safety.get("halt_reason") != "PENDING_COMMIT":

            raise RuntimeError(
                "Engine halted. Manual review required."
            )

        print(
            "Pending operation detected.",
            flush=True,
        )

        # Automatic pending recovery must not
        # proceed while market safety is blocked.

        verify_market_safety()

        result = recover_pending_event(
            enable_write=True
        )

        if not isinstance(result, dict):

            raise RuntimeError(
                "Invalid pending recovery result."
            )

        if result.get("status") not in {

            "PENDING_COMMIT_RECOVERED",

            "ENGINE_READY",

        }:

            raise RuntimeError(
                "Pending recovery not confirmed."
            )

        print(
            "Recovery status:",
            result["status"],
            flush=True,
        )


    # ======================================
    # 7. FINAL STARTUP VERIFICATION
    # ======================================

    verify_engine_ready()

    confirmed_safety = load_safety()

    validate_safety_record(
        confirmed_safety
    )

    if confirmed_safety["halted"] is not False:

        raise RuntimeError(
            "Engine safety lock remains active."
        )

    if confirmed_safety.get("pending_event_id") is not None:

        raise RuntimeError(
            "Pending event remains active."
        )

    if confirmed_safety.get("pending_event") is not None:

        raise RuntimeError(
            "Pending commit remains active."
        )

    verify_market_safety()

    print(
        "Startup mode: PAPER TRADING",
        flush=True,
    )

    print(
        "Persistent safety: VERIFIED",
        flush=True,
    )

    print(
        "Market safety: VERIFIED",
        flush=True,
    )

    print(
        "Live trading: DISABLED",
        flush=True,
    )

    return confirmed_safety


# ==========================================
# 8. LEGACY ENGINE LOCK
# ==========================================

def main(*, enable_write=False):

    print("=" * 45, flush=True)

    print(
        "DOGE AI SCALPER PRO V" + VERSION,
        flush=True,
    )

    print(
        "LEGACY ENGINE: DISABLED",
        flush=True,
    )

    print(
        "ACTIVE ENGINE: V10",
        flush=True,
    )

    print(
        "STARTUP SAFETY MODULE: AVAILABLE",
        flush=True,
    )

    print(
        "BINANCE REQUESTS: NONE",
        flush=True,
    )

    print(
        "DATABASE WRITES: NONE",
        flush=True,
    )

    print(
        "LIVE TRADING: DISABLED",
        flush=True,
    )

    print("=" * 45, flush=True)

    raise RuntimeError(
        "Legacy Engine V9 is disabled. "
        "Use Engine V10."
    )


# ==========================================
# 9. SAFE DEFAULT ENTRY POINT
# ==========================================

if __name__ == "__main__":

    main(enable_write=False)
