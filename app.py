"""Tränings- & Hälsodashboard inspirerad av Strava Premium och Apple Hälsa."""

import calendar
import hmac
import html
import io
import json
import math
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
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
PAGE_BG = "#000000"
MUTED_TEXT = "#9ca3af"
RING_MOVE = "#fa114f"
RING_EXERCISE = "#a2ff00"
RING_STAND = "#00f0ff"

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
    """Applicera iOS 26 Liquid Glass + Apple Health / Apple Fitness mörkt iPhone-tema."""
    st.markdown(
        f"""
        <style>
        #MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"] {{
            display: none !important;
        }}
        .stApp {{
            background: radial-gradient(circle at 75% -5%, rgba(10, 132, 255, 0.09) 0%, #000000 38%, #000000 100%);
            color: #f5f5f7;
            font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Segoe UI", Roboto, sans-serif;
        }}
        .block-container {{
            padding: 1rem 1.2rem 120px 1.2rem !important;
            max-width: 1280px;
        }}
        @media (max-width: 768px) {{
            .block-container {{
                padding: 0.65rem 0.65rem 120px 0.65rem !important;
            }}
            .apple-card {{
                padding: 13px 14px !important;
                border-radius: 20px !important;
            }}
            .apple-card-value {{
                font-size: 1.32rem !important;
            }}
            .section-title {{
                font-size: 1.04rem !important;
                margin: 12px 0 8px 0 !important;
            }}
        }}
        .apple-card {{
            background: linear-gradient(180deg, #18181b 0%, #121215 100%);
            border: 1px solid rgba(255, 255, 255, 0.09);
            border-radius: 22px;
            padding: 15px 17px;
            margin-bottom: 10px;
            box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.08);
        }}
        .apple-card-label {{
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            color: {MUTED_TEXT};
            margin-bottom: 5px;
        }}
        .apple-card-value {{
            font-size: 1.56rem;
            font-weight: 800;
            line-height: 1.15;
            color: #ffffff;
        }}
        .apple-card-sub {{
            font-size: 0.76rem;
            color: #a1a1aa;
            margin-top: 5px;
        }}
        .ios-header-bar {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 8px;
        }}
        .hk-avatar {{
            width: 36px;
            height: 36px;
            border-radius: 50%;
            background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
            border: 1px solid rgba(255, 255, 255, 0.25);
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 0.85rem;
            color: #ffffff;
            flex-shrink: 0;
        }}
        .rings-box {{
            display: flex;
            align-items: center;
            gap: 18px;
            background: linear-gradient(180deg, #18181b 0%, #121215 100%);
            border: 1px solid rgba(255, 255, 255, 0.09);
            border-radius: 22px;
            padding: 16px;
            margin-bottom: 10px;
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
        }}
        .cal-28-grid {{
            display: grid;
            grid-template-columns: repeat(7, 1fr);
            gap: 8px;
            justify-items: center;
            margin-top: 10px;
        }}
        .cal-28-dot {{
            width: 30px;
            height: 30px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.76rem;
            font-weight: 700;
            background: #27272a;
            color: #a1a1aa;
        }}
        .cal-28-dot-on {{
            background: {STRAVA_ORANGE};
            color: #ffffff;
            box-shadow: 0 3px 10px rgba(252, 76, 2, 0.45);
        }}
        .cal-28-dot-today {{
            border: 2px solid #ffffff;
        }}
        .spark-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            background: linear-gradient(180deg, #18181b 0%, #121215 100%);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 20px;
            padding: 14px 16px;
            margin-bottom: 9px;
        }}
        .vitals-strip {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            background: rgba(10, 132, 255, 0.10);
            border: 1px solid rgba(10, 132, 255, 0.25);
            border-radius: 14px;
            padding: 10px 14px;
            margin-top: 8px;
        }}
        .vitals-dots {{
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .vital-dot {{
            width: 12px;
            height: 12px;
            border-radius: 50%;
            background: #60a5fa;
            border: 2px solid #09090b;
            box-shadow: 0 0 8px rgba(59, 130, 246, 0.9);
        }}
        .kpi-grid-2 {{
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 10px;
            margin-bottom: 10px;
        }}
        .kpi-grid-3 {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 10px;
            margin-bottom: 10px;
        }}
        .kpi-grid-5 {{
            display: grid;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            gap: 10px;
            margin-bottom: 12px;
        }}
        @media (max-width: 768px) {{
            .kpi-grid-2 {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 8px;
            }}
            .kpi-grid-3 {{
                grid-template-columns: repeat(3, minmax(0, 1fr));
                gap: 7px;
            }}
            .kpi-grid-5 {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 8px;
            }}
        }}
        .kpi-grid-2 .apple-card,
        .kpi-grid-3 .apple-card,
        .kpi-grid-5 .apple-card {{
            margin-bottom: 0;
        }}
        .strava-badge {{
            display: inline-block;
            background: rgba(252, 76, 2, 0.16);
            color: {STRAVA_ORANGE};
            border: 1px solid rgba(252, 76, 2, 0.45);
            border-radius: 999px;
            padding: 3px 10px;
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.03em;
        }}
        .day-strip {{
            display: grid;
            grid-template-columns: repeat(7, minmax(0, 1fr));
            gap: 6px;
            background: #141417;
            border: 1px solid rgba(255, 255, 255, 0.07);
            border-radius: 18px;
            padding: 10px 8px;
            margin-bottom: 12px;
        }}
        .day-pill {{
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 7px 2px;
            border-radius: 14px;
            font-size: 0.72rem;
            font-weight: 700;
            color: #8e8e93;
        }}
        .day-pill-active {{
            background: linear-gradient(180deg, #ff621f 0%, {STRAVA_ORANGE} 100%);
            color: #ffffff;
            box-shadow: 0 4px 12px rgba(252, 76, 2, 0.35);
        }}
        .day-pill-today {{
            border: 1.5px solid rgba(255, 255, 255, 0.65);
            color: #ffffff;
        }}
        .focus-card {{
            background: linear-gradient(135deg, #1a1a1e 0%, #141417 100%);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 18px;
            padding: 15px 16px;
            margin-bottom: 12px;
        }}
        .focus-segments {{
            display: grid;
            grid-template-columns: repeat(16, minmax(0, 1fr));
            gap: 4px;
            margin: 10px 0 8px 0;
        }}
        .focus-seg-on {{
            height: 7px;
            border-radius: 999px;
            background: {APPLE_GREEN};
        }}
        .focus-seg-off {{
            height: 7px;
            border-radius: 999px;
            background: #2c2c30;
        }}
        .streak-box {{
            display: grid;
            grid-template-columns: 1fr 1.35fr;
            gap: 14px;
            align-items: center;
            background: linear-gradient(180deg, #1a1a1e 0%, #141417 100%);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 18px;
            padding: 16px;
            margin-bottom: 12px;
        }}
        .dot-grid {{
            display: grid;
            grid-template-columns: repeat(7, 1fr);
            gap: 6px;
            justify-items: center;
        }}
        .dot-cell {{
            width: 11px;
            height: 11px;
            border-radius: 50%;
            background: #2c2c30;
        }}
        .dot-cell-on {{
            background: #ffffff;
            box-shadow: 0 0 8px rgba(252, 76, 2, 0.75);
            border: 2px solid {STRAVA_ORANGE};
        }}
        .activity-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            background: #151518;
            border: 1px solid rgba(255, 255, 255, 0.07);
            border-radius: 16px;
            padding: 12px 14px;
            margin-bottom: 8px;
        }}
        .activity-icon {{
            width: 38px;
            height: 38px;
            border-radius: 50%;
            background: rgba(252, 76, 2, 0.18);
            border: 1px solid rgba(252, 76, 2, 0.45);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.05rem;
            flex-shrink: 0;
        }}
        .zone-row {{
            display: grid;
            grid-template-columns: 28px 1fr 56px 78px;
            align-items: center;
            gap: 8px;
            margin-bottom: 8px;
            font-size: 0.8rem;
        }}
        .zone-track {{
            background: #232328;
            border-radius: 6px;
            height: 18px;
            overflow: hidden;
        }}
        .zone-fill {{
            height: 100%;
            border-radius: 6px;
        }}
        .muscle-card {{
            background-color: {CARD_BG};
            border-radius: 14px;
            padding: 11px 10px;
            text-align: center;
            border: 1px solid rgba(255, 255, 255, 0.08);
            margin-bottom: 8px;
        }}
        .muscle-status-pill {{
            display: inline-block;
            border-radius: 999px;
            padding: 2px 9px;
            font-size: 0.7rem;
            font-weight: 700;
            margin-top: 5px;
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
            border: 1px solid rgba(252, 76, 2, 0.28);
            border-radius: 14px;
            padding: 13px 15px;
            margin-bottom: 8px;
        }}
        .section-title {{
            font-size: 1.08rem;
            font-weight: 800;
            color: #ffffff;
            margin: 14px 0 8px 0;
        }}
        /* --- FLOATING iOS 26 LIQUID GLASS BOTTOM DOCK --- */
        div[data-testid="stTabs"],
        div[data-testid="stTabs"] > div {{
            transform: none !important;
            contain: none !important;
        }}
        div[data-testid="stTabs"] [role="tablist"],
        div[data-testid="stTabs"] div[data-baseweb="tab-list"] {{
            position: fixed !important;
            bottom: 14px !important;
            left: 50% !important;
            transform: translateX(-50%) !important;
            width: min(calc(100vw - 16px), 540px) !important;
            height: auto !important;
            min-height: 54px !important;
            z-index: 9999 !important;
            display: flex !important;
            gap: 2px !important;
            background: rgba(26, 26, 30, 0.68) !important;
            backdrop-filter: blur(28px) saturate(195%) !important;
            -webkit-backdrop-filter: blur(28px) saturate(195%) !important;
            border: 1px solid rgba(255, 255, 255, 0.18) !important;
            border-radius: 36px !important;
            padding: 5px 6px !important;
            box-shadow: 0 20px 44px rgba(0, 0, 0, 0.72), inset 0 1px 1px rgba(255, 255, 255, 0.34) !important;
            justify-content: space-around !important;
            align-items: center !important;
            flex-wrap: nowrap !important;
            overflow: visible !important;
        }}
        div[data-testid="stTabs"] [role="tablist"]::before,
        div[data-testid="stTabs"] div[data-baseweb="tab-list"]::before {{
            content: "";
            position: absolute;
            inset: 0;
            border-radius: 36px;
            border-top: 1px solid rgba(255, 255, 255, 0.28);
            pointer-events: none;
        }}
        div[data-baseweb="tab-highlight"],
        div[data-baseweb="tab-border"],
        div[data-testid="stTabs"] [role="tablist"] > div:not([role="tab"]),
        div[data-testid="stTabs"] button[aria-label*="Scroll"],
        div[data-testid="stTabs"] [data-testid="stTabScrollButton"] {{
            display: none !important;
        }}
        div[data-testid="stTabs"] button[role="tab"],
        button[data-baseweb="tab"] {{
            border-radius: 26px !important;
            padding: 5px 1px !important;
            margin: 0 !important;
            height: auto !important;
            font-weight: 700 !important;
            font-size: 0.60rem !important;
            line-height: 1.15 !important;
            color: #a1a1aa !important;
            text-align: center !important;
            flex: 1 1 0 !important;
            min-width: 0 !important;
            max-width: 16.7% !important;
            overflow: hidden !important;
            background: transparent !important;
            transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1) !important;
        }}
        div[data-testid="stTabs"] button[role="tab"] p,
        button[data-baseweb="tab"] p {{
            font-size: 0.60rem !important;
            line-height: 1.15 !important;
            margin: 0 !important;
            white-space: normal !important;
        }}
        @media (min-width: 600px) {{
            div[data-testid="stTabs"] button[role="tab"],
            div[data-testid="stTabs"] button[role="tab"] p,
            button[data-baseweb="tab"],
            button[data-baseweb="tab"] p {{
                font-size: 0.74rem !important;
            }}
        }}
        div[data-testid="stTabs"] button[role="tab"][aria-selected="true"],
        button[data-baseweb="tab"][aria-selected="true"] {{
            background: rgba(255, 255, 255, 0.14) !important;
            color: {RING_EXERCISE} !important;
            box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.38), 0 4px 12px rgba(0, 0, 0, 0.32) !important;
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


def build_kpi_card_html(
    label: str,
    value: str,
    subtitle: str = "",
    accent: str = STRAVA_ORANGE,
    icon: str = "",
) -> str:
    """Bygg HTML-sträng för ett responsivt KPI-kort."""
    prefix = f"{esc(icon)} " if icon else ""
    sub_html = f'<div class="apple-card-sub">{esc(subtitle)}</div>' if subtitle else ""
    return (
        f'<div class="apple-card" style="border-top: 3px solid {accent};">'
        f'<div class="apple-card-label" style="color:{accent};">{prefix}{esc(label)}</div>'
        f'<div class="apple-card-value">{esc(value)}</div>'
        f'{sub_html}'
        f'</div>'
    )


def render_metric_card(
    label: str,
    value: str,
    subtitle: str = "",
    accent: str = STRAVA_ORANGE,
    icon: str = "",
) -> None:
    """Rendera ett rundat Apple Hälsa / Strava-inspirerat nyckeltalskort."""
    st.markdown(build_kpi_card_html(label, value, subtitle, accent, icon), unsafe_allow_html=True)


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


def compute_hr_zones(df_runs: pd.DataFrame, max_hr: int = 192) -> List[Dict[str, Any]]:
    """Beräkna fördelning i pulszon Z5-Z1 (sekunder & %) från strömmar eller snittpuls."""
    zones = [
        {"zone": "Z5", "min_pct": 0.90, "max_pct": 2.00, "color": "#ef4444", "sec": 0.0},
        {"zone": "Z4", "min_pct": 0.80, "max_pct": 0.90, "color": "#f87171", "sec": 0.0},
        {"zone": "Z3", "min_pct": 0.70, "max_pct": 0.80, "color": "#fb7185", "sec": 0.0},
        {"zone": "Z2", "min_pct": 0.60, "max_pct": 0.70, "color": "#f9a8d4", "sec": 0.0},
        {"zone": "Z1", "min_pct": 0.00, "max_pct": 0.60, "color": "#fbcfe8", "sec": 0.0},
    ]
    for z in zones:
        lo = int(round(max_hr * z["min_pct"]))
        hi = int(round(max_hr * z["max_pct"]))
        if z["zone"] == "Z5":
            z["range"] = f">{lo} bpm"
        elif z["zone"] == "Z1":
            z["range"] = f"<{hi} bpm"
        else:
            z["range"] = f"{lo}–{hi} bpm"

    if df_runs.empty:
        return zones

    for _, run in df_runs.iterrows():
        moving_s = float(safe_int(run.get("moving_time_s"), 0) or 0)
        if moving_s <= 0:
            continue
        streams = parse_json_field(run.get("streams"), {})
        hr_list = streams.get("heartrate") if isinstance(streams, dict) else None
        if isinstance(hr_list, list):
            valid_hrs = [safe_float(v) for v in hr_list if safe_float(v) is not None and safe_float(v) > 30]
        else:
            valid_hrs = []

        if valid_hrs:
            sec_per_pt = moving_s / float(len(valid_hrs))
            for hr_val in valid_hrs:
                pct = hr_val / float(max_hr)
                for z in zones:
                    if z["min_pct"] <= pct < z["max_pct"] or (z["zone"] == "Z5" and pct >= 0.90):
                        z["sec"] += sec_per_pt
                        break
        else:
            avg_hr = safe_float(run.get("average_heartrate"))
            if avg_hr is not None and avg_hr > 40:
                # Uppskatta realistisk fördelning runt snittpulsen när pulsström saknas
                samples = [avg_hr - 10, avg_hr - 5, avg_hr, avg_hr, avg_hr + 4, avg_hr + 8]
                sec_per_pt = moving_s / float(len(samples))
                for hr_val in samples:
                    pct = hr_val / float(max_hr)
                    for z in zones:
                        if z["min_pct"] <= pct < z["max_pct"] or (z["zone"] == "Z5" and pct >= 0.90):
                            z["sec"] += sec_per_pt
                            break

    total_sec = sum(z["sec"] for z in zones)
    for z in zones:
        z["pct"] = int(round((z["sec"] / total_sec) * 100.0)) if total_sec > 0 else 0
    return zones


def render_hr_zones_card(
    df_runs: pd.DataFrame,
    max_hr: int = 192,
    title: str = "💓 Pulszoner (Training Zones)",
    subtitle: str = "",
) -> None:
    """Rendera Strava-inspirerad pulszonsmodul (Z5-Z1)."""
    zones = compute_hr_zones(df_runs, max_hr=max_hr)
    total_sec = sum(z["sec"] for z in zones)
    if total_sec <= 0:
        return

    top_zone = max(zones, key=lambda item: item["sec"])
    max_zone_sec = max(z["sec"] for z in zones) or 1.0

    rows_html: List[str] = []
    for z in zones:
        bar_w = max(4, int(round((z["sec"] / max_zone_sec) * 100.0))) if z["sec"] > 0 else 2
        dur_txt = format_duration(int(round(z["sec"]))) if z["sec"] > 0 else "0s"
        rows_html.append(
            f'<div class="zone-row">'
            f'<span style="font-weight:800; color:#e4e4e7;">{esc(z["zone"])}</span>'
            f'<div class="zone-track"><div class="zone-fill" style="width:{bar_w}%; background:{z["color"]};"></div></div>'
            f'<span style="font-weight:700; color:#ffffff; text-align:right;">{esc(dur_txt)}</span>'
            f'<span style="color:{MUTED_TEXT}; font-size:0.74rem; text-align:right;">{esc(z["range"])}</span>'
            f'</div>'
        )

    sub_line = f'<div style="color:{MUTED_TEXT}; font-size:0.78rem; margin-bottom:12px;">{esc(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="apple-card">
            <div class="apple-card-label" style="color:{STRAVA_ORANGE};">{esc(title)}</div>
            <div style="font-size:1.45rem; font-weight:800; color:#ffffff; margin-bottom:2px;">
                {top_zone["pct"]}% i Zon {esc(top_zone["zone"][1:])}
            </div>
            {sub_line}
            {''.join(rows_html)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def compute_map_zoom(coords: List[Tuple[float, float]]) -> int:
    """Beräkna exakt Leaflet-zoomnivå från GPS-rutten så kartan aldrig hamnar på världsnivå."""
    if len(coords) < 2:
        return 13
    lats = [c[0] for c in coords]
    lons = [c[1] for c in coords]
    span = max(max(lats) - min(lats), max(lons) - min(lons), 0.002)
    zoom = int(round(math.log2(360.0 / span) - 1.3))
    return max(10, min(14, zoom))


def _svg_sparkline(values: List[float], highlight_color: str) -> str:
    """Skapa kompakt inline SVG-stapeldiagram som i Apple Hälsa."""
    if not values:
        return ""
    max_v = max(values) if max(values) > 0 else 1.0
    n = len(values)
    bar_w = 5
    gap = 3
    width = n * (bar_w + gap)
    height = 34
    rects: List[str] = []
    for idx, val in enumerate(values):
        h = max(4, int(round((val / max_v) * (height - 4))))
        y = height - h
        x = idx * (bar_w + gap)
        fill = highlight_color if idx == n - 1 else "#3f3f46"
        rects.append(f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" rx="2" fill="{fill}"/>')
    return f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}">{"".join(rects)}</svg>'


def render_activity_rings_card(
    workouts_df: pd.DataFrame,
    strength_df: pd.DataFrame,
    recovery_df: pd.DataFrame,
) -> None:
    """Rendera Apple Watch Aktivitetsringar (Rörelse, Träning, Steg) i SVG."""
    today = date.today()
    kcal_val = 0.0
    steps_val = 0
    steps_date_str = today.isoformat()
    if not recovery_df.empty and "log_date" in recovery_df.columns:
        rec = recovery_df.copy()
        rec["dt"] = pd.to_datetime(rec["log_date"], errors="coerce")
        rec["st"] = pd.to_numeric(rec.get("steps"), errors="coerce").fillna(0)
        rec_nz = rec[rec["st"] > 0]
        latest = rec_nz.sort_values("dt", ascending=False).iloc[0] if not rec_nz.empty else rec.sort_values("dt", ascending=False).iloc[0]
        steps_val = safe_int(latest.get("steps"), 0) or 0
        kcal_val = safe_float(latest.get("active_calories"), 0.0) or 0.0
        if pd.notna(latest.get("dt")):
            steps_date_str = latest["dt"].strftime("%Y-%m-%d")

    ex_min = 0
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        w = workouts_df.copy()
        w["dt"] = pd.to_datetime(w["start_date"], utc=True, errors="coerce")
        w_day = w[w["dt"].dt.date == today]
        if w_day.empty and not w.empty:
            latest_d = w["dt"].dropna().max()
            if pd.notna(latest_d):
                w_day = w[w["dt"].dt.date == latest_d.date()]
        ex_min += int(round((pd.to_numeric(w_day.get("moving_time_s"), errors="coerce").fillna(0).sum()) / 60.0))
        if kcal_val <= 0:
            kcal_val = float(pd.to_numeric(w_day.get("calories"), errors="coerce").fillna(0).sum())

    if not strength_df.empty and "workout_date" in strength_df.columns:
        s_today = strength_df[pd.to_datetime(strength_df["workout_date"], errors="coerce").dt.date == today]
        if not s_today.empty:
            ex_min += 45

    move_goal, ex_goal, step_goal = 600.0, 45.0, 10000.0
    p_move = min(1.0, kcal_val / move_goal) if kcal_val > 0 else 0.04
    p_ex = min(1.0, ex_min / ex_goal) if ex_min > 0 else 0.04
    p_step = min(1.0, steps_val / step_goal) if steps_val > 0 else 0.04

    r1, r2, r3 = 52, 39, 26
    c1, c2, c3 = 2 * math.pi * r1, 2 * math.pi * r2, 2 * math.pi * r3
    o1, o2, o3 = c1 * (1 - p_move), c2 * (1 - p_ex), c3 * (1 - p_step)

    rings_svg = (
        '<svg width="122" height="122" viewBox="0 0 124 124" style="flex-shrink:0;">'
        f'<circle cx="62" cy="62" r="{r1}" fill="none" stroke="rgba(250,17,79,0.22)" stroke-width="11"/>'
        f'<circle cx="62" cy="62" r="{r1}" fill="none" stroke="{RING_MOVE}" stroke-width="11" stroke-linecap="round" '
        f'stroke-dasharray="{c1:.1f}" stroke-dashoffset="{o1:.1f}" transform="rotate(-90 62 62)"/>'
        f'<circle cx="62" cy="62" r="{r2}" fill="none" stroke="rgba(162,255,0,0.22)" stroke-width="11"/>'
        f'<circle cx="62" cy="62" r="{r2}" fill="none" stroke="{RING_EXERCISE}" stroke-width="11" stroke-linecap="round" '
        f'stroke-dasharray="{c2:.1f}" stroke-dashoffset="{o2:.1f}" transform="rotate(-90 62 62)"/>'
        f'<circle cx="62" cy="62" r="{r3}" fill="none" stroke="rgba(0,240,255,0.22)" stroke-width="11"/>'
        f'<circle cx="62" cy="62" r="{r3}" fill="none" stroke="{RING_STAND}" stroke-width="11" stroke-linecap="round" '
        f'stroke-dasharray="{c3:.1f}" stroke-dashoffset="{o3:.1f}" transform="rotate(-90 62 62)"/>'
        '</svg>'
    )
    html_out = "".join(
        [
            '<div class="rings-box">',
            rings_svg,
            '<div style="flex:1; min-width:0;">',
            f'<div style="font-size:0.74rem; font-weight:700; color:{MUTED_TEXT}; text-transform:uppercase; margin-bottom:4px;">Aktivitetsringar · {esc(steps_date_str)}</div>',
            f'<div style="font-size:0.86rem; color:#d4d4d8;">Rörelse <strong style="color:{RING_MOVE}; font-size:1.05rem;">{int(round(kcal_val))}/{int(move_goal)} KCAL</strong></div>',
            f'<div style="font-size:0.86rem; color:#d4d4d8; margin-top:3px;">Träning <strong style="color:{RING_EXERCISE}; font-size:1.05rem;">{ex_min}/{int(ex_goal)} MIN</strong></div>',
            f'<div style="font-size:0.86rem; color:#d4d4d8; margin-top:3px;">Steg <strong style="color:{RING_STAND}; font-size:1.05rem;">{steps_val:,}/{int(step_goal):,}</strong></div>'.replace(",", " "),
            '</div>',
            '</div>',
        ]
    )
    st.markdown(html_out, unsafe_allow_html=True)


def render_training_load_card(
    workouts_df: pd.DataFrame,
    strength_df: pd.DataFrame,
    recovery_df: pd.DataFrame,
    sleep_df: pd.DataFrame,
) -> None:
    """Rendera Apple Fitness Träningsbelastning (7 d vs 28 d) + Vitalparametrar över natten."""
    st.markdown('<div class="section-title">📊 Träningsbelastning & Vitalparametrar</div>', unsafe_allow_html=True)
    daily_load: Dict[date, float] = defaultdict(float)

    if not workouts_df.empty and "start_date" in workouts_df.columns:
        w = workouts_df.copy()
        w["dt"] = pd.to_datetime(w["start_date"], utc=True, errors="coerce")
        for _, row in w.dropna(subset=["dt"]).iterrows():
            mins = (safe_float(row.get("moving_time_s"), 0.0) or 0.0) / 60.0
            hr = safe_float(row.get("average_heartrate"), 145.0) or 145.0
            factor = max(0.8, min(1.8, hr / 130.0))
            daily_load[row["dt"].date()] += mins * factor

    if not strength_df.empty and "workout_date" in strength_df.columns:
        s = strength_df.copy()
        s["dt"] = pd.to_datetime(s["workout_date"], errors="coerce")
        s = s.dropna(subset=["dt"])
        if not s.empty:
            unique_s = s.assign(
                d=s["dt"].dt.date,
                sn=s.get("session_name", "Pass").fillna("Pass"),
            )[["d", "sn"]].drop_duplicates()
            for _, row in unique_s.iterrows():
                daily_load[row["d"]] += 48.0

    end_d = max(daily_load.keys()) if daily_load else date.today()
    if (date.today() - end_d).days <= 28:
        end_d = date.today()

    dates_seq = [end_d - timedelta(days=i) for i in range(27, -1, -1)]
    loads = [daily_load.get(d, 0.0) for d in dates_seq]
    load_7d = sum(loads[-7:]) / 7.0
    load_28d = sum(loads) / 28.0
    if load_28d > 0.1:
        pct_diff = int(round(((load_7d - load_28d) / load_28d) * 100.0))
    else:
        pct_diff = 0

    if pct_diff >= 20:
        status_label, status_color = "Över", "#ec4899"
    elif pct_diff <= -18:
        status_label, status_color = "Under", "#818cf8"
    else:
        status_label, status_color = "Stadig", APPLE_BLUE

    sign_str = f"+{pct_diff}%" if pct_diff > 0 else f"{pct_diff}%"
    st.markdown(
        "".join(
            [
                '<div class="apple-card" style="padding-bottom:10px;">',
                f'<div style="font-size:1.35rem; font-weight:800; color:{status_color};">{status_label}</div>',
                f'<div style="font-size:0.75rem; font-weight:700; color:{MUTED_TEXT}; letter-spacing:0.03em; margin-top:2px;">',
                f'<span style="color:{status_color};">{sign_str}</span> · BELASTNING ÖVER 7 DAGAR vs. 28 DAGAR (t.o.m. {end_d.strftime("%d %b")})',
                '</div>',
                '</div>',
            ]
        ),
        unsafe_allow_html=True,
    )

    if sum(loads) > 0:
        chart_rows: List[Dict[str, Any]] = []
        for idx, d in enumerate(dates_seq):
            w7 = sum(loads[max(0, idx - 6) : idx + 1]) / float(min(7, idx + 1))
            w28 = sum(loads[: idx + 1]) / float(idx + 1)
            d_lbl = d.strftime("%d %b")
            chart_rows.append({"Datum": d_lbl, "Sort": idx, "Belastning": round(w7, 1), "Serie": "7 dagar"})
            chart_rows.append({"Datum": d_lbl, "Sort": idx, "Belastning": round(w28, 1), "Serie": "28 dagar"})
        tl_df = pd.DataFrame(chart_rows)
        tl_chart = (
            alt.Chart(tl_df)
            .mark_line(point=True, strokeWidth=2.5)
            .encode(
                x=alt.X("Datum:N", sort=list(tl_df["Datum"].unique()), title=""),
                y=alt.Y("Belastning:Q", title="Belastning"),
                color=alt.Color("Serie:N", scale=alt.Scale(domain=["7 dagar", "28 dagar"], range=["#a855f7", "#e4e4e7"])),
                tooltip=["Datum", "Serie", "Belastning"],
            )
        )
        st.altair_chart(style_altair_dark(tl_chart, height=175), use_container_width=True)

    # Vitalparametrar över natten (4 lysande blå prickar som i Apple Fitness)
    vitals_status = "Typiskt"
    if not recovery_df.empty:
        hrv_vals = pd.to_numeric(recovery_df.get("hrv_ms"), errors="coerce").dropna()
        if len(hrv_vals) >= 3 and hrv_vals.iloc[0] < hrv_vals.median() * 0.78:
            vitals_status = "Avvikande"

    st.markdown(
        "".join(
            [
                '<div class="vitals-strip">',
                '<div>',
                f'<div style="font-size:0.78rem; color:{MUTED_TEXT}; font-weight:600;">Vitalparametrar över natten</div>',
                f'<div style="font-size:1.05rem; font-weight:800; color:{APPLE_BLUE};">{vitals_status}</div>',
                '</div>',
                '<div style="text-align:center;">',
                '<div class="vitals-dots"><div class="vital-dot"></div><div class="vital-dot"></div><div class="vital-dot"></div><div class="vital-dot"></div></div>',
                '<div style="font-size:0.72rem; color:#93c5fd; margin-top:4px;">❤️ 🫁 ⚡ 🛌</div>',
                '</div>',
                '</div>',
            ]
        ),
        unsafe_allow_html=True,
    )


def render_four_week_calendar(workouts_df: pd.DataFrame, strength_df: pd.DataFrame) -> None:
    """Rendera Apple Hälsa-inspirerad 4-veckors träningskalender med orangea cirklar."""
    active_dates = set()
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        for dt_v in pd.to_datetime(workouts_df["start_date"], utc=True, errors="coerce").dropna():
            active_dates.add(dt_v.date())
    if not strength_df.empty and "workout_date" in strength_df.columns:
        for dt_v in pd.to_datetime(strength_df["workout_date"], errors="coerce").dropna():
            active_dates.add(dt_v.date())

    today = date.today()
    this_monday = today - timedelta(days=today.weekday())
    start_4w = this_monday - timedelta(days=21)
    days_28 = [start_4w + timedelta(days=i) for i in range(28)]
    active_28 = sum(1 for d in days_28 if d in active_dates)

    day_headers = "".join(f'<div style="font-size:0.7rem; color:{MUTED_TEXT}; font-weight:700;">{n}</div>' for n in ["mån", "tis", "ons", "tors", "fre", "lör", "sön"])
    dots = []
    for d in days_28:
        cls = "cal-28-dot"
        if d in active_dates:
            cls += " cal-28-dot-on"
        if d == today:
            cls += " cal-28-dot-today"
        dots.append(f'<div class="{cls}" title="{d.isoformat()}">{d.day}</div>')

    st.markdown(
        "".join(
            [
                '<div class="apple-card">',
                f'<div style="font-size:0.76rem; font-weight:700; color:{STRAVA_ORANGE};">🔥 Träningspass · Senaste 4 veckorna</div>',
                f'<div style="font-size:0.96rem; font-weight:700; color:#ffffff; margin-top:4px;">Under de senaste 4 veckorna har du tränat {active_28} olika dagar.</div>',
                f'<div class="cal-28-grid">{day_headers}{"".join(dots)}</div>',
                '</div>',
            ]
        ),
        unsafe_allow_html=True,
    )


def render_health_sparkline_cards(recovery_df: pd.DataFrame, sleep_df: pd.DataFrame) -> None:
    """Rendera Apple Hälsa-kort med inbäddade SVG-staplar (Steg, Vilopuls, HRV, Sömn)."""
    st.markdown('<div class="section-title">❤️ Alla hälsodata</div>', unsafe_allow_html=True)
    cards: List[str] = []

    if not recovery_df.empty and "log_date" in recovery_df.columns:
        rec = recovery_df.copy()
        rec["dt"] = pd.to_datetime(rec["log_date"], errors="coerce")
        rec = rec.dropna(subset=["dt"]).sort_values("dt", ascending=True)

        st_series = pd.to_numeric(rec.get("steps"), errors="coerce").fillna(0)
        st_nz = st_series[st_series > 0].tail(10).tolist()
        if st_nz:
            latest_s = int(round(st_nz[-1]))
            cards.append(
                "".join(
                    [
                        '<div class="spark-row">',
                        '<div>',
                        f'<div style="font-size:0.78rem; font-weight:700; color:{STRAVA_ORANGE};">🔥 Steg</div>',
                        f'<div style="font-size:1.45rem; font-weight:800; color:#ffffff;">{latest_s:,} <span style="font-size:0.85rem; color:{MUTED_TEXT}; font-weight:600;">steg</span></div>'.replace(",", " "),
                        '</div>',
                        _svg_sparkline(st_nz, STRAVA_ORANGE),
                        '</div>',
                    ]
                )
            )

        rhr_series = pd.to_numeric(rec.get("resting_hr"), errors="coerce").dropna().tail(10).tolist()
        if rhr_series:
            cards.append(
                "".join(
                    [
                        '<div class="spark-row">',
                        '<div>',
                        f'<div style="font-size:0.78rem; font-weight:700; color:{APPLE_RED};">💗 Vilopuls</div>',
                        f'<div style="font-size:1.45rem; font-weight:800; color:#ffffff;">{int(round(rhr_series[-1]))} <span style="font-size:0.85rem; color:{MUTED_TEXT}; font-weight:600;">slag/min</span></div>',
                        '</div>',
                        _svg_sparkline(rhr_series, APPLE_RED),
                        '</div>',
                    ]
                )
            )

        hrv_series = pd.to_numeric(rec.get("hrv_ms"), errors="coerce").dropna().tail(10).tolist()
        if hrv_series:
            cards.append(
                "".join(
                    [
                        '<div class="spark-row">',
                        '<div>',
                        f'<div style="font-size:0.78rem; font-weight:700; color:{APPLE_BLUE};">⚡ HRV</div>',
                        f'<div style="font-size:1.45rem; font-weight:800; color:#ffffff;">{hrv_series[-1]:.0f} <span style="font-size:0.85rem; color:{MUTED_TEXT}; font-weight:600;">ms</span></div>',
                        '</div>',
                        _svg_sparkline(hrv_series, APPLE_BLUE),
                        '</div>',
                    ]
                )
            )

    if not sleep_df.empty and "sleep_date" in sleep_df.columns:
        slp = sleep_df.copy()
        slp["dt"] = pd.to_datetime(slp["sleep_date"], errors="coerce")
        slp["hrs"] = pd.to_numeric(slp.get("total_hours"), errors="coerce").fillna(0.0)
        slp_v = slp[slp["hrs"] > 0].dropna(subset=["dt"]).sort_values("dt", ascending=True)
        slp_vals = slp_v["hrs"].tail(10).tolist()
        if slp_vals:
            cards.append(
                "".join(
                    [
                        '<div class="spark-row">',
                        '<div>',
                        f'<div style="font-size:0.78rem; font-weight:700; color:{APPLE_PURPLE};">🛌 Sömn</div>',
                        f'<div style="font-size:1.45rem; font-weight:800; color:#ffffff;">{format_hours_hm(slp_vals[-1])}</div>',
                        '</div>',
                        _svg_sparkline(slp_vals, APPLE_PURPLE),
                        '</div>',
                    ]
                )
            )

    if cards:
        st.markdown("".join(cards), unsafe_allow_html=True)


def _upsert_batched(supabase: Client, table: str, rows: List[Dict[str, Any]], on_conflict: str, chunk: int = 40) -> None:
    """Upserta listor i säkra batchar till Supabase."""
    for i in range(0, len(rows), chunk):
        supabase.table(table).upsert(rows[i : i + chunk], on_conflict=on_conflict).execute()


def import_apple_health_zip(zip_bytes: bytes, days_back: int = 365) -> Dict[str, int]:
    """Streama Apple Hälsa export.zip och synka all historik till Supabase utan dubbletter."""
    supabase = init_supabase()
    if supabase is None:
        raise RuntimeError("Supabase är inte konfigurerat i Secrets.")

    cutoff_date = date.today() - timedelta(days=days_back) if days_back > 0 else date(1970, 1, 1)
    cutoff_str = cutoff_date.isoformat()

    steps_by_day_src: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    cal_by_day_src: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    hrv_by_day: Dict[str, List[float]] = defaultdict(list)
    rhr_by_day: Dict[str, List[float]] = defaultdict(list)
    resp_by_day: Dict[str, List[float]] = defaultdict(list)
    sleep_by_day: Dict[str, Dict[str, float]] = defaultdict(lambda: {"deep": 0.0, "rem": 0.0, "core": 0.0, "other": 0.0, "awake": 0.0})
    weight_by_day: Dict[str, float] = {}
    height_by_day: Dict[str, float] = {}
    workouts_parsed: List[Dict[str, Any]] = []
    strength_parsed: List[Dict[str, Any]] = []

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        export_xml_name = next((n for n in names if n.lower().endswith("export.xml")), None)
        if not export_xml_name:
            raise ValueError("Hittade ingen export.xml inuti zip-filen.")

        gpx_index: Dict[str, str] = {}
        for n in names:
            if n.lower().endswith(".gpx"):
                gpx_index[n.lower()] = n
                gpx_index[n.rsplit("/", 1)[-1].lower()] = n

        with zf.open(export_xml_name) as xml_stream:
            context = ET.iterparse(xml_stream, events=("end",))
            for _, elem in context:
                tag = elem.tag.rsplit("}", 1)[-1]
                if tag == "Record":
                    rec_type = elem.attrib.get("type", "")
                    start_raw = elem.attrib.get("startDate", "")
                    end_raw = elem.attrib.get("endDate", "")
                    d_str = start_raw[:10]
                    if len(d_str) == 10 and d_str >= cutoff_str:
                        src = elem.attrib.get("sourceName", "Unknown")
                        val_raw = elem.attrib.get("value", "")
                        if rec_type == "HKQuantityTypeIdentifierStepCount":
                            v = safe_float(val_raw)
                            if v is not None and v > 0:
                                steps_by_day_src[d_str][src] += v
                        elif rec_type == "HKQuantityTypeIdentifierActiveEnergyBurned":
                            v = safe_float(val_raw)
                            if v is not None and v > 0:
                                unit = elem.attrib.get("unit", "kcal").lower()
                                cal_by_day_src[d_str][src] += (v / 4.184) if unit == "kj" else v
                        elif rec_type == "HKQuantityTypeIdentifierHeartRateVariabilitySDNN":
                            v = safe_float(val_raw)
                            if v is not None and v > 0:
                                hrv_by_day[d_str].append(v)
                        elif rec_type == "HKQuantityTypeIdentifierRestingHeartRate":
                            v = safe_float(val_raw)
                            if v is not None and v > 0:
                                rhr_by_day[d_str].append(v)
                        elif rec_type == "HKQuantityTypeIdentifierRespiratoryRate":
                            v = safe_float(val_raw)
                            if v is not None and v > 0:
                                resp_by_day[d_str].append(v)
                        elif rec_type == "HKQuantityTypeIdentifierBodyMass":
                            v = safe_float(val_raw)
                            if v is not None and v > 0:
                                weight_by_day[d_str] = v
                        elif rec_type == "HKQuantityTypeIdentifierHeight":
                            v = safe_float(val_raw)
                            if v is not None and v > 0:
                                height_by_day[d_str] = v * 100.0 if v < 3.0 else v
                        elif rec_type == "HKCategoryTypeIdentifierSleepAnalysis":
                            if "InBed" not in val_raw and len(start_raw) >= 19 and len(end_raw) >= 19:
                                try:
                                    t1 = datetime.strptime(start_raw[:19], "%Y-%m-%d %H:%M:%S")
                                    t2 = datetime.strptime(end_raw[:19], "%Y-%m-%d %H:%M:%S")
                                    hrs = max(0.0, (t2 - t1).total_seconds() / 3600.0)
                                    wake_d = end_raw[:10]
                                    if "AsleepDeep" in val_raw:
                                        sleep_by_day[wake_d]["deep"] += hrs
                                    elif "AsleepREM" in val_raw:
                                        sleep_by_day[wake_d]["rem"] += hrs
                                    elif "AsleepCore" in val_raw:
                                        sleep_by_day[wake_d]["core"] += hrs
                                    elif "Awake" in val_raw:
                                        sleep_by_day[wake_d]["awake"] += hrs
                                    elif "Asleep" in val_raw:
                                        sleep_by_day[wake_d]["other"] += hrs
                                except ValueError:
                                    pass
                    elem.clear()

                elif tag == "Workout":
                    start_raw = elem.attrib.get("startDate", "")
                    d_str = start_raw[:10]
                    if len(d_str) == 10 and d_str >= cutoff_str and len(start_raw) >= 19:
                        act_type = elem.attrib.get("workoutActivityType", "HKWorkoutActivityTypeRunning")
                        dur_val = safe_float(elem.attrib.get("duration"), 0.0) or 0.0
                        dur_unit = elem.attrib.get("durationUnit", "min").lower()
                        dur_min = dur_val / 60.0 if dur_unit == "s" else dur_val
                        dist_val = safe_float(elem.attrib.get("totalDistance"), 0.0) or 0.0
                        dist_unit = elem.attrib.get("totalDistanceUnit", "km").lower()
                        dist_m = dist_val if dist_unit == "m" else dist_val * 1000.0
                        cal_val = safe_float(elem.attrib.get("totalEnergyBurned"), 0.0) or 0.0
                        cal_unit = elem.attrib.get("totalEnergyBurnedUnit", "kcal").lower()
                        if cal_unit == "kj":
                            cal_val = cal_val / 4.184

                        avg_hr = None
                        max_hr = None
                        gpx_path = None
                        for sub in elem.iter():
                            st_tag = sub.tag.rsplit("}", 1)[-1]
                            if st_tag == "WorkoutStatistics":
                                st_t = sub.attrib.get("type", "")
                                if "HeartRate" in st_t:
                                    avg_hr = safe_float(sub.attrib.get("average")) or avg_hr
                                    max_hr = safe_float(sub.attrib.get("maximum")) or max_hr
                                elif "Distance" in st_t and dist_m <= 0:
                                    s_d = safe_float(sub.attrib.get("sum"), 0.0) or 0.0
                                    s_u = sub.attrib.get("unit", "km").lower()
                                    dist_m = s_d if s_u == "m" else s_d * 1000.0
                                elif "ActiveEnergyBurned" in st_t and cal_val <= 0:
                                    s_c = safe_float(sub.attrib.get("sum"), 0.0) or 0.0
                                    s_cu = sub.attrib.get("unit", "kcal").lower()
                                    cal_val = s_c / 4.184 if s_cu == "kj" else s_c
                            elif st_tag == "FileReference":
                                ref_p = (sub.attrib.get("path") or "").lstrip("/").lower()
                                if ref_p in gpx_index:
                                    gpx_path = gpx_index[ref_p]
                                elif ref_p.rsplit("/", 1)[-1] in gpx_index:
                                    gpx_path = gpx_index[ref_p.rsplit("/", 1)[-1]]

                        try:
                            start_dt = datetime.strptime(start_raw[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                        except ValueError:
                            start_dt = datetime.now(timezone.utc)

                        if "Strength" in act_type:
                            hr_txt = f"{int(round(avg_hr))} bpm" if avg_hr else "–"
                            strength_parsed.append(
                                {
                                    "workout_date": d_str,
                                    "session_name": "Traditionell styrketräning",
                                    "muscle_groups": ["Bröst", "Rygg", "Ben/Glutes"],
                                    "exercise": "Styrkepass (Apple Hälsa)",
                                    "sets": 1,
                                    "reps": 1,
                                    "weight_kg": 0,
                                    "notes": f"{int(round(dur_min))} min · Snittpuls {hr_txt}",
                                }
                            )
                        else:
                            nice_map = {
                                "Running": "Utomhuslöpning (Apple Watch)",
                                "Cycling": "Cykling (Apple Watch)",
                                "Walking": "Promenad (Apple Watch)",
                                "Badminton": "Badminton (Apple Watch)",
                                "StairClimbing": "Trappmaskin (Apple Watch)",
                            }
                            short_t = act_type.replace("HKWorkoutActivityType", "")
                            nice_name = nice_map.get(short_t, f"{short_t} (Apple Watch)")
                            sport_t = "Ride" if "Cycl" in short_t else "Run"

                            if gpx_path:
                                try:
                                    gpx_rec = parse_gpx_workout(zf.read(gpx_path), nice_name)
                                    gpx_rec["name"] = nice_name
                                    gpx_rec["sport_type"] = sport_t
                                    gpx_rec["strava_id"] = int(start_dt.timestamp())
                                    gpx_rec["start_date"] = start_dt.isoformat()
                                    if avg_hr and not gpx_rec.get("average_heartrate"):
                                        gpx_rec["average_heartrate"] = round(avg_hr, 1)
                                    if max_hr and not gpx_rec.get("max_heartrate"):
                                        gpx_rec["max_heartrate"] = round(max_hr, 1)
                                    if cal_val > 0:
                                        gpx_rec["calories"] = round(cal_val)
                                    workouts_parsed.append(gpx_rec)
                                    elem.clear()
                                    continue
                                except Exception:
                                    pass

                            moving_s = max(1, int(round(dur_min * 60.0)))
                            avg_spd = round(dist_m / float(moving_s), 4) if dist_m > 0 else None
                            workouts_parsed.append(
                                {
                                    "strava_id": int(start_dt.timestamp()),
                                    "name": nice_name,
                                    "sport_type": sport_t,
                                    "start_date": start_dt.isoformat(),
                                    "distance_m": round(dist_m, 1),
                                    "moving_time_s": moving_s,
                                    "elapsed_time_s": moving_s,
                                    "total_elevation_gain": 0.0,
                                    "average_speed": avg_spd,
                                    "gap_speed": avg_spd,
                                    "calories": round(cal_val) if cal_val > 0 else None,
                                    "average_heartrate": round(avg_hr, 1) if avg_hr else None,
                                    "max_heartrate": round(max_hr, 1) if max_hr else None,
                                    "updated_at": datetime.now(timezone.utc).isoformat(),
                                }
                            )
                    elem.clear()

    # Bygg och spara recovery-rader (undvik dubbelräkning genom att välja Apple Watch eller maxkälla per dag)
    all_rec_dates = set(steps_by_day_src.keys()) | set(cal_by_day_src.keys()) | set(hrv_by_day.keys()) | set(rhr_by_day.keys())
    rec_rows: List[Dict[str, Any]] = []
    for d_str in sorted(all_rec_dates):
        src_steps = steps_by_day_src.get(d_str, {})
        watch_s = [v for k, v in src_steps.items() if "watch" in k.lower()]
        day_steps = int(round(max(watch_s) if watch_s else (max(src_steps.values()) if src_steps else 0)))

        src_cal = cal_by_day_src.get(d_str, {})
        watch_c = [v for k, v in src_cal.items() if "watch" in k.lower()]
        day_cal = round(max(watch_c) if watch_c else (max(src_cal.values()) if src_cal else 0.0), 1)

        day_hrv = round(sum(hrv_by_day[d_str]) / len(hrv_by_day[d_str]), 1) if hrv_by_day[d_str] else None
        day_rhr = round(sum(rhr_by_day[d_str]) / len(rhr_by_day[d_str]), 1) if rhr_by_day[d_str] else None
        idx_val = None
        if day_hrv is not None or day_rhr is not None:
            idx_val = max(20, min(100, int(round(65.0 + ((day_hrv - 55.0) * 0.6 if day_hrv else 0.0) + ((52.0 - day_rhr) * 1.2 if day_rhr else 0.0)))))

        rec_rows.append(
            {
                "log_date": d_str,
                "steps": day_steps,
                "active_calories": day_cal,
                "hrv_ms": day_hrv,
                "resting_hr": day_rhr,
                "recovery_index": idx_val,
                "source": "apple_health_export",
            }
        )
    if rec_rows:
        _upsert_batched(supabase, "recovery", rec_rows, on_conflict="log_date")

    # Bygg och spara sömnrader
    sleep_rows: List[Dict[str, Any]] = []
    for d_str, stg in sorted(sleep_by_day.items()):
        tot = stg["deep"] + stg["rem"] + stg["core"] + stg["other"]
        if tot <= 0.2:
            continue
        core_tot = stg["core"] + stg["other"]
        sc = max(0, min(100, int(round((tot / 8.0) * 100.0))))
        rhr = round(sum(rhr_by_day[d_str]) / len(rhr_by_day[d_str]), 1) if rhr_by_day.get(d_str) else None
        resp = round(sum(resp_by_day[d_str]) / len(resp_by_day[d_str]), 1) if resp_by_day.get(d_str) else None
        sleep_rows.append(
            {
                "sleep_date": d_str,
                "total_hours": round(tot, 2),
                "deep_hours": round(stg["deep"], 2),
                "rem_hours": round(stg["rem"], 2),
                "core_hours": round(core_tot, 2),
                "awake_hours": round(stg["awake"], 2),
                "sleep_score": sc,
                "resting_hr": rhr,
                "respiratory_rate": resp,
                "source": "apple_health_export",
            }
        )
    if sleep_rows:
        _upsert_batched(supabase, "sleep", sleep_rows, on_conflict="sleep_date")

    # Kroppsdata
    body_rows: List[Dict[str, Any]] = []
    for d_str in sorted(set(weight_by_day.keys()) | set(height_by_day.keys())):
        body_rows.append(
            {
                "measured_date": d_str,
                "weight_kg": round(weight_by_day[d_str], 1) if d_str in weight_by_day else None,
                "height_cm": round(height_by_day[d_str], 0) if d_str in height_by_day else None,
            }
        )
    if body_rows:
        _upsert_batched(supabase, "body", body_rows, on_conflict="measured_date")

    # Konditionspass & Styrkepass
    if workouts_parsed:
        _upsert_batched(supabase, "workouts", workouts_parsed, on_conflict="strava_id", chunk=25)

    inserted_str = 0
    if strength_parsed:
        existing_s = supabase.table("strength_logs").select("workout_date, session_name").execute().data or []
        seen_s = {(str(r.get("workout_date")), str(r.get("session_name"))) for r in existing_s}
        new_s = [r for r in strength_parsed if (r["workout_date"], r["session_name"]) not in seen_s]
        if new_s:
            for i in range(0, len(new_s), 40):
                supabase.table("strength_logs").insert(new_s[i : i + 40]).execute()
            inserted_str = len(new_s)

    return {
        "recovery": len(rec_rows),
        "sleep": len(sleep_rows),
        "workouts": len(workouts_parsed),
        "strength": inserted_str,
        "body": len(body_rows),
    }


def render_apple_health_zip_importer(key_suffix: str = "main", expanded: bool = False) -> None:
    """Rendera uploader för Apple Hälsa export.zip för att få in all gammal historik."""
    with st.expander("📦 Importera ALL historik från Apple Hälsa (export.zip)", expanded=expanded):
        st.caption(
            "På iPhone: Öppna **Apple Hälsa** → tryck på din **profilbild (HK)** → scrolla längst ner → "
            "**Exportera all hälsodata** → ladda upp `export.zip` här så läses all historik in automatiskt!"
        )
        c1, c2 = st.columns([2, 1])
        with c1:
            zip_file = st.file_uploader(
                "Välj export.zip från Apple Hälsa",
                type=["zip"],
                key=f"ah_zip_{key_suffix}",
            )
        with c2:
            days_choice = st.selectbox(
                "Hur långt bakåt?",
                options=[90, 180, 365, 0],
                index=2,
                format_func=lambda d: "Alla år" if d == 0 else f"Senaste {d} dagarna",
                key=f"ah_days_{key_suffix}",
            )

        if st.button("Läs in all historik till Supabase", type="primary", disabled=zip_file is None, key=f"ah_btn_{key_suffix}"):
            with st.spinner("Packar upp export.xml och synkar steg, sömn, vilopuls, HRV och pass..."):
                try:
                    stats = import_apple_health_zip(zip_file.getvalue(), days_back=int(days_choice))
                    clear_data_cache()
                    st.success(
                        f"Klart! Synkade {stats['recovery']} dagars steg/HRV, {stats['sleep']} sömnnätter, "
                        f"{stats['workouts']} träningspass och {stats['strength']} styrkepass."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Kunde inte läsa export.zip: {exc}")


# =============================================================================
# Flik 1: ❤️ Översikt (Apple Hälsa / Apple Fitness + Strava)
# =============================================================================
def render_overview_tab(
    workouts_df: pd.DataFrame,
    strength_df: pd.DataFrame,
    sleep_df: pd.DataFrame,
    recovery_df: pd.DataFrame,
    goals_df: Optional[pd.DataFrame] = None,
) -> None:
    """Rendera Flik 1: Mobilanpassad översikt i iOS Apple Hälsa & Apple Fitness-stil."""
    today = date.today()
    week_start_date = today - timedelta(days=today.weekday())
    render_apple_health_zip_importer(key_suffix="overview", expanded=False)
    render_activity_rings_card(workouts_df, strength_df, recovery_df)
    render_training_load_card(workouts_df, strength_df, recovery_df, sleep_df)
    render_four_week_calendar(workouts_df, strength_df)
    active_dates = set()
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        for dt_val in pd.to_datetime(workouts_df["start_date"], utc=True, errors="coerce").dropna():
            active_dates.add(dt_val.date())
    if not strength_df.empty and "workout_date" in strength_df.columns:
        for dt_val in pd.to_datetime(strength_df["workout_date"], errors="coerce").dropna():
            active_dates.add(dt_val.date())

    # 1. Veckoremsa (Mån - Sön) i Strava iOS-stil
    week_start_date = today - timedelta(days=today.weekday())
    day_names = ["Mån", "Tis", "Ons", "Tor", "Fre", "Lör", "Sön"]
    strip_cells: List[str] = []
    for i in range(7):
        d_cur = week_start_date + timedelta(days=i)
        is_active = d_cur in active_dates
        is_today = d_cur == today
        cls = "day-pill"
        if is_active:
            cls += " day-pill-active"
        elif is_today:
            cls += " day-pill-today"
        mark = "🔥" if is_active else str(d_cur.day)
        strip_cells.append(
            f'<div class="{cls}">'
            f'<span style="font-size:0.68rem; opacity:0.85;">{day_names[i]}</span>'
            f'<span style="font-size:0.88rem; margin-top:2px;">{mark}</span>'
            f'</div>'
        )
    st.markdown(f'<div class="day-strip">{"".join(strip_cells)}</div>', unsafe_allow_html=True)

    # 2. Aktivt Fokusmål (segmenterad progressbar som i Strava iOS)
    if goals_df is not None and not goals_df.empty and "status" in goals_df.columns:
        active_goals = goals_df[goals_df["status"] == "Aktiv"]
        if not active_goals.empty:
            fg = active_goals.iloc[0]
            pct = max(0, min(100, safe_int(fg.get("progress_pct"), 0) or 0))
            filled_segs = int(round((pct / 100.0) * 16))
            segs_html = "".join(
                f'<div class="{"focus-seg-on" if k < filled_segs else "focus-seg-off"}"></div>'
                for k in range(16)
            )
            t_date_raw = pd.to_datetime(fg.get("target_date"), errors="coerce")
            countdown = ""
            t_date_str = ""
            if pd.notna(t_date_raw):
                days_left = (t_date_raw.date() - today).days
                t_date_str = t_date_raw.strftime("%Y-%m-%d")
                if days_left >= 14:
                    countdown = f"{days_left // 7} veckor kvar"
                elif days_left >= 0:
                    countdown = f"{days_left} dagar kvar"
                else:
                    countdown = "Måldatum passerat"
            st.markdown(
                f"""
                <div class="focus-card">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <span class="strava-badge">DITT FOKUS · {esc(fg.get("category"))}</span>
                        <span style="font-weight:800; color:{APPLE_GREEN}; font-size:0.9rem;">{pct}%</span>
                    </div>
                    <div style="font-size:1.15rem; font-weight:800; color:#ffffff; margin-top:8px;">
                        {esc(fg.get("title"))} ({esc(fg.get("target_value"))})
                    </div>
                    <div class="focus-segments">{segs_html}</div>
                    <div style="display:flex; justify-content:space-between; font-size:0.76rem; color:{MUTED_TEXT};">
                        <span>{esc(countdown or "Pågående mål")}</span>
                        <span>{esc(t_date_str)}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # 3. Fastnålat idag (2x2 på iPhone, 4x1 på desktop)
    st.markdown('<div class="section-title">📌 Fastnålat idag</div>', unsafe_allow_html=True)
    today_steps = "–"
    steps_sub = "Ingen stegdata ännu"
    if not recovery_df.empty:
        rec_sorted = recovery_df.copy()
        rec_sorted["log_date_dt"] = pd.to_datetime(rec_sorted["log_date"], errors="coerce")
        rec_sorted["steps_num"] = pd.to_numeric(rec_sorted.get("steps"), errors="coerce").fillna(0)
        steps_nonzero = rec_sorted[rec_sorted["steps_num"] > 0]
        target_rec = (
            steps_nonzero.sort_values("log_date_dt", ascending=False).iloc[0]
            if not steps_nonzero.empty
            else rec_sorted.sort_values("log_date_dt", ascending=False).iloc[0]
        )
        steps_num = safe_int(target_rec.get("steps"))
        if steps_num is not None:
            today_steps = f"{steps_num:,}".replace(",", " ")
        rec_dt = target_rec.get("log_date_dt")
        if pd.notna(rec_dt):
            steps_sub = f"Synkad: {rec_dt.strftime('%Y-%m-%d')}"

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
            sleep_sub = f"Senaste: {format_hours_hm(hrs)}"

    streak_weeks = compute_training_streak_weeks(workouts_df, strength_df)
    pinned_html = "".join(
        [
            build_kpi_card_html("Dagens Steg", today_steps, steps_sub, accent=APPLE_BLUE, icon="👟"),
            build_kpi_card_html("Sömnpoäng", sleep_score_str, sleep_sub, accent=APPLE_PURPLE, icon="🛌"),
            build_kpi_card_html("Återhämtning", recovery_val, recovery_sub, accent=APPLE_GREEN, icon="🔋"),
            build_kpi_card_html("Träningssvit", f"{streak_weeks} veckor", "I rad med pass", accent=STRAVA_ORANGE, icon="🔥"),
        ]
    )
    st.markdown(f'<div class="kpi-grid-2">{pinned_html}</div>', unsafe_allow_html=True)

    # 4. Denna vecka + 12-veckorsgraf (Strava iPhone "This week / Past 12 weeks")
    st.markdown('<div class="section-title">📈 Denna vecka & 12-veckorstrend</div>', unsafe_allow_html=True)
    week_start_ts = pd.Timestamp(week_start_date, tz="UTC")
    week_runs = 0
    week_run_km = 0.0
    week_run_sec = 0
    week_elev_m = 0.0
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        w_df = workouts_df.copy()
        w_df["dt"] = pd.to_datetime(w_df["start_date"], utc=True, errors="coerce")
        this_week_w = w_df[w_df["dt"] >= week_start_ts]
        week_runs = len(this_week_w)
        week_run_km = float(this_week_w.get("distance_m", pd.Series(dtype=float)).fillna(0).sum()) / 1000.0
        week_run_sec = int(this_week_w.get("moving_time_s", pd.Series(dtype=int)).fillna(0).sum())
        week_elev_m = float(this_week_w.get("total_elevation_gain", pd.Series(dtype=float)).fillna(0).sum())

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

    total_week_sec = week_run_sec + week_strength_sessions * 45 * 60
    total_logged_runs = len(workouts_df) if not workouts_df.empty else 0
    week_grid_html = "".join(
        [
            build_kpi_card_html("Distans", f"{week_run_km:.1f} km", f"{week_runs} löp / {total_logged_runs} tot", accent=STRAVA_ORANGE),
            build_kpi_card_html("Tid", format_duration(total_week_sec) if total_week_sec > 0 else "0:00", f"{week_strength_sessions} styrkepass", accent=APPLE_RED),
            build_kpi_card_html("Höjdökning", f"{week_elev_m:.0f} m", "Denna vecka", accent=APPLE_GREEN),
        ]
    )
    st.markdown(f'<div class="kpi-grid-3">{week_grid_html}</div>', unsafe_allow_html=True)

    # 12-veckors orange area+linjediagram (inspirerat av Strava Progress)
    trend_rows: List[Dict[str, Any]] = []
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        w_tmp = workouts_df.copy()
        w_tmp["dt"] = pd.to_datetime(w_tmp["start_date"], utc=True, errors="coerce").dt.tz_localize(None)
        w_tmp = w_tmp.dropna(subset=["dt"])
        for _, row in w_tmp.iterrows():
            mins = (safe_float(row.get("moving_time_s"), 0.0) or 0.0) / 60.0
            trend_rows.append({"dt": row["dt"], "minuter": mins})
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
                trend_rows.append({"dt": pd.Timestamp(row["d"]), "minuter": 45.0})

    if trend_rows:
        t_df = pd.DataFrame(trend_rows)
        t_df["sort_dt"] = t_df["dt"].dt.to_period("W-SUN").apply(lambda p: p.start_time)
        t_df["Vecka"] = t_df["sort_dt"].dt.strftime("%d %b")
        grouped_12 = (
            t_df.groupby(["sort_dt", "Vecka"], as_index=False)["minuter"]
            .sum()
            .sort_values("sort_dt")
            .tail(12)
        )
        base_12 = alt.Chart(grouped_12).encode(
            x=alt.X("Vecka:N", sort=list(grouped_12["Vecka"]), title="Senaste veckorna"),
            y=alt.Y("minuter:Q", title="Träning (min)"),
            tooltip=["Vecka", alt.Tooltip("minuter:Q", format=".0f", title="Minuter")],
        )
        area_12 = base_12.mark_area(color=STRAVA_ORANGE, opacity=0.22)
        line_12 = base_12.mark_line(color=STRAVA_ORANGE, strokeWidth=2.5)
        pts_12 = base_12.mark_point(filled=True, fill="#141417", stroke=STRAVA_ORANGE, strokeWidth=2, size=65)
        st.altair_chart(style_altair_dark(area_12 + line_12 + pts_12, height=210), use_container_width=True)

    # 5. Streak-flamma + Månadens aktivitetsprickar & Stegdiagram
    col_streak, col_steps = st.columns([1, 1.2])
    with col_streak:
        days_in_month = calendar.monthrange(today.year, today.month)[1]
        dots_html = "".join(
            f'<div class="{"dot-cell dot-cell-on" if date(today.year, today.month, d_num) in active_dates else "dot-cell"}" '
            f'title="{today.year}-{today.month:02d}-{d_num:02d}"></div>'
            for d_num in range(1, days_in_month + 1)
        )
        flame_svg = (
            '<svg width="46" height="54" viewBox="0 0 46 54" fill="none" xmlns="http://www.w3.org/2000/svg">'
            '<path d="M24 3C24 3 38 14 38 29C38 39.5 31.3 48 23 48C14.7 48 8 39.5 8 29C8 21 12 15 16 11'
            'C16 17 19 20 22 20C19 13 24 3 24 3Z" fill="#fc4c02"/>'
            '<path d="M23 23C23 23 30 29 30 36C30 41 26.9 45 23 45C19.1 45 16 41 16 36C16 31 19 27 23 23Z" fill="#ff9a5a"/>'
            '</svg>'
        )
        st.markdown(
            f"""
            <div class="streak-box">
                <div style="text-align:center;">
                    {flame_svg}
                    <div style="font-size:1.75rem; font-weight:900; color:#ffffff; line-height:1;">{streak_weeks}</div>
                    <div style="font-size:0.78rem; color:{MUTED_TEXT}; font-weight:700; margin-top:2px;">Veckors svit</div>
                </div>
                <div>
                    <div style="font-size:0.75rem; font-weight:700; color:{MUTED_TEXT}; text-transform:uppercase; margin-bottom:8px;">
                        Denna månad ({today.strftime('%b %Y')})
                    </div>
                    <div class="dot-grid">{dots_html}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_steps:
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
                        x=alt.X("Vecka:N", sort=list(weekly_steps["Vecka"]), title="Steg / vecka"),
                        y=alt.Y("steps:Q", title="Snitt steg/dag"),
                        tooltip=["Vecka", alt.Tooltip("steps:Q", format=",.0f", title="Steg/dag")],
                    )
                )
                st.altair_chart(style_altair_dark(bar_steps, height=185), use_container_width=True)

    # 6. Senaste Aktiviteter (Strava iPhone-flöde)
    feed_items: List[Dict[str, Any]] = []
    if not workouts_df.empty and "start_date" in workouts_df.columns:
        for _, r in workouts_df.head(6).iterrows():
            dt_v = pd.to_datetime(r.get("start_date"), utc=True, errors="coerce")
            if pd.isna(dt_v):
                continue
            km = (safe_float(r.get("distance_m"), 0.0) or 0.0) / 1000.0
            sport = str(r.get("sport_type") or "Run")
            icon = "🚴" if "ride" in sport.lower() else "🏃"
            feed_items.append(
                {
                    "dt": dt_v.date(),
                    "icon": icon,
                    "title": r.get("name") or "Löppass",
                    "sub": f"{dt_v.strftime('%Y-%m-%d')} · {format_duration(r.get('moving_time_s'))}",
                    "metric": f"{km:.2f} km",
                }
            )
    if not strength_df.empty and "workout_date" in strength_df.columns:
        s_grp = strength_df.copy()
        s_grp["dt"] = pd.to_datetime(s_grp["workout_date"], errors="coerce")
        s_grp = s_grp.dropna(subset=["dt"])
        for (d_val, s_name), grp in s_grp.groupby([s_grp["dt"].dt.date, s_grp["session_name"].fillna("Styrka")]):
            tot_sets = int(pd.to_numeric(grp.get("sets"), errors="coerce").fillna(0).sum())
            feed_items.append(
                {
                    "dt": d_val,
                    "icon": "💪",
                    "title": s_name,
                    "sub": f"{d_val.isoformat()} · {len(grp)} övningar",
                    "metric": f"{tot_sets} set",
                }
            )

    if feed_items:
        st.markdown('<div class="section-title">⚡ Senaste träningspass</div>', unsafe_allow_html=True)
        feed_items.sort(key=lambda x: x["dt"], reverse=True)
        for item in feed_items[:5]:
            st.markdown(
                f"""
                <div class="activity-row">
                    <div style="display:flex; align-items:center; gap:12px;">
                        <div class="activity-icon">{item["icon"]}</div>
                        <div>
                            <div style="font-weight:700; color:#ffffff; font-size:0.95rem;">{esc(item["title"])}</div>
                            <div style="font-size:0.76rem; color:{MUTED_TEXT};">{esc(item["sub"])}</div>
                        </div>
                    </div>
                    <div style="font-weight:800; color:{STRAVA_ORANGE}; font-size:1.02rem; white-space:nowrap;">
                        {esc(item["metric"])}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    render_health_sparkline_cards(recovery_df, sleep_df)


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

    # 10 Apple Fitness / Strava-mätvärden i responsivt 2x5 (iPhone) / 5x2 (Desktop) rutnät
    kpi_cards_html = "".join(
        [
            build_kpi_card_html("Distans", f"{dist_km:.2f} km", accent=RING_STAND),
            build_kpi_card_html("Träningstid", format_duration(moving_s), accent=APPLE_YELLOW),
            build_kpi_card_html("Snittempo", format_pace(avg_speed), accent=RING_STAND),
            build_kpi_card_html("GAP-tempo", format_pace(gap_speed), "Grade Adjusted", accent=APPLE_BLUE),
            build_kpi_card_html("Höjdökning", f"{elev:.0f} m", accent=RING_EXERCISE),
            build_kpi_card_html("Kalorier", f"{calories} kcal" if calories is not None else "–", accent=RING_MOVE),
            build_kpi_card_html("Snittpuls", f"{avg_hr} bpm" if avg_hr is not None else "–", accent=APPLE_RED),
            build_kpi_card_html("Maxpuls", f"{max_hr} bpm" if max_hr is not None else "–", accent=APPLE_RED),
            build_kpi_card_html("Snittkraft", f"{avg_watts} W" if avg_watts is not None else "–", accent=RING_EXERCISE),
            build_kpi_card_html("Ansträngning", f"{suffer}" if suffer is not None else "–", "Relativ belastning", accent=STRAVA_ORANGE),
        ]
    )
    st.markdown(f'<div class="kpi-grid-5">{kpi_cards_html}</div>', unsafe_allow_html=True)

    # Karta + Deltider
    col_map, col_splits = st.columns([1.25, 1])

    with col_map:
        st.markdown('<div class="section-title">🗺️ GPS-rutt</div>', unsafe_allow_html=True)
        map_style = st.radio(
            "Kartstil",
            options=["Mörk", "Topografisk", "Satellit"],
            horizontal=True,
            key=f"map_style_{selected_idx}",
        )
        tile_map = {
            "Mörk": (
                "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                "OpenStreetMap",
            ),
            "Topografisk": (
                "https://tile.opentopomap.org/{z}/{x}/{y}.png",
                "OpenTopoMap",
            ),
            "Satellit": (
                "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                "Esri World Imagery",
            ),
        }
        tile_url, tile_attr = tile_map[map_style]

        encoded_poly = run.get("summary_polyline") or ""
        coords: List[Tuple[float, float]] = []
        if isinstance(encoded_poly, str) and encoded_poly.strip():
            try:
                coords = polyline.decode(encoded_poly.strip())
            except Exception:
                coords = []

        if len(coords) >= 2:
            lats = [c[0] for c in coords]
            lons = [c[1] for c in coords]
            center_loc = [(min(lats) + max(lats)) / 2.0, (min(lons) + max(lons)) / 2.0]
            zoom_lvl = compute_map_zoom(coords)
            fmap = folium.Map(
                location=center_loc,
                zoom_start=zoom_lvl,
                tiles=tile_url,
                attr=tile_attr,
                control_scale=True,
            )
            if map_style == "Mörk":
                fmap.get_root().header.add_child(
                    folium.Element(
                        "<style>.leaflet-tile-pane { filter: invert(100%) hue-rotate(180deg) brightness(92%) contrast(95%) grayscale(35%); }</style>"
                    )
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
            fmap.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(20, 20), max_zoom=14)
            st_folium(
                fmap,
                use_container_width=True,
                height=360,
                returned_objects=[],
                key=f"run_map_{run.get('strava_id', selected_idx)}_{map_style}",
            )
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

    # Pulszoner för valt pass
    pass_max_hr = max_hr if (max_hr is not None and max_hr > 140) else 192
    render_hr_zones_card(
        df.iloc[[selected_idx]],
        max_hr=pass_max_hr,
        title="💓 Pulszoner i passet",
        subtitle=f"Baserat på maxpuls {pass_max_hr} bpm",
    )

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


def render_anatomical_muscle_svg(recovery_map: Dict[str, Dict[str, Any]]) -> None:
    """Rendera anatomisk muskelkarta (framsida & baksida) som i Strava Styrka."""
    c_brost = recovery_map["Bröst"]["color"]
    c_axlar = recovery_map["Axlar"]["color"]
    c_triceps = recovery_map["Triceps"]["color"]
    c_rygg = recovery_map["Rygg"]["color"]
    c_biceps = recovery_map["Biceps"]["color"]
    c_ben = recovery_map["Ben/Glutes"]["color"]
    c_core = recovery_map["Core"]["color"]

    svg_parts = [
        '<div class="apple-card" style="text-align:center; padding: 16px 12px;">',
        f'<div style="display:flex; justify-content:center; gap:14px; font-size:0.74rem; color:{MUTED_TEXT}; margin-bottom:10px;">',
        f'<span><span style="color:{APPLE_GREEN};">●</span> Redo</span>',
        f'<span><span style="color:{APPLE_YELLOW};">●</span> Återhämtar sig</span>',
        f'<span><span style="color:{APPLE_RED};">●</span> Behöver vila</span>',
        '</div>',
        '<svg viewBox="0 0 360 315" style="width:100%; max-width:390px; height:auto;">',
        '<text x="85" y="16" text-anchor="middle" fill="#a1a1aa" font-size="11" font-weight="700">FRAMSIDA</text>',
        '<circle cx="85" cy="40" r="16" fill="#232329" stroke="#3f3f46" stroke-width="1.5"/>',
        '<path d="M55 62 L115 62 L126 105 L112 108 L108 165 L62 165 L58 108 L44 105 Z" fill="#1e1e24" stroke="#3f3f46" stroke-width="1.2"/>',
        f'<ellipse cx="47" cy="74" rx="11" ry="13" fill="{c_axlar}" fill-opacity="0.72" stroke="{c_axlar}" stroke-width="1.2"/>',
        f'<ellipse cx="123" cy="74" rx="11" ry="13" fill="{c_axlar}" fill-opacity="0.72" stroke="{c_axlar}" stroke-width="1.2"/>',
        f'<path d="M58 68 L83 71 L83 96 L60 93 Z" fill="{c_brost}" fill-opacity="0.75" stroke="{c_brost}" stroke-width="1.2"/>',
        f'<path d="M112 68 L87 71 L87 96 L110 93 Z" fill="{c_brost}" fill-opacity="0.75" stroke="{c_brost}" stroke-width="1.2"/>',
        f'<rect x="36" y="89" width="12" height="36" rx="6" fill="{c_biceps}" fill-opacity="0.72" stroke="{c_biceps}" stroke-width="1.2"/>',
        f'<rect x="122" y="89" width="12" height="36" rx="6" fill="{c_biceps}" fill-opacity="0.72" stroke="{c_biceps}" stroke-width="1.2"/>',
        '<rect x="33" y="128" width="10" height="34" rx="5" fill="#232329" stroke="#3f3f46" stroke-width="1"/>',
        '<rect x="127" y="128" width="10" height="34" rx="5" fill="#232329" stroke="#3f3f46" stroke-width="1"/>',
        f'<rect x="69" y="100" width="32" height="54" rx="6" fill="{c_core}" fill-opacity="0.72" stroke="{c_core}" stroke-width="1.2"/>',
        '<line x1="85" y1="102" x2="85" y2="152" stroke="#141417" stroke-width="1.5"/>',
        '<line x1="71" y1="118" x2="99" y2="118" stroke="#141417" stroke-width="1.5"/>',
        '<line x1="71" y1="135" x2="99" y2="135" stroke="#141417" stroke-width="1.5"/>',
        f'<path d="M62 167 L83 167 L81 236 L63 236 Z" fill="{c_ben}" fill-opacity="0.72" stroke="{c_ben}" stroke-width="1.2"/>',
        f'<path d="M87 167 L108 167 L107 236 L89 236 Z" fill="{c_ben}" fill-opacity="0.72" stroke="{c_ben}" stroke-width="1.2"/>',
        f'<rect x="64" y="241" width="15" height="54" rx="6" fill="{c_ben}" fill-opacity="0.45" stroke="{c_ben}" stroke-width="1"/>',
        f'<rect x="91" y="241" width="15" height="54" rx="6" fill="{c_ben}" fill-opacity="0.45" stroke="{c_ben}" stroke-width="1"/>',
        '<text x="275" y="16" text-anchor="middle" fill="#a1a1aa" font-size="11" font-weight="700">BAKSIDA</text>',
        '<circle cx="275" cy="40" r="16" fill="#232329" stroke="#3f3f46" stroke-width="1.5"/>',
        '<path d="M245 62 L305 62 L316 105 L302 108 L298 165 L252 165 L248 108 L234 105 Z" fill="#1e1e24" stroke="#3f3f46" stroke-width="1.2"/>',
        f'<ellipse cx="237" cy="74" rx="11" ry="13" fill="{c_axlar}" fill-opacity="0.72" stroke="{c_axlar}" stroke-width="1.2"/>',
        f'<ellipse cx="313" cy="74" rx="11" ry="13" fill="{c_axlar}" fill-opacity="0.72" stroke="{c_axlar}" stroke-width="1.2"/>',
        f'<path d="M255 62 L295 62 L301 116 L275 138 L249 116 Z" fill="{c_rygg}" fill-opacity="0.76" stroke="{c_rygg}" stroke-width="1.2"/>',
        f'<rect x="226" y="89" width="12" height="36" rx="6" fill="{c_triceps}" fill-opacity="0.72" stroke="{c_triceps}" stroke-width="1.2"/>',
        f'<rect x="312" y="89" width="12" height="36" rx="6" fill="{c_triceps}" fill-opacity="0.72" stroke="{c_triceps}" stroke-width="1.2"/>',
        '<rect x="223" y="128" width="10" height="34" rx="5" fill="#232329" stroke="#3f3f46" stroke-width="1"/>',
        '<rect x="317" y="128" width="10" height="34" rx="5" fill="#232329" stroke="#3f3f46" stroke-width="1"/>',
        f'<path d="M252 155 L298 155 L298 192 L252 192 Z" fill="{c_ben}" fill-opacity="0.78" stroke="{c_ben}" stroke-width="1.2"/>',
        f'<path d="M253 195 L273 195 L271 236 L255 236 Z" fill="{c_ben}" fill-opacity="0.65" stroke="{c_ben}" stroke-width="1.2"/>',
        f'<path d="M277 195 L297 195 L295 236 L279 236 Z" fill="{c_ben}" fill-opacity="0.65" stroke="{c_ben}" stroke-width="1.2"/>',
        f'<rect x="255" y="241" width="15" height="54" rx="6" fill="{c_ben}" fill-opacity="0.45" stroke="{c_ben}" stroke-width="1"/>',
        f'<rect x="280" y="241" width="15" height="54" rx="6" fill="{c_ben}" fill-opacity="0.45" stroke="{c_ben}" stroke-width="1"/>',
        '</svg>',
        '</div>',
    ]
    st.markdown("".join(svg_parts), unsafe_allow_html=True)


def render_strength_summary_and_1rm(strength_df: pd.DataFrame) -> None:
    """Visa volymöversikt och beräknat 1RM (Epley-formeln) för loggade styrkeövningar."""
    if strength_df.empty:
        return

    df = strength_df.copy()
    df["sets_n"] = pd.to_numeric(df.get("sets"), errors="coerce").fillna(0)
    df["reps_n"] = pd.to_numeric(df.get("reps"), errors="coerce").fillna(0)
    df["kg_n"] = pd.to_numeric(df.get("weight_kg"), errors="coerce").fillna(0.0)
    df["vol_kg"] = df["sets_n"] * df["reps_n"] * df["kg_n"]

    total_vol = int(round(df["vol_kg"].sum()))
    total_sets = int(round(df["sets_n"].sum()))
    unique_sessions = len(
        df.assign(
            d=df["workout_date"].astype(str),
            sn=df.get("session_name", "Pass").fillna("Pass"),
        )[["d", "sn"]].drop_duplicates()
    )
    latest_dt = str(df["workout_date"].max())[:10]

    cards = "".join(
        [
            build_kpi_card_html("Total volym", f"{total_vol:,} kg".replace(",", " "), "Set × Reps × Vikt", accent=STRAVA_ORANGE),
            build_kpi_card_html("Totala set", f"{total_sets}", f"{len(df)} övningsrader", accent=APPLE_BLUE),
            build_kpi_card_html("Styrkepass", f"{unique_sessions}", "Totalt loggade", accent=APPLE_GREEN),
            build_kpi_card_html("Senaste pass", latest_dt, "Datum", accent=APPLE_PURPLE),
        ]
    )
    st.markdown(f'<div class="kpi-grid-2">{cards}</div>', unsafe_allow_html=True)

    weighted = df[df["kg_n"] > 0].copy()
    if not weighted.empty:
        weighted["est_1rm"] = weighted["kg_n"] * (1.0 + (weighted["reps_n"] / 30.0))
        best_1rm = (
            weighted.sort_values("est_1rm", ascending=False)
            .groupby("exercise", as_index=False)
            .first()[["exercise", "kg_n", "reps_n", "est_1rm", "workout_date"]]
            .sort_values("est_1rm", ascending=False)
            .head(8)
        )
        best_1rm["est_1rm"] = best_1rm["est_1rm"].round(1)
        best_1rm["Bästa set"] = best_1rm.apply(lambda r: f"{r['kg_n']:g} kg × {int(r['reps_n'])}", axis=1)
        with st.expander("🏋️ Beräknat 1RM (Epley-formeln)", expanded=False):
            st.dataframe(
                best_1rm[["exercise", "Bästa set", "est_1rm", "workout_date"]].rename(
                    columns={
                        "exercise": "Övning",
                        "est_1rm": "Est. 1RM (kg)",
                        "workout_date": "Datum",
                    }
                ),
                use_container_width=True,
                hide_index=True,
            )


# =============================================================================
# Flik 3: 💪 Styrketräning & Muskelstatus
# =============================================================================
def render_strength_tab(strength_df: pd.DataFrame, goals_df: pd.DataFrame) -> None:
    """Rendera Flik 3: Styrketräning, anatomisk muskelkarta, 1RM och loggning."""
    render_category_goals(goals_df, "Styrka")
    render_strength_summary_and_1rm(strength_df)

    st.markdown('<div class="section-title">🔥 Muskelåterhämtning (Anatomi & Status)</div>', unsafe_allow_html=True)
    recovery_map = compute_muscle_recovery(strength_df)

    svg_col, chips_col = st.columns([1.05, 1])
    with svg_col:
        render_anatomical_muscle_svg(recovery_map)
    with chips_col:
        chips_html: List[str] = []
        for muscle in MUSCLE_GROUPS:
            info = recovery_map[muscle]
            chips_html.append(
                f'<div class="muscle-card" style="border-top: 3px solid {info["color"]}; '
                f'background: linear-gradient(180deg, {info["bg"]} 0%, {CARD_BG} 78%); margin-bottom:0;">'
                f'<div style="font-weight:700; font-size:0.9rem;">{esc(muscle)}</div>'
                f'<div class="muscle-status-pill" style="background:{info["bg"]}; color:{info["color"]}; border: 1px solid {info["color"]};">'
                f'{esc(info["label"])}'
                f'</div>'
                f'<div style="font-size:0.72rem; color:{MUTED_TEXT}; margin-top:5px;">{esc(info["detail"])}</div>'
                f'</div>'
            )
        st.markdown(f'<div class="kpi-grid-2" style="grid-template-columns: repeat(2, minmax(0, 1fr));">{"".join(chips_html)}</div>', unsafe_allow_html=True)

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

        sleep_cards = "".join(
            [
                build_kpi_card_html("Snittsömn", format_hours_hm(avg_hours), avg_sub, accent=APPLE_PURPLE, icon="🛌"),
                build_kpi_card_html("Senaste natt", format_hours_hm(latest_hours), latest["dt"].strftime("%Y-%m-%d"), accent=APPLE_BLUE, icon="🌙"),
                build_kpi_card_html("Sömnpoäng", f"{latest_score}/100" if latest_score is not None else "–", "Mål: 8h 00m", accent=APPLE_GREEN, icon="✨"),
            ]
        )
        st.markdown(f'<div class="kpi-grid-3">{sleep_cards}</div>', unsafe_allow_html=True)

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
            body_cards = "".join(
                [
                    build_kpi_card_html("Vikt", f"{latest_w:.1f} kg", accent=APPLE_BLUE),
                    build_kpi_card_html("Längd", f"{latest_h:.0f} cm", accent=APPLE_GREEN),
                    build_kpi_card_html("BMI", f"{bmi:.1f}", accent=APPLE_PURPLE),
                ]
            )
            st.markdown(f'<div class="kpi-grid-3">{body_cards}</div>', unsafe_allow_html=True)

        st.markdown(
            f"""
            <div class="apple-card" style="border-left: 4px solid {APPLE_BLUE};">
                <div style="font-weight:700; font-size:0.9rem; color:#ffffff;">📱 Använd som iPhone-app (Helskärm)</div>
                <div style="font-size:0.78rem; color:{MUTED_TEXT}; margin-top:4px;">
                    Öppna länken i <strong>Safari</strong> på iPhone → tryck på <strong>Dela</strong> (rutan med pil upp) → välj
                    <strong>Lägg till på hemskärmen</strong> så får du en egen appikon och snabb åtkomst!
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        render_apple_health_zip_importer(key_suffix="profile", expanded=False)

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


def render_race_predictor(workouts_df: pd.DataFrame) -> None:
    """Rendera Lopptidsprediktor (Riegel-formeln) för 5k, 10k, Halvmaraton & Maraton."""
    st.markdown('<div class="section-title">⏱️ Lopptidsprediktor & Tempokalkylator</div>', unsafe_allow_html=True)
    default_km = 10.0
    default_min = 48.0
    if not workouts_df.empty and "distance_m" in workouts_df.columns:
        runs_only = workouts_df[workouts_df.get("sport_type", "Run") != "Ride"] if "sport_type" in workouts_df.columns else workouts_df
        if not runs_only.empty:
            best_row = runs_only.sort_values("distance_m", ascending=False).iloc[0]
            d_km = (safe_float(best_row.get("distance_m"), 0.0) or 0.0) / 1000.0
            t_min = (safe_float(best_row.get("moving_time_s"), 0.0) or 0.0) / 60.0
            if d_km >= 1.0 and t_min >= 3.0:
                default_km = round(d_km, 2)
                default_min = round(t_min, 1)

    p1, p2 = st.columns(2)
    with p1:
        ref_km = st.number_input("Referensdistans (km)", min_value=1.0, max_value=100.0, value=float(default_km), step=0.5, key="pred_km")
    with p2:
        ref_min = st.number_input("Tid på distansen (min)", min_value=3.0, max_value=600.0, value=float(default_min), step=0.5, key="pred_min")

    ref_sec = ref_min * 60.0
    targets = [("5 km", 5.0), ("10 km", 10.0), ("Halvmaraton", 21.0975), ("Maraton", 42.195)]
    cards: List[str] = []
    for label, dist in targets:
        pred_sec = int(round(ref_sec * ((dist / ref_km) ** 1.06)))
        pace_sec = int(round(pred_sec / dist))
        pace_str = f"{pace_sec // 60}:{pace_sec % 60:02d} /km"
        cards.append(build_kpi_card_html(label, format_duration(pred_sec), f"Måltempo: {pace_str}", accent=STRAVA_ORANGE))
    st.markdown(f'<div class="kpi-grid-2">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_statistics_tab(workouts_df: pd.DataFrame, strength_df: pd.DataFrame) -> None:
    """Rendera Flik 6: Strava-profilstatistik (Pulszoner, PR, Prediktor, Heatmap & CSV)."""
    render_yearly_heatmap(workouts_df, strength_df)
    render_csv_export(workouts_df, strength_df)
    render_race_predictor(workouts_df)

    if workouts_df.empty:
        st.info("Ingen löpstatistik tillgänglig ännu. Importera ett löppass från iPhone i Löpningsfliken först.")
        return

    df = workouts_df.copy()
    df["dt"] = pd.to_datetime(df["start_date"], utc=True, errors="coerce")
    df["dist_km"] = pd.to_numeric(df.get("distance_m"), errors="coerce").fillna(0.0) / 1000.0
    df["time_s"] = pd.to_numeric(df.get("moving_time_s"), errors="coerce").fillna(0).astype(int)
    df["elev_m"] = pd.to_numeric(df.get("total_elevation_gain"), errors="coerce").fillna(0.0)

    # Träningszoner (Training Zones Z1-Z5 som i Strava iOS)
    st.markdown('<div class="section-title">💓 Träningszoner (Training Zones)</div>', unsafe_allow_html=True)
    tz1, tz2 = st.columns([2, 1])
    with tz1:
        zone_period = st.radio(
            "Period",
            options=["7D", "1M", "3M", "1ÅR", "Alla"],
            index=4,
            horizontal=True,
            key="tz_period",
        )
    with tz2:
        obs_max = pd.to_numeric(df.get("max_heartrate"), errors="coerce").max()
        default_max_hr = int(obs_max) if pd.notna(obs_max) and obs_max >= 150 else 192
        user_max_hr = st.number_input("Maxpuls (bpm)", min_value=140, max_value=230, value=default_max_hr, step=1, key="tz_max_hr")

    days_map = {"7D": 7, "1M": 30, "3M": 90, "1ÅR": 365}
    if zone_period in days_map:
        cutoff_z = pd.Timestamp(datetime.now(timezone.utc) - timedelta(days=days_map[zone_period]))
        df_zones = df[df["dt"] >= cutoff_z]
    else:
        df_zones = df
    render_hr_zones_card(
        df_zones,
        max_hr=int(user_max_hr),
        title=f"TRÄNINGSZONER · {zone_period}",
        subtitle=f"{len(df_zones)} pass · Maxpuls {int(user_max_hr)} bpm",
    )

    # 1. Bästa insatser (PR)
    st.markdown('<div class="section-title">🏆 Bästa insatser (PR)</div>', unsafe_allow_html=True)
    prs = extract_best_efforts_pr(df)
    pr_cards: List[str] = []
    for label, _ in PR_DISTANCES:
        pr = prs.get(label)
        if pr:
            pr_cards.append(
                build_kpi_card_html(label, format_duration(pr["elapsed_time"]), f"{pr['date']} · {pr['run_name']}", accent=STRAVA_ORANGE, icon="🥇")
            )
        else:
            pr_cards.append(build_kpi_card_html(label, "–", "Inget rekord ännu", accent="#3f3f46", icon="🏅"))
    st.markdown(f'<div class="kpi-grid-2">{"".join(pr_cards)}</div>', unsafe_allow_html=True)

    # 2. Aktivitet (Snitt per vecka senaste 4 veckorna)
    st.markdown('<div class="section-title">📅 Aktivitet (Snitt per vecka · senaste 4 veckorna)</div>', unsafe_allow_html=True)
    cutoff_4w = pd.Timestamp(datetime.now(timezone.utc) - timedelta(days=28))
    recent_4w = df[df["dt"] >= cutoff_4w]
    avg_runs = len(recent_4w) / 4.0
    avg_time_s = int(recent_4w["time_s"].sum() / 4.0)
    avg_dist = recent_4w["dist_km"].sum() / 4.0
    avg_elev = recent_4w["elev_m"].sum() / 4.0

    avg_cards = "".join(
        [
            build_kpi_card_html("Rundor / vecka", f"{avg_runs:.1f}", accent=STRAVA_ORANGE),
            build_kpi_card_html("Tid / vecka", format_duration(avg_time_s) if avg_time_s > 0 else "0:00", accent=APPLE_BLUE),
            build_kpi_card_html("Distans / vecka", f"{avg_dist:.1f} km", accent=APPLE_GREEN),
            build_kpi_card_html("Höjd / vecka", f"{avg_elev:.0f} m", accent=APPLE_PURPLE),
        ]
    )
    st.markdown(f'<div class="kpi-grid-2">{avg_cards}</div>', unsafe_allow_html=True)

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
            "".join(
                [
                    '<div class="ios-header-bar">',
                    '<div style="display:flex; align-items:center; gap:10px;">',
                    '<div class="hk-avatar">HK</div>',
                    '<div>',
                    '<div style="font-size:1.35rem; font-weight:800; line-height:1.1; color:#ffffff;">Träningsapp</div>',
                    '<div style="font-size:0.72rem; color:#9ca3af;">Apple Hälsa · iPhone Dashboard</div>',
                    '</div>',
                    '</div>',
                    '</div>',
                ]
            ),
            unsafe_allow_html=True,
        )
    with h_mid:
        if st.button("🔄 Uppdatera", use_container_width=True):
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
            "❤️  \nÖversikt",
            "🏃  \nLöpning",
            "💪  \nStyrka",
            "🛌  \nSömn",
            "👤  \nDu",
            "📈  \nStatistik",
        ]
    )

    with tab1:
        render_overview_tab(workouts_df, strength_df, sleep_df, recovery_df, goals_df)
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
