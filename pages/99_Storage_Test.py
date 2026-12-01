"""
DOGE AI SCALPER PRO
Storage & Safety Diagnostics V2.0
Read-Only Cloud Diagnostics
Persistent Market Safety
Persistent Engine Safety
No Binance Requests
No Database Writes
"""

import streamlit as st
import config

from datetime import datetime, timezone
from decimal import Decimal

from storage import load_state_exact
from engine import validate_wallet
from engine_safety import load_safety
from market_safety import load_market_safety


# ==========================================
# 1. PAGE SETTINGS
# ==========================================

VERSION = "2.0"

st.set_page_config(
    page_title="DOGE AI - Safety Diagnostics",
    page_icon="🛡️",
    layout="wide",
)

st.title("🛡️ Storage & Safety Diagnostics")

st.caption(
    "DOGE AI SCALPER PRO | V" + VERSION
)

st.info(
    "صفحة تشخيص للقراءة فقط. "
    "لا تتصل بمنصة Binance ولا تنفذ "
    "صفقات أو تعديلات على قاعدة البيانات."
)


# ==========================================
# 2. VALIDATE CONFIGURATION
# ==========================================

def check_configuration():

    return (
        config.PAPER_TRADING is True
        and config.LIVE_TRADING is False
        and config.ENGINE_ENABLED is False
        and config.ENABLE_DATABASE_WRITES is False
    )


# ==========================================
# 3. VALIDATE WALLET
# ==========================================

def check_wallet():

    state = load_state_exact()

    if not isinstance(state, dict):

        raise RuntimeError(
            "Invalid wallet record."
        )

    validate_wallet(state)

    numeric_fields = (

        "balance",

        "realized_pnl",

        "day_start_balance",

        "daily_realized_pnl",

    )

    for field in numeric_fields:

        value = state[field]

        if (
            isinstance(value, bool)
            or not isinstance(
                value, (Decimal, int)
            )
        ):

            raise RuntimeError(
                "Invalid wallet precision."
            )

        if not Decimal(value).is_finite():

            raise RuntimeError(
                "Invalid wallet numeric value."
            )

    if state["day_start_balance"] < 0:

        raise RuntimeError(
            "Invalid daily starting balance."
        )

    position = state["position"]

    if (
        position is not None
        and not isinstance(position, dict)
    ):

        raise RuntimeError(
            "Invalid position record."
        )

    if not all(
        isinstance(trade, dict)
        for trade in state["closed_trades"]
    ):

        raise RuntimeError(
            "Invalid trade records."
        )

    return True


# ==========================================
# 4. ENGINE SAFETY DIAGNOSTICS
# ==========================================

def check_engine_safety():

    safety = load_safety()

    if not isinstance(safety, dict):

        raise RuntimeError(
            "Invalid engine safety record."
        )

    required = {

        "halted",

        "halt_reason",

        "pending_event_id",

        "pending_event",

    }

    if not required.issubset(safety):

        raise RuntimeError(
            "Incomplete engine safety record."
        )

    if type(safety["halted"]) is not bool:

        raise RuntimeError(
            "Invalid engine halt status."
        )

    pending = (
        safety["pending_event_id"] is not None
        or safety["pending_event"] is not None
    )

    if safety["halted"] is False and pending:

        raise RuntimeError(
            "Inconsistent pending event state."
        )

    if safety["halt_reason"] == "PENDING_COMMIT":

        if safety["halted"] is not True:

            raise RuntimeError(
                "Pending commit without halt."
            )

        if not safety["pending_event_id"]:

            raise RuntimeError(
                "Pending event ID missing."
            )

        if not isinstance(
            safety["pending_event"], dict
        ):

            raise RuntimeError(
                "Pending event payload missing."
            )

    return {

        "halted": safety["halted"],

        "pending": pending,

        "ready": (
            safety["halted"] is False
            and pending is False
        ),

    }


# ==========================================
# 5. MARKET SAFETY DIAGNOSTICS
# ==========================================

