
"""
DOGE AI SCALPER PRO
Persistent Engine Safety V1.0
PAPER TRADING ONLY
"""

import config

from storage import request_db

from cloud_writer import validate_write_mode

from commit_recovery import (
    safe_commit,
    reconcile_commit,
)


def load_safety():

    rows = request_db(
        method="GET",
        table="engine_safety",
        params={
            "id": "eq.1",
            "select": "*",
        },
        exact=True,
    )

    if not isinstance(rows, list):

        raise RuntimeError(
            "Invalid safety response."
        )

    if len(rows) != 1:

        raise RuntimeError(
            "Safety lock missing."
        )

    safety = rows[0]

    if not isinstance(
        safety.get("halted"), bool
    ):

        raise RuntimeError(
            "Invalid safety state."
        )

    return safety


def verify_engine_ready():

    safety = load_safety()

    if safety["halted"]:

        raise RuntimeError(
            "Persistent safety lock active."
        )

    if safety.get("pending_event_id") is not None:

        raise RuntimeError(
            "Pending event exists."
        )

    if safety.get("pending_event") is not None:

        raise RuntimeError(
            "Pending event data exists."
        )

    return True


def reserve_event(event, *, enable_write=False):

    validate_write_mode(enable_write)

    if not isinstance(event, dict):

        raise RuntimeError(
            "Invalid event."
        )

    result = request_db(

        method="POST",

        table="rpc/reserve_engine_event",

        payload={
            "p_event_id": event["p_event_id"],
            "p_event": event,
        },

        exact=True,

    )

    if result is True:
        return True

    if result is False:
        return False

    raise RuntimeError(
        "Invalid reservation response."
    )


def release_event(event_id, *, enable_write=False):

    validate_write_mode(enable_write)

    result = request_db(

        method="POST",

        table="rpc/release_engine_event",

        payload={
            "p_event_id": event_id,
        },

        exact=True,

    )

    if result is True:
        return True

    if result is False:
        return False

    raise RuntimeError(
        "Invalid release response."
    )


def protected_commit(event, *, enable_write=False):

    validate_write_mode(enable_write)

    verify_engine_ready()

    if event is None:

        return {
            "saved": False,
            "status": "NO_EVENT",
        }

    # Reserve before submitting commit

    reserved = reserve_event(
        event,
        enable_write=True,
    )

    if reserved is not True:

        raise RuntimeError(
            "Event reservation rejected."
        )

    print("Event reservation: CONFIRMED")

    # Execute protected commit

    result = safe_commit(
        event,
        enable_write=True,
    )

    if result.get("saved") is not True:

        raise RuntimeError(
            "Commit uncertain. "
            "Persistent lock retained."
        )

    if result.get("status") not in (
        "COMMITTED",
        "RECOVERED_COMMIT",
    ):

        raise RuntimeError(
            "Unexpected commit status."
        )

    # Release only confirmed operation

    released = release_event(
        event["p_event_id"],
        enable_write=True,
    )

    if released is not True:

        raise RuntimeError(
            "Safety release not confirmed."
        )

    verify_engine_ready()

    print("Safety release: CONFIRMED")

    return result


def recover_pending_event(*, enable_write=False):

    validate_write_mode(enable_write)

    safety = load_safety()

    if not safety["halted"]:

        verify_engine_ready()

        return {
            "status": "ENGINE_READY",
        }

    event = safety.get("pending_event")

    event_id = safety.get("pending_event_id")

    if not isinstance(event, dict):

        raise RuntimeError(
            "Engine halted. "
            "Manual review required."
        )

    if event.get("p_event_id") != event_id:

        raise RuntimeError(
            "Pending event mismatch."
        )

    if safety.get("halt_reason") != "PENDING_COMMIT":

        raise RuntimeError(
            "Unexpected halt reason."
        )

    # Check existing commit without resending

    result = reconcile_commit(event)

    if result.get("saved") is not True:

        raise RuntimeError(
            "Pending commit unresolved. "
            "Engine remains halted."
        )

    released = release_event(
        event_id,
        enable_write=True,
    )

    if released is not True:

        raise RuntimeError(
            "Recovery release failed."
        )

    verify_engine_ready()

    return {
        "saved": True,
        "status": "PENDING_COMMIT_RECOVERED",
    }


def main():

    if not config.PAPER_TRADING:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING:

        raise RuntimeError(
            "Live trading forbidden."
        )

    safety = load_safety()

    print("ENGINE SAFETY V1.0")

    print("Cloud safety connection: PASSED")

    print("Engine halted:", safety["halted"])

    print(
        "Pending event:",
        safety.get("pending_event_id")
        is not None,
    )

    print("Safety inspection completed.")
    print("No database writes performed.")


if __name__ == "__main__":

    main()
