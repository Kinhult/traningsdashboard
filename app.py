"""Tränings- & Hälsodashboard inspirerad av Strava Premium och Apple Hälsa."""

import hmac
import html
import json
import math
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import altair as alt
import folium
import pandas as pd
import polyline
import streamlit as st
from openai import OpenAI
from streamlit_folium import st_folium
from supabase import Client, create_client

# =============================================================================
# Konstanter & Färgpalett
# =============================================================================
STRAVA_ORANGE = "#fc4c02"
APPLE_RED = "#ff453a"
APPLE_BLUE = "#0a84ff"
APPLE_GREEN = "#30d158"
APPLE_YELLOW = "#ffd60a"
APPLE_PURPLE = "#5e5ce6"
CARD_BG = "#1c1c1e"
PAGE_BG = "#0e1117"
MUTED_TEXT = "#9ca3af"

MUSCLE_GROUPS = [
    "Bröst",
    "Axlar",
    "Triceps",
    "Rygg",
    "Biceps",
    "Ben/Glutes",
    "Core",
]

STRENGTH_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "Bröst, axlar, triceps": {
        "muscles": ["Bröst", "Axlar", "Triceps"],
        "exercises": ["Bänkpress", "Lutande hantelpress", "Militärpress", "Sidolyft", "Triceps pushdown", "Dips"],
    },
    "Rygg, biceps, axlar": {
        "muscles": ["Rygg", "Biceps", "Axlar"],
        "exercises": ["Marklyft", "Latsdrag", "Skivstångsrodd", "Face pulls", "Skivstångscurl", "Hammercurl"],
    },
    "Armar": {
        "muscles": ["Biceps", "Triceps"],
        "exercises": ["Skivstångscurl", "Hantelcurl", "Hammercurl", "Triceps pushdown", "Skullcrushers", "Dips"],
    },
    "Axlar": {
        "muscles": ["Axlar"],
        "exercises": ["Militärpress", "Hantelpress axlar", "Sidolyft", "Omvända flyes", "Face pulls"],
    },
    "Benpass": {
        "muscles": ["Ben/Glutes", "Core"],
        "exercises": ["Knäböj", "Rumänska marklyft", "Benpress", "Utfall", "Bencurl", "Plankan"],
    },
    "Eget anpassat pass": {
        "muscles": ["Core"],
        "exercises": [],
    },
}

PR_DISTANCES: List[Tuple[str, List[str]]] = [
    ("400 m", ["400m", "400 m"]),
    ("1 km", ["1k", "1 km", "1000m"]),
    ("5 km", ["5k", "5 km", "5000m"]),
    ("10 km", ["10k", "10 km", "10000m"]),
    ("15 km", ["15k", "15 km", "15000m"]),
    ("20 km", ["20k", "20 km", "20000m"]),
    ("Halvmaraton", ["half-marathon", "half marathon", "halvmaraton", "21.1k"]),
]


