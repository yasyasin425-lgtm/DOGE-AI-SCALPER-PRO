"""
DOGE AI SCALPER PRO
Full Offline Safety Tests V1.0

No real Binance requests.
No real Supabase requests.
No real financial operations.
Mock data only.
"""

import unittest
import socket
import importlib.util
import threading

from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch, MagicMock

import requests


# ==========================================
# 1. OFFLINE NETWORK GUARD
# ==========================================

NETWORK_ATTEMPTS = []


class NetworkForbiddenError(RuntimeError):
    pass


def deny_network(*args, **kwargs):

    NETWORK_ATTEMPTS.append(True)

    raise NetworkForbiddenError(
        "Real network access forbidden."
    )


def setUpModule():

    NETWORK_ATTEMPTS.clear()

    targets = [

        "socket.socket.connect",

        "socket.socket.connect_ex",

        "socket.create_connection",

        "socket.getaddrinfo",

        "requests.sessions.Session.request",

    ]

    for target in targets:

        guard = patch(
            target,
            side_effect=deny_network,
        )

        guard.start()

        unittest.addModuleCleanup(
            guard.stop
        )


def tearDownModule():

    if NETWORK_ATTEMPTS:

        raise AssertionError(
            "Unexpected real network attempts: "
            + str(len(NETWORK_ATTEMPTS))
        )

    print(
        "\nREAL NETWORK REQUESTS: ZERO",
        flush=True,
    )


# ==========================================
# 2. MOCK DATA
# ==========================================

def mock_wallet():

    return {

        "balance": Decimal("100.00"),

        "realized_pnl": Decimal("0.00"),

        "position": None,

        "closed_trades": [],

        "day_start_balance": Decimal("100.00"),

        "daily_realized_pnl": Decimal("0.00"),

    }


def mock_market(**changes):

    status = {

        "provider": "Binance",

        "blocked": False,

        "remaining_seconds": 0,

        "persistent_safety": True,

        "local_halt": False,

    }

    status.update(changes)

    return status


def mock_safety(**changes):

    safety = {

        "halted": False,

        "halt_reason": None,

        "pending_event_id": None,

        "pending_event": None,

    }

    safety.update(changes)

    return safety


def mock_market_record(**changes):

    safety = {

        "provider": "Binance",

        "blocked": False,

        "manual_review_required": False,

        "request_in_progress": False,

        "request_token": None,

        "blocked_until": None,

        "http_status": None,

    }

    safety.update(changes)

    return safety


# ==========================================
# 3. COMMON TEST CONFIGURATION
# ==========================================

class OfflineTestCase(unittest.TestCase):

    def setUp(self):

        import config

        self.config = config

        flags = {

            "PAPER_TRADING": True,

            "LIVE_TRADING": False,

            "ENGINE_ENABLED": False,

            "ENABLE_DATABASE_WRITES": False,

        }

        for name, value in flags.items():

            self.mock(
                config,
                name,
                value,
            )

    def mock(self, module, name, *args, **kwargs):

        patcher = patch.object(
            module,
            name,
            *args,
            **kwargs,
        )

        result = patcher.start()

        self.addCleanup(
            patcher.stop
        )

        return result

    def enable_mock_writes(self):

        self.config.ENGINE_ENABLED = True

        self.config.ENABLE_DATABASE_WRITES = True


# ==========================================
# 4. CENTRAL MARKET SAFETY TESTS
# ==========================================