def check_market_safety():

    safety = load_market_safety()

    if not isinstance(safety, dict):

        raise RuntimeError(
            "Invalid market safety record."
        )

    required = {

        "provider",

        "blocked",

        "manual_review_required",

        "request_in_progress",

        "request_token",

        "blocked_until",

        "http_status",

    }

    if not required.issubset(safety):

        raise RuntimeError(
            "Incomplete market safety record."
        )

    if safety["provider"] != "Binance":

        raise RuntimeError(
            "Unexpected market provider."
        )

    boolean_fields = (

        "blocked",

        "manual_review_required",

        "request_in_progress",

    )

    for field in boolean_fields:

        if type(safety[field]) is not bool:

            raise RuntimeError(
                "Invalid market safety flag."
            )

    request_locked = (
        safety["request_in_progress"] is True
        or safety["request_token"] is not None
    )

    cooldown_active = False

    remaining_seconds = 0

    deadline_value = safety["blocked_until"]

    if deadline_value is not None:

        if not isinstance(deadline_value, str):

            raise RuntimeError(
                "Invalid cooldown format."
            )

        deadline = datetime.fromisoformat(
            deadline_value.replace(
                "Z",
                "+00:00",
            )
        )

        if deadline.tzinfo is None:

            raise RuntimeError(
                "Invalid cooldown timezone."
            )

        remaining = (
            deadline
            - datetime.now(timezone.utc)
        ).total_seconds()

        if remaining > 0:

            cooldown_active = True

            import math

            remaining_seconds = math.ceil(
                remaining
            )

    http_status = safety["http_status"]

    if http_status is not None:

        if (
            type(http_status) is not int
            or http_status not in (418, 429)
        ):

            raise RuntimeError(
                "Invalid saved HTTP status."
            )

    ready = (

        safety["blocked"] is False

        and safety[
            "manual_review_required"
        ] is False

        and request_locked is False

        and cooldown_active is False

    )

    return {

        "blocked": safety["blocked"],

        "manual_review": safety[
            "manual_review_required"
        ],

        "request_locked": request_locked,

        "cooldown_active": cooldown_active,

        "remaining_seconds": remaining_seconds,

        "http_status": http_status,

        "ready": ready,

    }


# ==========================================
# 6. DIAGNOSTICS INTERFACE
# ==========================================

st.subheader("إعدادات الأمان المحلية")

configuration_ok = check_configuration()

if configuration_ok:

    st.success(
        "إعدادات التداول التجريبي آمنة."
    )

else:

    st.error(
        "إعدادات التشغيل تحتاج إلى مراجعة."
    )

col1, col2 = st.columns(2)

with col1:

    st.metric(
        "Paper Trading",
        "ON" if config.PAPER_TRADING
        else "OFF",
    )

    st.metric(
        "Engine Enabled",
        "ON" if config.ENGINE_ENABLED
        else "OFF",
    )

with col2:

    st.metric(
        "Live Trading",
        "ON" if config.LIVE_TRADING
        else "OFF",
    )

    st.metric(
        "Database Writes",
        "ON" if config.ENABLE_DATABASE_WRITES
        else "OFF",
    )


# ==========================================
# 7. MANUAL CLOUD DIAGNOSTICS
# ==========================================

st.divider()

st.subheader("تشخيص الحماية السحابية")

st.caption(
    "يتم الفحص عند الضغط على الزر فقط. "
    "لا يوجد تحديث تلقائي."
)

