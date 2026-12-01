"""
DOGE AI SCALPER PRO V10.1
Optimized Persistent Safety Engine
Market Safety Integration
Protected Entry and Exit
Protected Cloud Commit
PAPER TRADING ONLY
LIVE TRADING FORBIDDEN
"""

import config

from copy import deepcopy

from storage import load_state_exact

from storage_fast import (
    signal_exists,
    load_engine_context,
    load_safety_status,
)

from strategy import analyze_market

from engine import (
    validate_wallet,
    prepare_execution,
)

from engine_v7 import (
    validate_mode,
    validate_precision,
)

from engine_v9 import (
    startup_safety,
    verify_market_safety,
)

from paper_engine_v3 import (
    run_cycle,
    run_exit_cycle,
)

from cloud_writer import build_event

from engine_safety import (
    verify_engine_ready,
    protected_commit,
)

from market_connection import (
    MarketCooldownError,
)


# ==========================================
# 1. ENGINE SETTINGS
# ==========================================

VERSION = "10.1"


# ==========================================
# 2. VALIDATE ENGINE PERMISSIONS
# ==========================================

def validate_engine_permissions(
    *,
    enable_write=False,
):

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

    return True


# ==========================================
# 3. OPTIMIZED ENTRY ANALYSIS
# ==========================================

def prepare_entry_event(
    wallet,
    checkpoint,
):

    validate_wallet(wallet)

    if wallet.get("position") is not None:

        raise RuntimeError(
            "Entry forbidden while position is open."
        )

    # Verify market safety before analysis.

    verify_market_safety()

    snapshot, candles = analyze_market()

    # Verify market safety after candle requests.

    verify_market_safety()

    candle_time = int(
        snapshot["candle_time"]
    )

    if checkpoint is not None:

        if candle_time <= checkpoint:

            print(
                "Candle already processed.",
                flush=True,
            )

            return None

    if signal_exists(candle_time):

        print(
            "Historical signal protected.",
            flush=True,
        )

        return None

    # Verify before requesting execution price.

    verify_market_safety()

    snapshot = prepare_execution(

        wallet,

        snapshot,

    )

    # Stop if execution quote triggered
    # a market safety lock.

    verify_market_safety()

    result = run_cycle(

        wallet,

        snapshot,

        candles,

    )

    if not isinstance(result, dict):

        raise RuntimeError(
            "Invalid entry cycle result."
        )

    validate_wallet(
        result["state"]
    )

    event = build_event(

        wallet,

        result,

        candle_time,

    )

    verify_market_safety()

    return event


# ==========================================
# 4. OPTIMIZED EXIT MONITOR
# ==========================================

def prepare_exit_event(wallet):

    validate_wallet(wallet)

    if wallet.get("position") is None:

        return None

    # Never request an exit quote while
    # the market safety lock is active.

    verify_market_safety()

    result = run_exit_cycle(
        wallet
    )

    # Reject uncertain or blocked market access.

    verify_market_safety()

    if not isinstance(result, dict):

        raise RuntimeError(
            "Invalid exit cycle result."
        )

    validate_wallet(
        result["state"]
    )

    event = build_event(

        wallet,

        result,

    )

    verify_market_safety()

    return event


# ==========================================
# 5. SELECT ENGINE CYCLE
# ==========================================

def prepare_fast_cycle(context):

    if not isinstance(context, dict):

        raise RuntimeError(
            "Invalid engine context."
        )

    wallet = context["wallet"]

    validate_wallet(wallet)

    cycle_type = context["cycle_type"]

    verify_market_safety()

    if cycle_type == "EXIT_MONITOR":

        if wallet.get("position") is None:

            raise RuntimeError(
                "Exit cycle requires open position."
            )

        print(
            "Cycle: EXIT MONITOR",
            flush=True,
        )

        return prepare_exit_event(
            wallet
        )

    if cycle_type == "ENTRY_ANALYSIS":

        if wallet.get("position") is not None:

            raise RuntimeError(
                "Entry cycle requires flat wallet."
            )

        print(
            "Cycle: ENTRY ANALYSIS",
            flush=True,
        )

        return prepare_entry_event(

            wallet,

            context["checkpoint"],

        )

    raise RuntimeError(
        "Unknown engine cycle."
    )


# ==========================================
# 6. VALIDATE PREPARED EVENT
# ==========================================