class MarketSafetyTests(OfflineTestCase):

    def test_persistent_initial_lock(self):

        import market_safety as ms

        self.mock(
            ms,
            "load_market_safety",
            return_value=mock_market_record(
                blocked=True,
                manual_review_required=True,
            ),
        )

        with self.assertRaises(
            ms.PersistentMarketSafetyError
        ):

            ms.verify_market_access()

    def test_manual_review_blocks_access(self):

        import market_safety as ms

        self.mock(
            ms,
            "load_market_safety",
            return_value=mock_market_record(
                manual_review_required=True,
            ),
        )

        with self.assertRaises(
            ms.PersistentMarketSafetyError
        ):

            ms.verify_market_access()

    def test_active_cooldown_blocks_access(self):

        import market_safety as ms

        self.mock(
            ms,
            "load_market_safety",
            return_value=mock_market_record(
                blocked_until=(
                    "2099-01-01T00:00:00+00:00"
                ),
            ),
        )

        with self.assertRaises(
            ms.PersistentMarketSafetyError
        ):

            ms.verify_market_access()

    def test_request_lock_visible(self):

        import market_connection as mc

        self.mock(
            mc,
            "LOCAL_HALT",
            False,
        )

        self.mock(
            mc,
            "BLOCKED_UNTIL",
            0.0,
        )

        self.mock(
            mc,
            "load_market_safety",
            return_value=mock_market_record(
                request_in_progress=True,
                request_token="MOCK-TOKEN",
            ),
        )

        result = mc.connection_status()

        self.assertTrue(
            result["blocked"]
        )

    def test_unavailable_safety_fails_closed(self):

        import market_connection as mc

        self.mock(
            mc,
            "load_market_safety",
            side_effect=RuntimeError(
                "Mock database unavailable."
            ),
        )

        result = mc.connection_status()

        self.assertTrue(
            result["blocked"]
        )

        self.assertFalse(
            result["persistent_safety"]
        )


# ==========================================
# 5. ENGINE V9.1 TESTS
# ==========================================

class EngineV9Tests(OfflineTestCase):

    def test_legacy_engine_disabled(self):

        import engine_v9 as v9

        with self.assertRaises(RuntimeError):

            v9.main(
                enable_write=False
            )

    def test_market_ready(self):

        import engine_v9 as v9

        self.mock(
            v9,
            "connection_status",
            return_value=mock_market(),
        )

        self.assertTrue(
            v9.verify_market_safety()
        )

    def test_invalid_market_status_rejected(self):

        import engine_v9 as v9

        status = self.mock(
            v9,
            "connection_status",
        )

        invalid = [

            None,

            {},

            mock_market(blocked=True),

            mock_market(local_halt=True),

            mock_market(persistent_safety=False),

            mock_market(remaining_seconds=60),

            mock_market(remaining_seconds=False),

            mock_market(provider="UNKNOWN"),

        ]

        for value in invalid:

            with self.subTest(status=value):

                status.return_value = value

                with self.assertRaises(
                    v9.MarketCooldownError
                ):

                    v9.verify_market_safety()

    def test_blocked_startup_stops_before_cloud(self):

        import engine_v9 as v9

        self.mock(
            v9,
            "connection_status",
            return_value=mock_market(
                blocked=True
            ),
        )

        cloud = self.mock(
            v9,
            "load_safety",
        )

        recovery = self.mock(
            v9,
            "recover_pending_event",
        )

        with self.assertRaises(
            v9.MarketCooldownError
        ):

            v9.startup_safety()

        cloud.assert_not_called()

        recovery.assert_not_called()

    def test_dry_run_never_recovers_pending(self):

        import engine_v9 as v9

        pending = mock_safety(

            halted=True,

            halt_reason="PENDING_COMMIT",

            pending_event_id="MOCK-EVENT",

            pending_event={
                "p_event_id": "MOCK-EVENT"
            },

        )

        self.mock(
            v9,
            "connection_status",
            return_value=mock_market(),
        )

        self.mock(
            v9,
            "load_safety",
            return_value=pending,
        )

        recovery = self.mock(
            v9,
            "recover_pending_event",
        )

        result = v9.startup_safety()

        self.assertEqual(
            result,
            pending,
        )

        recovery.assert_not_called()

    def test_invalid_pending_record(self):

        import engine_v9 as v9

        with self.assertRaises(RuntimeError):

            v9.validate_safety_record(
                mock_safety(
                    pending_event_id="MOCK-EVENT"
                )
            )

    def test_pending_recovery_compatibility(self):

        import engine_v9 as v9
        import engine_safety as es

        self.enable_mock_writes()

        event = {
            "p_event_id": "MOCK-EVENT"
        }

        pending = mock_safety(

            halted=True,

            halt_reason="PENDING_COMMIT",

            pending_event_id="MOCK-EVENT",

            pending_event=event,

        )

        self.mock(
            v9,
            "connection_status",
            return_value=mock_market(),
        )

        self.mock(
            v9,
            "load_safety",
            side_effect=[
                pending,
                mock_safety(),
            ],
        )

        self.mock(
            es,
            "load_safety",
            return_value=pending,
        )

        self.mock(
            es,
            "reconcile_commit",
            return_value={
                "saved": True,
                "status": "RECOVERED_COMMIT",
            },
        )

        release = self.mock(
            es,
            "release_event",
            return_value=True,
        )

        self.mock(
            es,
            "verify_engine_ready",
            return_value=True,
        )

        self.mock(
            v9,
            "verify_engine_ready",
            return_value=True,
        )

        result = v9.startup_safety(
            enable_write=True
        )

        self.assertFalse(
            result["halted"]
        )

        release.assert_called_once_with(
            "MOCK-EVENT",
            enable_write=True,
        )


