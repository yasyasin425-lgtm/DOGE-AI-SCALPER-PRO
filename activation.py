
"""
DOGE AI SCALPER PRO
Safe Paper Activation V2.0
Shutdown Protection
LIVE TRADING FORBIDDEN
"""

import os
import argparse

import config


# ==========================================
# 1. ACTIVATION SETTINGS
# ==========================================

ACTIVATION_VARIABLE = "DOGE_PAPER_ACTIVATION"

ACTIVATION_VALUE = "ENABLE_PAPER_ONLY"


# ==========================================
# 2. BASE CONFIGURATION
# ==========================================

def validate_base_config():

    if config.PAPER_TRADING is not True:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING is not False:

        raise RuntimeError(
            "Live trading forbidden."
        )

    if config.ENGINE_ENABLED is not False:

        raise RuntimeError(
            "Default engine must be disabled."
        )

    if config.ENABLE_DATABASE_WRITES is not False:

        raise RuntimeError(
            "Default writes must be disabled."
        )


# ==========================================
# 3. ACTIVATION AUTHORIZATION
# ==========================================

def activation_requested():

    return (

        os.environ.get(
            ACTIVATION_VARIABLE,
            ""
        )

        == ACTIVATION_VALUE

    )


# ==========================================
# 4. CLOUD SAFETY
# ==========================================

def verify_cloud_safety():

    from engine_safety import load_safety

    safety = load_safety()

    if safety["halted"]:

        raise RuntimeError(
            "Cloud safety lock is active."
        )

    if safety.get("pending_event_id") is not None:

        raise RuntimeError(
            "Pending event detected."
        )

    if safety.get("pending_event") is not None:

        raise RuntimeError(
            "Pending commit detected."
        )

    return True


# ==========================================
# 5. RUNTIME ACTIVATION
# ==========================================

def activate_paper_mode():

    validate_base_config()

    if not activation_requested():

        raise RuntimeError(
            "Explicit activation required."
        )

    verify_cloud_safety()

    config.ENGINE_ENABLED = True

    config.ENABLE_DATABASE_WRITES = True

    print(
        "Runtime paper activation: ENABLED",
        flush=True,
    )

    print("Live trading: DISABLED")


# ==========================================
# 6. RUNTIME DEACTIVATION
# ==========================================

def deactivate_paper_mode():

    config.ENGINE_ENABLED = False

    config.ENABLE_DATABASE_WRITES = False

    print(
        "Runtime paper activation: DISABLED",
        flush=True,
    )


# ==========================================
# 7. RECOVER PENDING COMMIT
# ==========================================

def recover_startup():

    validate_base_config()

    if not activation_requested():

        raise RuntimeError(
            "Explicit activation required."
        )

    from engine_safety import (
        load_safety,
        recover_pending_event,
    )

    safety = load_safety()

    if not safety["halted"]:

        return

    if safety.get("halt_reason") != "PENDING_COMMIT":

        raise RuntimeError(
            "Cloud safety lock is active."
        )

    try:

        config.ENGINE_ENABLED = True

        config.ENABLE_DATABASE_WRITES = True

        result = recover_pending_event(
            enable_write=True
        )

        if result.get("status") not in {
            "PENDING_COMMIT_RECOVERED",
            "ENGINE_READY",
        }:

            raise RuntimeError(
                "Pending recovery failed."
            )

        print("Startup recovery: PASSED")

    finally:

        deactivate_paper_mode()


# ==========================================
# 8. PROTECTED RUNNER
# ==========================================

def start_paper_runner(max_cycles=3):

    if type(max_cycles) is not int:

        raise ValueError(
            "Invalid cycle count."
        )

    if not 1 <= max_cycles <= 30:

        raise ValueError(
            "Cycle count must be 1-30."
        )

    try:

        recover_startup()

        activate_paper_mode()

        import runner

        from shutdown_guard import (
            drain_open_position,
        )

        runner.STOP_EVENT.clear()

        runner.install_signal_handlers()

        result = runner.run_loop(

            enable_write=True,

            max_cycles=max_cycles,

        )

        if result.get("status") != "STOPPED":

            raise RuntimeError(
                "Unexpected runner status."
            )

        print("Normal runner stop confirmed")

        print("Starting shutdown protection")

        shutdown_result = drain_open_position(

            enable_write=True,

            max_seconds=420,

        )

        if shutdown_result.get("status") != "SAFE_SHUTDOWN":

            raise RuntimeError(
                "Shutdown protection failed."
            )

        if shutdown_result.get("position_open") is not False:

            raise RuntimeError(
                "Position remains open."
            )

        print("PROTECTED SHUTDOWN PASSED")

        return {

            **result,

            "shutdown_status": "SAFE_SHUTDOWN",

            "position_open": False,

        }

    except Exception:

        print(
            "WARNING: RUNNER INTERRUPTED",
            flush=True,
        )

        print(
            "Manual safety verification required.",
            flush=True,
        )

        raise

    finally:

        deactivate_paper_mode()


# ==========================================
# 9. READ-ONLY CHECK
# ==========================================

def check_activation():

    validate_base_config()

    from engine_safety import load_safety

    safety = load_safety()

    print("PAPER ACTIVATION V2.0")

    print("Paper trading: ENABLED")

    print("Live trading: DISABLED")

    print("Default engine: DISABLED")

    print("Default database writes: DISABLED")

    print("Shutdown protection: AVAILABLE")

    print(
        "Activation requested:",
        activation_requested(),
    )

    print(
        "Cloud safety halted:",
        safety["halted"],
    )

    print("Database writes: NONE")

    print("ACTIVATION CHECK PASSED")


# ==========================================
# 10. COMMAND LINE
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(

        "--activate",

        action="store_true",

        help="Explicit paper activation.",

    )

    parser.add_argument(

        "--cycles",

        type=int,

        default=3,

    )

    args = parser.parse_args()

    if args.activate:

        return start_paper_runner(

            max_cycles=args.cycles

        )

    return check_activation()


if __name__ == "__main__":

    main()