if st.button(
    "تشغيل فحص الحماية",
    type="primary",
    disabled=not configuration_ok,
):

    wallet_ok = False

    engine_ok = False

    market_ok = False

    engine_result = None

    market_result = None

    with st.spinner(
        "جاري قراءة سجلات الحماية..."
    ):

        # ==================================
        # WALLET DIAGNOSTICS
        # ==================================

        st.markdown("### 1. حماية المحفظة")

        try:

            wallet_ok = check_wallet()

            st.success(
                "قراءة المحفظة من Supabase ناجحة."
            )

            st.success(
                "التحقق البنيوي والرقمي ناجح."
            )

        except Exception:

            st.error(
                "تعذر التحقق من المحفظة. "
                "تجب المراجعة اليدوية."
            )


        # ==================================
        # ENGINE DIAGNOSTICS
        # ==================================

        st.markdown("### 2. حماية المحرك")

        try:

            engine_result = (
                check_engine_safety()
            )

            engine_ok = True

            st.success(
                "سجل حماية المحرك قابل للقراءة."
            )

            if engine_result["halted"]:

                st.warning(
                    "قفل المحرك المالي فعال."
                )

            else:

                st.success(
                    "قفل المحرك المالي غير فعال."
                )

            if engine_result["pending"]:

                st.warning(
                    "توجد عملية معلقة تحتاج "
                    "إلى المراجعة."
                )

            else:

                st.success(
                    "لا توجد عمليات معلقة."
                )

        except Exception:

            st.error(
                "تعذر التحقق من حماية المحرك."
            )


        # ==================================
        # MARKET DIAGNOSTICS
        # ==================================

        st.markdown("### 3. حماية السوق")

        try:

            market_result = (
                check_market_safety()
            )

            market_ok = True

            st.success(
                "سجل حماية السوق قابل للقراءة."
            )

            if market_result["blocked"]:

                st.warning(
                    "قفل السوق فعال."
                )

            else:

                st.info(
                    "قفل السوق غير فعال."
                )

            if market_result["manual_review"]:

                st.warning(
                    "المراجعة اليدوية مطلوبة."
                )

            else:

                st.info(
                    "لا توجد علامة مراجعة يدوية."
                )

            if market_result["request_locked"]:

                st.warning(
                    "قفل طلب السوق فعال."
                )

            else:

                st.success(
                    "لا يوجد قفل طلب سوق محفوظ."
                )

            if market_result["cooldown_active"]:

                st.warning(
                    "فترة الانتظار المحفوظة "
                    "لا تزال فعالة."
                )

                st.metric(
                    "الوقت المتبقي بالثواني",
                    market_result[
                        "remaining_seconds"
                    ],
                )

            else:

                st.info(
                    "لا توجد فترة انتظار "
                    "محفوظة وفعالة حالياً."
                )

            if market_result["http_status"]:

                st.warning(
                    "آخر رمز حظر محفوظ: HTTP "
                    + str(
                        market_result[
                            "http_status"
                        ]
                    )
                )

        except Exception:

            st.error(
                "تعذر التحقق من حماية السوق."
            )


    # ======================================
    # 8. FINAL DIAGNOSTICS SUMMARY
    # ======================================

    st.divider()

    st.subheader("نتيجة الفحص")

    diagnostics_ok = (

        configuration_ok

        and wallet_ok

        and engine_ok

        and market_ok

    )

    if diagnostics_ok:

        st.success(
            "DIAGNOSTICS PASSED"
        )

        st.caption(
            "نجحت قراءة السجلات وفحص بنيتها."
        )

        if not market_result["ready"]:

            st.warning(
                "MARKET SAFETY LOCK ACTIVE"
            )

        if not engine_result["ready"]:

            st.warning(
                "ENGINE SAFETY REVIEW REQUIRED"
            )

        if (
            market_result["ready"]
            and engine_result["ready"]
        ):

            st.info(
                "لا تظهر أقفال فعالة في "
                "السجلات المقروءة."
            )

    else:

        st.error(
            "DIAGNOSTICS INCOMPLETE"
        )

        st.warning(
            "تجب المراجعة قبل أي محاولة تشغيل."
        )

    st.info(
        "هذا الفحص لا يمنح إذن التشغيل "
        "ولا يؤكد انتهاء حظر Binance."
    )

    st.caption(
        "وقت الفحص UTC: "
        + datetime.now(
            timezone.utc
        ).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    )


# ==========================================
# 9. PERMANENT SAFETY NOTICE
# ==========================================

st.divider()

st.subheader("حدود صفحة التشخيص")

st.write(
    "🔒 Binance requests: NONE"
)

st.write(
    "🔒 Database writes: NONE"
)

st.write(
    "🔒 Wallet reset: DISABLED"
)

st.write(
    "🔒 Automatic activation: DISABLED"
)

st.caption(
    "الصفحة لا تتحقق من حالة Render الفعلية "
    "ولا من حالة المحرك داخل عملية تشغيل أخرى."
)

st.caption(
    "يجب إبقاء لوحة المراقبة خاصة "
    "ومحمية من الوصول غير المصرح به."
)