# ==========================================
# 6. ENGINE V10.1 TESTS
# ==========================================

class EngineV10Tests(OfflineTestCase):

    def prepare_context(self, v10):

        wallet = mock_wallet()

        safety = mock_safety()

        context = {

            "wallet": wallet,

            "safety": safety,

            "cycle_type": "ENTRY_ANALYSIS",

            "checkpoint": None,

        }

        self.mock(
            v10,
            "verify_market_safety",
            return_value=True,
        )

        self.mock(
            v10,
            "startup_safety",
            return_value=safety,
        )

        self.mock(
            v10,
            "load_engine_context",
            return_value=context,
        )

        self.mock(
            v10,
            "load_state_exact",
            return_value=deepcopy(wallet),
        )

        self.mock(
            v10,
            "load_safety_status",
            return_value=deepcopy(safety),
        )

        self.mock(
            v10,
            "verify_engine_ready",
            return_value=True,
        )

        return context

    def test_dry_run_no_commit(self):

        import engine_v10 as v10

        self.prepare_context(v10)

        self.mock(
            v10,
            "prepare_fast_cycle",
            return_value=None,
        )

        commit = self.mock(
            v10,
            "protected_commit",
        )

        result = v10.main()

        self.assertEqual(
            result["status"],
            "DRY_RUN",
        )

        self.assertFalse(
            result["saved"]
        )

        commit.assert_not_called()

    def test_live_mode_rejected(self):

        import engine_v10 as v10

        self.config.LIVE_TRADING = True

        market = self.mock(
            v10,
            "verify_market_safety",
        )

        with self.assertRaises(RuntimeError):

            v10.main()

        market.assert_not_called()

    def test_unauthorized_write_rejected(self):

        import engine_v10 as v10

        with self.assertRaises(RuntimeError):

            v10.main(
                enable_write=True
            )

    def test_market_block_prevents_analysis(self):

        import engine_v10 as v10

        self.mock(
            v10,
            "verify_market_safety",
            side_effect=v10.MarketCooldownError(
                "Mock market lock."
            ),
        )

        analysis = self.mock(
            v10,
            "prepare_fast_cycle",
        )

        commit = self.mock(
            v10,
            "protected_commit",
        )

        with self.assertRaises(
            v10.MarketCooldownError
        ):

            v10.main()

        analysis.assert_not_called()

        commit.assert_not_called()

    def test_wallet_mutation_detected(self):

        import engine_v10 as v10

        context = self.prepare_context(v10)

        def mutate(data):

            data["wallet"]["balance"] = (
                Decimal("1")
            )

            return None

        self.mock(
            v10,
            "prepare_fast_cycle",
            side_effect=mutate,
        )

        commit = self.mock(
            v10,
            "protected_commit",
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Original wallet modified",
        ):

            v10.main()

        commit.assert_not_called()

    def test_duplicate_candle_skipped(self):

        import engine_v10 as v10

        self.mock(
            v10,
            "verify_market_safety",
            return_value=True,
        )

        self.mock(
            v10,
            "analyze_market",
            return_value=(
                {"candle_time": 60000},
                None,
            ),
        )

        execution = self.mock(
            v10,
            "prepare_execution",
        )

        result = v10.prepare_entry_event(
            mock_wallet(),
            60000,
        )

        self.assertIsNone(result)

        execution.assert_not_called()

    def test_existing_signal_protected(self):

        import engine_v10 as v10

        self.mock(
            v10,
            "verify_market_safety",
            return_value=True,
        )

        self.mock(
            v10,
            "analyze_market",
            return_value=(
                {"candle_time": 120000},
                None,
            ),
        )

        self.mock(
            v10,
            "signal_exists",
            return_value=True,
        )

        execution = self.mock(
            v10,
            "prepare_execution",
        )

        result = v10.prepare_entry_event(
            mock_wallet(),
            60000,
        )

        self.assertIsNone(result)

        execution.assert_not_called()

    def test_exit_cycle_rejects_entry(self):

        import engine_v10 as v10

        wallet = mock_wallet()

        wallet["position"] = {
            "mock": True
        }

        context = {

            "wallet": wallet,

            "cycle_type": "EXIT_MONITOR",

        }

        event = {

            "p_event_type": "ENTRY",

            "p_state": mock_wallet(),

        }

        with self.assertRaises(RuntimeError):

            v10.validate_cycle_event(
                context,
                event,
            )

    def test_market_block_after_analysis(self):

        import engine_v10 as v10

        self.prepare_context(v10)

        self.enable_mock_writes()

        market = self.mock(
            v10,
            "verify_market_safety",
            return_value=True,
        )

        def prepare(context):

            market.side_effect = (
                v10.MarketCooldownError(
                    "Mock block after analysis."
                )
            )

            return None

        self.mock(
            v10,
            "prepare_fast_cycle",
            side_effect=prepare,
        )

        commit = self.mock(
            v10,
            "protected_commit",
        )

        with self.assertRaises(
            v10.MarketCooldownError
        ):

            v10.main(
                enable_write=True
            )

        commit.assert_not_called()

    def test_final_market_gate_before_commit(self):

        import engine_v10 as v10

        self.prepare_context(v10)

        self.enable_mock_writes()

        self.mock(
            v10,
            "prepare_fast_cycle",
            return_value=None,
        )

        market = self.mock(
            v10,
            "verify_market_safety",
            return_value=True,
        )

        def cloud_wallet():

            market.side_effect = (
                v10.MarketCooldownError(
                    "Mock block before commit."
                )
            )

            return mock_wallet()

        self.mock(
            v10,
            "load_state_exact",
            side_effect=cloud_wallet,
        )

        commit = self.mock(
            v10,
            "protected_commit",
        )

        with self.assertRaises(
            v10.MarketCooldownError
        ):

            v10.main(
                enable_write=True
            )

        commit.assert_not_called()

    def test_mock_protected_no_event(self):

        import engine_v10 as v10

        self.prepare_context(v10)

        self.enable_mock_writes()

        self.mock(
            v10,
            "prepare_fast_cycle",
            return_value=None,
        )

        commit = self.mock(
            v10,
            "protected_commit",
            return_value={
                "saved": False,
                "status": "NO_EVENT",
            },
        )

        result = v10.main(
            enable_write=True
        )

        self.assertEqual(
            result["status"],
            "NO_EVENT",
        )

        commit.assert_called_once_with(
            None,
            enable_write=True,
        )


