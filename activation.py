"""
DOGE AI SCALPER PRO
Safe Paper Activation V2.1
Market Safety Integration
Shutdown Protection
LIVE TRADING FORBIDDEN
"""

import os
import argparse

import config

from market_connection import (
    MarketCooldownError,
    connection_status,
)


# ==========================================
# 1. ACTIVATION SETTINGS
# ==========================================

VERSION = "2.1"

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
# 4. MARKET SAFETY
# ==========================================

def verify_market_safety():

    try:

        status = connection_status()

    except Exception as error:

        raise MarketCooldownError(
            "Market safety status unavailable."
        ) from error

    if not isinstance(status, dict):

        raise MarketCooldownError(
            "Invalid market safety status."
        )

    if status.get("provider") != "Binance":

        raise MarketCooldownError(
            "Unexpected market provider."
        )

    if status.get("persistent_safety") is not True:

        raise MarketCooldownError(
            "Persistent market safety unavailable."
        )

    if status.get("blocked") is not False:

        raise MarketCooldownError(
            "Persistent market lock active."
        )

    if status.get("local_halt") is not False:

        raise MarketCooldownError(
            "Local market halt active."
        )

    remaining = status.get(
        "remaining_seconds"
    )

    if (
        type(remaining) is not int
        or remaining != 0
    ):

        raise MarketCooldownError(
            "Market cooldown active or uncertain."
        )

    print(
        "MARKET SAFETY VERIFIED",
        flush=True,
    )

    return True


# ==========================================
# 5. CLOUD SAFETY
# ==========================================

def verify_cloud_safety():

    from engine_safety import load_safety

    safety = load_safety()

    if not isinstance(safety, dict):

        raise RuntimeError(
            "Invalid cloud safety status."
        )

    if safety.get("halted") is not False:

        raise RuntimeError(
            "Cloud safety lock is active."
        )

    if "pending_event_id" not in safety:

        raise RuntimeError(
            "Pending event status unavailable."
        )

    if "pending_event" not in safety:

        raise RuntimeError(
            "Pending commit status unavailable."
        )

    if safety.get("pending_event_id") is not None:

        raise RuntimeError(
            "Pending event detected."
        )

    if safety.get("pending_event") is not None:

        raise RuntimeError(
            "Pending commit detected."
        )

    print(
        "CLOUD SAFETY VERIFIED",
        flush=True,
    )

    return True


# ==========================================
# 6. RUNTIME ACTIVATION
# ==========================================

def activate_paper_mode():

    validate_base_config()

    if not activation_requested():

        raise RuntimeError(
            "Explicit activation required."
        )

    # Market safety must be verified before
    # enabling engine or database writes.

    verify_market_safety()

    verify_cloud_safety()

    verify_market_safety()

    config.ENGINE_ENABLED = True

    config.ENABLE_DATABASE_WRITES = True

    print(
        "Runtime paper activation: ENABLED",
        flush=True,
    )

    print(
        "Paper trading: ENABLED",
        flush=True,
    )

    print(
        "Live trading: DISABLED",
        flush=True,
    )


# ==========================================
# 7. RUNTIME DEACTIVATION
# ==========================================

def deactivate_paper_mode():

    config.ENGINE_ENABLED = False

    config.ENABLE_DATABASE_WRITES = False

    print(
        "Runtime paper activation: DISABLED",
        flush=True,
    )

    print(
        "Database writes: DISABLED",
        flush=True,
    )


# ==========================================
# 8. RECOVER PENDING COMMIT
# ==========================================

def recover_startup():

    validate_base_config()

    if not activation_requested():

        raise RuntimeError(
            "Explicit activation required."
        )

    # Do not start automatic recovery
    # while market safety is blocked.

    verify_market_safety()

    from engine_safety import (
        load_safety,
        recover_pending_event,
    )

    safety = load_safety()

    if not isinstance(safety, dict):

        raise RuntimeError(
            "Invalid cloud safety status."
        )

    if safety.get("halted") is False:

        verify_cloud_safety()

        return

    if safety.get("halted") is not True:

        raise RuntimeError(
            "Cloud safety status uncertain."
        )

    if safety.get("halt_reason") != "PENDING_COMMIT":

        raise RuntimeError(
            "Cloud safety lock is active."
        )

    if not safety.get("pending_event_id"):

        raise RuntimeError(
            "Pending event ID missing."
        )

    if not isinstance(
        safety.get("pending_event"),
        dict,
    ):

        raise RuntimeError(
            "Pending event payload missing."
        )

    try:

        verify_market_safety()

        config.ENGINE_ENABLED = True

        config.ENABLE_DATABASE_WRITES = True

        result = recover_pending_event(
            enable_write=True
        )

        if not isinstance(result, dict):

            raise RuntimeError(
                "Invalid recovery result."
            )

        if result.get("status") not in {
            "PENDING_COMMIT_RECOVERED",
            "ENGINE_READY",
        }:

            raise RuntimeError(
                "Pending recovery failed."
            )

        verify_cloud_safety()

        print(
            "Startup recovery: PASSED",
            flush=True,
        )

    finally:

        deactivate_paper_mode()