def validate_event(event):

    if event is None:

        return

    if not isinstance(event, dict):

        raise RuntimeError(
            "Invalid prepared event."
        )

    required = {

        "p_state",

        "p_payload",

        "p_event_type",

    }

    if not required.issubset(event):

        raise RuntimeError(
            "Incomplete prepared event."
        )

    validate_wallet(
        event["p_state"]
    )

    validate_precision(event)

    payload = event["p_payload"]

    if not isinstance(payload, dict):

        raise RuntimeError(
            "Invalid event payload."
        )

    if payload.get("paper_trading") is not True:

        raise RuntimeError(
            "Paper trading required."
        )

    if payload.get("live_trading") is not False:

        raise RuntimeError(
            "Live trading forbidden."
        )

    if event["p_event_type"] not in {

        "ENTRY",

        "EXIT",

        "SIGNAL",

    }:

        raise RuntimeError(
            "Unsupported engine event."
        )


# ==========================================
# 7. VALIDATE CYCLE EVENT
# ==========================================

def validate_cycle_event(
    context,
    event,
):

    if event is None:

        return

    cycle_type = context["cycle_type"]

    event_type = event["p_event_type"]

    wallet = context["wallet"]

    new_wallet = event["p_state"]

    if cycle_type == "ENTRY_ANALYSIS":

        if event_type not in {

            "ENTRY",

            "SIGNAL",

        }:

            raise RuntimeError(
                "Invalid entry cycle event."
            )

        if wallet.get("position") is not None:

            raise RuntimeError(
                "Original wallet is not flat."
            )

        if event_type == "ENTRY":

            if new_wallet.get("position") is None:

                raise RuntimeError(
                    "Entry position missing."
                )

        if event_type == "SIGNAL":

            if new_wallet.get("position") is not None:

                raise RuntimeError(
                    "Signal cannot open position."
                )

    elif cycle_type == "EXIT_MONITOR":

        if event_type != "EXIT":

            raise RuntimeError(
                "Exit cycle cannot create entry."
            )

        if wallet.get("position") is None:

            raise RuntimeError(
                "Original position missing."
            )

        if new_wallet.get("position") is not None:

            raise RuntimeError(
                "Exit position remains open."
            )

    else:

        raise RuntimeError(
            "Unknown cycle type."
        )


# ==========================================
# 8. MAIN ENGINE CYCLE
# ==========================================

