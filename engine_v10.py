
"""
DOGE AI SCALPER PRO V10.0
Optimized Persistent Safety Engine
PAPER TRADING ONLY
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

from engine_v9 import startup_safety

from paper_engine_v3 import (
    run_cycle,
    run_exit_cycle,
)

from cloud_writer import build_event

from engine_safety import (
    verify_engine_ready,
    protected_commit,
)


# ==========================================
# 1. OPTIMIZED ENTRY ANALYSIS
# ==========================================

def prepare_entry_event(wallet, checkpoint):

    snapshot, candles = analyze_market()

    candle_time = int(
        snapshot["candle_time"]
    )

    if checkpoint is not None:

        if candle_time <= checkpoint:

            print("Candle already processed.")

            return None

    if signal_exists(candle_time):

        print("Historical signal protected.")

        return None

    snapshot = prepare_execution(
        wallet,
        snapshot,
    )

    result = run_cycle(
        wallet,
        snapshot,
        candles,
    )

    validate_wallet(
        result["state"]
    )

    return build_event(
        wallet,
        result,
        candle_time,
    )


# ==========================================
# 2. OPTIMIZED EXIT MONITOR
# ==========================================

def prepare_exit_event(wallet):

    if wallet.get("position") is None:

        return None

    result = run_exit_cycle(
        wallet
    )

    validate_wallet(
        result["state"]
    )

    return build_event(
        wallet,
        result,
    )


# ==========================================
# 3. SELECT ENGINE CYCLE
# ==========================================

def prepare_fast_cycle(context):

    wallet = context["wallet"]

    cycle_type = context["cycle_type"]

    if cycle_type == "EXIT_MONITOR":

        print("Cycle: EXIT MONITOR")

        return prepare_exit_event(
            wallet
        )

    if cycle_type == "ENTRY_ANALYSIS":

        print("Cycle: ENTRY ANALYSIS")

        return prepare_entry_event(
            wallet,
            context["checkpoint"],
        )

    raise RuntimeError(
        "Unknown engine cycle."
    )


# ==========================================
# 4. VALIDATE PREPARED EVENT
# ==========================================

def validate_event(event):

    if event is None:

        return

    validate_wallet(
        event["p_state"]
    )

    validate_precision(event)

    payload = event["p_payload"]

    if payload.get("paper_trading") is not True:

        raise RuntimeError(
            "Paper trading required."
        )

    if payload.get("live_trading") is not False:

        raise RuntimeError(
            "Live trading forbidden."
        )


# ==========================================
# 5. MAIN ENGINE
# ==========================================

def main(*, enable_write=False):

    validate_mode()

    print("=" * 45)

    print("DOGE AI SCALPER PRO V10.0")

    print("Mode: PAPER TRADING")

    print("Live trading: DISABLED")

    print("Storage: OPTIMIZED")

    print("=" * 45)


    # Startup protection

    startup_safety(
        enable_write=enable_write
    )


    # Load essential data only

    context = load_engine_context()

    wallet = context["wallet"]

    validate_wallet(wallet)

    wallet_backup = deepcopy(wallet)

    safety_backup = deepcopy(
        context["safety"]
    )


    # Prepare optimized cycle

    event = prepare_fast_cycle(
        context
    )


    # Protect original wallet

    if wallet != wallet_backup:

        raise RuntimeError(
            "Original wallet modified."
        )


    # Validate prepared event

    validate_event(event)

    if event is None:

        print("No event required.")

    else:

        print(
            "Prepared event:",
            event["p_event_type"],
        )


    # ======================================
    # 6. READ-ONLY MODE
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

        print("Wallet protection: PASSED")

        print("Safety protection: PASSED")

        print("Full signal history: NOT LOADED")

        print("Database writes: DISABLED")

        print("Live trading: DISABLED")

        print("ENGINE V10 DRY RUN PASSED")

        return {

            "saved": False,

            "status": "DRY_RUN",

        }


    # ======================================
    # 7. PROTECTED PAPER COMMIT
    # ======================================

    if enable_write is not True:

        raise RuntimeError(
            "Explicit write permission required."
        )

    result = protected_commit(
        event,
        enable_write=True,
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


    # ======================================
    # 8. FINAL VERIFICATION
    # ======================================

    confirmed_wallet = load_state_exact()

    validate_wallet(
        confirmed_wallet
    )

    verify_engine_ready()

    print("Commit status:", status)

    print("Wallet verification: PASSED")

    print("Safety verification: PASSED")

    print("ENGINE V10 CYCLE COMPLETED")

    return result


# ==========================================
# 9. SAFE DEFAULT ENTRY POINT
# ==========================================

if __name__ == "__main__":

    main(enable_write=False)
