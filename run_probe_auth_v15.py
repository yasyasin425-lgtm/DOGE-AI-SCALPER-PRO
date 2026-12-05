# File: run_probe_auth_v15.py
# Commit: Add combined authentication regression runner V1.5
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.4.4

"""
Combined authentication security tests V1.5.

40 original V1.4 regression tests.
20 additional V1.5 preparation tests.

Offline execution only.
Production authentication remains locked.
"""

import os
import sys
import ast
import hashlib
import subprocess

from pathlib import Path


# ==========================================
# 1. CONFIGURATION
# ==========================================

VERSION = "1.5"

REAL_AUTH_ENABLED = False
REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False
AUTOMATIC_RETRIES = False

EXPECTED_V14_TESTS = 40
EXPECTED_V15_TESTS = 20
EXPECTED_TOTAL_TESTS = 60

TEST_TIMEOUT = 120

ROOT = Path(__file__).resolve().parent

V14_FILE = ROOT / "test_probe_db_connection.py"

V15_FILE = ROOT / "test_probe_auth_v15.py"

AUTH_FILE = ROOT / "probe_auth_local.py"

GUARD_FILE = ROOT / "probe_relock_guard.py"

V14_EXPECTED_BLOB_SHA = (
    "28cf4d25bd45bc0fd9d7d7c057355d935c4b4b9e"
)

FORBIDDEN_ENVIRONMENT = (

    "SUPABASE_URL",

    "SUPABASE_SERVICE_ROLE_KEY",

    "SUPABASE_URL_V2",

    "SUPABASE_SERVICE_ROLE_KEY_V2",

    "DOGE_PROBE_DB_PASSWORD",

    "DOGE_DB_TEST_APPROVAL",

    "DOGE_PAPER_ACTIVATION",

    "DOGE_MARKET_START",

    "DATABASE_URL",

)


# ==========================================
# 2. SECURITY ERRORS
# ==========================================

class RunnerSafetyError(Exception):

    pass


def require(condition, label):

    if condition is not True:

        raise RunnerSafetyError(label)


# ==========================================
# 3. CONFIGURATION VALIDATION
# ==========================================

def validate_configuration():

    require(

        REAL_AUTH_ENABLED is False

        and REAL_MARKET_ENABLED is False

        and LIVE_TRADING_ENABLED is False

        and FINANCIAL_WRITES_ENABLED is False

        and AUTOMATIC_RETRIES is False,

        "RUNNER_CONFIGURATION_UNSAFE"

    )

    require(

        EXPECTED_V14_TESTS == 40

        and EXPECTED_V15_TESTS == 20

        and EXPECTED_TOTAL_TESTS == 60

        and EXPECTED_V14_TESTS

        + EXPECTED_V15_TESTS

        == EXPECTED_TOTAL_TESTS,

        "TEST_COUNT_CONFIGURATION_INVALID"

    )


def validate_environment():

    require(

        not any(

            os.environ.get(name)

            for name in FORBIDDEN_ENVIRONMENT

        ),

        "PRODUCTION_ENVIRONMENT_DETECTED"

    )

    require(

        not any(

            name.startswith("PG")

            for name in os.environ

        ),

        "LIBPQ_OVERRIDE_DETECTED"

    )


# ==========================================
# 4. SOURCE FILE VALIDATION
# ==========================================

def validate_source_file(path):

    require(

        path.parent == ROOT,

        "SOURCE_PATH_UNSAFE"

    )

    require(

        path.is_file()

        and not path.is_symlink(),

        "SOURCE_FILE_INVALID"

    )

    require(

        path.stat().st_size <= 2097152,

        "SOURCE_FILE_SIZE_INVALID"

    )

    return path.read_bytes()


def git_blob_sha(content):

    header = (

        f"blob {len(content)}\0"

        .encode("ascii")

    )

    return hashlib.sha1(

        header + content

    ).hexdigest()


def verify_original_v14():

    content = validate_source_file(

        V14_FILE

    )

    require(

        git_blob_sha(content)

        == V14_EXPECTED_BLOB_SHA,

        "ORIGINAL_V14_SOURCE_CHANGED"

    )

    print(

        "ORIGINAL_V14_SOURCE_INTEGRITY_VERIFIED",

        flush=True

    )


