
"""
DOGE AI SCALPER PRO
Cloud Engine V8.0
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

from commit_recovery import safe_commit


def main(*, enable_write=False):

    validate_mode()

    print("DOGE AI SCALPER PRO V8")
    print("Mode: PAPER TRADING")
    print("Live trading: DISABLED")

    if config.ENGINE_ENABLED:

        if enable_write is not True:

            raise RuntimeError(
                "Explicit write permission required."
            )

    # =================================
    # LOAD AUTHORITATIVE CLOUD STATE
    # =================================

    original_state = load_state_exact()

    original_history = load_signal_history(
        exact=True
    )

    checkpoint = load_last_engine_candle()

    validate_wallet(original_state)

    state_backup = deepcopy(original_state)

    history_backup = deepcopy(original_history)

    # =================================
    # PREPARE ENGINE EVENT
    # =================================

    event = prepare_cycle(
        original_state,
        original_history,
        checkpoint,
    )

    if original_state != state_backup:

        raise RuntimeError(
            "Original wallet modified."
        )

    if original_history != history_backup:

        raise RuntimeError(
            "Original signals modified."
        )

    if event is not None:

        validate_wallet(event["p_state"])

        validate_precision(event)

        print(
            "Prepared event:",
            event["p_event_type"],
        )

    else:

        print("No event required.")

    # =================================
    # READ ONLY MODE
    # =================================

    if not config.ENGINE_ENABLED:

        verify_read_only(
            state_backup,
            history_backup,
            checkpoint,
        )

        print("Database writes: DISABLED")
        print("Cloud data unchanged.")
        print("Recovery module: LOADED")
        print("ENGINE V8 DRY RUN PASSED")

        return {
            "saved": False,
            "status": "DRY_RUN",
        }

    # =================================
    # SAFE CLOUD COMMIT
    # =================================

    result = safe_commit(
        event,
        enable_write=True,
    )

    status = result.get("status")

    print("Commit status:", status)

    # =================================
    # EMERGENCY HALT
    # =================================

    if result.get("halt_required"):

        print("COMMIT CONFIRMATION UNCERTAIN")
        print("Automatic resend: BLOCKED")
        print("ENGINE HALT REQUIRED")

        raise RuntimeError(
            "Engine halted: "
            "commit confirmation unavailable."
        )

    allowed_statuses = {

        "COMMITTED",

        "RECOVERED_COMMIT",

        "NO_EVENT",

    }

    if status not in allowed_statuses:

        raise RuntimeError(
            "Unexpected commit status."
        )

    # =================================
    # RELOAD CONFIRMED CLOUD WALLET
    # =================================

    confirmed_state = load_state_exact()

    validate_wallet(confirmed_state)

    print("Cloud wallet verified.")
    print("ENGINE V8 CYCLE COMPLETED")

    return result


if __name__ == "__main__":

    main(enable_write=False)
