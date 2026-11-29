
"""
DOGE AI SCALPER PRO V9.0
Persistent Safety Engine
PAPER TRADING ONLY
"""

import config

from copy import deepcopy

from storage import (
    load_state_exact,
    load_signal_history,
    load_last_engine_candle,
)

from engine import validate_wallet

from engine_v7 import (
    validate_mode,
    validate_precision,
    prepare_cycle,
    verify_read_only,
)

from engine_safety import (
    load_safety,
    verify_engine_ready,
    protected_commit,
    recover_pending_event,
)


# ==========================================
# 1. STARTUP SAFETY
# ==========================================

def startup_safety(*, enable_write=False):

    validate_mode()

    safety = load_safety()

    if not config.ENGINE_ENABLED:

        print("Startup mode: DRY RUN")

        print(
            "Persistent lock:",
            safety["halted"],
        )

        return safety

    if enable_write is not True:

        raise RuntimeError(
            "Explicit write permission required."
        )

    if safety["halted"]:

        if safety.get("halt_reason") != "PENDING_COMMIT":

            raise RuntimeError(
                "Engine halted. Manual review required."
            )

        print("Pending operation detected.")

        result = recover_pending_event(
            enable_write=True
        )

        print(
            "Recovery status:",
            result["status"],
        )

    verify_engine_ready()

    return load_safety()


# ==========================================
# 2. ENGINE CYCLE
# ==========================================

def main(*, enable_write=False):

    print("=" * 45)

    print("DOGE AI SCALPER PRO V9.0")

    print("Mode: PAPER TRADING")

    print("Live trading: DISABLED")

    print("=" * 45)

    original_safety = startup_safety(
        enable_write=enable_write
    )

    original_state = load_state_exact()

    original_history = load_signal_history(
        exact=True
    )

    checkpoint = load_last_engine_candle()

    validate_wallet(original_state)

    state_backup = deepcopy(
        original_state
    )

    history_backup = deepcopy(
        original_history
    )

    safety_backup = deepcopy(
        original_safety
    )


    # Prepare market or exit cycle

    event = prepare_cycle(

        original_state,

        original_history,

        checkpoint,

    )


    # Protect original data

    if original_state != state_backup:

        raise RuntimeError(
            "Original wallet modified."
        )

    if original_history != history_backup:

        raise RuntimeError(
            "Original signals modified."
        )


    # Validate prepared event

    if event is not None:

        validate_wallet(
            event["p_state"]
        )

        validate_precision(event)

        print(
            "Prepared event:",
            event["p_event_type"],
        )

    else:

        print("No event required.")


    # ======================================
    # 3. READ-ONLY TEST MODE
    # ======================================

    if not config.ENGINE_ENABLED:

        verify_read_only(

            state_backup,

            history_backup,

            checkpoint,

        )

        current_safety = load_safety()

        if current_safety != safety_backup:

            raise RuntimeError(
                "Safety state changed."
            )

        print("Cloud wallet unchanged.")

        print("Signal history unchanged.")

        print("Persistent lock unchanged.")

        print("Database writes: DISABLED")

        print("Live trading: DISABLED")

        print("ENGINE V9 DRY RUN PASSED")

        return {

            "saved": False,

            "status": "DRY_RUN",

        }


    # ======================================
    # 4. PROTECTED PAPER COMMIT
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
    # 5. FINAL VERIFICATION
    # ======================================

    confirmed_state = load_state_exact()

    validate_wallet(
        confirmed_state
    )

    verify_engine_ready()

    print("Commit status:", status)

    print("Cloud wallet verified.")

    print("Persistent safety verified.")

    print("ENGINE V9 CYCLE COMPLETED")

    return result


# ==========================================
# 6. SAFE DEFAULT ENTRY POINT
# ==========================================

if __name__ == "__main__":

    main(enable_write=False)
