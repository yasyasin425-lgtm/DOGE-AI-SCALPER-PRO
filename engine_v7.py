
"""
DOGE AI SCALPER PRO
Cloud Engine V7.0
PAPER TRADING ONLY
"""

import config
import simplejson

from copy import deepcopy

from storage import (
    load_state_exact,
    load_signal_history,
    load_last_engine_candle,
)

from strategy import analyze_market

from engine import (
    validate_wallet,
    prepare_execution,
)

from paper_engine_v3 import (
    run_cycle,
    run_exit_cycle,
)

from cloud_writer import (
    build_event,
    commit_event,
)


# =====================================
# ENGINE SAFETY
# =====================================

def validate_mode():

    if not config.PAPER_TRADING:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING:

        raise RuntimeError(
            "Live trading forbidden."
        )

    if (
        config.ENGINE_ENABLED
        != config.ENABLE_DATABASE_WRITES
    ):

        raise RuntimeError(
            "Inconsistent engine settings."
        )


# =====================================
# EXACT FINANCIAL PRECISION
# =====================================

def validate_precision(value):

    encoded = simplejson.dumps(
        value,
        use_decimal=True,
        allow_nan=False,
    )

    decoded = simplejson.loads(
        encoded,
        use_decimal=True,
    )

    if decoded != value:

        raise RuntimeError(
            "Financial precision mismatch."
        )


# =====================================
# PROTECT EXISTING SIGNALS
# =====================================

def protect_signals(result, history):

    result = deepcopy(result)

    existing = {
        int(item["candle_time"])
        for item in history
    }

    protected = []

    for signal in result.get(
        "signals", []
    ):

        candle = int(
            signal["candle_time"]
        )

        if candle in existing:
            continue

        protected.append(signal)

        existing.add(candle)

    result["signals"] = protected

    return result


# =====================================
# VERIFY READ-ONLY MODE
# =====================================

def verify_read_only(
    original_state,
    original_history,
    original_checkpoint,
):

    if load_state_exact() != original_state:

        raise RuntimeError(
            "Cloud wallet changed."
        )

    if load_signal_history(
        exact=True
    ) != original_history:

        raise RuntimeError(
            "Cloud signals changed."
        )

    if (
        load_last_engine_candle()
        != original_checkpoint
    ):

        raise RuntimeError(
            "Cloud checkpoint changed."
        )


# =====================================
# PREPARE ENGINE CYCLE
# =====================================

def prepare_cycle(
    original_state,
    history,
    checkpoint,
):

    # Monitor existing position first.
    # Exit does not require a new candle.

    if original_state.get(
        "position"
    ) is not None:

        result = run_exit_cycle(
            original_state
        )

        return build_event(
            original_state,
            result,
        )

    # Analyze market for new entry.

    snapshot, candles = analyze_market()

    candle_time = int(
        snapshot["candle_time"]
    )

    # Prevent processing old candles.

    if (
        checkpoint is not None
        and candle_time <= checkpoint
    ):

        print(
            "Candle already processed."
        )

        return None

    # Protect historical signals.

    existing = {
        int(item["candle_time"])
        for item in history
    }

    if candle_time in existing:

        print(
            "Historical signal protected."
        )

        return None

    # Validate current execution price.

    snapshot = prepare_execution(
        original_state,
        snapshot,
    )

    result = run_cycle(
        original_state,
        snapshot,
        candles,
    )

    result = protect_signals(
        result,
        history,
    )

    validate_wallet(
        result["state"]
    )

    return build_event(
        original_state,
        result,
        candle_time,
    )


# =====================================
# MAIN ENGINE
# =====================================

def main(*, enable_write=False):

    validate_mode()

    print("DOGE AI SCALPER PRO V7")
    print("Mode: PAPER TRADING")

    original_state = load_state_exact()

    original_history = load_signal_history(
        exact=True
    )

    checkpoint = load_last_engine_candle()

    validate_wallet(
        original_state
    )

    state_backup = deepcopy(
        original_state
    )

    history_backup = deepcopy(
        original_history
    )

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

    # =================================
    # READ-ONLY MODE
    # =================================

    if not config.ENGINE_ENABLED:

        verify_read_only(
            state_backup,
            history_backup,
            checkpoint,
        )

        print("Database writes: DISABLED")
        print("Live trading: DISABLED")
        print("Cloud data unchanged.")
        print("ENGINE V7 DRY RUN PASSED")

        return {
            "saved": False,
            "status": "DRY_RUN",
        }

    # =================================
    # EXPLICIT WRITE PERMISSION
    # =================================

    if enable_write is not True:

        raise RuntimeError(
            "Explicit write permission required."
        )

    # =================================
    # ATOMIC CLOUD SAVE
    # =================================

    result = commit_event(
        event,
        enable_write=True,
    )

    print(
        "Commit status:",
        result["status"],
    )

    return result


if __name__ == "__main__":

    main(enable_write=False)
