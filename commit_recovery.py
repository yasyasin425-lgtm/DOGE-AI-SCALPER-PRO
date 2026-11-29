
"""
DOGE AI SCALPER PRO
Commit Recovery V1.0
PAPER TRADING ONLY
"""

import time
import requests

from storage import (
    request_db,
    load_state_exact,
)

from cloud_writer import (
    commit_event,
    validate_write_mode,
)


MAX_RECOVERY_ATTEMPTS = 3
RECOVERY_DELAY_SECONDS = 2


def find_saved_event(event_id):

    rows = request_db(
        method="GET",
        table="engine_events",
        params={
            "event_id": f"eq.{event_id}",
            "select": (
                "event_id,event_type,"
                "event_time,candle_time,payload"
            ),
            "limit": 1,
        },
        exact=True,
    )

    if not isinstance(rows, list):

        raise RuntimeError(
            "Invalid recovery response."
        )

    if not rows:
        return None

    return rows[0]


def verify_saved_event(saved, expected):

    fields = {
        "event_id": "p_event_id",
        "event_type": "p_event_type",
        "event_time": "p_event_time",
        "candle_time": "p_candle_time",
        "payload": "p_payload",
    }

    for saved_key, expected_key in fields.items():

        if saved.get(saved_key) != expected.get(
            expected_key
        ):

            raise RuntimeError(
                "Saved event does not match."
            )

    return True


def reconcile_commit(event):

    for attempt in range(MAX_RECOVERY_ATTEMPTS):

        try:

            saved = find_saved_event(
                event["p_event_id"]
            )

            if saved is not None:

                verify_saved_event(
                    saved,
                    event,
                )

                current_state = load_state_exact()

                return {
                    "saved": True,
                    "status": "RECOVERED_COMMIT",
                    "state": current_state,
                    "retry_allowed": False,
                }

        except (
            requests.RequestException,
            RuntimeError,
        ):

            pass

        if attempt < MAX_RECOVERY_ATTEMPTS - 1:

            time.sleep(
                RECOVERY_DELAY_SECONDS
            )

    return {
        "saved": None,
        "status": "COMMIT_UNCERTAIN",
        "state": None,
        "retry_allowed": False,
        "halt_required": True,
    }


def safe_commit(event, *, enable_write=False):

    validate_write_mode(enable_write)

    if event is None:

        return {
            "saved": False,
            "status": "NO_EVENT",
            "retry_allowed": False,
        }

    try:

        result = commit_event(
            event,
            enable_write=True,
        )

    except (
        requests.RequestException,
        RuntimeError,
    ):

        print(
            "Commit confirmation unavailable."
        )

        return reconcile_commit(event)

    if result.get("status") == "COMMITTED":

        return {
            "saved": True,
            "status": "COMMITTED",
            "retry_allowed": False,
        }

    if result.get("status") == "DUPLICATE_OR_OLD":

        return reconcile_commit(event)

    return {
        "saved": None,
        "status": "COMMIT_UNCERTAIN",
        "retry_allowed": False,
        "halt_required": True,
    }