# ==========================================
# 7. ACTIVATION V2.1 TESTS
# ==========================================

class ActivationTests(OfflineTestCase):

    def test_explicit_activation_required(self):

        import activation as ac

        self.mock(
            ac,
            "activation_requested",
            return_value=False,
        )

        with self.assertRaises(RuntimeError):

            ac.activate_paper_mode()

        self.assertFalse(
            self.config.ENGINE_ENABLED
        )

    def test_blocked_market_prevents_activation(self):

        import activation as ac

        self.mock(
            ac,
            "activation_requested",
            return_value=True,
        )

        self.mock(
            ac,
            "connection_status",
            return_value=mock_market(
                blocked=True
            ),
        )

        cloud = self.mock(
            ac,
            "verify_cloud_safety",
        )

        with self.assertRaises(
            ac.MarketCooldownError
        ):

            ac.activate_paper_mode()

        cloud.assert_not_called()

        self.assertFalse(
            self.config.ENGINE_ENABLED
        )

        self.assertFalse(
            self.config.ENABLE_DATABASE_WRITES
        )

    def test_pending_cloud_event_blocks_activation(self):

        import activation as ac
        import engine_safety as es

        self.mock(
            ac,
            "activation_requested",
            return_value=True,
        )

        self.mock(
            ac,
            "connection_status",
            return_value=mock_market(),
        )

        self.mock(
            es,
            "load_safety",
            return_value=mock_safety(
                pending_event_id="MOCK-EVENT"
            ),
        )

        with self.assertRaises(RuntimeError):

            ac.activate_paper_mode()

        self.assertFalse(
            self.config.ENGINE_ENABLED
        )

    def test_mock_activation_and_deactivation(self):

        import activation as ac

        self.mock(
            ac,
            "activation_requested",
            return_value=True,
        )

        self.mock(
            ac,
            "connection_status",
            return_value=mock_market(),
        )

        self.mock(
            ac,
            "verify_cloud_safety",
            return_value=True,
        )

        try:

            ac.activate_paper_mode()

            self.assertTrue(
                self.config.ENGINE_ENABLED
            )

            self.assertTrue(
                self.config.ENABLE_DATABASE_WRITES
            )

            self.assertFalse(
                self.config.LIVE_TRADING
            )

        finally:

            ac.deactivate_paper_mode()

        self.assertFalse(
            self.config.ENGINE_ENABLED
        )

        self.assertFalse(
            self.config.ENABLE_DATABASE_WRITES
        )


