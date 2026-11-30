"""
DOGE AI SCALPER PRO
Cloud Dashboard V2.0
Persistent Safety Monitoring
READ ONLY - PAPER TRADING
"""

import streamlit as st
import pandas as pd
import simplejson

from datetime import datetime, timezone

from storage import (
    load_state_exact,
    load_signal_history,
)

from market_safety import load_market_safety


# ==========================================
# DASHBOARD CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="DOGE AI SCALPER PRO",
    page_icon="🐕",
    layout="wide",
)

st.title("🐕 DOGE AI SCALPER PRO")

st.caption(
    "Cloud Dashboard V2.0 | Binance Spot | DOGE/USDT"
)

st.warning(
    "محاكاة فقط — التداول الحقيقي معطل."
)

st.info(
    "لوحة مراقبة للقراءة فقط. "
    "لا تتصل مباشرة بمنصة Binance."
)

st.button(
    "🔄 تحديث البيانات",
    use_container_width=True,
)


# ==========================================
# CLOUD STORAGE
# ==========================================

try:

    state = load_state_exact()

    history = load_signal_history(
        exact=True
    )

    required = {
        "balance",
        "realized_pnl",
        "position",
        "closed_trades",
    }

    if not required.issubset(state):

        raise RuntimeError(
            "Incomplete wallet."
        )

    if not isinstance(history, list):

        raise RuntimeError(
            "Invalid signal history."
        )

    st.success("🟢 Supabase متصل")

except Exception:

    st.error(
        "تعذر تحميل البيانات السحابية."
    )

    st.stop()


# ==========================================
# PERSISTENT MARKET SAFETY
# ==========================================

st.divider()

st.subheader("🛡️ نظام الحماية الدائمة")

try:

    safety = load_market_safety()

    blocked = (
        safety.get("blocked") is not False

        or safety.get(
            "manual_review_required"
        ) is not False

        or safety.get(
            "request_in_progress"
        ) is not False

        or safety.get(
            "request_token"
        ) is not None
    )

    deadline = safety.get("blocked_until")

    if deadline is not None:

        until = datetime.fromisoformat(
            deadline.replace("Z", "+00:00")
        )

        if until.tzinfo is None:

            raise ValueError(
                "Invalid cooldown timezone."
            )

        if datetime.now(timezone.utc) < until:

            blocked = True

    if blocked:

        st.error(
            "🔴 الاتصال بالسوق مقفل "
            "أو يوجد طلب قيد التنفيذ."
        )

    else:

        st.success(
            "🟢 لا يوجد قفل سوق محفوظ حالياً."
        )

    st.write(
        "**سبب حالة الحماية:**",
        safety.get("reason", "غير متاح"),
    )

    st.write(
        "**HTTP Status:**",
        safety.get("http_status") or "—",
    )

    st.write(
        "**موعد انتهاء المهلة المحفوظة:**",
        deadline or "غير محدد",
    )

    st.write(
        "**المراجعة اليدوية:**",
        "مطلوبة"
        if safety.get(
            "manual_review_required"
        ) is not False
        else "غير مطلوبة",
    )

    st.write(
        "**قفل الطلب:**",
        "نشط"
        if safety.get(
            "request_in_progress"
        ) is not False
        else "غير نشط",
    )

    st.caption(
        "حالة القفل لا تؤكد أن محرك Render "
        "يعمل أو أن Binance رفع الحظر."
    )

except Exception:

    st.error(
        "تعذر التحقق من حالة الحماية."
    )


# ==========================================
# PAPER WALLET
# ==========================================

st.divider()

st.subheader("💰 المحفظة التجريبية")

balance = state["balance"]

pnl = state["realized_pnl"]

trades = state["closed_trades"]

position = state["position"]

a, b = st.columns(2)

a.metric(
    "الرصيد النقدي المتاح",
    f"{balance:.2f} USDT",
)

b.metric(
    "الأرباح المحققة",
    f"{pnl:.4f} USDT",
)

c, d = st.columns(2)

c.metric(
    "الصفقات المغلقة",
    len(trades),
)

d.metric(
    "وضع التشغيل",
    "محاكاة",
)


# ==========================================
# LAST SAVED MARKET SIGNAL
# ==========================================

st.divider()

st.subheader("📊 آخر تحليل محفوظ")

snapshot = None

if history:

    snapshot = max(
        history,
        key=lambda item: int(
            item.get("candle_time") or 0
        ),
    )

if snapshot:

    st.warning(
        "هذه بيانات تاريخية محفوظة "
        "وليست أسعاراً مباشرة."
    )

    price = snapshot.get("price")

    score = snapshot.get("score")

    signal = snapshot.get("signal")

    a, b = st.columns(2)

    a.metric(
        "آخر سعر محفوظ",
        f"{float(price):.6f} USDT"
        if price is not None
        else "غير متاح",
    )

    b.metric(
        "آخر إشارة محفوظة",
        signal or "غير متاح",
    )

    if score is not None:

        score = int(score)

        st.progress(
            max(
                0.0,
                min(1.0, score / 5),
            )
        )

        st.write(
            f"قوة الإشارة: {score}/5"
        )

    st.write(
        "**جودة الإشارة:**",
        snapshot.get("quality") or "غير متاح",
    )

    st.write(
        "**وقت التسجيل:**",
        snapshot.get("recorded_at")
        or "غير متاح",
    )

    candle_time = snapshot.get("candle_time")

    if candle_time:

        candle_date = datetime.fromtimestamp(
            int(candle_time) / 1000,
            tz=timezone.utc,
        )

        st.write(
            "**وقت الشمعة UTC:**",
            candle_date.isoformat(),
        )

        age = (
            datetime.now(timezone.utc)
            - candle_date
        ).total_seconds()

        if age >= 0:

            st.caption(
                f"عمر البيانات: "
                f"{age / 60:.1f} دقيقة"
            )

    for key, label in [
        ("rsi", "RSI 14"),
        ("ema9", "EMA 9"),
        ("ema21", "EMA 21"),
        ("macd_hist", "MACD Histogram"),
    ]:

        value = snapshot.get(key)

        if value is not None:

            st.write(
                f"**{label}:**",
                value,
            )

    st.subheader("🧠 شروط الاستراتيجية")

    for name, passed in (
        snapshot.get("checks") or {}
    ).items():

        if passed is True:

            st.success(f"✅ {name}")

        elif passed is False:

            st.warning(f"⏳ {name}")

        else:

            st.write(
                f"{name}: غير متاح"
            )

