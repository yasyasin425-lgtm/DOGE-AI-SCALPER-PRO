
"""
DOGE AI SCALPER PRO
Shutdown Guard V1.0
PAPER TRADING ONLY
"""

import time
import config

from storage import load_state_exact

from engine import validate_wallet

from paper_engine_v3 import run_exit_cycle

from cloud_writer import build_event

from engine_v10 import validate_event

from engine_safety import (
    protected_commit,
    verify_engine_ready,
)

from cloud_writer import validate_write_mode


# ==========================================
# 1. SETTINGS
# ==========================================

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
# 3. EXIT-ONLY CYCLE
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

    result = run_exit_cycle(wallet)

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

    commit_result = protected_commit(
        event,
        enable_write=True,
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
# 4. GRACEFUL POSITION DRAIN
# ==========================================

def drain_open_position(
    *,
    enable_write=False,
    max_seconds=MAX_DRAIN_SECONDS,
):

    validate_write_mode(enable_write)

    if not 1 <= max_seconds <= MAX_DRAIN_SECONDS:

        raise ValueError(
            "Invalid shutdown time limit."
        )

    deadline = time.monotonic() + max_seconds

    print("SHUTDOWN GUARD STARTED", flush=True)

    print("New entries: DISABLED", flush=True)

    while time.monotonic() < deadline:

        result = exit_only_cycle(
            enable_write=True
        )

        status = result["status"]

        if status in {
            "FLAT",
            "POSITION_CLOSED",
        }:

            print(
                "NO OPEN POSITION",
                flush=True,
            )

            return {
                "status": "SAFE_SHUTDOWN",
                "position_open": False,
            }

        remaining = deadline - time.monotonic()

        if remaining > 0:

            time.sleep(
                min(
                    EXIT_CHECK_INTERVAL,
                    remaining,
                )
            )

    if not has_open_position():

        return {
            "status": "SAFE_SHUTDOWN",
            "position_open": False,
        }

    print(
        "WARNING: POSITION REMAINS OPEN",
        flush=True,
    )

    raise RuntimeError(
        "Shutdown timeout. "
        "Position requires monitoring."
    )


# ==========================================
# 5. READ-ONLY VERIFICATION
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

    print("SHUTDOWN GUARD V1.0")

    print(
        "Open position:",
        has_open_position(),
    )

    print("Database writes: NONE")

    print("Live trading: DISABLED")

    print("SHUTDOWN GUARD CHECK PASSED")


if __name__ == "__main__":

    main()