# ==========================================
# 8. SHUTDOWN GUARD V1.1 TESTS
# ==========================================

class ShutdownGuardTests(OfflineTestCase):

    def test_market_block_rejected(self):

        import shutdown_guard as sg

        self.mock(
            sg,
            "connection_status",
            return_value=mock_market(
                blocked=True
            ),
        )

        with self.assertRaises(
            sg.MarketCooldownError
        ):

            sg.verify_shutdown_market()

    def test_flat_wallet_safe_shutdown(self):

        import shutdown_guard as sg

        self.mock(
            sg,
            "exit_only_cycle",
            return_value={
                "status": "FLAT",
                "saved": False,
            },
        )

        result = sg.drain_open_position(
            max_seconds=10,
            enable_write=False,
        )

        self.assertEqual(
            result["status"],
            "SAFE_SHUTDOWN",
        )

        self.assertFalse(
            result["position_open"]
        )

    def test_blocked_shutdown_never_retries(self):

        import shutdown_guard as sg

        cycle = self.mock(
            sg,
            "exit_only_cycle",
            side_effect=sg.MarketCooldownError(
                "Mock market blocked."
            ),
        )

        with self.assertRaises(
            sg.MarketCooldownError
        ):

            sg.drain_open_position(
                max_seconds=10,
                enable_write=False,
            )

        cycle.assert_called_once()

    def test_invalid_drain_duration(self):

        import shutdown_guard as sg

        for seconds in (0, -1, 421, True):

            with self.subTest(seconds=seconds):

                with self.assertRaises(
                    (ValueError, RuntimeError)
                ):

                    sg.drain_open_position(
                        max_seconds=seconds,
                        enable_write=False,
                    )


# ==========================================
# 9. RUNNER V1.1 TESTS
# ==========================================

class RunnerTests(OfflineTestCase):

    def test_runner_stops_on_market_lock(self):

        import runner

        self.mock(
            runner,
            "STOP_EVENT",
            threading.Event(),
        )

        self.mock(
            runner,
            "connection_status",
            return_value=mock_market(
                blocked=True
            ),
        )

        engine = self.mock(
            runner,
            "run_engine",
        )

        result = runner.run_loop(
            max_cycles=3,
            enable_write=False,
        )

        self.assertEqual(
            result["status"],
            "MARKET_BLOCKED",
        )

        self.assertEqual(
            result["completed_cycles"],
            0,
        )

        self.assertTrue(
            runner.STOP_EVENT.is_set()
        )

        engine.assert_not_called()

    def test_runner_never_retries_market_error(self):

        import runner

        self.mock(
            runner,
            "STOP_EVENT",
            threading.Event(),
        )

        self.mock(
            runner,
            "connection_status",
            return_value=mock_market(),
        )

        self.mock(
            runner,
            "load_safety_status",
            return_value=mock_safety(),
        )

        engine = self.mock(
            runner,
            "run_engine",
            side_effect=runner.MarketCooldownError(
                "Mock HTTP 418."
            ),
        )

        result = runner.run_loop(
            max_cycles=3,
            enable_write=False,
        )

        self.assertEqual(
            result["status"],
            "MARKET_BLOCKED",
        )

        engine.assert_called_once()

    def test_runner_single_dry_cycle(self):

        import runner

        self.mock(
            runner,
            "STOP_EVENT",
            threading.Event(),
        )

        self.mock(
            runner,
            "connection_status",
            return_value=mock_market(),
        )

        self.mock(
            runner,
            "load_safety_status",
            return_value=mock_safety(),
        )

        self.mock(
            runner,
            "load_state_exact",
            return_value=mock_wallet(),
        )

        engine = self.mock(
            runner,
            "run_engine",
            return_value={
                "saved": False,
                "status": "DRY_RUN",
            },
        )

        result = runner.run_loop(
            max_cycles=1,
            enable_write=False,
        )

        self.assertEqual(
            result["completed_cycles"],
            1,
        )

        self.assertEqual(
            result["status"],
            "STOPPED",
        )

        engine.assert_called_once_with(
            enable_write=False
        )