else:

    st.info(
        "لا توجد إشارات محفوظة."
    )


# ==========================================
# OPEN POSITION
# ==========================================

st.divider()

st.subheader("📌 الصفقة المفتوحة")

if position:

    st.warning(
        "توجد صفقة تجريبية محفوظة. "
        "حالة مراقبتها الفعلية غير مؤكدة."
    )

    for key, value in position.items():

        st.write(
            f"**{key}:** {value}"
        )

    st.caption(
        "الربح غير المحقق غير متاح "
        "دون سعر سوق حديث."
    )

else:

    st.info(
        "لا توجد صفقة مفتوحة."
    )


# ==========================================
# TRADE HISTORY
# ==========================================

st.divider()

st.subheader("📜 سجل الصفقات")

if trades:

    st.dataframe(
        pd.DataFrame(trades).iloc[::-1],
        use_container_width=True,
        hide_index=True,
    )

else:

    st.info(
        "لا توجد صفقات مغلقة."
    )


# ==========================================
# SIGNAL ANALYTICS
# ==========================================

st.divider()

st.subheader("🧠 تحليل أداء الإشارات")

evaluated = [
    item
    for item in history
    if item.get("evaluated") is True
]

buy_evaluated = [
    item
    for item in evaluated
    if item.get("signal") == "BUY"
]

wins = [
    item
    for item in buy_evaluated
    if item.get("outcome") == "نجاح"
]

a, b = st.columns(2)

a.metric(
    "إجمالي الإشارات",
    len(history),
)

b.metric(
    "الإشارات المقيمة",
    len(evaluated),
)

c, d = st.columns(2)

c.metric(
    "قيد الانتظار",
    len(history) - len(evaluated),
)

rate = (
    f"{len(wins) / len(buy_evaluated) * 100:.1f}%"
    if buy_evaluated
    else "لا توجد بيانات"
)

d.metric(
    "نجاح إشارات BUY",
    rate,
)

st.caption(
    "إحصائيات الإشارات المحفوظة، "
    "وليست نسبة نجاح الصفقات "
    "أو تعلماً ذاتياً."
)

if history:

    rows = []

    ordered_history = sorted(
        history,
        key=lambda item: int(
            item.get("candle_time") or 0
        ),
        reverse=True,
    )

    for item in ordered_history:

        rows.append({

            "وقت التسجيل":
                item.get("recorded_at"),

            "الإشارة":
                item.get("signal"),

            "السعر":
                item.get("price"),

            "القوة":
                item.get("score"),

            "السعر اللاحق":
                item.get("future_price"),

            "التغير %":
                item.get("return_pct"),

            "التقييم":
                item.get("outcome")
                or "قيد الانتظار",

        })

    st.dataframe(
        pd.DataFrame(rows),
        use_container_width=True,
        hide_index=True,
    )


# ==========================================
# EXACT DATA BACKUPS
# ==========================================

st.divider()

with st.expander("💾 النسخ الاحتياطية"):

    st.warning(
        "احتفظ بالنسخ الاحتياطية بشكل خاص. "
        "لا ترفعها إلى المستودع العام."
    )

    st.download_button(
        "تنزيل المحفظة",
        simplejson.dumps(
            state,
            ensure_ascii=False,
            indent=2,
            use_decimal=True,
            allow_nan=False,
        ),
        "doge_paper_state.json",
        "application/json",
    )

    st.download_button(
        "تنزيل سجل الإشارات",
        simplejson.dumps(
            history,
            ensure_ascii=False,
            indent=2,
            use_decimal=True,
            allow_nan=False,
        ),
        "doge_signal_history.json",
        "application/json",
    )


# ==========================================
# SYSTEM STATUS
# ==========================================

st.divider()

st.subheader("⚙️ حالة النظام")

st.write("**المنصة:** Binance Spot")

st.write("**الزوج:** DOGE/USDT")

st.write("**رأس المال الابتدائي:** 100 USDT")

st.write("**المخاطرة:** محافظة")

st.write("**التخزين:** Supabase")

st.write("**الواجهة:** قراءة فقط")

st.write("**طلبات Binance من الواجهة:** معطلة")

st.write("**التداول الحقيقي:** معطل")

st.write("**حالة المحرك:** غير مؤكدة من الواجهة")

st.write("**التعلم الذاتي:** غير مفعل")

st.write("**إعادة ضبط المحفظة:** معطلة")

st.caption(
    "آخر تحديث للواجهة UTC: "
    + datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
)