# =============================================================================
# Sidkonfiguration & CSS
# =============================================================================
st.set_page_config(
    page_title="Tränings- & Hälsodashboard",
    page_icon="🔥",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def inject_custom_css() -> None:
    """Applicera mörkt tema inspirerat av Strava Premium och Apple Hälsa."""
    st.markdown(
        f"""
        <style>
        .stApp {{
            background: radial-gradient(circle at top right, #181a20 0%, {PAGE_BG} 45%, #090b0f 100%);
            color: #f5f5f7;
        }}
        .block-container {{
            padding-top: 1.5rem;
            padding-bottom: 3rem;
            max-width: 1320px;
        }}
        .apple-card {{
            background-color: {CARD_BG};
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 16px;
            padding: 16px 18px;
            margin-bottom: 12px;
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.28);
        }}
        .apple-card-label {{
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.03em;
            text-transform: uppercase;
            color: {MUTED_TEXT};
            margin-bottom: 6px;
        }}
        .apple-card-value {{
            font-size: 1.7rem;
            font-weight: 700;
            line-height: 1.15;
            color: #f5f5f7;
        }}
        .apple-card-sub {{
            font-size: 0.8rem;
            color: #a1a1aa;
            margin-top: 5px;
        }}
        .strava-badge {{
            display: inline-block;
            background: rgba(252, 76, 2, 0.16);
            color: {STRAVA_ORANGE};
            border: 1px solid rgba(252, 76, 2, 0.4);
            border-radius: 999px;
            padding: 3px 10px;
            font-size: 0.75rem;
            font-weight: 600;
        }}
        .muscle-card {{
            background-color: {CARD_BG};
            border-radius: 14px;
            padding: 14px 12px;
            text-align: center;
            border: 1px solid rgba(255, 255, 255, 0.08);
            margin-bottom: 10px;
        }}
        .muscle-status-pill {{
            display: inline-block;
            border-radius: 999px;
            padding: 2px 10px;
            font-size: 0.72rem;
            font-weight: 700;
            margin-top: 6px;
        }}
        .goal-card {{
            background: linear-gradient(135deg, #1c1c1e 0%, #232327 100%);
            border-left: 4px solid {STRAVA_ORANGE};
            border-radius: 12px;
            padding: 12px 16px;
            margin-bottom: 10px;
        }}
        .pr-card {{
            background-color: {CARD_BG};
            border: 1px solid rgba(252, 76, 2, 0.25);
            border-radius: 14px;
            padding: 14px 16px;
            margin-bottom: 10px;
        }}
        .section-title {{
            font-size: 1.12rem;
            font-weight: 700;
            color: #f5f5f7;
            margin: 10px 0 10px 0;
        }}
        div[data-baseweb="tab-list"] {{
            gap: 6px;
            background-color: #161618;
            padding: 6px;
            border-radius: 14px;
            border: 1px solid rgba(255, 255, 255, 0.07);
        }}
        button[data-baseweb="tab"] {{
            border-radius: 10px !important;
            padding: 8px 14px !important;
            font-weight: 600 !important;
            color: #a1a1aa !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] {{
            background-color: {STRAVA_ORANGE} !important;
            color: #ffffff !important;
        }}
        div[data-testid="stMetric"] {{
            background-color: {CARD_BG};
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 14px;
            padding: 12px 14px;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


# =============================================================================
# Hjälpfunktioner för formatering & säker typkonvertering
# =============================================================================
def esc(text: Any) -> str:
    """Escapa text säkert innan rendering i HTML-kort."""
    return html.escape(str(text if text is not None else ""))


def safe_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    """Konvertera värde till float utan att krascha på None/NaN."""
    if value is None:
        return default
    try:
        if pd.isna(value):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def safe_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    """Konvertera värde till int utan att krascha."""
    num = safe_float(value)
    if num is None:
        return default
    return int(round(num))


def parse_json_field(value: Any, fallback: Any) -> Any:
    """Parsa JSONB-fält som antingen redan är dict/list eller JSON-sträng."""
    if value is None:
        return fallback
    if isinstance(value, (list, dict)):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return fallback
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return fallback
    return fallback


def format_duration(seconds: Any) -> str:
    """Formatera sekunder till H:MM:SS eller MM:SS."""
    sec = safe_int(seconds)
    if sec is None or sec <= 0:
        return "–"
    hours = sec // 3600
    minutes = (sec % 3600) // 60
    rem = sec % 60
    if hours > 0:
        return f"{hours}:{minutes:02d}:{rem:02d}"
    return f"{minutes}:{rem:02d}"


def format_hours_hm(hours_val: Any) -> str:
    """Formatera decimaltimmar till t.ex. 7h 42m."""
    hrs = safe_float(hours_val)
    if hrs is None or hrs <= 0:
        return "–"
    total_mins = int(round(hrs * 60))
    return f"{total_mins // 60}h {total_mins % 60:02d}m"


def format_pace(speed_mps: Any) -> str:
    """Konvertera m/s till löptempo min:sek /km."""
    spd = safe_float(speed_mps)
    if spd is None or spd <= 0.1:
        return "–"
    sec_per_km = int(round(1000.0 / spd))
    return f"{sec_per_km // 60}:{sec_per_km % 60:02d} /km"


def render_metric_card(
    label: str,
    value: str,
    subtitle: str = "",
    accent: str = STRAVA_ORANGE,
    icon: str = "",
) -> None:
    """Rendera ett rundat Apple Hälsa / Strava-inspirerat nyckeltalskort."""
    prefix = f"{esc(icon)} " if icon else ""
    sub_html = f'<div class="apple-card-sub">{esc(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="apple-card" style="border-top: 3px solid {accent};">
            <div class="apple-card-label" style="color:{accent};">{prefix}{esc(label)}</div>
            <div class="apple-card-value">{esc(value)}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_altair_dark(chart: alt.Chart, height: int = 260) -> alt.Chart:
    """Applicera konsekvent mörkt tema på Altair-diagram."""
    return (
        chart.properties(height=height)
        .configure_view(strokeOpacity=0, fill="#161618")
        .configure_axis(
            gridColor="rgba(255,255,255,0.07)",
            domainColor="rgba(255,255,255,0.12)",
            labelColor="#a1a1aa",
            titleColor="#d4d4d8",
        )
        .configure_legend(labelColor="#d4d4d8", titleColor="#d4d4d8")
    )


# =============================================================================
# Autentisering & Supabase-klient
# =============================================================================
def get_secret(key: str) -> str:
    """Hämta hemlighet säkert från st.secrets utan att krascha."""
    try:
        return str(st.secrets.get(key, "")).strip()
    except Exception:
        return ""


def check_authentication() -> bool:
    """Lösenordsskydd via st.secrets['APP_PASSWORD']."""
    expected_pw = get_secret("APP_PASSWORD")
    if not expected_pw:
        st.error(
            "APP_PASSWORD saknas i Streamlit Secrets. Lägg till `APP_PASSWORD`, "
            "`SUPABASE_URL`, `SUPABASE_KEY` och `GROQ_API_KEY` under App Settings -> Secrets."
        )
        return False

    if st.session_state.get("authenticated", False):
        return True

    col_left, col_mid, col_right = st.columns([1, 1.3, 1])
    with col_mid:
        st.markdown(
            f"""
            <div class="apple-card" style="margin-top: 4rem; border-top: 4px solid {STRAVA_ORANGE};">
                <div class="strava-badge">PRIVAT HÄLSODASHBOARD</div>
                <h2 style="margin: 12px 0 4px 0;">🔥 Tränings- & Hälsocenter</h2>
                <p style="color:{MUTED_TEXT}; font-size: 0.92rem; margin-bottom: 8px;">
                    Logga in med ditt app-lösenord för att komma åt Strava-data,
                    styrkeloggar, sömnanalys och AI-coach.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.form("login_form"):
            entered = st.text_input("Lösenord", type="password", placeholder="Ange lösenord...")
            submitted = st.form_submit_button("Logga in", type="primary", use_container_width=True)
            if submitted:
                if hmac.compare_digest(entered, expected_pw):
                    st.session_state["authenticated"] = True
                    st.rerun()
                else:
                    st.error("Fel lösenord. Försök igen.")
    return False


@st.cache_resource
def init_supabase() -> Optional[Client]:
    """Initiera Supabase-klient från st.secrets."""
    url = get_secret("SUPABASE_URL")
    key = get_secret("SUPABASE_KEY")
    if not url or not key:
        return None
    try:
        return create_client(url, key)
    except Exception:
        return None


@st.cache_data(ttl=120)
def fetch_table_df(table_name: str, order_col: Optional[str] = None, desc: bool = True) -> pd.DataFrame:
    """Hämta en tabell från Supabase som DataFrame. Returnerar tom DataFrame vid tomt/fel."""
    client = init_supabase()
    if client is None:
        return pd.DataFrame()
    try:
        query = client.table(table_name).select("*")
        if order_col:
            query = query.order(order_col, desc=desc)
        response = query.execute()
        rows = response.data or []
        return pd.DataFrame(rows)
    except Exception:
        return pd.DataFrame()


def clear_data_cache() -> None:
    """Rensa cachad Supabase-data efter skrivning eller manuell uppdatering."""
    fetch_table_df.clear()


# =============================================================================
# Databearbetning för sammanfattningar & AI-kontext
# =============================================================================
def compute_training_streak_weeks(workouts_df: pd.DataFrame, strength_df: pd.DataFrame) -> int:
    """Beräkna antal veckor i rad (bakåt från denna/förra veckan) med minst 1 pass."""
    active_weeks = set()

    if not workouts_df.empty and "start_date" in workouts_df.columns:
        dt_series = pd.to_datetime(workouts_df["start_date"], utc=True, errors="coerce").dropna()
        for dt_val in dt_series:
            iso = dt_val.isocalendar()
            active_weeks.add((int(iso.year), int(iso.week)))

    if not strength_df.empty and "workout_date" in strength_df.columns:
        dt_series = pd.to_datetime(strength_df["workout_date"], errors="coerce").dropna()
        for dt_val in dt_series:
            iso = dt_val.isocalendar()
            active_weeks.add((int(iso.year), int(iso.week)))

    if not active_weeks:
        return 0

    today = datetime.now(timezone.utc).date()
    cur_monday = today - timedelta(days=today.weekday())
    cur_iso = cur_monday.isocalendar()
    if (int(cur_iso.year), int(cur_iso.week)) not in active_weeks:
        cur_monday = cur_monday - timedelta(days=7)

    streak = 0
    while True:
        iso = cur_monday.isocalendar()
        if (int(iso.year), int(iso.week)) in active_weeks:
            streak += 1
            cur_monday = cur_monday - timedelta(days=7)
        else:
            break
    return streak


def compute_muscle_recovery(strength_df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """Beräkna återhämtningsstatus (Röd/Gul/Grön) för varje muskelgrupp."""
    today = date.today()
    status_map: Dict[str, Dict[str, Any]] = {}
    last_trained: Dict[str, Optional[date]] = {m: None for m in MUSCLE_GROUPS}

    if not strength_df.empty and "workout_date" in strength_df.columns and "muscle_groups" in strength_df.columns:
        for _, row in strength_df.iterrows():
            raw_date = pd.to_datetime(row.get("workout_date"), errors="coerce")
            if pd.isna(raw_date):
                continue
            w_date = raw_date.date()
            groups = row.get("muscle_groups") or []
            if isinstance(groups, str):
                groups = [g.strip() for g in groups.strip("{}").split(",") if g.strip()]
            for grp in groups:
                if grp in last_trained:
                    prev = last_trained[grp]
                    if prev is None or w_date > prev:
                        last_trained[grp] = w_date

    for muscle in MUSCLE_GROUPS:
        dt_val = last_trained[muscle]
        if dt_val is None:
            status_map[muscle] = {
                "days_ago": None,
                "label": "Redo",
                "detail": "Ej loggad ännu",
                "color": APPLE_GREEN,
                "bg": "rgba(48, 209, 88, 0.16)",
            }
            continue

        days_ago = (today - dt_val).days
        if days_ago <= 1:
            status_map[muscle] = {
                "days_ago": days_ago,
                "label": "Behöver vila",
                "detail": "Idag" if days_ago == 0 else "Igår",
                "color": APPLE_RED,
                "bg": "rgba(255, 69, 58, 0.18)",
            }
        elif days_ago == 2:
            status_map[muscle] = {
                "days_ago": days_ago,
                "label": "Återhämtar sig",
                "detail": "2 dagar sedan",
                "color": APPLE_YELLOW,
                "bg": "rgba(255, 214, 10, 0.18)",
            }
        else:
            status_map[muscle] = {
                "days_ago": days_ago,
                "label": "Redo",
                "detail": f"{days_ago} dagar sedan",
                "color": APPLE_GREEN,
                "bg": "rgba(48, 209, 88, 0.16)",
            }

    return status_map


def render_category_goals(goals_df: pd.DataFrame, category: str) -> None:
    """Visa aktiva mål för vald kategori på Löp- eller Styrkefliken."""
    if goals_df.empty or "category" not in goals_df.columns:
        return
    subset = goals_df[
        (goals_df["category"] == category) & (goals_df.get("status", "Aktiv") != "Pausat")
    ]
    if subset.empty:
        return

    st.markdown(f'<div class="section-title">🎯 Aktiva mål ({esc(category)})</div>', unsafe_allow_html=True)
    cols = st.columns(min(3, len(subset)))
    for idx, (_, row) in enumerate(subset.head(3).iterrows()):
        pct = max(0, min(100, safe_int(row.get("progress_pct"), 0) or 0))
        target_val = row.get("target_value") or "–"
        current_val = row.get("current_value") or ""
        sub_txt = f"Mål: {target_val}" + (f" · Nu: {current_val}" if current_val else "")
        with cols[idx % len(cols)]:
            st.markdown(
                f"""
                <div class="goal-card">
                    <div style="display:flex; justify-content:space-between; font-weight:700;">
                        <span>{esc(row.get("title"))}</span>
                        <span style="color:{STRAVA_ORANGE};">{pct}%</span>
                    </div>
                    <div style="font-size:0.82rem; color:{MUTED_TEXT}; margin:4px 0 8px 0;">{esc(sub_txt)}</div>
                    <div style="background:#2c2c2e; border-radius:999px; height:7px; overflow:hidden;">
                        <div style="width:{pct}%; background:{STRAVA_ORANGE}; height:100%;"></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def compute_recovery_index(
    recovery_df: pd.DataFrame,
    sleep_df: pd.DataFrame,
) -> Tuple[Optional[int], str]:
    """Beräkna återhämtningsindex (0-100) från sparat värde eller HRV/vilopuls/sömn."""
    if recovery_df.empty or "log_date" not in recovery_df.columns:
        return None, "Väntar på iOS Genväg"

    rec_sorted = recovery_df.copy()
    rec_sorted["log_date_dt"] = pd.to_datetime(rec_sorted["log_date"], errors="coerce")
    rec_sorted = rec_sorted.sort_values("log_date_dt", ascending=False)
    latest = rec_sorted.iloc[0]

    hrv = safe_float(latest.get("hrv_ms"))
    rhr = safe_float(latest.get("resting_hr"))
    parts: List[str] = []
    if hrv is not None:
        parts.append(f"HRV {hrv:.0f} ms")
    if rhr is not None:
        parts.append(f"Vilopuls {rhr:.0f} bpm")
    subtitle = " · ".join(parts) if parts else "Återhämtningsindex"

    explicit_idx = safe_int(latest.get("recovery_index"))
    if explicit_idx is not None:
        return max(0, min(100, explicit_idx)), subtitle

    if hrv is None and rhr is None:
        return None, "Väntar på HRV / vilopuls"

    score = 72.0
    hrv_series = pd.to_numeric(rec_sorted.get("hrv_ms"), errors="coerce").dropna()
    if hrv is not None and not hrv_series.empty:
        med_hrv = float(hrv_series.median())
        score += (hrv - med_hrv) * 0.65

    rhr_series = pd.to_numeric(rec_sorted.get("resting_hr"), errors="coerce").dropna()
    if rhr is not None and not rhr_series.empty:
        med_rhr = float(rhr_series.median())
        score += (med_rhr - rhr) * 1.5

    if not sleep_df.empty and "total_hours" in sleep_df.columns:
        slp_valid = sleep_df.copy()
        slp_valid["hrs"] = pd.to_numeric(slp_valid["total_hours"], errors="coerce").fillna(0.0)
        slp_valid = slp_valid[slp_valid["hrs"] > 0]
        if not slp_valid.empty:
            slp_valid["dt"] = pd.to_datetime(slp_valid["sleep_date"], errors="coerce")
            top_slp = slp_valid.sort_values("dt", ascending=False).iloc[0]
            slp_hrs = safe_float(top_slp.get("total_hours"), 7.5) or 7.5
            slp_score = safe_float(top_slp.get("sleep_score"))
            if slp_score is None:
                slp_score = max(0.0, min(100.0, (slp_hrs / 8.0) * 100.0))
            score += (slp_score - 80.0) * 0.2

    return max(20, min(100, int(round(score)))), subtitle


# =============================================================================
# Flik 1: ❤️ Översikt (Apple Hälsa-stil)
# =============================================================================
def render_overview_tab(
    workouts_df: pd.DataFrame,
    strength_df: pd.DataFrame,
    sleep_df: pd.DataFrame,
    recovery_df: pd.DataFrame,
) -> None:
    """Rendera Flik 1: Översikt i Apple Hälsa-stil."""
    st.markdown('<div class="section-title">📌 Fastnålat idag</div>', unsafe_allow_html=True)

    today_steps = "–"
    steps_sub = "Ingen stegdata ännu"
    if not recovery_df.empty:
        rec_sorted = recovery_df.copy()
        rec_sorted["log_date_dt"] = pd.to_datetime(rec_sorted["log_date"], errors="coerce")
        rec_sorted["steps_num"] = pd.to_numeric(rec_sorted.get("steps"), errors="coerce").fillna(0)
        steps_nonzero = rec_sorted[rec_sorted["steps_num"] > 0]
        target_rec = steps_nonzero.sort_values("log_date_dt", ascending=False).iloc[0] if not steps_nonzero.empty else rec_sorted.sort_values("log_date_dt", ascending=False).iloc[0]
        steps_num = safe_int(target_rec.get("steps"))
        if steps_num is not None:
            today_steps = f"{steps_num:,}".replace(",", " ")
        rec_dt = target_rec.get("log_date_dt")
        if pd.notna(rec_dt):
            steps_sub = f"Senast synkad: {rec_dt.strftime('%Y-%m-%d')}"

    idx_num, recovery_sub = compute_recovery_index(recovery_df, sleep_df)
    recovery_val = f"{idx_num}/100" if idx_num is not None else "–"

    sleep_score_str = "–"
    sleep_sub = "Ingen sömndata ännu"
    if not sleep_df.empty:
        slp_sorted = sleep_df.copy()
        slp_sorted["sleep_date_dt"] = pd.to_datetime(slp_sorted["sleep_date"], errors="coerce")
        slp_sorted["hrs_num"] = pd.to_numeric(slp_sorted.get("total_hours"), errors="coerce").fillna(0.0)
        slp_valid = slp_sorted[slp_sorted["hrs_num"] > 0]
        slp_pool = slp_valid if not slp_valid.empty else slp_sorted
        slp_pool = slp_pool.sort_values("sleep_date_dt", ascending=False)
        latest_slp = slp_pool.iloc[0]
        score = safe_int(latest_slp.get("sleep_score"))
        hrs = safe_float(latest_slp.get("total_hours"))
        if score is not None:
            sleep_score_str = f"{score}/100"
        elif hrs is not None and hrs > 0:
            calc_score = max(0, min(100, int(round((hrs / 8.0) * 100))))
            sleep_score_str = f"{calc_score}/100"
        if hrs is not None and hrs > 0:
            sleep_sub = f"Senaste natt: {format_hours_hm(hrs)}"

    streak_weeks = compute_training_streak_weeks(workouts_df, strength_df)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_metric_card("Dagens Steg", today_steps, steps_sub, accent=APPLE_BLUE, icon="👟")
    with c2:
        render_metric_card("Sömnpoäng", sleep_score_str, sleep_sub, accent=APPLE_PURPLE, icon="🛌")
    with c3:
        render_metric_card("Återhämtningsindex", recovery_val, recovery_sub, accent=APPLE_GREEN, icon="🔋")
    with c4:
        render_metric_card(
            "Träningssvit",
            f"{streak_weeks} veckor",
            "Veckor i rad med träning",
            accent=STRAVA_ORANGE,
            icon="🔥",
        )

    # Veckans sammanfattning
    st.markdown('<div class="section-title">📅 Veckans sammanfattning</div>', unsafe_allow_html=True)
    now_utc = datetime.now(timezone.utc)
    week_start_date = now_utc.date() - timedelta(days=now_utc.weekday())
    week_start_ts = pd.Timestamp(week_start_date, tz="UTC")

    week_runs = 0
    week_run_km = 0.0
    week_run_sec = 0
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        w_df = workouts_df.copy()
        w_df["dt"] = pd.to_datetime(w_df["start_date"], utc=True, errors="coerce")
        this_week_w = w_df[w_df["dt"] >= week_start_ts]
        week_runs = len(this_week_w)
        week_run_km = float(this_week_w.get("distance_m", pd.Series(dtype=float)).fillna(0).sum()) / 1000.0
        week_run_sec = int(this_week_w.get("moving_time_s", pd.Series(dtype=int)).fillna(0).sum())

    week_strength_sessions = 0
    if not strength_df.empty and "workout_date" in strength_df.columns:
        s_df = strength_df.copy()
        s_df["dt"] = pd.to_datetime(s_df["workout_date"], errors="coerce")
        this_week_s = s_df[s_df["dt"].dt.date >= week_start_date]
        if not this_week_s.empty:
            week_strength_sessions = len(
                this_week_s.assign(
                    d=this_week_s["dt"].dt.date.astype(str),
                    sn=this_week_s.get("session_name", "Pass").fillna("Pass"),
                )[["d", "sn"]].drop_duplicates()
            )

    est_strength_sec = week_strength_sessions * 45 * 60
    total_week_sec = week_run_sec + est_strength_sec

    s1, s2, s3 = st.columns(3)
    total_logged_runs = len(workouts_df) if not workouts_df.empty else 0
    total_logged_str = 0
    if not strength_df.empty and "workout_date" in strength_df.columns:
        total_logged_str = len(
            strength_df.assign(
                d=strength_df["workout_date"].astype(str),
                sn=strength_df.get("session_name", "Pass").fillna("Pass"),
            )[["d", "sn"]].drop_duplicates()
        )
    pass_sub = (
        f"{week_runs} löp · {week_strength_sessions} styrka denna vecka"
        if (week_runs + week_strength_sessions) > 0
        else f"Totalt sparat: {total_logged_runs} pass · {total_logged_str} styrkepass"
    )
    with s1:
        render_metric_card(
            "Antal pass i veckan",
            f"{week_runs + week_strength_sessions}",
            pass_sub,
            accent=APPLE_RED,
            icon="🏋️",
        )
    with s2:
        render_metric_card(
            "Total träningstid",
            format_duration(total_week_sec) if total_week_sec > 0 else "0:00",
            "Löpning + loggad styrka",
            accent=STRAVA_ORANGE,
            icon="⏱️",
        )
    with s3:
        render_metric_card(
            "Löpdistans i veckan",
            f"{week_run_km:.1f} km",
            f"Måndag {week_start_date.strftime('%d/%m')} – idag",
            accent=APPLE_BLUE,
            icon="🏃",
        )

    # Stapeldiagram för Steg och Träningstid per vecka
    ch1, ch2 = st.columns(2)
    with ch1:
        st.markdown('<div class="section-title">👟 Steg per vecka (snitt/dag)</div>', unsafe_allow_html=True)
        if not recovery_df.empty and "log_date" in recovery_df.columns and "steps" in recovery_df.columns:
            r_chart_df = recovery_df.copy()
            r_chart_df["dt"] = pd.to_datetime(r_chart_df["log_date"], errors="coerce")
            r_chart_df = r_chart_df.dropna(subset=["dt"])
            r_chart_df["steps"] = pd.to_numeric(r_chart_df["steps"], errors="coerce").fillna(0)
            if (r_chart_df["steps"] > 0).any():
                r_chart_df = r_chart_df[r_chart_df["steps"] > 0]
            if not r_chart_df.empty:
                r_chart_df["Vecka"] = r_chart_df["dt"].dt.to_period("W-SUN").apply(lambda p: p.start_time.strftime("%d %b"))
                r_chart_df["sort_dt"] = r_chart_df["dt"].dt.to_period("W-SUN").apply(lambda p: p.start_time)
                weekly_steps = (
                    r_chart_df.groupby(["sort_dt", "Vecka"], as_index=False)["steps"]
                    .mean()
                    .sort_values("sort_dt")
                    .tail(8)
                )
                bar_steps = (
                    alt.Chart(weekly_steps)
                    .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, color=APPLE_BLUE)
                    .encode(
                        x=alt.X("Vecka:N", sort=list(weekly_steps["Vecka"]), title="Vecka"),
                        y=alt.Y("steps:Q", title="Snitt steg/dag"),
                        tooltip=["Vecka", alt.Tooltip("steps:Q", format=",.0f", title="Steg/dag")],
                    )
                )
                st.altair_chart(style_altair_dark(bar_steps, height=250), use_container_width=True)
            else:
                st.info("Ingen giltig stegdata tillgänglig ännu.")
        else:
            st.info("Stegdata saknas. Konfigurera iOS-genvägen i README för automatisk daglig synk.")

    with ch2:
        st.markdown('<div class="section-title">⏱️ Träningstid per vecka (minuter)</div>', unsafe_allow_html=True)
        week_rows: List[Dict[str, Any]] = []
        if not workouts_df.empty and "start_date" in workouts_df.columns:
            w_tmp = workouts_df.copy()
            w_tmp["dt"] = pd.to_datetime(w_tmp["start_date"], utc=True, errors="coerce").dt.tz_localize(None)
            w_tmp = w_tmp.dropna(subset=["dt"])
            for _, row in w_tmp.iterrows():
                mins = (safe_float(row.get("moving_time_s"), 0.0) or 0.0) / 60.0
                week_rows.append({"dt": row["dt"], "minuter": mins, "Typ": "Löpning"})

        if not strength_df.empty and "workout_date" in strength_df.columns:
            s_tmp = strength_df.copy()
            s_tmp["dt"] = pd.to_datetime(s_tmp["workout_date"], errors="coerce")
            s_tmp = s_tmp.dropna(subset=["dt"])
            if not s_tmp.empty:
                unique_s = s_tmp.assign(
                    d=s_tmp["dt"].dt.date,
                    sn=s_tmp.get("session_name", "Pass").fillna("Pass"),
                )[["d", "sn"]].drop_duplicates()
                for _, row in unique_s.iterrows():
                    week_rows.append({"dt": pd.Timestamp(row["d"]), "minuter": 45.0, "Typ": "Styrka"})

        if week_rows:
            t_df = pd.DataFrame(week_rows)
            t_df["sort_dt"] = t_df["dt"].dt.to_period("W-SUN").apply(lambda p: p.start_time)
            t_df["Vecka"] = t_df["sort_dt"].dt.strftime("%d %b")
            grouped_t = (
                t_df.groupby(["sort_dt", "Vecka", "Typ"], as_index=False)["minuter"]
                .sum()
                .sort_values("sort_dt")
            )
            recent_weeks = grouped_t["sort_dt"].drop_duplicates().tail(8)
            grouped_t = grouped_t[grouped_t["sort_dt"].isin(recent_weeks)]
            bar_time = (
                alt.Chart(grouped_t)
                .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
                .encode(
                    x=alt.X("Vecka:N", sort=list(grouped_t["Vecka"].unique()), title="Vecka"),
                    y=alt.Y("minuter:Q", title="Minuter"),
                    color=alt.Color(
                        "Typ:N",
                        scale=alt.Scale(domain=["Löpning", "Styrka"], range=[STRAVA_ORANGE, APPLE_RED]),
                    ),
                    tooltip=["Vecka", "Typ", alt.Tooltip("minuter:Q", format=".0f", title="Minuter")],
                )
            )
            st.altair_chart(style_altair_dark(bar_time, height=250), use_container_width=True)
        else:
            st.info("Ingen träningstid loggad ännu. Importera ett löppass från iPhone eller logga ett styrkepass.")


# =============================================================================
# Flik 2: 🏃‍♂️ Löpning & iPhone GPX-import
# =============================================================================
def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Beräkna avstånd i meter mellan två GPS-koordinater."""
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _xml_local_name(tag: str) -> str:
    """Returnera XML-taggnamn utan namespace i gemener."""
    return tag.rsplit("}", 1)[-1].lower()


def parse_gpx_workout(
    file_bytes: bytes,
    filename: str,
    user_weight_kg: float = 75.0,
) -> Dict[str, Any]:
    """Parsa en GPX-fil från iPhone/Apple Watch till ett komplett workouts-objekt."""
    root = ET.fromstring(file_bytes)
    default_name = filename.rsplit(".", 1)[0] if "." in filename else filename
    track_name = default_name or "Löppass (iPhone)"

    for elem in root.iter():
        if _xml_local_name(elem.tag) == "trk":
            for child in elem:
                if _xml_local_name(child.tag) == "name" and child.text and child.text.strip():
                    track_name = child.text.strip()
                    break
            break

    points: List[Dict[str, Any]] = []
    for elem in root.iter():
        if _xml_local_name(elem.tag) != "trkpt":
            continue
        lat_raw = elem.attrib.get("lat")
        lon_raw = elem.attrib.get("lon")
        if lat_raw is None or lon_raw is None:
            continue
        try:
            lat = float(lat_raw)
            lon = float(lon_raw)
        except ValueError:
            continue

        ele: Optional[float] = None
        time_str: Optional[str] = None
        hr: Optional[float] = None
        watts: Optional[float] = None

        for sub in elem.iter():
            tag_name = _xml_local_name(sub.tag)
            if sub.text is None or not sub.text.strip():
                continue
            txt = sub.text.strip()
            if tag_name == "ele" and ele is None:
                ele = safe_float(txt)
            elif tag_name == "time" and time_str is None:
                time_str = txt
            elif tag_name in ("hr", "heartrate") and hr is None:
                hr = safe_float(txt)
            elif tag_name in ("power", "watts") and watts is None:
                watts = safe_float(txt)

        dt_val = pd.to_datetime(time_str, utc=True, errors="coerce") if time_str else pd.NaT
        points.append(
            {
                "lat": lat,
                "lon": lon,
                "ele": ele,
                "dt": None if pd.isna(dt_val) else dt_val.to_pydatetime(),
                "hr": hr,
                "watts": watts,
            }
        )

    if len(points) < 2:
        raise ValueError("GPX-filen innehåller för få GPS-punkter (minst 2 krävs).")

    has_real_times = sum(1 for p in points if p["dt"] is not None) >= 2
    base_now = datetime.now(timezone.utc)
    if not has_real_times:
        for i, pt in enumerate(points):
            pt["dt"] = base_now + timedelta(seconds=i * 2)
    else:
        last_dt = next((p["dt"] for p in points if p["dt"] is not None), base_now)
        for pt in points:
            if pt["dt"] is None:
                pt["dt"] = last_dt
            else:
                last_dt = pt["dt"]

    start_dt: datetime = points[0]["dt"]
    cum_dist = 0.0
    cum_moving_s = 0.0
    elev_gain = 0.0
    last_ref_ele = points[0]["ele"]

    cum_dists: List[float] = [0.0]
    cum_elapsed: List[float] = [0.0]
    hr_all: List[float] = []
    watts_all: List[float] = []
    if points[0]["hr"] is not None:
        hr_all.append(points[0]["hr"])
    if points[0]["watts"] is not None:
        watts_all.append(points[0]["watts"])

    splits_metric: List[Dict[str, Any]] = []
    split_num = 1
    split_start_dist = 0.0
    split_start_elapsed = 0.0
    split_start_moving = 0.0
    split_start_ele = points[0]["ele"]
    split_hrs: List[float] = []

    for idx in range(1, len(points)):
        prev_pt = points[idx - 1]
        cur_pt = points[idx]
        seg_dist = haversine_m(prev_pt["lat"], prev_pt["lon"], cur_pt["lat"], cur_pt["lon"])
        dt_s = max(0.0, (cur_pt["dt"] - prev_pt["dt"]).total_seconds())

        # Filtrera uppenbara GPS-hopp (> 15 m/s)
        if dt_s > 0 and (seg_dist / dt_s) > 15.0:
            seg_dist = 0.0

        cum_dist += seg_dist
        elapsed_now = max(0.0, (cur_pt["dt"] - start_dt).total_seconds())
        if dt_s <= 60.0 and (dt_s == 0.0 or (seg_dist / max(dt_s, 0.1)) >= 0.4):
            cum_moving_s += dt_s

        if cur_pt["ele"] is not None:
            if last_ref_ele is None:
                last_ref_ele = cur_pt["ele"]
            else:
                diff_ele = cur_pt["ele"] - last_ref_ele
                if diff_ele >= 1.5:
                    elev_gain += diff_ele
                    last_ref_ele = cur_pt["ele"]
                elif diff_ele <= -1.5:
                    last_ref_ele = cur_pt["ele"]

        if cur_pt["hr"] is not None:
            hr_all.append(cur_pt["hr"])
            split_hrs.append(cur_pt["hr"])
        if cur_pt["watts"] is not None:
            watts_all.append(cur_pt["watts"])

        cum_dists.append(cum_dist)
        cum_elapsed.append(elapsed_now)

        if cum_dist - split_start_dist >= 1000.0 or idx == len(points) - 1:
            sp_dist = cum_dist - split_start_dist
            sp_elapsed = max(1.0, elapsed_now - split_start_elapsed)
            sp_moving = max(1.0, cum_moving_s - split_start_moving)
            if sp_dist >= 50.0 or idx < len(points) - 1:
                sp_ele_diff = (
                    (cur_pt["ele"] - split_start_ele)
                    if (cur_pt["ele"] is not None and split_start_ele is not None)
                    else 0.0
                )
                sp_speed = sp_dist / sp_moving
                grade_pct = (sp_ele_diff / sp_dist) * 100.0 if sp_dist > 0 else 0.0
                gap_factor = max(0.7, min(1.8, 1.0 + 0.045 * grade_pct))
                splits_metric.append(
                    {
                        "split": split_num,
                        "distance": round(sp_dist, 1),
                        "elapsed_time": int(round(sp_elapsed)),
                        "moving_time": int(round(sp_moving)),
                        "elevation_difference": round(sp_ele_diff, 1),
                        "average_speed": round(sp_speed, 4),
                        "average_grade_adjusted_speed": round(sp_speed * gap_factor, 4),
                        "average_heartrate": round(sum(split_hrs) / len(split_hrs), 1) if split_hrs else None,
                    }
                )
                split_num += 1
                split_start_dist = cum_dist
                split_start_elapsed = elapsed_now
                split_start_moving = cum_moving_s
                split_start_ele = cur_pt["ele"]
                split_hrs = []

    elapsed_total_s = int(round(max(1.0, cum_elapsed[-1])))
    moving_total_s = int(round(max(1.0, cum_moving_s if cum_moving_s > 0 else elapsed_total_s)))
    avg_speed = cum_dist / float(moving_total_s) if moving_total_s > 0 else 0.0

    gap_weighted_num = sum(
        sp["average_grade_adjusted_speed"] * sp["distance"]
        for sp in splits_metric
        if sp.get("average_grade_adjusted_speed") and sp.get("distance")
    )
    gap_weighted_den = sum(sp["distance"] for sp in splits_metric if sp.get("distance"))
    gap_speed = (gap_weighted_num / gap_weighted_den) if gap_weighted_den > 0 else avg_speed

    # Best efforts via glidande fönster för Statistik-fliken (PR)
    best_efforts: List[Dict[str, Any]] = []
    if has_real_times and cum_dist >= 400.0:
        targets = [
            ("400m", 400.0),
            ("1k", 1000.0),
            ("5k", 5000.0),
            ("10k", 10000.0),
            ("15k", 15000.0),
            ("20k", 20000.0),
            ("Half-Marathon", 21097.5),
        ]
        for label, target_m in targets:
            if cum_dist < target_m:
                continue
            left = 0
            best_sec: Optional[float] = None
            for right in range(len(cum_dists)):
                while left < right and (cum_dists[right] - cum_dists[left + 1]) >= target_m:
                    left += 1
                span_dist = cum_dists[right] - cum_dists[left]
                if span_dist >= target_m:
                    span_time = cum_elapsed[right] - cum_elapsed[left]
                    scaled_time = span_time * (target_m / span_dist)
                    if scaled_time > 0 and (best_sec is None or scaled_time < best_sec):
                        best_sec = scaled_time
            if best_sec is not None:
                best_efforts.append(
                    {
                        "name": label,
                        "distance": target_m,
                        "elapsed_time": int(round(best_sec)),
                        "moving_time": int(round(best_sec)),
                        "pr_rank": None,
                    }
                )

    # Nedsamplade koordinater för karta (<= 600 punkter)
    total_pts = len(points)
    map_step = max(1, total_pts // 600)
    map_coords = [(points[i]["lat"], points[i]["lon"]) for i in range(0, total_pts, map_step)]
    if map_coords[-1] != (points[-1]["lat"], points[-1]["lon"]):
        map_coords.append((points[-1]["lat"], points[-1]["lon"]))
    encoded_poly = polyline.encode(map_coords)

    # Nedsamplade grafer (<= 120 punkter)
    max_stream_pts = 120
    if total_pts <= max_stream_pts:
        s_indices = list(range(total_pts))
    else:
        step_f = (total_pts - 1) / float(max_stream_pts - 1)
        s_indices = [int(round(i * step_f)) for i in range(max_stream_pts)]
        s_indices[-1] = total_pts - 1

    streams: Dict[str, List[Any]] = {
        "distance_km": [round(cum_dists[i] / 1000.0, 3) for i in s_indices]
    }
    if hr_all:
        streams["heartrate"] = [
            int(round(points[i]["hr"])) if points[i]["hr"] is not None else None for i in s_indices
        ]
    if any(p["ele"] is not None for p in points):
        streams["altitude"] = [
            round(points[i]["ele"], 1) if points[i]["ele"] is not None else None for i in s_indices
        ]
    if watts_all:
        streams["watts"] = [
            round(points[i]["watts"], 1) if points[i]["watts"] is not None else None for i in s_indices
        ]

    avg_hr = round(sum(hr_all) / len(hr_all), 1) if hr_all else None
    max_hr = round(max(hr_all), 1) if hr_all else None
    avg_watts = round(sum(watts_all) / len(watts_all), 1) if watts_all else None
    calories = round(1.036 * user_weight_kg * (cum_dist / 1000.0))
    intensity = 1.4 if (avg_hr is not None and avg_hr >= 155) else 1.0
    suffer_score = int(round((moving_total_s / 60.0) * intensity))

    return {
        "strava_id": int(start_dt.timestamp()),
        "name": track_name,
        "sport_type": "Run",
        "start_date": start_dt.isoformat(),
        "distance_m": round(cum_dist, 1),
        "moving_time_s": moving_total_s,
        "elapsed_time_s": elapsed_total_s,
        "total_elevation_gain": round(elev_gain, 1),
        "average_speed": round(avg_speed, 4),
        "max_speed": None,
        "gap_speed": round(gap_speed, 4),
        "calories": calories,
        "average_heartrate": avg_hr,
        "max_heartrate": max_hr,
        "average_watts": avg_watts,
        "weighted_average_watts": avg_watts,
        "suffer_score": suffer_score,
        "pr_count": 0,
        "achievement_count": len(best_efforts),
        "summary_polyline": encoded_poly,
        "start_latlng": [points[0]["lat"], points[0]["lon"]],
        "splits_metric": splits_metric,
        "best_efforts": best_efforts,
        "segment_efforts": [],
        "streams": streams,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def render_iphone_workout_importer(expanded: bool = False) -> None:
    """Rendera import av GPX-filer från iPhone/Apple Watch samt manuell loggning."""
    supabase = init_supabase()
    with st.expander("📲 Importera löppass från iPhone (GPX / Manuellt)", expanded=expanded):
        imp_col, man_col = st.columns([1.15, 1])

        with imp_col:
            st.markdown("**Ladda upp `.gpx`-filer från iPhone / Apple Watch**")
            st.caption(
                "Exportera passet som GPX från t.ex. Apple Hälsa, WorkOutDoors eller HealthFit "
                "och släpp filen här för att få GPS-karta, deltider, puls, höjd och PR."
            )
            uploaded_files = st.file_uploader(
                "Välj en eller flera .gpx-filer",
                type=["gpx"],
                accept_multiple_files=True,
                key="gpx_uploader",
            )
            if st.button("Importera GPX-pass till Supabase", type="primary", disabled=not uploaded_files):
                if supabase is None:
                    st.error("Supabase är inte konfigurerat.")
                else:
                    imported = 0
                    for gpx_file in uploaded_files:
                        try:
                            record = parse_gpx_workout(gpx_file.getvalue(), gpx_file.name)
                            supabase.table("workouts").upsert(record, on_conflict="strava_id").execute()
                            imported += 1
                        except Exception as exc:
                            st.error(f"Kunde inte läsa {gpx_file.name}: {exc}")
                    if imported > 0:
                        clear_data_cache()
                        st.success(f"Importerade {imported} löppass till Supabase!")
                        st.rerun()

        with man_col:
            st.markdown("**Snabblogga löppass manuellt**")
            with st.form("manual_run_form", clear_on_submit=True):
                m1, m2 = st.columns(2)
                with m1:
                    r_date = st.date_input("Datum", value=date.today(), key="manual_run_date")
                    r_name = st.text_input("Passnamn", value="Löppass")
                    r_dist_km = st.number_input("Distans (km)", min_value=0.1, max_value=250.0, value=5.0, step=0.1)
                    r_elev = st.number_input("Höjdökning (m)", min_value=0.0, max_value=5000.0, value=45.0, step=5.0)
                with m2:
                    r_time_min = st.number_input("Tid (minuter)", min_value=1.0, max_value=600.0, value=28.0, step=0.5)
                    r_avg_hr = st.number_input("Snittpuls (bpm)", min_value=0, max_value=230, value=155, step=1)
                    r_max_hr = st.number_input("Maxpuls (bpm)", min_value=0, max_value=240, value=175, step=1)
                    r_cal = st.number_input("Kalorier (kcal)", min_value=0, max_value=10000, value=380, step=10)

                if st.form_submit_button("Spara manuellt löppass", type="primary"):
                    if supabase is None:
                        st.error("Supabase är inte konfigurerat.")
                    else:
                        start_dt = datetime.combine(r_date, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=8)
                        moving_s = int(round(r_time_min * 60.0))
                        dist_m = float(r_dist_km) * 1000.0
                        avg_spd = dist_m / float(moving_s) if moving_s > 0 else 0.0
                        payload = {
                            "strava_id": int(start_dt.timestamp()),
                            "name": r_name.strip() or "Löppass",
                            "sport_type": "Run",
                            "start_date": start_dt.isoformat(),
                            "distance_m": round(dist_m, 1),
                            "moving_time_s": moving_s,
                            "elapsed_time_s": moving_s,
                            "total_elevation_gain": float(r_elev),
                            "average_speed": round(avg_spd, 4),
                            "gap_speed": round(avg_spd, 4),
                            "calories": float(r_cal) if r_cal > 0 else None,
                            "average_heartrate": float(r_avg_hr) if r_avg_hr > 0 else None,
                            "max_heartrate": float(r_max_hr) if r_max_hr > 0 else None,
                            "updated_at": datetime.now(timezone.utc).isoformat(),
                        }
                        try:
                            supabase.table("workouts").upsert(payload, on_conflict="strava_id").execute()
                            clear_data_cache()
                            st.success("Löppass sparat!")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Kunde inte spara löppass: {exc}")


def render_running_tab(workouts_df: pd.DataFrame, goals_df: pd.DataFrame) -> None:
    """Rendera Flik 2: Löpning, GPS-karta & iPhone-import."""
    render_category_goals(goals_df, "Löpning")
    render_iphone_workout_importer(expanded=workouts_df.empty)

    if workouts_df.empty:
        st.info(
            "Inga löppass finns i Supabase ännu. Ladda upp en `.gpx`-fil från din iPhone/Apple Watch "
            "ovan eller synka via Apple Genvägar (se README)."
        )
        return

    df = workouts_df.copy()
    df["dt"] = pd.to_datetime(df["start_date"], utc=True, errors="coerce")
    df = df.sort_values("dt", ascending=False).reset_index(drop=True)

    labels: List[str] = []
    for idx, row in df.iterrows():
        dt_str = row["dt"].strftime("%Y-%m-%d %H:%M") if pd.notna(row["dt"]) else "Okänt datum"
        dist_km = (safe_float(row.get("distance_m"), 0.0) or 0.0) / 1000.0
        name = row.get("name") or "Löppass"
        labels.append(f"{dt_str} — {name} ({dist_km:.2f} km)")

    selected_idx = st.selectbox(
        "Välj löppass att analysera",
        options=list(range(len(labels))),
        format_func=lambda i: labels[i],
    )
    run = df.iloc[selected_idx]

    dist_km = (safe_float(run.get("distance_m"), 0.0) or 0.0) / 1000.0
    moving_s = safe_int(run.get("moving_time_s"), 0) or 0
    avg_speed = safe_float(run.get("average_speed"))
    gap_speed = safe_float(run.get("gap_speed")) or avg_speed
    elev = safe_float(run.get("total_elevation_gain"), 0.0) or 0.0
    calories = safe_int(run.get("calories"))
    avg_hr = safe_int(run.get("average_heartrate"))
    max_hr = safe_int(run.get("max_heartrate"))
    avg_watts = safe_int(run.get("weighted_average_watts")) or safe_int(run.get("average_watts"))
    suffer = safe_int(run.get("suffer_score"))

    # 10 Strava Premium-mätvärden i 2 rader om 5 kort
    r1 = st.columns(5)
    with r1[0]:
        render_metric_card("Distans", f"{dist_km:.2f} km", accent=STRAVA_ORANGE)
    with r1[1]:
        render_metric_card("Tid i rörelse", format_duration(moving_s), accent=STRAVA_ORANGE)
    with r1[2]:
        render_metric_card("Snittempo", format_pace(avg_speed), accent=STRAVA_ORANGE)
    with r1[3]:
        render_metric_card("GAP-tempo", format_pace(gap_speed), "Grade Adjusted Pace", accent=APPLE_BLUE)
    with r1[4]:
        render_metric_card("Höjdökning", f"{elev:.0f} m", accent=APPLE_GREEN)

    r2 = st.columns(5)
    with r2[0]:
        render_metric_card("Kalorier", f"{calories} kcal" if calories is not None else "–", accent=APPLE_YELLOW)
    with r2[1]:
        render_metric_card("Snittpuls", f"{avg_hr} bpm" if avg_hr is not None else "–", accent=APPLE_RED)
    with r2[2]:
        render_metric_card("Maxpuls", f"{max_hr} bpm" if max_hr is not None else "–", accent=APPLE_RED)
    with r2[3]:
        render_metric_card("Snitteffekt", f"{avg_watts} W" if avg_watts is not None else "–", accent=APPLE_PURPLE)
    with r2[4]:
        render_metric_card("Relativ ansträngning", f"{suffer}" if suffer is not None else "–", accent=STRAVA_ORANGE)

    # Karta + Deltider
    col_map, col_splits = st.columns([1.25, 1])

    with col_map:
        st.markdown('<div class="section-title">🗺️ GPS-rutt (CartoDB Dark)</div>', unsafe_allow_html=True)
        encoded_poly = run.get("summary_polyline") or ""
        coords: List[Tuple[float, float]] = []
        if isinstance(encoded_poly, str) and encoded_poly.strip():
            try:
                coords = polyline.decode(encoded_poly.strip())
            except Exception:
                coords = []

        if len(coords) >= 2:
            mid_idx = len(coords) // 2
            fmap = folium.Map(
                location=coords[mid_idx],
                zoom_start=13,
                tiles="CartoDB dark_matter",
                control_scale=True,
            )
            folium.PolyLine(
                coords,
                color=STRAVA_ORANGE,
                weight=4.5,
                opacity=0.95,
            ).add_to(fmap)
            folium.CircleMarker(
                location=coords[0],
                radius=6,
                color=APPLE_GREEN,
                fill=True,
                fill_color=APPLE_GREEN,
                tooltip="Start",
            ).add_to(fmap)
            folium.CircleMarker(
                location=coords[-1],
                radius=6,
                color=APPLE_RED,
                fill=True,
                fill_color=APPLE_RED,
                tooltip="Mål",
            ).add_to(fmap)
            fmap.fit_bounds(coords)
            st_folium(fmap, width=None, height=380, returned_objects=[])
        else:
            st.info("Ingen GPS-polyline finns för det här passet (t.ex. löpband eller inomhuspass).")

    with col_splits:
        st.markdown('<div class="section-title">⏱️ Deltider per kilometer</div>', unsafe_allow_html=True)
        splits = parse_json_field(run.get("splits_metric"), [])
        if isinstance(splits, list) and splits:
            split_rows: List[Dict[str, Any]] = []
            for idx_s, sp in enumerate(splits, start=1):
                if not isinstance(sp, dict):
                    continue
                sp_dist = safe_float(sp.get("distance"), 0.0) or 0.0
                sp_hr = safe_int(sp.get("average_heartrate"))
                sp_elev = safe_float(sp.get("elevation_difference"), 0.0) or 0.0
                split_rows.append(
                    {
                        "Km": sp.get("split") or idx_s,
                        "Sträcka": f"{sp_dist / 1000.0:.2f} km",
                        "Tempo": format_pace(sp.get("average_speed")),
                        "GAP": format_pace(sp.get("average_grade_adjusted_speed")),
                        "Höjd (m)": f"{sp_elev:+.0f}",
                        "Puls": f"{sp_hr} bpm" if sp_hr is not None else "–",
                    }
                )
            if split_rows:
                st.dataframe(pd.DataFrame(split_rows), use_container_width=True, hide_index=True, height=380)
            else:
                st.info("Inga kilometerdeltider tillgängliga.")
        else:
            st.info("Inga kilometerdeltider sparade för detta pass.")

    # Grafer för Puls, Höjd och Effekt
    st.markdown('<div class="section-title">📊 Puls, Höjd & Effekt</div>', unsafe_allow_html=True)
    streams = parse_json_field(run.get("streams"), {})
    stream_df = pd.DataFrame()
    if isinstance(streams, dict) and streams:
        valid_cols = {k: v for k, v in streams.items() if isinstance(v, list) and len(v) > 0}
        if valid_cols:
            min_len = min(len(v) for v in valid_cols.values())
            trimmed = {k: v[:min_len] for k, v in valid_cols.items()}
            stream_df = pd.DataFrame(trimmed)

    x_col = "distance_km" if "distance_km" in stream_df.columns else ("index" if "index" in stream_df.columns else None)
    x_title = "Distans (km)" if x_col == "distance_km" else "Sekvens"

    g1, g2, g3 = st.columns(3)
    with g1:
        if x_col and "heartrate" in stream_df.columns and stream_df["heartrate"].notna().any():
            hr_chart = (
                alt.Chart(stream_df)
                .mark_area(color=APPLE_RED, opacity=0.35, line={"color": APPLE_RED, "strokeWidth": 2})
                .encode(
                    x=alt.X(f"{x_col}:Q", title=x_title),
                    y=alt.Y("heartrate:Q", title="Puls (bpm)", scale=alt.Scale(zero=False)),
                    tooltip=[alt.Tooltip(f"{x_col}:Q", title=x_title), alt.Tooltip("heartrate:Q", title="Puls")],
                )
            )
            st.altair_chart(style_altair_dark(hr_chart, height=220), use_container_width=True)
        else:
            st.info("Pulsström saknas för detta pass.")

    with g2:
        if x_col and "altitude" in stream_df.columns and stream_df["altitude"].notna().any():
            alt_chart = (
                alt.Chart(stream_df)
                .mark_area(color=APPLE_BLUE, opacity=0.35, line={"color": APPLE_BLUE, "strokeWidth": 2})
                .encode(
                    x=alt.X(f"{x_col}:Q", title=x_title),
                    y=alt.Y("altitude:Q", title="Höjd (m)", scale=alt.Scale(zero=False)),
                    tooltip=[alt.Tooltip(f"{x_col}:Q", title=x_title), alt.Tooltip("altitude:Q", title="Höjd")],
                )
            )
            st.altair_chart(style_altair_dark(alt_chart, height=220), use_container_width=True)
        else:
            st.info("Höjdström saknas för detta pass.")

    with g3:
        if x_col and "watts" in stream_df.columns and stream_df["watts"].notna().any():
            watts_chart = (
                alt.Chart(stream_df)
                .mark_line(color=STRAVA_ORANGE, strokeWidth=2)
                .encode(
                    x=alt.X(f"{x_col}:Q", title=x_title),
                    y=alt.Y("watts:Q", title="Effekt (W)", scale=alt.Scale(zero=False)),
                    tooltip=[alt.Tooltip(f"{x_col}:Q", title=x_title), alt.Tooltip("watts:Q", title="Watt")],
                )
            )
            st.altair_chart(style_altair_dark(watts_chart, height=220), use_container_width=True)
        else:
            st.info("Effektdata (Watt) saknas för detta pass.")

    # Segment- och utmärkelsekort
    st.markdown('<div class="section-title">🏅 Utmärkelser & Segment</div>', unsafe_allow_html=True)
    best_efforts = parse_json_field(run.get("best_efforts"), [])
    segment_efforts = parse_json_field(run.get("segment_efforts"), [])

    award_col, seg_col = st.columns(2)
    with award_col:
        awards_shown = 0
        if isinstance(best_efforts, list):
            for eff in best_efforts:
                if not isinstance(eff, dict):
                    continue
                pr_rank = safe_int(eff.get("pr_rank"))
                if pr_rank in (1, 2, 3):
                    medal = "🥇 PR #1" if pr_rank == 1 else ("🥈 #2" if pr_rank == 2 else "🥉 #3")
                    t_str = format_duration(eff.get("elapsed_time"))
                    st.markdown(
                        f"""
                        <div class="pr-card">
                            <span class="strava-badge">{medal}</span>
                            <strong style="margin-left:8px;">{esc(eff.get("name"))}</strong>
                            <span style="float:right; font-weight:700; color:{STRAVA_ORANGE};">{esc(t_str)}</span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    awards_shown += 1
        if awards_shown == 0:
            pr_total = safe_int(run.get("pr_count"), 0) or 0
            ach_total = safe_int(run.get("achievement_count"), 0) or 0
            st.markdown(
                f"""
                <div class="apple-card">
                    <div class="apple-card-label">Utmärkelser</div>
                    <div class="apple-card-value">{ach_total} utmärkelser · {pr_total} PR</div>
                    <div class="apple-card-sub">Inga topp-3 best efforts registrerade på detta pass.</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with seg_col:
        if isinstance(segment_efforts, list) and segment_efforts:
            seg_rows: List[Dict[str, Any]] = []
            for seg in segment_efforts[:10]:
                if not isinstance(seg, dict):
                    continue
                pr_r = safe_int(seg.get("pr_rank"))
                badge = f"🥇 #{pr_r}" if pr_r in (1, 2, 3) else "–"
                seg_rows.append(
                    {
                        "Segment": seg.get("name") or "Segment",
                        "Distans": f"{(safe_float(seg.get('distance'), 0.0) or 0.0) / 1000.0:.2f} km",
                        "Tid": format_duration(seg.get("elapsed_time")),
                        "Lutning": f"{safe_float(seg.get('average_grade'), 0.0) or 0.0:.1f}%",
                        "Placering": badge,
                    }
                )
            st.dataframe(pd.DataFrame(seg_rows), use_container_width=True, hide_index=True)
        else:
            st.info("Inga Strava-segment kopplade till detta pass.")


# =============================================================================
# Flik 3: 💪 Styrketräning & Muskelstatus
# =============================================================================
def render_strength_tab(strength_df: pd.DataFrame, goals_df: pd.DataFrame) -> None:
    """Rendera Flik 3: Styrketräning, muskelheatmap och loggning."""
    render_category_goals(goals_df, "Styrka")

    st.markdown('<div class="section-title">🔥 Muskelåterhämtning (Heatmap)</div>', unsafe_allow_html=True)
    recovery_map = compute_muscle_recovery(strength_df)
    m_cols = st.columns(len(MUSCLE_GROUPS))
    for idx, muscle in enumerate(MUSCLE_GROUPS):
        info = recovery_map[muscle]
        with m_cols[idx]:
            st.markdown(
                f"""
                <div class="muscle-card" style="border-top: 3px solid {info['color']}; background: linear-gradient(180deg, {info['bg']} 0%, {CARD_BG} 75%);">
                    <div style="font-weight:700; font-size:0.95rem;">{esc(muscle)}</div>
                    <div class="muscle-status-pill" style="background:{info['bg']}; color:{info['color']}; border: 1px solid {info['color']};">
                        {esc(info['label'])}
                    </div>
                    <div style="font-size:0.75rem; color:{MUTED_TEXT}; margin-top:6px;">{esc(info['detail'])}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown('<div class="section-title">➕ Logga nytt styrkepass</div>', unsafe_allow_html=True)
    template_name = st.selectbox(
        "Välj passmall / snabbval",
        options=list(STRENGTH_TEMPLATES.keys()),
    )
    tpl = STRENGTH_TEMPLATES[template_name]
    default_muscles = tpl["muscles"]
    suggested_exercises = tpl["exercises"]

    supabase = init_supabase()
    with st.form("log_strength_form", clear_on_submit=True):
        f1, f2 = st.columns([1, 2])
        with f1:
            workout_date = st.date_input("Datum", value=date.today())
            session_name = st.text_input("Passnamn", value=template_name)
        with f2:
            selected_muscles = st.multiselect(
                "Muskelgrupper som tränas",
                options=MUSCLE_GROUPS,
                default=default_muscles,
            )
            exercise_hint = f"T.ex. {', '.join(suggested_exercises[:3])}" if suggested_exercises else "T.ex. Chins"
            exercise_name = st.text_input("Övning", placeholder=exercise_hint)

        f3, f4, f5, f6 = st.columns([1, 1, 1, 2])
        with f3:
            sets = st.number_input("Set", min_value=1, max_value=30, value=3, step=1)
        with f4:
            reps = st.number_input("Reps", min_value=1, max_value=100, value=10, step=1)
        with f5:
            weight_kg = st.number_input("Vikt (kg)", min_value=0.0, max_value=500.0, value=40.0, step=2.5)
        with f6:
            notes = st.text_input("Anteckning (valfritt)", placeholder="RPE, känsla, tempo...")

        save_btn = st.form_submit_button("Spara övning i Supabase", type="primary")
        if save_btn:
            if supabase is None:
                st.error("Supabase är inte konfigurerat i Secrets.")
            elif not exercise_name.strip():
                st.warning("Fyll i namnet på övningen innan du sparar.")
            else:
                payload = {
                    "workout_date": workout_date.isoformat(),
                    "session_name": session_name.strip() or template_name,
                    "muscle_groups": selected_muscles if selected_muscles else ["Core"],
                    "exercise": exercise_name.strip(),
                    "sets": int(sets),
                    "reps": int(reps),
                    "weight_kg": float(weight_kg),
                    "notes": notes.strip() or None,
                }
                try:
                    supabase.table("strength_logs").insert(payload).execute()
                    clear_data_cache()
                    st.success(f"Sparade {exercise_name.strip()} ({sets}x{reps} @ {weight_kg:g} kg)!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Kunde inte spara i Supabase: {exc}")

    st.markdown('<div class="section-title">📝 Granska & redigera tidigare styrkepass</div>', unsafe_allow_html=True)
    if strength_df.empty:
        st.info("Inga styrkepass loggade ännu. Använd formuläret ovan för att lägga till ditt första pass.")
        return

    edit_df = strength_df.copy()
    edit_df["workout_date"] = pd.to_datetime(edit_df["workout_date"], errors="coerce").dt.date
    edit_df = edit_df.sort_values(["workout_date", "id"], ascending=[False, False]).reset_index(drop=True)
    edit_df["Ta bort"] = False

    display_cols = [
        "id",
        "workout_date",
        "session_name",
        "exercise",
        "sets",
        "reps",
        "weight_kg",
        "notes",
        "Ta bort",
    ]
    available_cols = [c for c in display_cols if c in edit_df.columns]
    edited = st.data_editor(
        edit_df[available_cols],
        use_container_width=True,
        hide_index=True,
        disabled=["id"],
        column_config={
            "id": st.column_config.NumberColumn("ID", width="small"),
            "workout_date": st.column_config.DateColumn("Datum"),
            "session_name": st.column_config.TextColumn("Pass"),
            "exercise": st.column_config.TextColumn("Övning"),
            "sets": st.column_config.NumberColumn("Set", min_value=1, max_value=50, step=1),
            "reps": st.column_config.NumberColumn("Reps", min_value=1, max_value=200, step=1),
            "weight_kg": st.column_config.NumberColumn("Vikt (kg)", min_value=0.0, max_value=600.0, step=0.5),
            "notes": st.column_config.TextColumn("Anteckningar"),
            "Ta bort": st.column_config.CheckboxColumn("Ta bort"),
        },
        key="strength_editor",
    )

    if st.button("Spara ändringar i styrkehistorik", type="primary"):
        if supabase is None:
            st.error("Supabase är inte konfigurerat.")
            return
        try:
            orig_by_id = edit_df.set_index("id").to_dict("index")
            updated = 0
            deleted = 0
            for _, row in edited.iterrows():
                row_id = int(row["id"])
                if bool(row.get("Ta bort", False)):
                    supabase.table("strength_logs").delete().eq("id", row_id).execute()
                    deleted += 1
                    continue

                orig = orig_by_id.get(row_id, {})
                new_date = row["workout_date"].isoformat() if pd.notna(row["workout_date"]) else None
                orig_date = orig.get("workout_date").isoformat() if pd.notna(orig.get("workout_date")) else None
                changed = (
                    new_date != orig_date
                    or str(row.get("session_name") or "") != str(orig.get("session_name") or "")
                    or str(row.get("exercise") or "") != str(orig.get("exercise") or "")
                    or safe_int(row.get("sets"), 0) != safe_int(orig.get("sets"), 0)
                    or safe_int(row.get("reps"), 0) != safe_int(orig.get("reps"), 0)
                    or safe_float(row.get("weight_kg"), 0.0) != safe_float(orig.get("weight_kg"), 0.0)
                    or str(row.get("notes") or "") != str(orig.get("notes") or "")
                )
                if changed:
                    supabase.table("strength_logs").update(
                        {
                            "workout_date": new_date,
                            "session_name": str(row.get("session_name") or ""),
                            "exercise": str(row.get("exercise") or ""),
                            "sets": safe_int(row.get("sets"), 3),
                            "reps": safe_int(row.get("reps"), 10),
                            "weight_kg": safe_float(row.get("weight_kg"), 0.0),
                            "notes": str(row.get("notes") or "") or None,
                        }
                    ).eq("id", row_id).execute()
                    updated += 1

            clear_data_cache()
            st.success(f"Uppdaterade {updated} rader och tog bort {deleted} rader.")
            st.rerun()
        except Exception as exc:
            st.error(f"Fel vid sparning av ändringar: {exc}")


# =============================================================================
# Flik 4: 🛌 Sömnanalys (Apple Hälsa-stil)
# =============================================================================
def render_sleep_tab(sleep_df: pd.DataFrame) -> None:
    """Rendera Flik 4: Sömnanalys i Apple Hälsa-stil."""
    period_choice = st.radio("Tidsperiod", options=[7, 30], format_func=lambda d: f"Senaste {d} dagarna", horizontal=True)

    if not sleep_df.empty and "sleep_date" in sleep_df.columns:
        df = sleep_df.copy()
        df["dt"] = pd.to_datetime(df["sleep_date"], errors="coerce")
        df["hrs_num"] = pd.to_numeric(df.get("total_hours"), errors="coerce").fillna(0.0)
        df = df.dropna(subset=["dt"])
        if (df["hrs_num"] > 0).any():
            df = df[df["hrs_num"] > 0]
        df = df.sort_values("dt", ascending=False)
        cutoff = pd.Timestamp(date.today() - timedelta(days=period_choice))
        period_df = df[df["dt"] >= cutoff].sort_values("dt", ascending=True)
        avg_sub = f"Snitt ({period_choice} dagar)"
        if len(period_df) < 2:
            period_df = df.head(period_choice).sort_values("dt", ascending=True)
            avg_sub = f"Senaste {len(period_df)} loggade nätter"

        avg_hours = pd.to_numeric(period_df.get("total_hours"), errors="coerce").mean()
        latest = df.iloc[0]
        latest_hours = safe_float(latest.get("total_hours"))
        latest_score = safe_int(latest.get("sleep_score"))
        if latest_score is None and latest_hours is not None and latest_hours > 0:
            latest_score = max(0, min(100, int(round((latest_hours / 8.0) * 100))))

        c1, c2, c3 = st.columns(3)
        with c1:
            render_metric_card("Genomsnittlig sömntid", format_hours_hm(avg_hours), avg_sub, accent=APPLE_PURPLE, icon="🛌")
        with c2:
            render_metric_card(
                "Senaste nattens sömn",
                format_hours_hm(latest_hours),
                latest["dt"].strftime("%Y-%m-%d"),
                accent=APPLE_BLUE,
                icon="🌙",
            )
        with c3:
            render_metric_card(
                "Sömnpoäng",
                f"{latest_score}/100" if latest_score is not None else "–",
                "Mål: 8h 00m per natt",
                accent=APPLE_GREEN,
                icon="✨",
            )

        period_df["Datum"] = period_df["dt"].dt.strftime("%d %b")
        g1, g2 = st.columns(2)
        with g1:
            st.markdown('<div class="section-title">📈 Sömnutveckling (timmar)</div>', unsafe_allow_html=True)
            period_df["total_hours_num"] = pd.to_numeric(period_df.get("total_hours"), errors="coerce").fillna(0)
            bars = (
                alt.Chart(period_df)
                .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5, color=APPLE_PURPLE)
                .encode(
                    x=alt.X("Datum:N", sort=list(period_df["Datum"]), title="Datum"),
                    y=alt.Y("total_hours_num:Q", title="Timmar"),
                    tooltip=["Datum", alt.Tooltip("total_hours_num:Q", format=".2f", title="Timmar")],
                )
            )
            goal_line = alt.Chart(pd.DataFrame({"y": [8.0]})).mark_rule(color=APPLE_GREEN, strokeDash=[4, 4]).encode(y="y:Q")
            st.altair_chart(style_altair_dark(bars + goal_line, height=250), use_container_width=True)

        with g2:
            st.markdown('<div class="section-title">🌊 Sömnstadier (Djupsömn, REM, Bassömn)</div>', unsafe_allow_html=True)
            stage_cols = [c for c in ("deep_hours", "rem_hours", "core_hours") if c in period_df.columns]
            if stage_cols:
                stage_long = period_df[["Datum"] + stage_cols].melt(
                    id_vars="Datum", var_name="Stadium", value_name="Timmar"
                )
                stage_labels = {"deep_hours": "Djupsömn", "rem_hours": "REM", "core_hours": "Bassömn"}
                stage_long["Stadium"] = stage_long["Stadium"].map(stage_labels)
                stage_long["Timmar"] = pd.to_numeric(stage_long["Timmar"], errors="coerce").fillna(0)
                if stage_long["Timmar"].sum() > 0:
                    stage_chart = (
                        alt.Chart(stage_long)
                        .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                        .encode(
                            x=alt.X("Datum:N", sort=list(period_df["Datum"]), title="Datum"),
                            y=alt.Y("Timmar:Q", title="Timmar"),
                            color=alt.Color(
                                "Stadium:N",
                                scale=alt.Scale(
                                    domain=["Djupsömn", "REM", "Bassömn"],
                                    range=[APPLE_PURPLE, APPLE_BLUE, "#64d2ff"],
                                ),
                            ),
                            tooltip=["Datum", "Stadium", alt.Tooltip("Timmar:Q", format=".2f")],
                        )
                    )
                    st.altair_chart(style_altair_dark(stage_chart, height=250), use_container_width=True)
                else:
                    st.info("Inga sömnstadier registrerade ännu.")
            else:
                st.info("Inga sömnstadier tillgängliga.")

        st.markdown('<div class="section-title">💓 Vitalparametrar under natten</div>', unsafe_allow_html=True)
        v1, v2 = st.columns(2)
        with v1:
            if "resting_hr" in period_df.columns and pd.to_numeric(period_df["resting_hr"], errors="coerce").notna().any():
                rhr_df = period_df.copy()
                rhr_df["rhr"] = pd.to_numeric(rhr_df["resting_hr"], errors="coerce")
                rhr_df = rhr_df.dropna(subset=["rhr"])
                rhr_chart = (
                    alt.Chart(rhr_df)
                    .mark_line(point=True, color=APPLE_RED, strokeWidth=2.5)
                    .encode(
                        x=alt.X("Datum:N", sort=list(rhr_df["Datum"]), title="Datum"),
                        y=alt.Y("rhr:Q", title="Vilopuls (bpm)", scale=alt.Scale(zero=False)),
                        tooltip=["Datum", alt.Tooltip("rhr:Q", format=".0f", title="Vilopuls")],
                    )
                )
                st.altair_chart(style_altair_dark(rhr_chart, height=220), use_container_width=True)
            else:
                st.info("Ingen vilopuls loggad ännu.")

        with v2:
            if "respiratory_rate" in period_df.columns and pd.to_numeric(period_df["respiratory_rate"], errors="coerce").notna().any():
                resp_df = period_df.copy()
                resp_df["resp"] = pd.to_numeric(resp_df["respiratory_rate"], errors="coerce")
                resp_df = resp_df.dropna(subset=["resp"])
                resp_chart = (
                    alt.Chart(resp_df)
                    .mark_line(point=True, color=APPLE_BLUE, strokeWidth=2.5)
                    .encode(
                        x=alt.X("Datum:N", sort=list(resp_df["Datum"]), title="Datum"),
                        y=alt.Y("resp:Q", title="Andningsfrekvens (andetag/min)", scale=alt.Scale(zero=False)),
                        tooltip=["Datum", alt.Tooltip("resp:Q", format=".1f", title="Andetag/min")],
                    )
                )
                st.altair_chart(style_altair_dark(resp_chart, height=220), use_container_width=True)
            else:
                st.info("Ingen andningsfrekvens loggad ännu.")

        st.markdown('<div class="section-title">📋 Sömnhistorik</div>', unsafe_allow_html=True)
        hist_cols = [
            c
            for c in (
                "sleep_date",
                "total_hours",
                "deep_hours",
                "rem_hours",
                "core_hours",
                "sleep_score",
                "resting_hr",
                "respiratory_rate",
            )
            if c in df.columns
        ]
        st.dataframe(df[hist_cols].rename(columns={
            "sleep_date": "Datum",
            "total_hours": "Total (h)",
            "deep_hours": "Djup (h)",
            "rem_hours": "REM (h)",
            "core_hours": "Bas (h)",
            "sleep_score": "Poäng",
            "resting_hr": "Vilopuls",
            "respiratory_rate": "Andning",
        }), use_container_width=True, hide_index=True)
    else:
        st.info("Ingen sömndata i Supabase ännu. Synka via Apple Hälsa-genvägen eller registrera manuellt nedan.")

    with st.expander("➕ Registrera / testa sömn manuellt"):
        supabase = init_supabase()
        with st.form("manual_sleep_form"):
            s1, s2, s3, s4 = st.columns(4)
            with s1:
                s_date = st.date_input("Datum", value=date.today(), key="sleep_manual_date")
                s_total = st.number_input("Total sömn (h)", min_value=0.0, max_value=16.0, value=7.5, step=0.1)
            with s2:
                s_deep = st.number_input("Djupsömn (h)", min_value=0.0, max_value=8.0, value=1.5, step=0.1)
                s_rem = st.number_input("REM (h)", min_value=0.0, max_value=8.0, value=1.8, step=0.1)
            with s3:
                s_core = st.number_input("Bassömn (h)", min_value=0.0, max_value=12.0, value=4.2, step=0.1)
                s_score = st.number_input("Sömnpoäng (0–100)", min_value=0, max_value=100, value=85, step=1)
            with s4:
                s_rhr = st.number_input("Vilopuls (bpm)", min_value=30.0, max_value=120.0, value=52.0, step=1.0)
                s_resp = st.number_input("Andningsfrekvens", min_value=8.0, max_value=30.0, value=14.5, step=0.5)

            if st.form_submit_button("Spara sömndata", type="primary"):
                if supabase is None:
                    st.error("Supabase är inte konfigurerat.")
                else:
                    try:
                        supabase.table("sleep").upsert(
                            {
                                "sleep_date": s_date.isoformat(),
                                "total_hours": float(s_total),
                                "deep_hours": float(s_deep),
                                "rem_hours": float(s_rem),
                                "core_hours": float(s_core),
                                "sleep_score": int(s_score),
                                "resting_hr": float(s_rhr),
                                "respiratory_rate": float(s_resp),
                                "source": "manual",
                            },
                            on_conflict="sleep_date",
                        ).execute()
                        clear_data_cache()
                        st.success("Sömndata sparad!")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Kunde inte spara sömn: {exc}")


# =============================================================================
# Flik 5: 👤 Du, Mål & AI-Coach
# =============================================================================
def build_coach_system_prompt(
    workouts_df: pd.DataFrame,
    strength_df: pd.DataFrame,
    sleep_df: pd.DataFrame,
    recovery_df: pd.DataFrame,
    body_df: pd.DataFrame,
    goals_df: pd.DataFrame,
) -> str:
    """Bygg datarik svensk systemprompt till Groq AI-coachen."""
    lines: List[str] = [
        "Du är användarens personliga AI-coach för löpning, styrketräning, sömn och återhämtning.",
        "Svara alltid på tydlig, peppande och konkret svenska baserat på användarens faktiska data nedan.",
        "Om en datakälla är tom, nämn det kort utan att hitta på siffror.",
        "",
        "=== AKTUELL DATA FRÅN SUPABASE ===",
    ]

    # Sömn
    if not sleep_df.empty and "sleep_date" in sleep_df.columns:
        slp = sleep_df.sort_values("sleep_date", ascending=False).head(5)
        lines.append("Senaste sömnnätter:")
        for _, r in slp.iterrows():
            lines.append(
                f"- {r.get('sleep_date')}: {r.get('total_hours')} h, poäng {r.get('sleep_score')}, "
                f"djup {r.get('deep_hours')} h, REM {r.get('rem_hours')} h, vilopuls {r.get('resting_hr')} bpm"
            )
    else:
        lines.append("Sömn: Ingen data registrerad ännu.")

    # Återhämtning / steg
    if not recovery_df.empty and "log_date" in recovery_df.columns:
        rec = recovery_df.sort_values("log_date", ascending=False).head(3)
        lines.append("Senaste återhämtning & steg:")
        for _, r in rec.iterrows():
            lines.append(
                f"- {r.get('log_date')}: {r.get('steps')} steg, index {r.get('recovery_index')}/100, "
                f"HRV {r.get('hrv_ms')} ms"
            )

    # Löpning
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        w = workouts_df.sort_values("start_date", ascending=False).head(5)
        lines.append("Senaste löppass:")
        for _, r in w.iterrows():
            km = (safe_float(r.get("distance_m"), 0.0) or 0.0) / 1000.0
            lines.append(
                f"- {str(r.get('start_date'))[:10]} '{r.get('name')}': {km:.2f} km, "
                f"tid {format_duration(r.get('moving_time_s'))}, tempo {format_pace(r.get('average_speed'))}, "
                f"snittpuls {r.get('average_heartrate')} bpm"
            )
    else:
        lines.append("Löpning: Inga löppass synkade ännu.")

    # Muskelåterhämtning & styrka
    muscle_map = compute_muscle_recovery(strength_df)
    muscle_summary = ", ".join(f"{m}: {info['label']} ({info['detail']})" for m, info in muscle_map.items())
    lines.append(f"Muskelåterhämtning: {muscle_summary}")

    if not strength_df.empty:
        s = strength_df.sort_values("workout_date", ascending=False).head(6)
        lines.append("Senaste styrkeövningar:")
        for _, r in s.iterrows():
            lines.append(
                f"- {r.get('workout_date')}: {r.get('exercise')} {r.get('sets')}x{r.get('reps')} @ {r.get('weight_kg')} kg"
            )

    # Kroppsdata
    if not body_df.empty and "measured_date" in body_df.columns:
        b = body_df.sort_values("measured_date", ascending=False).iloc[0]
        lines.append(
            f"Kroppsdata ({b.get('measured_date')}): vikt {b.get('weight_kg')} kg, längd {b.get('height_cm')} cm"
        )

    # Mål
    if not goals_df.empty:
        lines.append("Aktiva mål:")
        for _, g in goals_df.iterrows():
            lines.append(
                f"- [{g.get('category')}] {g.get('title')}: mål {g.get('target_value')}, "
                f"progress {g.get('progress_pct')}% ({g.get('status')})"
            )

    return "\n".join(lines)


def render_profile_goals_coach_tab(
    workouts_df: pd.DataFrame,
    strength_df: pd.DataFrame,
    sleep_df: pd.DataFrame,
    recovery_df: pd.DataFrame,
    body_df: pd.DataFrame,
    goals_df: pd.DataFrame,
) -> None:
    """Rendera Flik 5: Du, Mål & AI-Coach."""
    supabase = init_supabase()
    col_left, col_right = st.columns([1.05, 1.15])

    with col_left:
        st.markdown('<div class="section-title">🎯 Målhanterare</div>', unsafe_allow_html=True)
        with st.form("create_goal_form", clear_on_submit=True):
            g1, g2 = st.columns([1, 2])
            with g1:
                g_cat = st.selectbox("Kategori", options=["Löpning", "Styrka"])
            with g2:
                g_title = st.text_input("Måltitel", placeholder="T.ex. Springa milen under 45 min")

            g3, g4, g5 = st.columns(3)
            with g3:
                g_target = st.text_input("Målvärde", placeholder="T.ex. 44:59 / 100 kg")
            with g4:
                g_current = st.text_input("Nuvarande", placeholder="T.ex. 47:20 / 85 kg")
            with g5:
                g_prog = st.slider("Progress (%)", min_value=0, max_value=100, value=25)

            g_date = st.date_input("Måldatum", value=date.today() + timedelta(days=90))
            if st.form_submit_button("Skapa mål", type="primary"):
                if supabase is None:
                    st.error("Supabase är inte konfigurerat.")
                elif not g_title.strip() or not g_target.strip():
                    st.warning("Fyll i både titel och målvärde.")
                else:
                    try:
                        supabase.table("goals").insert(
                            {
                                "category": g_cat,
                                "title": g_title.strip(),
                                "target_value": g_target.strip(),
                                "current_value": g_current.strip(),
                                "progress_pct": int(g_prog),
                                "target_date": g_date.isoformat(),
                                "status": "Avklarat" if int(g_prog) == 100 else "Aktiv",
                            }
                        ).execute()
                        clear_data_cache()
                        st.success("Nytt mål sparat!")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Kunde inte skapa mål: {exc}")

        if not goals_df.empty:
            for _, g in goals_df.iterrows():
                gid = int(g["id"])
                pct = max(0, min(100, safe_int(g.get("progress_pct"), 0) or 0))
                with st.expander(f"[{g.get('category')}] {g.get('title')} — {pct}%"):
                    new_pct = st.slider("Uppdatera progress (%)", 0, 100, pct, key=f"goal_pct_{gid}")
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("Spara progress", key=f"save_goal_{gid}"):
                            if supabase:
                                supabase.table("goals").update(
                                    {
                                        "progress_pct": int(new_pct),
                                        "status": "Avklarat" if int(new_pct) == 100 else "Aktiv",
                                        "updated_at": datetime.now(timezone.utc).isoformat(),
                                    }
                                ).eq("id", gid).execute()
                                clear_data_cache()
                                st.rerun()
                    with b2:
                        if st.button("Ta bort mål", key=f"del_goal_{gid}"):
                            if supabase:
                                supabase.table("goals").delete().eq("id", gid).execute()
                                clear_data_cache()
                                st.rerun()

        # Kroppsdata
        st.markdown('<div class="section-title">⚖️ Kroppsdata</div>', unsafe_allow_html=True)
        latest_w = 75.0
        latest_h = 180.0
        if not body_df.empty and "measured_date" in body_df.columns:
            b_sorted = body_df.sort_values("measured_date", ascending=False)
            top_b = b_sorted.iloc[0]
            latest_w = safe_float(top_b.get("weight_kg"), 75.0) or 75.0
            latest_h = safe_float(top_b.get("height_cm"), 180.0) or 180.0
            bmi = latest_w / ((latest_h / 100.0) ** 2) if latest_h > 0 else 0.0
            bc1, bc2, bc3 = st.columns(3)
            with bc1:
                render_metric_card("Vikt", f"{latest_w:.1f} kg", accent=APPLE_BLUE)
            with bc2:
                render_metric_card("Längd", f"{latest_h:.0f} cm", accent=APPLE_GREEN)
            with bc3:
                render_metric_card("BMI", f"{bmi:.1f}", accent=APPLE_PURPLE)

        with st.form("body_form"):
            bf1, bf2, bf3 = st.columns(3)
            with bf1:
                b_date = st.date_input("Datum", value=date.today(), key="body_date")
            with bf2:
                b_weight = st.number_input("Vikt (kg)", min_value=30.0, max_value=250.0, value=float(latest_w), step=0.2)
            with bf3:
                b_height = st.number_input("Längd (cm)", min_value=100.0, max_value=240.0, value=float(latest_h), step=1.0)
            if st.form_submit_button("Spara kroppsdata"):
                if supabase:
                    try:
                        supabase.table("body").upsert(
                            {
                                "measured_date": b_date.isoformat(),
                                "weight_kg": float(b_weight),
                                "height_cm": float(b_height),
                            },
                            on_conflict="measured_date",
                        ).execute()
                        clear_data_cache()
                        st.success("Kroppsdata uppdaterad!")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Kunde inte spara kroppsdata: {exc}")

    with col_right:
        st.markdown('<div class="section-title">🤖 AI-Coach (Groq · Llama 3.3 70B)</div>', unsafe_allow_html=True)
        groq_key = get_secret("GROQ_API_KEY")
        if not groq_key:
            st.warning("Lägg till `GROQ_API_KEY` i Streamlit Secrets för att aktivera AI-coachen.")
            return

        if "coach_messages" not in st.session_state:
            st.session_state["coach_messages"] = [
                {
                    "role": "assistant",
                    "content": (
                        "Hej! Jag har läst in din senaste data från Supabase (sömn, löpning, "
                        "muskelåterhämtning, steg och mål). Vad vill du fokusera på idag?"
                    ),
                }
            ]

        q1, q2, q3 = st.columns(3)
        quick_prompt: Optional[str] = None
        with q1:
            if st.button("Vad ska jag träna idag?", use_container_width=True):
                quick_prompt = "Baserat på min muskelåterhämtning, sömn och senaste löppass — vad bör jag träna idag?"
        with q2:
            if st.button("Analysera min sömn", use_container_width=True):
                quick_prompt = "Analysera min sömndata och återhämtning den senaste veckan och ge 3 konkreta tips."
        with q3:
            if st.button("Rensa chatt", use_container_width=True):
                st.session_state["coach_messages"] = st.session_state["coach_messages"][:1]
                st.rerun()

        chat_box = st.container(height=420)
        with chat_box:
            for msg in st.session_state["coach_messages"]:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

        user_prompt = st.chat_input("Fråga din AI-coach om träning, återhämtning eller mål...")
        final_prompt = quick_prompt or user_prompt

        if final_prompt:
            st.session_state["coach_messages"].append({"role": "user", "content": final_prompt})
            with chat_box:
                with st.chat_message("user"):
                    st.markdown(final_prompt)

                with st.chat_message("assistant"):
                    with st.spinner("Analyserar din träningsdata..."):
                        try:
                            system_prompt = build_coach_system_prompt(
                                workouts_df, strength_df, sleep_df, recovery_df, body_df, goals_df
                            )
                            client = OpenAI(
                                api_key=groq_key,
                                base_url="https://api.groq.com/openai/v1",
                            )
                            api_messages = [{"role": "system", "content": system_prompt}] + [
                                {"role": m["role"], "content": m["content"]}
                                for m in st.session_state["coach_messages"][-12:]
                            ]
                            completion = client.chat.completions.create(
                                model="llama-3.3-70b-versatile",
                                messages=api_messages,
                                temperature=0.6,
                                max_tokens=900,
                            )
                            reply = completion.choices[0].message.content or "Inget svar från modellen."
                        except Exception as exc:
                            reply = f"Kunde inte kontakta Groq API: {exc}"
                        st.markdown(reply)
            st.session_state["coach_messages"].append({"role": "assistant", "content": reply})


# =============================================================================
# Flik 6: 📈 Statistik (Strava Profilstatistik)
# =============================================================================
def extract_best_efforts_pr(workouts_df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """Hitta snabbaste registrerade tid för varje standarddistans across all runs."""
    prs: Dict[str, Dict[str, Any]] = {}
    if workouts_df.empty or "best_efforts" not in workouts_df.columns:
        return prs

    for _, run in workouts_df.iterrows():
        efforts = parse_json_field(run.get("best_efforts"), [])
        if not isinstance(efforts, list):
            continue
        run_date = str(run.get("start_date") or "")[:10]
        run_name = run.get("name") or "Löppass"

        for eff in efforts:
            if not isinstance(eff, dict):
                continue
            raw_name = str(eff.get("name") or "").strip().lower()
            elapsed = safe_int(eff.get("elapsed_time"))
            if elapsed is None or elapsed <= 0:
                continue

            for display_label, aliases in PR_DISTANCES:
                if raw_name in aliases:
                    current = prs.get(display_label)
                    if current is None or elapsed < current["elapsed_time"]:
                        prs[display_label] = {
                            "elapsed_time": elapsed,
                            "date": run_date,
                            "run_name": run_name,
                        }
                    break
    return prs


def render_yearly_heatmap(workouts_df: pd.DataFrame, strength_df: pd.DataFrame) -> None:
    """Rendera årsvis tränings-heatmap (inspirerad av Lapbook / Strava) för innevarande år."""
    current_year = date.today().year
    st.markdown(f'<div class="section-title">🗓️ Års-heatmap ({current_year})</div>', unsafe_allow_html=True)

    daily_info: Dict[date, Dict[str, Any]] = {}
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        w_tmp = workouts_df.copy()
        w_tmp["dt"] = pd.to_datetime(w_tmp["start_date"], utc=True, errors="coerce")
        w_tmp = w_tmp.dropna(subset=["dt"])
        for _, row in w_tmp.iterrows():
            d_val = row["dt"].date()
            if d_val.year != current_year:
                continue
            km = (safe_float(row.get("distance_m"), 0.0) or 0.0) / 1000.0
            entry = daily_info.setdefault(d_val, {"runs": 0, "km": 0.0, "strength": 0})
            entry["runs"] += 1
            entry["km"] += km

    if not strength_df.empty and "workout_date" in strength_df.columns:
        s_tmp = strength_df.copy()
        s_tmp["dt"] = pd.to_datetime(s_tmp["workout_date"], errors="coerce")
        s_tmp = s_tmp.dropna(subset=["dt"])
        if not s_tmp.empty:
            unique_s = s_tmp.assign(
                d=s_tmp["dt"].dt.date,
                sn=s_tmp.get("session_name", "Pass").fillna("Pass"),
            )[["d", "sn"]].drop_duplicates()
            for _, row in unique_s.iterrows():
                d_val = row["d"]
                if d_val.year != current_year:
                    continue
                entry = daily_info.setdefault(d_val, {"runs": 0, "km": 0.0, "strength": 0})
                entry["strength"] += 1

    jan1 = date(current_year, 1, 1)
    dec31 = date(current_year, 12, 31)
    first_monday = jan1 - timedelta(days=jan1.weekday())
    weekday_labels = ["Mån", "Tis", "Ons", "Tor", "Fre", "Lör", "Sön"]

    cal_rows: List[Dict[str, Any]] = []
    cur = jan1
    while cur <= dec31:
        info = daily_info.get(cur)
        if info:
            score = min(4, info["runs"] + info["strength"] + (1 if info["km"] >= 10.0 else 0))
            parts: List[str] = []
            if info["runs"] > 0:
                parts.append(f"{info['runs']} löppass ({info['km']:.1f} km)")
            if info["strength"] > 0:
                parts.append(f"{info['strength']} styrkepass")
            summary_txt = " + ".join(parts)
        else:
            score = 0
            summary_txt = "Vilodag"

        week_idx = (cur - first_monday).days // 7
        cal_rows.append(
            {
                "Vecka": week_idx,
                "Veckodag": weekday_labels[cur.weekday()],
                "Datum": cur.isoformat(),
                "Aktivitet": summary_txt,
                "Niva": score,
            }
        )
        cur += timedelta(days=1)

    cal_df = pd.DataFrame(cal_rows)
    heatmap = (
        alt.Chart(cal_df)
        .mark_rect(cornerRadius=3, stroke="#0e1117", strokeWidth=2)
        .encode(
            x=alt.X("Vecka:O", title="Vecka på året", axis=alt.Axis(labels=False, ticks=False)),
            y=alt.Y("Veckodag:O", sort=weekday_labels, title=""),
            color=alt.Color(
                "Niva:Q",
                scale=alt.Scale(
                    domain=[0, 1, 2, 4],
                    range=["#1c1c1e", "#6b2608", "#c43c02", STRAVA_ORANGE],
                ),
                legend=None,
            ),
            tooltip=["Datum", "Aktivitet"],
        )
    )
    st.altair_chart(style_altair_dark(heatmap, height=195), use_container_width=True)


def render_csv_export(workouts_df: pd.DataFrame, strength_df: pd.DataFrame) -> None:
    """Rendera CSV-exportknappar för full äganderätt av träningsdatan."""
    st.markdown('<div class="section-title">📥 Exportera träningsdata (CSV)</div>', unsafe_allow_html=True)
    c_run, c_str = st.columns(2)

    with c_run:
        if not workouts_df.empty:
            export_w = pd.DataFrame(
                {
                    "datum": pd.to_datetime(workouts_df.get("start_date"), utc=True, errors="coerce").dt.strftime("%Y-%m-%d %H:%M"),
                    "passnamn": workouts_df.get("name"),
                    "typ": workouts_df.get("sport_type"),
                    "distans_km": (pd.to_numeric(workouts_df.get("distance_m"), errors="coerce").fillna(0.0) / 1000.0).round(2),
                    "tid_i_rorelse_s": workouts_df.get("moving_time_s"),
                    "hojdokning_m": workouts_df.get("total_elevation_gain"),
                    "snittpuls": workouts_df.get("average_heartrate"),
                    "maxpuls": workouts_df.get("max_heartrate"),
                    "kalorier": workouts_df.get("calories"),
                    "snitteffekt_w": workouts_df.get("average_watts"),
                }
            )
            st.download_button(
                "⬇️ Ladda ner löppass (.csv)",
                data=export_w.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"loppass_{date.today().isoformat()}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.caption("Inga löppass att exportera ännu.")

    with c_str:
        if not strength_df.empty:
            export_s_cols = [
                c
                for c in ("workout_date", "session_name", "muscle_groups", "exercise", "sets", "reps", "weight_kg", "notes")
                if c in strength_df.columns
            ]
            st.download_button(
                "⬇️ Ladda ner styrkepass (.csv)",
                data=strength_df[export_s_cols].to_csv(index=False).encode("utf-8-sig"),
                file_name=f"styrkepass_{date.today().isoformat()}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.caption("Inga styrkepass att exportera ännu.")


def render_statistics_tab(workouts_df: pd.DataFrame, strength_df: pd.DataFrame) -> None:
    """Rendera Flik 6: Strava-profilstatistik (PR, Snitt/vecka, I år & Någonsin, Heatmap & CSV)."""
    render_yearly_heatmap(workouts_df, strength_df)
    render_csv_export(workouts_df, strength_df)

    if workouts_df.empty:
        st.info("Ingen löpstatistik tillgänglig ännu. Importera ett löppass från iPhone i Löpningsfliken först.")
        return

    df = workouts_df.copy()
    df["dt"] = pd.to_datetime(df["start_date"], utc=True, errors="coerce")
    df["dist_km"] = pd.to_numeric(df.get("distance_m"), errors="coerce").fillna(0.0) / 1000.0
    df["time_s"] = pd.to_numeric(df.get("moving_time_s"), errors="coerce").fillna(0).astype(int)
    df["elev_m"] = pd.to_numeric(df.get("total_elevation_gain"), errors="coerce").fillna(0.0)

    # 1. Bästa insatser (PR)
    st.markdown('<div class="section-title">🏆 Bästa insatser (PR)</div>', unsafe_allow_html=True)
    prs = extract_best_efforts_pr(df)
    pr_cols = st.columns(4)
    for idx, (label, _) in enumerate(PR_DISTANCES):
        pr = prs.get(label)
        with pr_cols[idx % 4]:
            if pr:
                render_metric_card(
                    label,
                    format_duration(pr["elapsed_time"]),
                    f"{pr['date']} · {pr['run_name']}",
                    accent=STRAVA_ORANGE,
                    icon="🥇",
                )
            else:
                render_metric_card(label, "–", "Inget registrerat rekord ännu", accent="#3f3f46", icon="🏅")

    # 2. Aktivitet (Snitt per vecka senaste 4 veckorna)
    st.markdown('<div class="section-title">📅 Aktivitet (Snitt per vecka · senaste 4 veckorna)</div>', unsafe_allow_html=True)
    cutoff_4w = pd.Timestamp(datetime.now(timezone.utc) - timedelta(days=28))
    recent_4w = df[df["dt"] >= cutoff_4w]
    avg_runs = len(recent_4w) / 4.0
    avg_time_s = int(recent_4w["time_s"].sum() / 4.0)
    avg_dist = recent_4w["dist_km"].sum() / 4.0
    avg_elev = recent_4w["elev_m"].sum() / 4.0

    a1, a2, a3, a4 = st.columns(4)
    with a1:
        render_metric_card("Rundor / vecka", f"{avg_runs:.1f}", accent=STRAVA_ORANGE)
    with a2:
        render_metric_card("Tid / vecka", format_duration(avg_time_s) if avg_time_s > 0 else "0:00", accent=APPLE_BLUE)
    with a3:
        render_metric_card("Distans / vecka", f"{avg_dist:.1f} km", accent=APPLE_GREEN)
    with a4:
        render_metric_card("Höjdökning / vecka", f"{avg_elev:.0f} m", accent=APPLE_PURPLE)

    # 3. I år & Någonsin
    st.markdown('<div class="section-title">📊 I år & Någonsin</div>', unsafe_allow_html=True)
    current_year = datetime.now(timezone.utc).year
    this_year = df[df["dt"].dt.year == current_year]

    col_year, col_all = st.columns(2)
    with col_year:
        st.markdown(
            f"""
            <div class="apple-card" style="border-top: 3px solid {STRAVA_ORANGE};">
                <div class="apple-card-label" style="color:{STRAVA_ORANGE};">I år ({current_year})</div>
                <div style="display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-top:10px;">
                    <div><div style="color:{MUTED_TEXT}; font-size:0.8rem;">Rundor</div><div style="font-size:1.45rem; font-weight:700;">{len(this_year)}</div></div>
                    <div><div style="color:{MUTED_TEXT}; font-size:0.8rem;">Tid</div><div style="font-size:1.45rem; font-weight:700;">{format_duration(this_year["time_s"].sum())}</div></div>
                    <div><div style="color:{MUTED_TEXT}; font-size:0.8rem;">Distans</div><div style="font-size:1.45rem; font-weight:700;">{this_year["dist_km"].sum():.1f} km</div></div>
                    <div><div style="color:{MUTED_TEXT}; font-size:0.8rem;">Höjdökning</div><div style="font-size:1.45rem; font-weight:700;">{this_year["elev_m"].sum():.0f} m</div></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_all:
        st.markdown(
            f"""
            <div class="apple-card" style="border-top: 3px solid {APPLE_BLUE};">
                <div class="apple-card-label" style="color:{APPLE_BLUE};">Någonsin</div>
                <div style="display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-top:10px;">
                    <div><div style="color:{MUTED_TEXT}; font-size:0.8rem;">Rundor</div><div style="font-size:1.45rem; font-weight:700;">{len(df)}</div></div>
                    <div><div style="color:{MUTED_TEXT}; font-size:0.8rem;">Tid</div><div style="font-size:1.45rem; font-weight:700;">{format_duration(df["time_s"].sum())}</div></div>
                    <div><div style="color:{MUTED_TEXT}; font-size:0.8rem;">Distans</div><div style="font-size:1.45rem; font-weight:700;">{df["dist_km"].sum():.1f} km</div></div>
                    <div><div style="color:{MUTED_TEXT}; font-size:0.8rem;">Höjdökning</div><div style="font-size:1.45rem; font-weight:700;">{df["elev_m"].sum():.0f} m</div></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# =============================================================================
# Huvudflöde
# =============================================================================
def main() -> None:
    """Startpunkt för Streamlit-applikationen."""
    inject_custom_css()
    if not check_authentication():
        return

    h_left, h_mid, h_right = st.columns([4, 1, 1])
    with h_left:
        st.markdown(
            f"""
            <div style="display:flex; align-items:center; gap:12px; margin-bottom:6px;">
                <span style="font-size:1.7rem; font-weight:800;">🔥 Tränings- & Hälsodashboard</span>
                <span class="strava-badge">IPHONE · APPLE HÄLSA</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h_mid:
        if st.button("🔄 Uppdatera data", use_container_width=True):
            clear_data_cache()
            st.rerun()
    with h_right:
        if st.button("🚪 Logga ut", use_container_width=True):
            st.session_state["authenticated"] = False
            st.rerun()

    if init_supabase() is None:
        st.warning(
            "Supabase-anslutning saknas (`SUPABASE_URL` eller `SUPABASE_KEY`). "
            "Lägg till dina nycklar i Streamlit Secrets."
        )

    workouts_df = fetch_table_df("workouts", order_col="start_date", desc=True)
    strength_df = fetch_table_df("strength_logs", order_col="workout_date", desc=True)
    sleep_df = fetch_table_df("sleep", order_col="sleep_date", desc=True)
    recovery_df = fetch_table_df("recovery", order_col="log_date", desc=True)
    body_df = fetch_table_df("body", order_col="measured_date", desc=True)
    goals_df = fetch_table_df("goals", order_col="created_at", desc=True)

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
        [
            "❤️ Översikt",
            "🏃‍♂️ Löpning & Strava",
            "💪 Styrketräning",
            "🛌 Sömnanalys",
            "👤 Du, Mål & AI-Coach",
            "📈 Statistik",
        ]
    )

    with tab1:
        render_overview_tab(workouts_df, strength_df, sleep_df, recovery_df)
    with tab2:
        render_running_tab(workouts_df, goals_df)
    with tab3:
        render_strength_tab(strength_df, goals_df)
    with tab4:
        render_sleep_tab(sleep_df)
    with tab5:
        render_profile_goals_coach_tab(
            workouts_df, strength_df, sleep_df, recovery_df, body_df, goals_df
        )
    with tab6:
        render_statistics_tab(workouts_df, strength_df)


if __name__ == "__main__":
    main()
