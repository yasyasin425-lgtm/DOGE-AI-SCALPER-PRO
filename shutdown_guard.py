"""
DOGE AI SCALPER PRO
Shutdown Guard V1.1
MARKET SAFETY INTEGRATION
PAPER TRADING ONLY
"""

import time
import config

from storage import load_state_exact

from engine import validate_wallet

from paper_engine_v3 import run_exit_cycle

from cloud_writer import (
    build_event,
    validate_write_mode,
)

from engine_v10 import validate_event

from engine_safety import (
    protected_commit,
    verify_engine_ready,
)

from market_connection import (
    MarketCooldownError,
    connection_status,
)


# ==========================================
# 1. SETTINGS
# ==========================================

VERSION = "1.1"

EXIT_CHECK_INTERVAL = 5

MAX_DRAIN_SECONDS = 420


# ==========================================
# 2. CHECK OPEN POSITION
# ==========================================

def has_open_position():

    wallet = load_state_exact()

    validate_wallet(wallet)

    return wallet.get("position") is not None


# ==========================================
# 3. MARKET SAFETY VERIFICATION
# ==========================================

def verify_shutdown_market():

    try:

        status = connection_status()

    except Exception as error:

        raise MarketCooldownError(
            "Market safety status unavailable."
        ) from error

    if not isinstance(status, dict):

        raise MarketCooldownError(
            "Invalid market safety status."
        )

    if status.get("persistent_safety") is not True:

        raise MarketCooldownError(
            "Persistent market safety unavailable."
        )

    if status.get("blocked") is not False:

        raise MarketCooldownError(
            "Market safety lock active."
        )

    if status.get("local_halt") is not False:

        raise MarketCooldownError(
            "Local market halt active."
        )

    remaining = status.get("remaining_seconds")

    if (
        isinstance(remaining, bool)
        or not isinstance(remaining, int)
        or remaining != 0
    ):

        raise MarketCooldownError(
            "Market cooldown active or uncertain."
        )

    return status


# ==========================================
# 4. EXIT-ONLY CYCLE
# ==========================================

def exit_only_cycle(*, enable_write=False):

    validate_write_mode(enable_write)

    verify_engine_ready()

    wallet = load_state_exact()

    validate_wallet(wallet)

    if wallet.get("position") is None:

        return {
            "status": "FLAT",
            "saved": False,
        }

    # Verify market safety before requesting
    # any execution price.

    verify_shutdown_market()

    try:

        result = run_exit_cycle(wallet)

    except MarketCooldownError:

        print(
            "SHUTDOWN MARKET BLOCKED",
            flush=True,
        )

        print(
            "NO AUTOMATIC MARKET RETRY",
            flush=True,
        )

        raise

    # Verify safety again before processing
    # any exit decision.

    verify_shutdown_market()

    decision = result["decision"]

    action = decision.get("action")

    if action == "BUY":

        raise RuntimeError(
            "New entries forbidden during shutdown."
        )

    if action == "HOLD":

        return {
            "status": "POSITION_OPEN",
            "saved": False,
        }

    if action != "SELL":

        raise RuntimeError(
            "Unexpected exit decision."
        )

    event = build_event(
        wallet,
        result,
    )

    if event is None:

        raise RuntimeError(
            "Exit event missing."
        )

    if event["p_event_type"] != "EXIT":

        raise RuntimeError(
            "Only exit events permitted."
        )

    validate_event(event)

    # Final safety check before committing.

    verify_shutdown_market()

    commit_result = protected_commit(
        event,
        enable_write=enable_write,
    )

    if commit_result.get("saved") is not True:

        raise RuntimeError(
            "Exit commit not confirmed."
        )

    if has_open_position():

        raise RuntimeError(
            "Position remains open."
        )

    return {
        "status": "POSITION_CLOSED",
        "saved": True,
    }


# ==========================================
# 5. GRACEFUL POSITION DRAIN
# ==========================================

def drain_open_position(
    *,
    enable_write=False,
    max_seconds=MAX_DRAIN_SECONDS,
):

    validate_write_mode(enable_write)

    if (
        isinstance(max_seconds, bool)
        or not isinstance(max_seconds, int)
        or not 1 <= max_seconds <= MAX_DRAIN_SECONDS
    ):

        raise ValueError(
            "Invalid shutdown time limit."
        )

    deadline = time.monotonic() + max_seconds

    print("=" * 45, flush=True)

    print(
        "SHUTDOWN GUARD V" + VERSION,
        flush=True,
    )

    print(
        "SHUTDOWN GUARD STARTED",
        flush=True,
    )

    print(
        "New entries: DISABLED",
        flush=True,
    )

    print(
        "Live trading: DISABLED",
        flush=True,
    )

    print("=" * 45, flush=True)

    while time.monotonic() < deadline:

        try:

            result = exit_only_cycle(
                enable_write=enable_write
            )

        except MarketCooldownError as error:

            print(
                "SHUTDOWN STATUS: MARKET_BLOCKED",
                flush=True,
            )

            print(
                "MARKET RETRIES: DISABLED",
                flush=True,
            )

            print(
                "POSITION REQUIRES REVIEW",
                flush=True,
            )

            print(
                "NO FORCED EXIT",
                flush=True,
            )

            print(
                "SAFE SHUTDOWN NOT CONFIRMED",
                flush=True,
            )

            raise MarketCooldownError(
                "Shutdown interrupted by market safety. "
                "Position requires manual review."
            ) from error

        status = result["status"]

        if status in {
            "FLAT",
            "POSITION_CLOSED",
        }:

            print(
                "NO OPEN POSITION",
                flush=True,
            )

            print(
                "SAFE SHUTDOWN CONFIRMED",
                flush=True,
            )

            return {
                "status": "SAFE_SHUTDOWN",
                "position_open": False,
            }

        if status != "POSITION_OPEN":

            raise RuntimeError(
                "Unexpected shutdown status."
            )

        remaining = deadline - time.monotonic()

        if remaining > 0:

            time.sleep(
                min(
                    EXIT_CHECK_INTERVAL,
                    remaining,
                )
            )

    # Final wallet verification.
    # No market request is required here.

    if not has_open_position():

        print(
            "SAFE SHUTDOWN CONFIRMED",
            flush=True,
        )

        return {
            "status": "SAFE_SHUTDOWN",
            "position_open": False,
        }

    print(
        "WARNING: POSITION REMAINS OPEN",
        flush=True,
    )

    print(
        "SAFE SHUTDOWN NOT CONFIRMED",
        flush=True,
    )

    raise RuntimeError(
        "Shutdown timeout. "
        "Position requires monitoring."
    )


# ==========================================
# 6. READ-ONLY VERIFICATION
# ==========================================

def main():

    if config.PAPER_TRADING is not True:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING is not False:

        raise RuntimeError(
            "Live trading forbidden."
        )

    print("=" * 45)

    print("DOGE AI SCALPER PRO")

    print("SHUTDOWN GUARD V" + VERSION)

    print("MODE: READ ONLY")

    print("=" * 45)

    position_open = has_open_position()

    print(
        "Open position:",
        position_open,
    )

    try:

        verify_shutdown_market()

        print(
            "Market safety: READY"
        )

    except MarketCooldownError:

        print(
            "Market safety: BLOCKED"
        )

        print(
            "Market requests: DISABLED"
        )

    print("Database writes: NONE")

    print("Binance requests: NONE")

    print("Live trading: DISABLED")

    print("READ-ONLY VERIFICATION COMPLETED")

    print("=" * 45)


# ==========================================
# 7. STARTUP
# ==========================================

if __name__ == "__main__":

    main()