def run_engine_cycle(
    *,
    enable_write=False,
):

    validate_engine_permissions(
        enable_write=enable_write
    )

    print("=" * 45, flush=True)

    print(
        "DOGE AI SCALPER PRO V" + VERSION,
        flush=True,
    )

    print(
        "Mode: PAPER TRADING",
        flush=True,
    )

    print(
        "Live trading: DISABLED",
        flush=True,
    )

    print(
        "Storage: OPTIMIZED",
        flush=True,
    )

    print(
        "Market protection: ENABLED",
        flush=True,
    )

    print("=" * 45, flush=True)


    # ======================================
    # 9. STARTUP PROTECTION
    # ======================================

    verify_market_safety()

    startup_safety(
        enable_write=enable_write
    )

    verify_market_safety()


    # ======================================
    # 10. LOAD AUTHORITATIVE CLOUD STATE
    # ======================================

    context = load_engine_context()

    if not isinstance(context, dict):

        raise RuntimeError(
            "Invalid cloud engine context."
        )

    wallet = context["wallet"]

    validate_wallet(wallet)

    wallet_backup = deepcopy(wallet)

    safety_backup = deepcopy(
        context["safety"]
    )

    context_backup = deepcopy(context)


    # ======================================
    # 11. PREPARE OPTIMIZED CYCLE
    # ======================================

    verify_market_safety()

    event = prepare_fast_cycle(
        context
    )

    verify_market_safety()


    # ======================================
    # 12. PROTECT ORIGINAL DATA
    # ======================================

    if wallet != wallet_backup:

        raise RuntimeError(
            "Original wallet modified."
        )

    if context != context_backup:

        raise RuntimeError(
            "Original engine context modified."
        )


    # ======================================
    # 13. VALIDATE PREPARED EVENT
    # ======================================

    validate_event(event)

    validate_cycle_event(
        context,
        event,
    )

    if event is None:

        print(
            "No event required.",
            flush=True,
        )

    else:

        print(

            "Prepared event:",

            event["p_event_type"],

            flush=True,

        )


    # ======================================
    # 14. DRY RUN MODE
    # ======================================

    if not config.ENGINE_ENABLED:

        if load_state_exact() != wallet_backup:

            raise RuntimeError(
                "Cloud wallet changed."
            )

        if load_safety_status() != safety_backup:

            raise RuntimeError(
                "Cloud safety changed."
            )

        verify_market_safety()

        print(
            "Wallet protection: PASSED",
            flush=True,
        )

        print(
            "Safety protection: PASSED",
            flush=True,
        )

        print(
            "Market protection: PASSED",
            flush=True,
        )

        print(
            "Full signal history: NOT LOADED",
            flush=True,
        )

        print(
            "Trading database writes: DISABLED",
            flush=True,
        )

        print(
            "Live trading: DISABLED",
            flush=True,
        )

        print(
            "ENGINE V10.1 DRY RUN PASSED",
            flush=True,
        )

        return {

            "saved": False,

            "status": "DRY_RUN",

        }


    # ======================================
    # 15. PROTECTED PAPER COMMIT
    # ======================================

    validate_engine_permissions(
        enable_write=enable_write
    )

    if enable_write is not True:

        raise RuntimeError(
            "Explicit write permission required."
        )

    verify_engine_ready()

    # Reject an event if the authoritative
    # wallet changed during preparation.

    if load_state_exact() != wallet_backup:

        raise RuntimeError(
            "Cloud wallet changed before commit."
        )

    # Final market safety verification
    # before protected financial commit.

    verify_market_safety()

    result = protected_commit(

        event,

        enable_write=True,

    )

    if not isinstance(result, dict):

        raise RuntimeError(
            "Invalid protected commit result."
        )

    status = result.get("status")

    if status not in {

        "COMMITTED",

        "RECOVERED_COMMIT",

        "NO_EVENT",

    }:

        raise RuntimeError(
            "Unexpected commit status."
        )

    if status in {

        "COMMITTED",

        "RECOVERED_COMMIT",

    }:

        if result.get("saved") is not True:

            raise RuntimeError(
                "Commit confirmation missing."
            )

    if status == "NO_EVENT":

        if event is not None:

            raise RuntimeError(
                "Prepared event was not committed."
            )


    # ======================================
    # 16. FINAL CLOUD VERIFICATION
    # ======================================

    confirmed_wallet = load_state_exact()

    validate_wallet(
        confirmed_wallet
    )

    verify_engine_ready()

    if event is not None:

        if confirmed_wallet != event["p_state"]:

            raise RuntimeError(
                "Confirmed wallet mismatch."
            )

    elif confirmed_wallet != wallet_backup:

        raise RuntimeError(
            "Wallet changed without event."
        )

    print(

        "Commit status:",

        status,

        flush=True,

    )

    print(
        "Wallet verification: PASSED",
        flush=True,
    )

    print(
        "Safety verification: PASSED",
        flush=True,
    )

    print(
        "ENGINE V10.1 CYCLE COMPLETED",
        flush=True,
    )

    return result


# ==========================================
# 17. MARKET SAFETY ERROR HANDLING
# ==========================================

def main(*, enable_write=False):

    try:

        return run_engine_cycle(
            enable_write=enable_write
        )

    except MarketCooldownError:

        print("=" * 45, flush=True)

        print(
            "ENGINE STATUS: MARKET_BLOCKED",
            flush=True,
        )

        print(
            "MARKET SAFETY STOP",
            flush=True,
        )

        print(
            "AUTOMATIC RETRY: DISABLED",
            flush=True,
        )

        print(
            "FORCED EXIT: DISABLED",
            flush=True,
        )

        print(
            "MANUAL SAFETY REVIEW REQUIRED",
            flush=True,
        )

        print("=" * 45, flush=True)

        # Propagate the error to Runner
        # and Activation safety handlers.

        raise

    except Exception:

        print(
            "ENGINE V10.1 CYCLE INTERRUPTED",
            flush=True,
        )

        print(
            "CHECK CLOUD SAFETY BEFORE RESTART",
            flush=True,
        )

        raise


# ==========================================
# 18. SAFE DEFAULT ENTRY POINT
# ==========================================

if __name__ == "__main__":

    main(enable_write=False)