# ==========================================
# 5. STATIC SECURITY CHECKS
# ==========================================

def read_constants(path):

    source = validate_source_file(path)

    tree = ast.parse(

        source,

        filename=path.name

    )

    constants = {}

    for node in tree.body:

        if isinstance(node, ast.Assign):

            for target in node.targets:

                if isinstance(target, ast.Name):

                    if isinstance(

                        node.value,

                        ast.Constant

                    ):

                        constants[target.id] = (

                            node.value.value

                        )

                    else:

                        constants.pop(

                            target.id,

                            None

                        )

    return constants


def verify_constants(path, expected):

    constants = read_constants(path)

    for name, value in expected.items():

        require(

            name in constants

            and type(constants[name])

            is type(value)

            and constants[name] == value,

            "SOURCE_CONSTANT_MISMATCH"

        )


def verify_all_sources():

    verify_original_v14()

    verify_constants(

        V14_FILE,

        {

            "VERSION": "1.4",

            "EXPECTED_TEST_COUNT": 40,

            "REAL_AUTH_ENABLED": False,

            "RELOCK_MECHANISM_VERIFIED": False,

            "REAL_MARKET_ENABLED": False,

            "LIVE_TRADING_ENABLED": False,

            "FINANCIAL_WRITES_ENABLED": False,

            "AUTOMATIC_RETRIES": False,

        }

    )

    verify_constants(

        AUTH_FILE,

        {

            "VERSION": "1.5",

            "REAL_AUTH_ENABLED": False,

            "LOCAL_AUTH_ENABLED": False,

            "RELOCK_MECHANISM_VERIFIED": False,

            "REAL_MARKET_ENABLED": False,

            "LIVE_TRADING_ENABLED": False,

            "FINANCIAL_WRITES_ENABLED": False,

            "AUTOMATIC_RETRIES": False,

        }

    )

    verify_constants(

        GUARD_FILE,

        {

            "VERSION": "1.5",

            "REAL_AUTH_ENABLED": False,

            "DATABASE_RELOCK_ENABLED": False,

            "REAL_MARKET_ENABLED": False,

            "LIVE_TRADING_ENABLED": False,

            "FINANCIAL_WRITES_ENABLED": False,

        }

    )

    verify_constants(

        V15_FILE,

        {

            "VERSION": "1.5",

            "PREVIOUS_TEST_COUNT": 40,

            "EXPECTED_TEST_COUNT": 20,

            "TARGET_TOTAL_TEST_COUNT": 60,

            "REAL_AUTH_ENABLED": False,

            "REAL_MARKET_ENABLED": False,

            "LIVE_TRADING_ENABLED": False,

            "FINANCIAL_WRITES_ENABLED": False,

            "AUTOMATIC_RETRIES": False,

        }

    )

    print(

        "ALL_SOURCE_CONFIGURATION_CHECKS_PASSED",

        flush=True

    )


# ==========================================
# 6. MINIMAL CHILD ENVIRONMENT
# ==========================================

def child_environment():

    return {

        "PATH": os.defpath,

        "LANG": "C.UTF-8",

        "LC_ALL": "C.UTF-8",

        "PYTHONUNBUFFERED": "1",

    }


# ==========================================
# 7. OFFLINE TEST PROCESS
# ==========================================

def run_test_process(

    path,

    arguments,

    required_markers,

    label

):

    validate_source_file(path)

    print(

        f"STARTING: {label}",

        flush=True

    )

    try:

        result = subprocess.run(

            [

                sys.executable,

                "-E",

                "-s",

                str(path),

                *arguments

            ],

            cwd=str(ROOT),

            env=child_environment(),

            stdout=subprocess.PIPE,

            stderr=subprocess.PIPE,

            text=True,

            encoding="utf-8",

            errors="replace",

            timeout=TEST_TIMEOUT,

            shell=False,

            check=False

        )

    except subprocess.TimeoutExpired:

        raise RunnerSafetyError(

            "OFFLINE_TEST_TIMEOUT"

        ) from None

    except Exception:

        raise RunnerSafetyError(

            "OFFLINE_TEST_PROCESS_FAILED"

        ) from None

    require(

        result.returncode == 0,

        "OFFLINE_TEST_NONZERO_EXIT"

    )

    lines = {

        line.strip()

        for line in

        result.stdout.splitlines()

    }

    for marker in required_markers:

        require(

            marker in lines,

            "REQUIRED_TEST_EVIDENCE_MISSING"

        )

    print(

        f"SUCCESS: {label}",

        flush=True

    )


