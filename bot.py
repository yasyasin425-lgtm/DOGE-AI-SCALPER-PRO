"""
DOGE AI SCALPER PRO
Legacy Bot V2.0
Cloud Read-Only Compatibility Module
Supabase Authoritative Storage
Legacy Trading Disabled
Legacy Market Access Disabled
PAPER TRADING ONLY
LIVE TRADING FORBIDDEN
"""

import config


# ==========================================
# 1. MODULE SETTINGS
# ==========================================

VERSION = "2.0"

LEGACY_BOT_ENABLED = False

LEGACY_MARKET_ENABLED = False

LOCAL_STORAGE_ENABLED = False

DATABASE_WRITES_ENABLED = False

SYMBOL = config.SYMBOL

START_BALANCE = config.START_BALANCE

RISK_FRACTION = config.RISK_FRACTION

DAILY_LOSS_LIMIT = config.DAILY_LOSS_LIMIT

FEE_RATE = config.FEE_RATE

MAX_POSITION_FRACTION = config.MAX_POSITION_FRACTION

REWARD_RISK_RATIO = config.REWARD_RISK_RATIO

MIN_STOP_FRACTION = config.MIN_STOP_FRACTION


# ==========================================
# 2. LEGACY SAFETY ERROR
# ==========================================

class LegacyBotDisabledError(RuntimeError):

    pass


# ==========================================
# 3. VERIFY SAFE MODE
# ==========================================

def validate_read_only_mode():

    if config.PAPER_TRADING is not True:

        raise RuntimeError(
            "Paper trading required."
        )

    if config.LIVE_TRADING is not False:

        raise RuntimeError(
            "Live trading forbidden."
        )

    if LEGACY_BOT_ENABLED is not False:

        raise RuntimeError(
            "Legacy engine must remain disabled."
        )

    if LEGACY_MARKET_ENABLED is not False:

        raise RuntimeError(
            "Legacy market access must remain disabled."
        )

    if LOCAL_STORAGE_ENABLED is not False:

        raise RuntimeError(
            "Legacy local storage must remain disabled."
        )

    if DATABASE_WRITES_ENABLED is not False:

        raise RuntimeError(
            "Legacy database writes forbidden."
        )

    return True


# ==========================================
# 4. READ AUTHORITATIVE CLOUD WALLET
# ==========================================

def load_state():

    validate_read_only_mode()

    from storage import load_state_exact

    from engine import validate_wallet

    state = load_state_exact()

    if not isinstance(state, dict):

        raise RuntimeError(
            "Invalid cloud wallet."
        )

    validate_wallet(state)

    return state


# ==========================================
# 5. READ CLOUD SIGNAL HISTORY
# ==========================================

def load_signal_history():

    validate_read_only_mode()

    from storage import (
        load_signal_history as cloud_load_history,
    )

    history = cloud_load_history(
        exact=True
    )

    if not isinstance(history, list):

        raise RuntimeError(
            "Invalid cloud signal history."
        )

    return history


# ==========================================
# 6. READ MARKET SAFETY STATUS
# ==========================================

def load_market_status():

    validate_read_only_mode()

    from market_connection import (
        connection_status,
    )

    status = connection_status()

    if not isinstance(status, dict):

        raise RuntimeError(
            "Invalid market safety status."
        )

    return status


# ==========================================
# 7. READ ENGINE SAFETY STATUS
# ==========================================

def load_engine_status():

    validate_read_only_mode()

    from engine_safety import load_safety

    safety = load_safety()

    if not isinstance(safety, dict):

        raise RuntimeError(
            "Invalid engine safety status."
        )

    return safety


# ==========================================
# 8. DISABLE LEGACY MARKET ACCESS
# ==========================================

def fetch_market(interval="1m", limit=300):

    from market_connection import (
        MarketCooldownError,
    )

    raise MarketCooldownError(
        "Legacy market access disabled. "
        "Use the protected cloud engine."
    )


# ==========================================
# 9. DISABLE LEGACY PAPER TRADING
# ==========================================

