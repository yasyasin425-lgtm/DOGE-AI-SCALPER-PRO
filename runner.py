
"""
DOGE AI SCALPER PRO
Continuous Runner V1.0
PAPER TRADING ONLY
"""

import argparse
import signal
import time
import threading

from datetime import datetime, timezone

import config

from engine_v10 import main as run_engine

from storage import load_state_exact

from storage_fast import load_safety_status


# ==========================================
# 1. RUNNER SETTINGS
# ==========================================

ENTRY_INTERVAL = 60

EXIT_INTERVAL = 5

MAX_CONSECUTIVE_ERRORS = 3

ERROR_RETRY_SECONDS = 15

STOP_EVENT = threading.Event()


# ==========================================
# 2. LOGGING
# ==========================================

def log(message):

    timestamp = datetime.now(
        timezone.utc
    ).isoformat()

    print(
        f"[{timestamp}] {message}",
        flush=True,
    )


# ==========================================
# 3. GRACEFUL SHUTDOWN
# ==========================================

def request_shutdown(signum=None, frame=None):

    log("Shutdown requested.")

    STOP_EVENT.set()


def install_signal_handlers():

    signal.signal(
        signal.SIGINT,
        request_shutdown,
    )

    signal.signal(
        signal.SIGTERM,
        request_shutdown,
    )


# ==========================================
# 4. SAFETY VALIDATION
# ==========================================

def validate_runner_mode(enable_write=False):

    if config.PAPER_TRADING is not True:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING is not False:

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

    if enable_write:

        if not config.ENGINE_ENABLED:

            raise RuntimeError(
                "Engine activation required."
            )

        if not config.ENABLE_DATABASE_WRITES:

            raise RuntimeError(
                "Database writes disabled."
            )

    else:

        if config.ENGINE_ENABLED:

            raise RuntimeError(
                "Dry run requires disabled engine."
            )


# ==========================================
# 5. DETERMINE CYCLE INTERVAL
# ==========================================

def get_cycle_interval(wallet):

    if wallet.get("position") is not None:

        return EXIT_INTERVAL

    return ENTRY_INTERVAL


# ==========================================
# 6. VERIFY PERSISTENT SAFETY
# ==========================================

def verify_runner_safety(enable_write=False):

    safety = load_safety_status()

    if not enable_write:

        return safety

    if safety["halted"]:

        if (
            safety.get("halt_reason")
            != "PENDING_COMMIT"
        ):

            raise RuntimeError(
                "Persistent safety lock active."
            )

    return safety


# ==========================================
# 7. CONTINUOUS ENGINE LOOP
# ==========================================

def run_loop(
    *,
    enable_write=False,
    max_cycles=None,
):

    validate_runner_mode(
        enable_write
    )

    if max_cycles is not None:

        if max_cycles < 1:

            raise ValueError(
                "Invalid cycle limit."
            )

    completed_cycles = 0

    consecutive_errors = 0

    log("=" * 45)

    log("DOGE AI SCALPER PRO")

    log("CONTINUOUS RUNNER V1.0")

    log("Live trading: DISABLED")

    log(
        "Mode: PAPER WRITE"
        if enable_write
        else "Mode: DRY RUN"
    )

    log("=" * 45)

    while not STOP_EVENT.is_set():

        started_at = time.monotonic()

        try:

            validate_runner_mode(
                enable_write
            )

            verify_runner_safety(
                enable_write
            )

            result = run_engine(
                enable_write=enable_write
            )

            status = result.get(
                "status"
            )

            allowed_statuses = {

                "DRY_RUN",

                "COMMITTED",

                "RECOVERED_COMMIT",

                "NO_EVENT",

            }

            if status not in allowed_statuses:

                raise RuntimeError(
                    "Unexpected engine status."
                )

            wallet = load_state_exact()

            interval = get_cycle_interval(
                wallet
            )

            consecutive_errors = 0

            completed_cycles += 1

            log(
                f"Cycle {completed_cycles}: "
                f"{status}"
            )

            if wallet.get("position") is not None:

                log("Monitoring open position.")

            else:

                log("Waiting for entry analysis.")

            if max_cycles is not None:

                if completed_cycles >= max_cycles:

                    log("Cycle limit reached.")

                    break

            elapsed = (
                time.monotonic()
                - started_at
            )

            delay = max(
                0.5,
                interval - elapsed,
            )

            log(
                f"Next cycle in "
                f"{delay:.1f} seconds."
            )

            STOP_EVENT.wait(delay)

        except Exception as error:

            consecutive_errors += 1

            log(f"Cycle error: {type(error).__name__} | HTTP status: {getattr(getattr(error, 'response', None), 'status_code', None)}")

            # Never automatically retry writes
            # after an unexpected failure.

            if enable_write:

                log(
                    "Write-mode error. "
                    "Runner stopped for safety."
                )

                raise

            if (
                consecutive_errors
                >= MAX_CONSECUTIVE_ERRORS
            ):

                log(
                    "Maximum consecutive "
                    "errors reached."
                )

                raise

            log(
                "Retrying read-only cycle."
            )

            STOP_EVENT.wait(
                ERROR_RETRY_SECONDS
            )

    log("Runner stopped safely.")

    return {

        "status": "STOPPED",

        "completed_cycles": completed_cycles,

        "live_trading": False,

    }


# ==========================================
# 8. COMMAND LINE INTERFACE
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(

        "--cycles",

        type=int,

        default=3,

        help="Maximum test cycles.",

    )

    parser.add_argument(

        "--continuous",

        action="store_true",

        help="Run continuously in dry-run mode.",

    )

    args = parser.parse_args()

    install_signal_handlers()

    max_cycles = (

        None

        if args.continuous

        else args.cycles

    )

    return run_loop(

        enable_write=False,

        max_cycles=max_cycles,

    )


if __name__ == "__main__":

    main()