# ==========================================
# 8. ORIGINAL V1.4 REGRESSION
# ==========================================

def run_v14_regression():

    run_test_process(

        V14_FILE,

        ["--offline"],

        (

            "OFFLINE_PREFLIGHT_SUCCESS",

            "OFFLINE_TESTS_PASSED: 40/40",

            "REAL_DATABASE_CONNECTIONS: ZERO",

            "REAL_AUTHENTICATION_HARD_LOCKED",

            "AUTH_SECURITY_V1_4_SUCCESS",

        ),

        "V14_REGRESSION_40_TESTS"

    )

    print(

        "V14_REGRESSION_TESTS_PASSED: 40/40",

        flush=True

    )


# ==========================================
# 9. NEW V1.5 TESTS
# ==========================================

def run_v15_preparation():

    run_test_process(

        V15_FILE,

        [],

        (

            "V15_NEW_OFFLINE_TESTS_PASSED: 20/20",

            "PSYCOPG_CONNECTION_ATTEMPTS: ZERO",

            "PRODUCTION_AUTHENTICATION_HARD_LOCKED",

            "LOCAL_AUTHENTICATION_HARD_LOCKED",

            "V15_OFFLINE_PREPARATION_SUCCESS",

        ),

        "V15_PREPARATION_20_TESTS"

    )

    print(

        "V15_PREPARATION_TESTS_PASSED: 20/20",

        flush=True

    )


# ==========================================
# 10. FINAL COMBINED EXECUTION
# ==========================================

def run_combined_tests():

    try:

        validate_configuration()

        validate_environment()

        verify_all_sources()

        run_v14_regression()

        run_v15_preparation()

        verify_all_sources()

        print(

            "COMBINED_AUTH_TESTS_PASSED: 60/60"

        )

        print(

            "ORIGINAL_V14_TESTS_PRESERVED"

        )

        print(

            "PRODUCTION_AUTHENTICATION_HARD_LOCKED"

        )

        print(

            "LOCAL_AUTHENTICATION_HARD_LOCKED"

        )

        print(

            "PSYCOPG_CONNECTION_ATTEMPTS: ZERO"

        )

        print(

            "REAL_TLS_TEST_PENDING"

        )

        print(

            "DATABASE_RELOCK_PENDING_INTEGRATION"

        )

        print(

            "PRODUCTION_CREDENTIALS_NOT_USED"

        )

        print(

            "REAL_MARKET_REQUESTS: ZERO"

        )

        print(

            "PRODUCTION_FINANCIAL_WRITES: ZERO"

        )

        print(

            "TRADING_ENGINE_NOT_STARTED"

        )

        print(

            "KEEP_ALL_CONNECTIONS_LOCKED"

        )

        print(

            "AUTH_SECURITY_V15_COMBINED_SUCCESS"

        )

        return 0

    except RunnerSafetyError as error:

        print(

            f"COMBINED_TEST_FAILED: {error}"

        )

        print(

            "KEEP_ALL_CONNECTIONS_LOCKED"

        )

        return 1

    except Exception:

        print(

            "COMBINED_TEST_UNEXPECTED_FAILURE"

        )

        print(

            "KEEP_ALL_CONNECTIONS_LOCKED"

        )

        return 1


# ==========================================
# 11. ENTRY POINT
# ==========================================

def main():

    if sys.argv[1:] != ["--offline"]:

        print(

            "EXPLICIT_OFFLINE_MODE_REQUIRED"

        )

        return 1

    return run_combined_tests()


if __name__ == "__main__":

    raise SystemExit(main())