# ==========================================
# 9. PROTECTED RUNNER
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

    validate_base_config()

    try:

        if not activation_requested():

            raise RuntimeError(
                "Explicit activation required."
            )

        print("=" * 45, flush=True)

        print(
            "DOGE AI SCALPER PRO",
            flush=True,
        )

        print(
            "PAPER ACTIVATION V" + VERSION,
            flush=True,
        )

        print(
            "MODE: PAPER TRADING",
            flush=True,
        )

        print(
            "LIVE TRADING: DISABLED",
            flush=True,
        )

        print("=" * 45, flush=True)

        # First market safety gate.

        verify_market_safety()

        # Recover only previously pending
        # database operations.

        recover_startup()

        # Verify safety again before activation.

        verify_market_safety()

        activate_paper_mode()

        import runner

        from shutdown_guard import (
            drain_open_position,
        )

        # Final verification before running.

        verify_market_safety()

        runner.STOP_EVENT.clear()

        runner.install_signal_handlers()

        result = runner.run_loop(

            enable_write=True,

            max_cycles=max_cycles,

        )

        if not isinstance(result, dict):

            raise RuntimeError(
                "Invalid runner result."
            )

        if result.get("status") == "MARKET_BLOCKED":

            raise MarketCooldownError(
                "Runner stopped by market safety."
            )

        if result.get("status") != "STOPPED":

            raise RuntimeError(
                "Unexpected runner status."
            )

        print(
            "Normal runner stop confirmed",
            flush=True,
        )

        print(
            "Starting shutdown protection",
            flush=True,
        )

        # Shutdown Guard V1.1 independently
        # verifies market safety before requesting
        # any execution price.

        shutdown_result = drain_open_position(

            enable_write=True,

            max_seconds=420,

        )

        if not isinstance(shutdown_result, dict):

            raise RuntimeError(
                "Invalid shutdown result."
            )

        if shutdown_result.get("status") != "SAFE_SHUTDOWN":

            raise RuntimeError(
                "Shutdown protection failed."
            )

        if shutdown_result.get("position_open") is not False:

            raise RuntimeError(
                "Position remains open."
            )

        verify_cloud_safety()

        print(
            "PROTECTED SHUTDOWN PASSED",
            flush=True,
        )

        return {

            **result,

            "shutdown_status": "SAFE_SHUTDOWN",

            "position_open": False,

        }

    except MarketCooldownError:

        print("=" * 45, flush=True)

        print(
            "ACTIVATION STATUS: MARKET_BLOCKED",
            flush=True,
        )

        print(
            "MARKET RETRIES: DISABLED",
            flush=True,
        )

        print(
            "NO FORCED EXIT",
            flush=True,
        )

        print(
            "MANUAL SAFETY REVIEW REQUIRED",
            flush=True,
        )

        print(
            "SAFE SHUTDOWN NOT CONFIRMED",
            flush=True,
        )

        print("=" * 45, flush=True)

        raise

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
# 10. READ-ONLY CHECK
# ==========================================

def check_activation():

    validate_base_config()

    from engine_safety import load_safety

    safety = load_safety()

    print("=" * 45)

    print("DOGE AI SCALPER PRO")

    print("PAPER ACTIVATION V" + VERSION)

    print("MODE: READ ONLY")

    print("=" * 45)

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
        safety.get("halted"),
    )

    print(
        "Pending event:",
        safety.get("pending_event_id") is not None,
    )

    market_ready = False

    try:

        verify_market_safety()

        market_ready = True

        print(
            "Market safety: READY"
        )

    except MarketCooldownError:

        print(
            "Market safety: BLOCKED"
        )

        print(
            "Paper activation: DENIED"
        )

    print("Database writes: NONE")

    print("Binance requests: NONE")

    print("READ-ONLY CHECK COMPLETED")

    print("=" * 45)

    return {

        "status": "READ_ONLY",

        "market_ready": market_ready,

        "engine_enabled": False,

        "database_writes": False,

        "live_trading": False,

    }


# ==========================================
# 11. COMMAND LINE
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


# ==========================================
# 12. SAFE STARTUP
# ==========================================

if __name__ == "__main__":

    main()
