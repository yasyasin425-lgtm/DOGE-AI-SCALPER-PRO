
"""
DOGE AI SCALPER PRO
Cloud API Integration Test V1.0
PAPER TRADING ONLY
"""

import time
import uuid
import config

from copy import deepcopy

from storage import (
    request_db,
    load_state_exact,
    load_signal_history,
    load_last_engine_candle,
)

from cloud_writer import (
    build_event,
    commit_event,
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

    print("CLOUD API INTEGRATION TEST")

    # =================================
    # 1. SAFETY SETTINGS
    # =================================

    assert config.PAPER_TRADING is True
    assert config.LIVE_TRADING is False
    assert config.ENGINE_ENABLED is False
    assert config.ENABLE_DATABASE_WRITES is False

    print("01 Safety settings: PASSED")

    # =================================
    # 2. ORIGINAL CLOUD DATA
    # =================================

    original_state = load_state_exact()

    original_signals = load_signal_history(
        exact=True
    )

    original_checkpoint = (
        load_last_engine_candle()
    )

    original_events = load_events()

    print("02 Cloud connection: PASSED")

    if original_state["position"] is not None:

        raise RuntimeError(
            "Test requires no open position."
        )

    candle_time = max(
        [original_checkpoint or 0]
        + [
            int(item["candle_time"])
            for item in original_signals
        ]
    ) + 60000

    # =================================
    # 3. BUILD TEST EVENT
    # =================================

    result = {
        "state": deepcopy(original_state),
        "decision": {
            "action": "HOLD",
            "reason": "API integration test",
        },
        "signals": [],
    }

    event = build_event(
        original_state,
        result,
        candle_time,
    )

    if event["p_event_type"] != "SIGNAL":

        raise RuntimeError(
            "Invalid test event."
        )

    print("03 Event preparation: PASSED")

    # =================================
    # 4. WRITE GUARD
    # =================================

    try:

        commit_event(
            event,
            enable_write=True,
        )

    except RuntimeError as error:

        if str(error) != "Engine is disabled.":

            raise

        print("04 Write protection: PASSED")

    else:

        raise RuntimeError(
            "Write guard failed."
        )

    # =================================
    # 5. SERVER REJECTION TEST
    # =================================

    invalid_event = deepcopy(event)

    invalid_event["p_event_id"] = (
        "TEST-API-" + uuid.uuid4().hex
    )

    invalid_event["p_event_time"] = int(
        time.time() * 1000
    )

    # Multiple independent rejection guards.
    # This request must never be committed.

    invalid_event["p_expected_state"] = {}

    invalid_event["p_state"]["balance"] = -1

    try:

        request_db(
            method="POST",
            table="rpc/commit_engine_event",
            payload=invalid_event,
            exact=True,
        )

    except RuntimeError as error:

        message = str(error)

        if (
            "HTTP 400" not in message
            or "P0001" not in message
        ):

            raise

        print("05 Server rejection: PASSED")

    else:

        raise RuntimeError(
            "Invalid API request was accepted."
        )

    # =================================
    # 6. VERIFY WALLET
    # =================================

    if load_state_exact() != original_state:

        raise RuntimeError(
            "Cloud wallet changed."
        )

    print("06 Wallet unchanged: PASSED")

    # =================================
    # 7. VERIFY SIGNAL HISTORY
    # =================================

    if load_signal_history(
        exact=True
    ) != original_signals:

        raise RuntimeError(
            "Signal history changed."
        )

    print("07 Signal history unchanged: PASSED")

    # =================================
    # 8. VERIFY CHECKPOINT
    # =================================

    if (
        load_last_engine_candle()
        != original_checkpoint
    ):

        raise RuntimeError(
            "Engine checkpoint changed."
        )

    print("08 Checkpoint unchanged: PASSED")

    # =================================
    # 9. VERIFY EVENT HISTORY
    # =================================

    if load_events() != original_events:

        raise RuntimeError(
            "Engine event history changed."
        )

    print("09 Event history unchanged: PASSED")

    print("Database writes: DISABLED")
    print("Live trading: DISABLED")
    print("ALL 9 CLOUD API TESTS PASSED")


if __name__ == "__main__":

    main()
