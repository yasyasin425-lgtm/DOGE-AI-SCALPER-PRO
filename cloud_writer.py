
"""
DOGE AI SCALPER PRO
Cloud Writer V1.0
Atomic Commit V2.2
PAPER TRADING ONLY
"""

import time
import config

from copy import deepcopy

from money import decimal_value
from storage import request_db


# =====================================
# SAFETY PROTECTION
# =====================================

def validate_write_mode(enable_write):

    if not config.PAPER_TRADING:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING:

        raise RuntimeError(
            "Live trading is forbidden."
        )

    if not config.ENGINE_ENABLED:

        raise RuntimeError(
            "Engine is disabled."
        )

    if not config.ENABLE_DATABASE_WRITES:

        raise RuntimeError(
            "Database writes are disabled."
        )

    if enable_write is not True:

        raise RuntimeError(
            "Explicit write permission required."
        )


# =====================================
# WALLET VALIDATION
# =====================================

def validate_wallet(state):

    if not isinstance(state, dict):

        raise RuntimeError(
            "Invalid wallet."
        )

    required = {
        "balance",
        "realized_pnl",
        "position",
        "closed_trades",
        "day_start_balance",
        "daily_realized_pnl",
    }

    if not required.issubset(state):

        raise RuntimeError(
            "Incomplete wallet."
        )

    balance = decimal_value(
        state["balance"]
    )

    if balance < 0:

        raise RuntimeError(
            "Negative balance."
        )

    decimal_value(
        state["realized_pnl"]
    )

    if not isinstance(
        state["closed_trades"], list
    ):

        raise RuntimeError(
            "Invalid trade history."
        )


# =====================================
# EVENT PREPARATION
# =====================================

def build_event(
    original_state,
    result,
    candle_time=None,
):

    old = deepcopy(original_state)

    new = deepcopy(result["state"])

    decision = deepcopy(
        result["decision"]
    )

    validate_wallet(old)
    validate_wallet(new)

    action = decision["action"]

    old_trades = old["closed_trades"]
    new_trades = new["closed_trades"]

    if (
        new_trades[:len(old_trades)]
        != old_trades
    ):

        raise RuntimeError(
            "Original trade history changed."
        )

    signals = deepcopy(
        result.get("signals", [])
    )

    if not isinstance(signals, list):

        raise RuntimeError(
            "Invalid signal history."
        )

    # =================================
    # ENTRY EVENT
    # =================================

    if action == "BUY":

        if old["position"] is not None:

            raise RuntimeError(
                "Position already open."
            )

        position = new["position"]

        if not isinstance(position, dict):

            raise RuntimeError(
                "Missing new position."
            )

        if candle_time is None:

            raise RuntimeError(
                "Missing entry candle."
            )

        candle_time = int(candle_time)

        event_time = int(
            position["execution_timestamp"]
        )

        if event_time <= candle_time:

            raise RuntimeError(
                "Invalid entry timestamp."
            )

        if int(
            position["signal_candle_time"]
        ) != candle_time:

            raise RuntimeError(
                "Entry candle mismatch."
            )

        event_type = "ENTRY"

        event_id = (
            f"{config.SYMBOL}:ENTRY:"
            f"{candle_time}"
        )

    # =================================
    # EXIT EVENT
    # =================================

    elif action == "SELL":

        position = old["position"]

        if not isinstance(position, dict):

            raise RuntimeError(
                "No position to close."
            )

        if new["position"] is not None:

            raise RuntimeError(
                "Position was not closed."
            )

        if len(new_trades) != len(old_trades) + 1:

            raise RuntimeError(
                "Invalid exit trade count."
            )

        trade = new_trades[-1]

        entry_time = int(
            position["execution_timestamp"]
        )

        event_time = int(
            trade["exit_execution_timestamp"]
        )

        if event_time < entry_time:

            raise RuntimeError(
                "Invalid exit timestamp."
            )

        if int(
            trade["entry_execution_timestamp"]
        ) != entry_time:

            raise RuntimeError(
                "Exit position mismatch."
            )

        event_type = "EXIT"

        event_id = (
            f"{config.SYMBOL}:EXIT:"
            f"{entry_time}"
        )

        candle_time = None

        signals = []

    # =================================
    # SIGNAL EVENT
    # =================================

    elif action == "HOLD":

        if old["position"] is not None:

            return None

        if candle_time is None:

            return None

        candle_time = int(candle_time)

        event_time = int(
            time.time() * 1000
        )

        event_type = "SIGNAL"

        event_id = (
            f"{config.SYMBOL}:SIGNAL:"
            f"{candle_time}"
        )

        for key in (
            "balance",
            "realized_pnl",
            "position",
            "closed_trades",
        ):

            if old[key] != new[key]:

                raise RuntimeError(
                    "Signal changed wallet."
                )

    else:

        raise RuntimeError(
            "Unknown engine action."
        )

    if event_time <= 0:

        raise RuntimeError(
            "Invalid event time."
        )

    if (
        candle_time is not None
        and candle_time <= 0
    ):

        raise RuntimeError(
            "Invalid candle time."
        )

    return {

        "p_event_id": event_id,

        "p_event_type": event_type,

        "p_event_time": event_time,

        "p_candle_time": candle_time,

        "p_expected_state": old,

        "p_state": new,

        "p_signals": signals,

        "p_payload": {

            "symbol": config.SYMBOL,

            "paper_trading": True,

            "live_trading": False,

            "writer_version": "1.0",

            "decision": decision,

        },

    }


# =====================================
# ATOMIC CLOUD COMMIT
# =====================================

def commit_event(
    event,
    *,
    enable_write=False,
):

    validate_write_mode(
        enable_write
    )

    if event is None:

        return {
            "saved": False,
            "status": "NO_EVENT",
        }

    result = request_db(

        method="POST",

        table="rpc/commit_engine_event",

        payload=event,

        exact=True,

    )

    if result is True:

        return {
            "saved": True,
            "status": "COMMITTED",
        }

    if result is False:

        return {
            "saved": False,
            "status": "DUPLICATE_OR_OLD",
        }

    raise RuntimeError(
        "Unexpected database response."
    )