# ==========================================
# 10. HISTORICAL RECOVERY TESTS
# ==========================================

class RecoveryTests(OfflineTestCase):

    def test_recovery_disabled(self):

        import recovery

        self.mock(
            recovery,
            "RECOVERY_ENABLED",
            False,
        )

        wallet = self.mock(
            recovery,
            "load_state",
        )

        with self.assertRaises(
            recovery.MarketCooldownError
        ):

            recovery.main()

        wallet.assert_not_called()

    def test_recovery_market_access_disabled(self):

        import recovery

        with self.assertRaises(
            recovery.MarketCooldownError
        ):

            recovery.fetch_candles(
                0,
                1,
            )


# ==========================================
# 11. LEGACY BOT V2.0 TESTS
# ==========================================

class LegacyBotTests(OfflineTestCase):

    def test_legacy_offline_status(self):

        import bot

        status = bot.main()

        self.assertFalse(
            status["legacy_engine_enabled"]
        )

        self.assertFalse(
            status["database_writes_enabled"]
        )

        self.assertFalse(
            status["live_trading"]
        )

    def test_legacy_market_access_disabled(self):

        import bot
        from market_connection import (
            MarketCooldownError,
        )

        with self.assertRaises(
            MarketCooldownError
        ):

            bot.fetch_market()

    def test_legacy_reset_forbidden(self):

        import bot

        with self.assertRaises(
            bot.LegacyBotDisabledError
        ):

            bot.reset_state()

    def test_legacy_wallet_write_forbidden(self):

        import bot

        with self.assertRaises(
            bot.LegacyBotDisabledError
        ):

            bot.save_state(
                mock_wallet()
            )

    def test_legacy_local_write_forbidden(self):

        import bot

        with self.assertRaises(
            bot.LegacyBotDisabledError
        ):

            bot.save_json(
                "mock.json",
                {},
            )

    def test_legacy_trading_disabled(self):

        import bot

        result = bot.run_paper_cycle(
            {},
            None,
        )

        self.assertFalse(
            result["saved"]
        )

        self.assertEqual(
            result["status"],
            "LEGACY_DISABLED",
        )

    def test_legacy_mock_cloud_read(self):

        import bot
        import storage

        self.mock(
            storage,
            "load_state_exact",
            return_value=mock_wallet(),
        )

        result = bot.load_state()

        self.assertEqual(
            result["balance"],
            Decimal("100.00"),
        )


# ==========================================
# 12. STORAGE DIAGNOSTICS V2.0 TESTS
# ==========================================

