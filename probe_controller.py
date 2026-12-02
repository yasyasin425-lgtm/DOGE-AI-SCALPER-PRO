
"""
DOGE AI SCALPER PRO
Probe Controller V1.0
Offline Integrated Lifecycle
"""

from dataclasses import dataclass
from unittest.mock import Mock
from threading import Lock

import market_probe
import probe_storage


# =====================================
# 1. SAFETY CONFIGURATION
# =====================================

VERSION = "1.0"

REAL_MARKET_ENABLED = False

REAL_DATABASE_ENABLED = False

FINANCIAL_WRITES_ENABLED = False

AUTOMATIC_RETRIES = False


class ProbeControllerError(RuntimeError):
    pass


# =====================================
# 2. VALIDATE CONFIGURATION
# =====================================

def validate_configuration():

    market_probe.validate_configuration()

    probe_storage.validate_configuration()

    if REAL_MARKET_ENABLED is not False:

        raise ProbeControllerError(
            "Real market access forbidden."
        )

    if REAL_DATABASE_ENABLED is not False:

        raise ProbeControllerError(
            "Real database access forbidden."
        )

    if FINANCIAL_WRITES_ENABLED is not False:

        raise ProbeControllerError(
            "Financial writes forbidden."
        )

    if AUTOMATIC_RETRIES is not False:

        raise ProbeControllerError(
            "Automatic retries forbidden."
        )

    return True


# =====================================
# 3. CONTROLLER RESULT
# =====================================

@dataclass(frozen=True)
class ControllerResult:

    status: str

    probe_result: (
        market_probe.ProbeResult | None
    ) = None

    authorization_granted: bool = False

    authorization_consumed: bool = False

    result_saved: bool = False

    uncertain: bool = False

    requests: int = 0

    mode: str = "OFFLINE_SIMULATION"

    automatic_retry: bool = False

    market_lock_required: bool = True

    financial_writes: bool = False


# =====================================
# 4. OFFLINE CONTROLLER
# =====================================

class OfflineProbeController:

    def __init__(self, transport):

        validate_configuration()

        if not isinstance(transport, Mock):

            raise ProbeControllerError(
                "Only mock transport allowed."
            )

        self._storage = (
            probe_storage.OfflineProbeStorage(
                transport
            )
        )

        self._probe = (
            market_probe.OfflineMarketProbe()
        )

        self._started = False

        self._lock = Lock()

    @property
    def started(self):

        return self._started

    @property
    def requests(self):

        return self._probe.requests

    # ---------------------------------
    # VALIDATE MOCK INPUT
    # ---------------------------------

    def _validate_input(
        self,
        response,
        error,
    ):

        if (
            (response is None)
            == (error is None)
        ):

            raise ProbeControllerError(
                "Provide exactly one mock outcome."
            )

        if (
            response is not None
            and not isinstance(response, Mock)
        ):

            raise ProbeControllerError(
                "Real response forbidden."
            )

        if (
            error is not None
            and not isinstance(error, Exception)
        ):

            raise ProbeControllerError(
                "Invalid mock exception."
            )

    # ---------------------------------
    # SINGLE CONTROLLER CYCLE
    # ---------------------------------

    def run(
        self,
        response=None,
        error=None,
    ):

        validate_configuration()

        self._validate_input(
            response,
            error,
        )

        with self._lock:

            if self._started:

                raise ProbeControllerError(
                    "Controller already used."
                )

            self._started = True

        granted = False

        consumed = False

        result = None

        # -----------------------------
        # STEP 1: MOCK GRANT
        # -----------------------------

        try:

            token = self._storage.grant()

        except Exception:

            return ControllerResult(

                status="GRANT_UNCERTAIN",

                uncertain=True,

            )

        if token is None:

            return ControllerResult(

                status="GRANT_DENIED",

            )

        granted = True

        # -----------------------------
        # STEP 2: MOCK CONSUMPTION
        # -----------------------------

        try:

            consumed = self._storage.consume(
                token
            )

        except Exception:

            return ControllerResult(

                status="CONSUME_UNCERTAIN",

                authorization_granted=granted,

                uncertain=True,

            )

        if consumed is not True:

            return ControllerResult(

                status="CONSUME_DENIED",

                authorization_granted=granted,

            )

        # -----------------------------
        # STEP 3: ONE MOCK REQUEST
        # -----------------------------

        try:

            result = self._probe.run(

                response=response,

                error=error,

            )

        except Exception:

            return ControllerResult(

                status="PROBE_UNCERTAIN",

                authorization_granted=granted,

                authorization_consumed=consumed,

                uncertain=True,

                requests=self._probe.requests,

            )

        # -----------------------------
        # STEP 4: MOCK RESULT SAVE
        # -----------------------------

        try:

            saved = self._storage.finish(

                token,

                result,

            )

        except Exception:

            return ControllerResult(

                status="FINISH_UNCERTAIN",

                probe_result=result,

                authorization_granted=granted,

                authorization_consumed=consumed,

                uncertain=True,

                requests=self._probe.requests,

            )

        if saved is not True:

            return ControllerResult(

                status="FINISH_UNCONFIRMED",

                probe_result=result,

                authorization_granted=granted,

                authorization_consumed=consumed,

                uncertain=True,

                requests=self._probe.requests,

            )

        # -----------------------------
        # STEP 5: FINAL RESULT
        # -----------------------------

        uncertain = (

            result.result
            == "REQUEST_UNCERTAIN"

        )

        return ControllerResult(

            status=(

                "COMPLETED_UNCERTAIN"

                if uncertain

                else "COMPLETED"

            ),

            probe_result=result,

            authorization_granted=granted,

            authorization_consumed=consumed,

            result_saved=True,

            uncertain=uncertain,

            requests=self._probe.requests,

        )


# =====================================
# 5. REAL CONTROLLER DISABLED
# =====================================

def run_real_controller(*args, **kwargs):

    raise ProbeControllerError(

        "Real controller disabled. "

        "Manual safety review required."

    )


# =====================================
# 6. CONTROLLER STATUS
# =====================================

def controller_status():

    validate_configuration()

    return {

        "version": VERSION,

        "mode": "OFFLINE_ONLY",

        "real_market_enabled": False,

        "real_database_enabled": False,

        "financial_writes": False,

        "automatic_retries": False,

        "authorization_required": True,

        "market_lock_required": True,

        "mock_transport_only": True,

        "max_requests": 1,

        "real_controller_ready": False,

    }


# =====================================
# 7. SAFE MAIN
# =====================================

def main():

    print("=" * 45)

    print("DOGE AI SCALPER PRO")

    print("PROBE CONTROLLER V1.0")

    print("=" * 45)

    for key, value in (
        controller_status().items()
    ):

        print(f"{key}: {value}")

    print("=" * 45)

    print("REAL MARKET ACCESS: DISABLED")

    print("REAL DATABASE ACCESS: DISABLED")

    print("FINANCIAL WRITES: DISABLED")

    print("AUTOMATIC RETRIES: DISABLED")

    print("KEEP MARKET LOCK ACTIVE")


if __name__ == "__main__":

    main()