def run_paper_cycle(snapshot, df1=None):

    validate_read_only_mode()

    return {

        "status": "LEGACY_DISABLED",

        "saved": False,

        "trading_enabled": False,

        "message": (
            "محرك التداول القديم معطل. "
            "المحرك الرئيسي V10 هو المسؤول "
            "عن التداول التجريبي."
        ),

    }


# ==========================================
# 10. PROTECT EXISTING WALLET
# ==========================================

def default_state():

    raise LegacyBotDisabledError(
        "Creating a replacement wallet is forbidden. "
        "Supabase is the authoritative storage."
    )


def save_state(state):

    raise LegacyBotDisabledError(
        "Legacy wallet writes are forbidden."
    )


def reset_state():

    raise LegacyBotDisabledError(
        "Wallet reset is forbidden. "
        "Existing cloud data must be preserved."
    )


# ==========================================
# 11. PROTECT LOCAL HISTORICAL FILES
# ==========================================

def save_json(path, data):

    raise LegacyBotDisabledError(
        "Legacy local file writes are forbidden."
    )


# ==========================================
# 12. PROTECT SIGNAL HISTORY
# ==========================================

def save_signal_history(history):

    raise LegacyBotDisabledError(
        "Legacy signal writes are forbidden."
    )


def record_signal(snapshot):

    raise LegacyBotDisabledError(
        "Only the protected cloud engine "
        "may record signals."
    )


def update_signal_outcomes(df1):

    raise LegacyBotDisabledError(
        "Legacy signal evaluation is disabled."
    )


# ==========================================
# 13. DISABLE LEGACY ANALYSIS
# ==========================================

def add_indicators(df):

    raise LegacyBotDisabledError(
        "Legacy indicator analysis disabled. "
        "Use the strategy module."
    )


def build_snapshot(df1, df5):

    raise LegacyBotDisabledError(
        "Legacy market analysis disabled. "
        "Use the protected cloud engine."
    )


def calculate_position_levels(
    entry,
    atr,
    reward_risk=REWARD_RISK_RATIO,
):

    raise LegacyBotDisabledError(
        "Legacy risk calculations disabled. "
        "Use the current risk module."
    )


# ==========================================
# 14. OFFLINE MODULE STATUS
# ==========================================

def module_status():

    validate_read_only_mode()

    return {

        "version": VERSION,

        "symbol": SYMBOL,

        "mode": "READ_ONLY_COMPATIBILITY",

        "legacy_engine_enabled": False,

        "legacy_market_enabled": False,

        "local_storage_enabled": False,

        "database_writes_enabled": False,

        "wallet_reset_enabled": False,

        "storage": "SUPABASE",

        "active_engine": "V10",

        "paper_trading": True,

        "live_trading": False,

    }


# ==========================================
# 15. SAFE OFFLINE ENTRY POINT
# ==========================================

def main():

    status = module_status()

    print("=" * 45, flush=True)

    print(
        "DOGE AI SCALPER PRO",
        flush=True,
    )

    print(
        "LEGACY BOT V" + VERSION,
        flush=True,
    )

    print(
        "MODE: READ ONLY COMPATIBILITY",
        flush=True,
    )

    print(
        "LEGACY ENGINE: DISABLED",
        flush=True,
    )

    print(
        "LEGACY MARKET ACCESS: DISABLED",
        flush=True,
    )

    print(
        "LOCAL STORAGE WRITES: DISABLED",
        flush=True,
    )

    print(
        "DATABASE WRITES: DISABLED",
        flush=True,
    )

    print(
        "WALLET RESET: DISABLED",
        flush=True,
    )

    print(
        "STORAGE AUTHORITY: SUPABASE",
        flush=True,
    )

    print(
        "ACTIVE ENGINE: V10",
        flush=True,
    )

    print(
        "BINANCE REQUESTS: NONE",
        flush=True,
    )

    print(
        "SUPABASE REQUESTS: NONE",
        flush=True,
    )

    print(
        "LIVE TRADING: DISABLED",
        flush=True,
    )

    print(
        "LEGACY SAFETY CHECK PASSED",
        flush=True,
    )

    print("=" * 45, flush=True)

    return status


if __name__ == "__main__":

    main()
