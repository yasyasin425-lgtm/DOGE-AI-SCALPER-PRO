
"""
DOGE AI SCALPER PRO
Safe Cloud Commit API Test V1.0
PAPER TRADING ONLY
"""

import config

from storage import (
    request_db,
    load_state_exact,
    load_signal_history,
    load_last_engine_candle,
)


def load_events():

    return request_db(
        method="GET",
        table="engine_events",
        params={
            "select": "event_id",
            "order": "event_id.asc",
        },
        exact=True,
    )


def main():

    print("SAFE CLOUD COMMIT API TEST")

    # =================================
    # SAFETY SETTINGS
    # =================================

    assert config.PAPER_TRADING is True
    assert config.LIVE_TRADING is False
    assert config.ENGINE_ENABLED is False
    assert config.ENABLE_DATABASE_WRITES is False

    print("Safety settings: PASSED")

    # =================================
    # ORIGINAL CLOUD DATA
    # =================================

    original_state = load_state_exact()

    original_signals = load_signal_history(
        exact=True
    )

    original_checkpoint = (
        load_last_engine_candle()
    )

    original_events = load_events()

    if original_state["position"] is not None:

        raise RuntimeError(
            "Test requires no open position."
        )

    print("Cloud connection: PASSED")

    # =================================
    # SAFE COMMIT RPC
    # =================================

    result = request_db(

        method="POST",

        table="rpc/test_engine_commit",

        payload={},

        exact=True,

    )

    if not isinstance(result, dict):

        raise RuntimeError(
            "Invalid API response."
        )

    required_checks = (

        "passed",

        "valid_commit",

        "event_saved",

        "checkpoint_saved",

        "signal_saved",

        "duplicate_blocked",

        "rollback_successful",

        "wallet_unchanged",

        "history_unchanged",

    )

    for check in required_checks:

        if result.get(check) is not True:

            raise RuntimeError(
                f"Failed check: {check}"
            )

        print(f"{check}: PASSED")

    # =================================
    # VERIFY ORIGINAL WALLET
    # =================================

    if load_state_exact() != original_state:

        raise RuntimeError(
            "Wallet changed."
        )

    print("Wallet protection: PASSED")

    # =================================
    # VERIFY ORIGINAL SIGNALS
    # =================================

    if load_signal_history(
        exact=True
    ) != original_signals:

        raise RuntimeError(
            "Signal history changed."
        )

    print("Signal protection: PASSED")

    # =================================
    # VERIFY ORIGINAL CHECKPOINT
    # =================================

    if (
        load_last_engine_candle()
        != original_checkpoint
    ):

        raise RuntimeError(
            "Checkpoint changed."
        )

    print("Checkpoint protection: PASSED")

    # =================================
    # VERIFY ORIGINAL EVENTS
    # =================================

    if load_events() != original_events:

        raise RuntimeError(
            "Event history changed."
        )

    print("Event protection: PASSED")

    # =================================
    # FINAL RESULT
    # =================================

    print("Database writes: DISABLED")
    print("Live trading: DISABLED")
    print("ALL 15 SAFE COMMIT CHECKS PASSED")


if __name__ == "__main__":

    main()