class StorageDiagnosticsTests(OfflineTestCase):

    def load_page(self):

        import streamlit

        ui = MagicMock()

        ui.button.return_value = False

        ui.columns.return_value = [

            MagicMock(),

            MagicMock(),

        ]

        path = (

            Path(__file__).resolve().parent

            / "pages"

            / "99_Storage_Test.py"

        )

        spec = importlib.util.spec_from_file_location(
            "offline_storage_diagnostics",
            path,
        )

        module = importlib.util.module_from_spec(
            spec
        )

        with patch.dict(
            "sys.modules",
            {"streamlit": ui},
        ):

            spec.loader.exec_module(
                module
            )

        return module

    def test_diagnostics_configuration(self):

        page = self.load_page()

        self.assertTrue(
            page.check_configuration()
        )

        self.config.LIVE_TRADING = True

        self.assertFalse(
            page.check_configuration()
        )

    def test_diagnostics_wallet_valid(self):

        page = self.load_page()

        self.mock(
            page,
            "load_state_exact",
            return_value=mock_wallet(),
        )

        self.assertTrue(
            page.check_wallet()
        )

    def test_diagnostics_negative_balance(self):

        page = self.load_page()

        wallet = mock_wallet()

        wallet["balance"] = Decimal("-1")

        self.mock(
            page,
            "load_state_exact",
            return_value=wallet,
        )

        with self.assertRaises(RuntimeError):

            page.check_wallet()

    def test_diagnostics_market_blocked(self):

        page = self.load_page()

        self.mock(
            page,
            "load_market_safety",
            return_value=mock_market_record(
                blocked=True,
                manual_review_required=True,
            ),
        )

        result = page.check_market_safety()

        self.assertTrue(
            result["blocked"]
        )

        self.assertFalse(
            result["ready"]
        )

    def test_diagnostics_request_lock(self):

        page = self.load_page()

        self.mock(
            page,
            "load_market_safety",
            return_value=mock_market_record(
                request_in_progress=True,
                request_token="MOCK-TOKEN",
            ),
        )

        result = page.check_market_safety()

        self.assertTrue(
            result["request_locked"]
        )

        self.assertFalse(
            result["ready"]
        )

    def test_diagnostics_engine_pending(self):

        page = self.load_page()

        self.mock(
            page,
            "load_safety",
            return_value=mock_safety(

                halted=True,

                halt_reason="PENDING_COMMIT",

                pending_event_id="MOCK-EVENT",

                pending_event={
                    "p_event_id": "MOCK-EVENT"
                },

            ),
        )

        result = page.check_engine_safety()

        self.assertTrue(
            result["pending"]
        )

        self.assertFalse(
            result["ready"]
        )

    def test_diagnostics_invalid_engine_record(self):

        page = self.load_page()

        self.mock(
            page,
            "load_safety",
            return_value=mock_safety(
                pending_event_id="MOCK-EVENT"
            ),
        )

        with self.assertRaises(RuntimeError):

            page.check_engine_safety()


# ==========================================
# 13. FINANCIAL COMMIT SAFETY TESTS
# ==========================================

class FinancialSafetyTests(OfflineTestCase):

    def test_unconfirmed_commit_retains_lock(self):

        import engine_safety as es

        self.enable_mock_writes()

        self.mock(
            es,
            "verify_engine_ready",
            return_value=True,
        )

        self.mock(
            es,
            "reserve_event",
            return_value=True,
        )

        self.mock(
            es,
            "safe_commit",
            return_value={
                "saved": False,
                "status": "UNCERTAIN",
            },
        )

        release = self.mock(
            es,
            "release_event",
        )

        with self.assertRaises(RuntimeError):

            es.protected_commit(
                {"p_event_id": "MOCK-EVENT"},
                enable_write=True,
            )

        release.assert_not_called()

    def test_rejected_reservation_prevents_commit(self):

        import engine_safety as es

        self.enable_mock_writes()

        self.mock(
            es,
            "verify_engine_ready",
            return_value=True,
        )

        self.mock(
            es,
            "reserve_event",
            return_value=False,
        )

        commit = self.mock(
            es,
            "safe_commit",
        )

        with self.assertRaises(RuntimeError):

            es.protected_commit(
                {"p_event_id": "MOCK-EVENT"},
                enable_write=True,
            )

        commit.assert_not_called()

    def test_confirmed_mock_commit_releases_lock(self):

        import engine_safety as es

        self.enable_mock_writes()

        self.mock(
            es,
            "verify_engine_ready",
            return_value=True,
        )

        self.mock(
            es,
            "reserve_event",
            return_value=True,
        )

        self.mock(
            es,
            "safe_commit",
            return_value={
                "saved": True,
                "status": "COMMITTED",
            },
        )

        release = self.mock(
            es,
            "release_event",
            return_value=True,
        )

        result = es.protected_commit(
            {"p_event_id": "MOCK-EVENT"},
            enable_write=True,
        )

        self.assertTrue(
            result["saved"]
        )

        release.assert_called_once_with(
            "MOCK-EVENT",
            enable_write=True,
        )


# ==========================================
# 14. TEST ENTRY POINT
# ==========================================

if __name__ == "__main__":

    unittest.main(
        verbosity=2
    )
