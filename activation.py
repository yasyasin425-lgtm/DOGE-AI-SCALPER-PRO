
"""
DOGE AI SCALPER PRO
Safe Paper Activation V1.0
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
# 2. VALIDATE BASE CONFIGURATION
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
# 3. CHECK ACTIVATION AUTHORIZATION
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
# 4. CHECK CLOUD SAFETY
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
# 5. TEMPORARY RUNTIME ACTIVATION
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

    print("Runtime paper activation: ENABLED")

    print("Live trading: DISABLED")


# ==========================================
# 6. DEACTIVATE RUNTIME
# ==========================================

def deactivate_paper_mode():

    config.ENGINE_ENABLED = False

    config.ENABLE_DATABASE_WRITES = False

    print("Runtime paper activation: DISABLED")


# ==========================================
# 7. SAFE RUNNER START
# ==========================================

def start_paper_runner(max_cycles=3):

    if not isinstance(max_cycles, int):

        raise ValueError(
            "Invalid cycle count."
        )

    if not 1 <= max_cycles <= 30:

        raise ValueError(
            "Cycle count must be 1-30."
        )

    try:

        activate_paper_mode()

        # Import after runtime activation.

        import runner

        runner.install_signal_handlers()

        return runner.run_loop(

            enable_write=True,

            max_cycles=max_cycles,

        )

    finally:

        deactivate_paper_mode()


# ==========================================
# 8. READ-ONLY ACTIVATION CHECK
# ==========================================

def check_activation():

    validate_base_config()

    from engine_safety import load_safety

    safety = load_safety()

    print("PAPER ACTIVATION V1.0")

    print("Paper trading: ENABLED")

    print("Live trading: DISABLED")

    print("Default engine: DISABLED")

    print("Default database writes: DISABLED")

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
# 9. COMMAND LINE INTERFACE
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
