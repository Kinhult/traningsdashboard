"""Tränings- & Hälsodashboard inspirerad av Strava Premium och Apple Hälsa."""

import calendar
import hashlib
import hmac
import html
import io
import json
import math
import re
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
    "Främre axlar",
    "Sidoaxlar",
    "Bakre axlar",
    "Traps",
    "Rygg",
    "Biceps",
    "Triceps",
    "Underarmar",
    "Core",
    "Glutes",
    "Framsida lår",
    "Baksida lår",
    "Vader",
]

STRENGTH_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "Bröst, axlar, triceps": {
        "muscles": ["Bröst", "Främre axlar", "Sidoaxlar", "Triceps"],
        "exercises": ["Bänkpress", "Lutande hantelpress", "Militärpress", "Sidolyft", "Triceps pushdown", "Dips"],
    },
    "Rygg, biceps, axlar": {
        "muscles": ["Rygg", "Traps", "Bakre axlar", "Sidoaxlar", "Biceps", "Underarmar"],
        "exercises": ["Marklyft", "Latsdrag", "Skivstångsrodd", "Shrugs", "Face pulls", "Skivstångscurl", "Hammercurl"],
    },
    "Armar": {
        "muscles": ["Biceps", "Triceps", "Underarmar"],
        "exercises": ["Skivstångscurl", "Hantelcurl", "Hammercurl", "Triceps pushdown", "Skullcrushers", "Underarmscurl"],
    },
    "Axlar": {
        "muscles": ["Främre axlar", "Sidoaxlar", "Bakre axlar", "Traps"],
        "exercises": ["Militärpress", "Hantelpress axlar", "Sidolyft", "Omvända flyes", "Face pulls", "Shrugs"],
    },
    "Benpass": {
        "muscles": ["Glutes", "Framsida lår", "Baksida lår", "Vader", "Core"],
        "exercises": ["Knäböj", "Rumänska marklyft", "Benpress", "Utfall", "Bencurl", "Vadpress", "Plankan"],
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


def inject_custom_css(is_mobile: bool = True) -> None:
    """Applicera Apple HIG Dark Mode + enhetsanpassad layout (iPhone-docka vs Dator-toppmeny)."""
    block_pad = "0.6rem 0.75rem 155px 0.75rem" if is_mobile else "0.95rem 1.75rem 48px 1.75rem"
    block_max_w = "100%" if is_mobile else "1280px"
    kpi2_cols = "repeat(2, minmax(0, 1fr))" if is_mobile else "repeat(4, minmax(0, 1fr))"
    kpi5_cols = "repeat(2, minmax(0, 1fr))" if is_mobile else "repeat(5, minmax(0, 1fr))"
    if is_mobile:
        dock_css = """
            position: fixed !important;
            bottom: max(50px, calc(30px + env(safe-area-inset-bottom, 20px))) !important;
            left: 50% !important;
            transform: translateX(-50%) !important;
            width: min(calc(100vw - 16px), 374px) !important;
            z-index: 9999 !important;
        """
        tab_extra_css = """
            padding: 6px 4px !important;
            height: 48px !important;
            min-height: 48px !important;
            min-width: 52px !important;
            font-size: 0.62rem !important;
        """
        tab_p_size = "0.62rem"
    else:
        dock_css = """
            position: sticky !important;
            top: 8px !important;
            left: auto !important;
            transform: none !important;
            margin: 0 auto 18px auto !important;
            width: fit-content !important;
            min-width: 560px !important;
            max-width: 740px !important;
            z-index: 999 !important;
        """
        tab_extra_css = """
            padding: 6px 12px !important;
            height: 46px !important;
            min-height: 46px !important;
            min-width: 86px !important;
            font-size: 0.76rem !important;
        """
        tab_p_size = "0.76rem"

    st.markdown(
        f"""
        <style>
        :root, html, body, .stApp {{
            color-scheme: dark;
            overflow-x: hidden;
        }}
        #MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"] {{
            display: none !important;
        }}
        .stApp {{
            background-color: #000000;
            color: #ffffff;
            font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Segoe UI", Roboto, sans-serif;
        }}
        .block-container {{
            padding: {block_pad} !important;
            max-width: {block_max_w} !important;
        }}
        .apple-large-title {{
            font-size: 2rem;
            font-weight: 800;
            letter-spacing: -0.03em;
            line-height: 1.1;
            color: #ffffff;
            margin: 2px 0 12px 0;
        }}
        .apple-subtitle {{
            font-size: 0.88rem;
            color: #8e8e93;
            margin: -6px 0 14px 0;
            line-height: 1.35;
        }}
        @media (max-width: 768px) {{
            .block-container {{
                padding: 0.65rem 0.75rem 155px 0.75rem !important;
            }}
            .apple-large-title {{
                font-size: 1.75rem !important;
                margin: 0 0 10px 0 !important;
            }}
            .apple-card {{
                padding: 13px 14px !important;
                border-radius: 18px !important;
            }}
            .apple-card-value {{
                font-size: 1.32rem !important;
            }}
            .section-title {{
                font-size: 1.02rem !important;
                margin: 14px 0 8px 0 !important;
            }}
        }}
        .apple-card {{
            background-color: #1c1c1e;
            border: 0.5px solid rgba(255, 255, 255, 0.09);
            border-radius: 20px;
            padding: 15px 17px;
            margin-bottom: 12px;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
        }}
        .apple-card-label {{
            font-size: 0.71rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            color: #8e8e93;
            margin-bottom: 5px;
        }}
        .apple-card-value {{
            font-size: 1.54rem;
            font-weight: 800;
            line-height: 1.15;
            color: #ffffff;
            font-variant-numeric: tabular-nums;
        }}
        .apple-card-sub {{
            font-size: 0.75rem;
            color: #8e8e93;
            margin-top: 4px;
        }}
        .apple-list {{
            background-color: #1c1c1e;
            border: 0.5px solid rgba(255, 255, 255, 0.09);
            border-radius: 20px;
            overflow: hidden;
            margin-bottom: 12px;
        }}
        .apple-list-row {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            padding: 12px 15px;
            border-bottom: 0.5px solid rgba(255, 255, 255, 0.08);
            font-variant-numeric: tabular-nums;
        }}
        .apple-list-row:last-child {{
            border-bottom: none;
        }}
        .ios-header-bar {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 4px;
        }}
        .hk-avatar {{
            width: 34px;
            height: 34px;
            border-radius: 50%;
            background: linear-gradient(135deg, {STRAVA_ORANGE} 0%, #c2410c 100%);
            border: 1px solid rgba(255, 255, 255, 0.25);
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 0.82rem;
            color: #ffffff;
            flex-shrink: 0;
        }}
        .rings-box {{
            display: flex;
            align-items: center;
            gap: 18px;
            background-color: #1c1c1e;
            border: 0.5px solid rgba(255, 255, 255, 0.09);
            border-radius: 20px;
            padding: 16px;
            margin-bottom: 12px;
            font-variant-numeric: tabular-nums;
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
            background: #2c2c2e;
            color: #8e8e93;
        }}
        .cal-28-dot-on {{
            background: {STRAVA_ORANGE};
            color: #ffffff;
            box-shadow: 0 3px 10px rgba(252, 76, 2, 0.42);
        }}
        .cal-28-dot-today {{
            border: 2px solid #ffffff;
        }}
        .vitals-strip {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            background: rgba(10, 132, 255, 0.12);
            border: 0.5px solid rgba(10, 132, 255, 0.28);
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
            width: 11px;
            height: 11px;
            border-radius: 50%;
            background: #60a5fa;
            border: 2px solid #000000;
            box-shadow: 0 0 8px rgba(59, 130, 246, 0.85);
        }}
        .kpi-grid-2 {{
            display: grid;
            grid-template-columns: {kpi2_cols};
            gap: 10px;
            margin-bottom: 12px;
        }}
        .kpi-grid-3 {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 10px;
            margin-bottom: 12px;
        }}
        .kpi-grid-5 {{
            display: grid;
            grid-template-columns: {kpi5_cols};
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
            border: 1px solid rgba(252, 76, 2, 0.42);
            border-radius: 999px;
            padding: 3px 10px;
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.03em;
        }}
        .activity-icon {{
            width: 36px;
            height: 36px;
            border-radius: 50%;
            background: rgba(252, 76, 2, 0.16);
            border: 1px solid rgba(252, 76, 2, 0.40);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1rem;
            flex-shrink: 0;
        }}
        .zone-row {{
            display: grid;
            grid-template-columns: 28px 1fr 56px 78px;
            align-items: center;
            gap: 8px;
            margin-bottom: 8px;
            font-size: 0.8rem;
            font-variant-numeric: tabular-nums;
        }}
        .zone-track {{
            background: #2c2c2e;
            border-radius: 6px;
            height: 18px;
            overflow: hidden;
        }}
        .zone-fill {{
            height: 100%;
            border-radius: 6px;
        }}
        .muscle-card {{
            background-color: #1c1c1e;
            border-radius: 14px;
            padding: 11px 10px;
            text-align: center;
            border: 0.5px solid rgba(255, 255, 255, 0.09);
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
            background: #1c1c1e;
            border-left: 4px solid {STRAVA_ORANGE};
            border-radius: 14px;
            padding: 12px 15px;
            margin-bottom: 10px;
        }}
        .pr-card {{
            background-color: #1c1c1e;
            border: 1px solid rgba(252, 76, 2, 0.28);
            border-radius: 14px;
            padding: 12px 14px;
            margin-bottom: 8px;
            font-variant-numeric: tabular-nums;
        }}
        .section-title {{
            font-size: 1.08rem;
            font-weight: 700;
            letter-spacing: -0.01em;
            color: #ffffff;
            margin: 16px 0 8px 0;
        }}
        div.stButton > button,
        div.stFormSubmitButton > button {{
            min-height: 44px !important;
            border-radius: 14px !important;
            font-weight: 600 !important;
            transition: transform 0.14s ease, opacity 0.14s ease !important;
        }}
        div.stButton > button[kind="secondary"],
        div.stFormSubmitButton > button[kind="secondary"] {{
            background-color: #1c1c1e !important;
            border: 0.5px solid rgba(255, 255, 255, 0.14) !important;
            color: #ffffff !important;
        }}
        div.stButton > button:active,
        div.stFormSubmitButton > button:active {{
            transform: scale(0.98) !important;
        }}
        button:focus-visible,
        input:focus-visible,
        [role="tab"]:focus-visible {{
            outline: 2px solid {STRAVA_ORANGE} !important;
            outline-offset: 2px !important;
        }}
        [data-testid="stExpander"] {{
            background-color: #1c1c1e !important;
            border: 0.5px solid rgba(255, 255, 255, 0.09) !important;
            border-radius: 18px !important;
            overflow: hidden !important;
            margin-bottom: 10px !important;
        }}
        div[role="radiogroup"][aria-orientation="horizontal"],
        div[data-testid="stRadio"] > div[role="radiogroup"] {{
            background-color: #1c1c1e;
            border: 0.5px solid rgba(255, 255, 255, 0.09);
            border-radius: 14px;
            padding: 4px 8px;
            gap: 6px;
        }}
        button[kind="primary"] {{
            background-color: {STRAVA_ORANGE} !important;
            border-color: {STRAVA_ORANGE} !important;
            color: #ffffff !important;
            border-radius: 14px !important;
            font-weight: 700 !important;
        }}
        /* --- FLOATING APPLE LIQUID GLASS BOTTOM DOCK --- */
        div[data-testid="stTabs"],
        div[data-testid="stTabs"] > div {{
            transform: none !important;
            contain: none !important;
        }}
        div[data-testid="stTabs"] [role="tablist"],
        div[data-testid="stTabs"] div[data-baseweb="tab-list"] {{
            {dock_css}
            height: auto !important;
            min-height: 54px !important;
            display: flex !important;
            gap: 4px !important;
            background: rgba(28, 28, 30, 0.82) !important;
            backdrop-filter: blur(26px) saturate(190%) !important;
            -webkit-backdrop-filter: blur(26px) saturate(190%) !important;
            border: 1px solid rgba(255, 255, 255, 0.18) !important;
            border-radius: 32px !important;
            padding: 5px 6px !important;
            box-shadow: 0 16px 36px rgba(0, 0, 0, 0.72), inset 0 1px 1px rgba(255, 255, 255, 0.30) !important;
            justify-content: space-around !important;
            align-items: center !important;
            flex-wrap: nowrap !important;
            overflow: visible !important;
        }}
        @media (prefers-reduced-transparency: reduce) {{
            div[data-testid="stTabs"] [role="tablist"],
            div[data-testid="stTabs"] div[data-baseweb="tab-list"] {{
                background: #1c1c1e !important;
                backdrop-filter: none !important;
                -webkit-backdrop-filter: none !important;
                border: 1px solid rgba(255, 255, 255, 0.28) !important;
            }}
        }}
        @media (prefers-reduced-motion: reduce) {{
            div[data-testid="stTabs"] button[role="tab"],
            button[data-baseweb="tab"],
            div.stButton > button,
            div.stFormSubmitButton > button {{
                transition: none !important;
            }}
        }}
        div[data-baseweb="tab-highlight"],
        div[data-baseweb="tab-border"],
        div[data-testid="stTabs"] [role="tablist"] > div:not([role="tab"]),
        div[data-testid="stTabs"] button[aria-label*="Scroll"],
        div[data-testid="stTabs"] [data-testid="stTabScrollButton"] {{
            display: none !important;
        }}
        .stApp div[data-testid="stTabs"] [role="tablist"] button[role="tab"],
        .stApp div[data-testid="stTabs"] button[data-baseweb="tab"],
        div[data-testid="stTabs"] button[role="tab"],
        button[data-baseweb="tab"] {{
            border-radius: 26px !important;
            margin: 0 !important;
            {tab_extra_css}
            display: flex !important;
            flex-direction: column !important;
            align-items: center !important;
            justify-content: center !important;
            font-weight: 700 !important;
            line-height: 1.15 !important;
            color: #8e8e93 !important;
            text-align: center !important;
            flex: 1 1 0 !important;
            max-width: 17% !important;
            overflow: hidden !important;
            background: transparent !important;
            border: 1px solid transparent !important;
            transition: all 0.22s cubic-bezier(0.16, 1, 0.3, 1) !important;
        }}
        div[data-testid="stTabs"] button[role="tab"] p,
        button[data-baseweb="tab"] p {{
            font-size: {tab_p_size} !important;
            line-height: 1.15 !important;
            margin: 0 !important;
            white-space: normal !important;
        }}
        div[data-testid="stTabs"] button[role="tab"][aria-selected="true"],
        button[data-baseweb="tab"][aria-selected="true"] {{
            background: rgba(252, 76, 2, 0.22) !important;
            color: {STRAVA_ORANGE} !important;
            border: 1px solid rgba(252, 76, 2, 0.48) !important;
            box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.24), 0 4px 12px rgba(0, 0, 0, 0.28) !important;
        }}
        div[data-testid="stMetric"] {{
            background-color: #1c1c1e;
            border: 0.5px solid rgba(255, 255, 255, 0.09);
            border-radius: 16px;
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


def derive_remember_token(password: str) -> str:
    """Skapa ett stabilt HMAC-token för att komma ihåg inloggad iPhone / dator."""
    return hmac.new(
        password.encode("utf-8"),
        b"traningsapp-remember-v1",
        hashlib.sha256,
    ).hexdigest()[:32]


def detect_is_mobile() -> bool:
    """Identifiera iPhone/mobil vs dator via User-Agent eller manuellt valt läge."""
    override = str(st.session_state.get("device_view_override") or "").strip().lower()
    if override == "mobile":
        return True
    if override == "desktop":
        return False
    try:
        q_view = str(st.query_params.get("view", "")).strip().lower()
        if q_view == "mobile":
            return True
        if q_view == "desktop":
            return False
    except Exception:
        pass
    try:
        ua = str(st.context.headers.get("User-Agent", "")).lower()
        if any(tok in ua for tok in ("iphone", "ipod", "android", "mobile")):
            return True
    except Exception:
        pass
    return False


def logout_user() -> None:
    """Logga ut och rensa sparat enhetstoken från URL."""
    st.session_state["authenticated"] = False
    try:
        st.query_params.pop("auth", None)
    except Exception:
        pass
    st.rerun()


def check_authentication() -> bool:
    """Lösenordsskydd med automatisk enhetsigenkänning via HMAC-token i URL."""
    expected_pw = get_secret("APP_PASSWORD")
    if not expected_pw:
        st.error(
            "APP_PASSWORD saknas i Streamlit Secrets. Lägg till `APP_PASSWORD`, "
            "`SUPABASE_URL`, `SUPABASE_KEY` och `GROQ_API_KEY` under App Settings -> Secrets."
        )
        return False

    expected_token = derive_remember_token(expected_pw)
    try:
        auth_param = str(st.query_params.get("auth", "")).strip()
        if auth_param and hmac.compare_digest(auth_param, expected_token):
            st.session_state["authenticated"] = True
            return True
    except Exception:
        pass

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
                    Logga in en gång och välj <strong>Kom ihåg denna enhet</strong> så slipper du
                    slå lösenord på din iPhone och dator framöver.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.form("login_form"):
            entered = st.text_input("Lösenord", type="password", placeholder="Ange lösenord...")
            remember_me = st.checkbox("Kom ihåg denna enhet (iPhone / Dator)", value=True)
            submitted = st.form_submit_button("Logga in", type="primary", use_container_width=True)
            if submitted:
                if hmac.compare_digest(entered, expected_pw):
                    st.session_state["authenticated"] = True
                    if remember_me:
                        try:
                            st.query_params["auth"] = expected_token
                        except Exception:
                            pass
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


def _assign_inferred_strength_muscles(strength_df: pd.DataFrame) -> List[Tuple[date, List[str]]]:
    """Tilldela muskelgrupper för olagrade Apple Watch-styrkepass med smart Push/Pull/Ben+Core-alternering."""
    if strength_df.empty or "workout_date" not in strength_df.columns:
        return []

    tmp = strength_df.copy()
    tmp["dt"] = pd.to_datetime(tmp["workout_date"], errors="coerce")
    tmp = tmp.dropna(subset=["dt"]).sort_values("dt", ascending=True)

    sessions: List[Tuple[date, List[str]]] = []
    unlabelled_dates: List[date] = []
    unlabelled_idx = 0
    pull_count = 0

    for _, row in tmp.iterrows():
        w_date = row["dt"].date()
        ex_name = str(row.get("exercise") or "")
        raw_groups = row.get("muscle_groups") or []
        if isinstance(raw_groups, str):
            raw_groups = [g.strip() for g in raw_groups.strip("{}").split(",") if g.strip()]

        is_generic = (ex_name == "Styrkepass (Apple Hälsa)") or (
            set(raw_groups) == {"Bröst", "Rygg", "Ben/Glutes"}
        ) or (len(raw_groups) == 0)

        if is_generic:
            density_5d = sum(1 for prev_d in unlabelled_dates if 0 < (w_date - prev_d).days <= 5)
            unlabelled_dates.append(w_date)
            if density_5d >= 3 or (unlabelled_idx % 5 == 4):
                assigned = ["Glutes", "Framsida lår", "Baksida lår", "Vader", "Core"]
            elif unlabelled_idx % 2 == 0:
                assigned = ["Bröst", "Triceps", "Främre axlar", "Sidoaxlar"]
            else:
                assigned = ["Rygg", "Traps", "Biceps", "Bakre axlar", "Sidoaxlar", "Underarmar"]
                if pull_count % 2 == 1:
                    assigned.append("Core")
                pull_count += 1
            unlabelled_idx += 1
            sessions.append((w_date, assigned))
        else:
            expanded: List[str] = []
            for grp in raw_groups:
                if grp == "Axlar":
                    expanded.extend(["Främre axlar", "Sidoaxlar", "Bakre axlar"])
                elif grp == "Ben/Glutes":
                    expanded.extend(["Glutes", "Framsida lår", "Baksida lår", "Vader"])
                elif grp in MUSCLE_GROUPS:
                    expanded.append(grp)
            if not expanded:
                expanded = ["Core"]
            sessions.append((w_date, expanded))

    return sessions


def compute_running_rbe_summary(workouts_df: Optional[pd.DataFrame]) -> Dict[str, Any]:
    """Beräkna löpningens Repeated Bout Effect (RBE) senaste 28 dagarna och påverkan på benen."""
    today = date.today()
    summary: Dict[str, Any] = {
        "runs_28d": 0,
        "km_28d": 0.0,
        "rbe_factor": 1.35,
        "rbe_label": "Låg löpfrekvens / uppehåll",
        "recent_runs": [],
    }
    if workouts_df is None or workouts_df.empty or "start_date" not in workouts_df.columns:
        return summary

    w = workouts_df.copy()
    w["dt"] = pd.to_datetime(w["start_date"], utc=True, errors="coerce")
    w["dist_m"] = pd.to_numeric(w.get("distance_m"), errors="coerce").fillna(0.0)
    w["elev_m"] = pd.to_numeric(w.get("total_elevation_gain"), errors="coerce").fillna(0.0)
    w = w.dropna(subset=["dt"])
    w_runs = w[(w.get("sport_type", "Run").astype(str).str.lower() != "ride") & (w["dist_m"] >= 2000.0)]
    if w_runs.empty:
        return summary

    cutoff_28 = today - timedelta(days=28)
    runs_28 = w_runs[w_runs["dt"].dt.date >= cutoff_28]
    runs_cnt = int(len(runs_28))
    km_28 = float(runs_28["dist_m"].sum() / 1000.0)

    if runs_cnt >= 8:
        rbe_factor, rbe_label = 0.65, "Hög löpvana (stark RBE)"
    elif runs_cnt >= 4:
        rbe_factor, rbe_label = 0.85, "Måttlig löpvana (normal RBE)"
    else:
        rbe_factor, rbe_label = 1.35, "Låg löpfrekvens / uppehåll (svag RBE)"

    cutoff_7 = today - timedelta(days=7)
    recent_list: List[Dict[str, Any]] = []
    now_utc = datetime.now(timezone.utc)
    for _, r in w_runs[w_runs["dt"].dt.date >= cutoff_7].iterrows():
        hours_ago = max(1.0, (now_utc - r["dt"].to_pydatetime()).total_seconds() / 3600.0)
        km = float(r["dist_m"] / 1000.0)
        elev = float(r["elev_m"])
        rec_h = min(96.0, (16.0 + km * 2.5 + (elev / 40.0)) * rbe_factor)
        pct = min(100, int(round((hours_ago / rec_h) * 100.0)))
        recent_list.append(
            {
                "date": r["dt"].date(),
                "km": round(km, 1),
                "elev": round(elev, 0),
                "hours_ago": hours_ago,
                "rec_h": round(rec_h, 0),
                "pct": pct,
            }
        )

    summary["runs_28d"] = runs_cnt
    summary["km_28d"] = round(km_28, 1)
    summary["rbe_factor"] = rbe_factor
    summary["rbe_label"] = rbe_label
    summary["recent_runs"] = recent_list
    return summary


def compute_muscle_recovery(
    strength_df: pd.DataFrame,
    workouts_df: Optional[pd.DataFrame] = None,
) -> Dict[str, Dict[str, Any]]:
    """Beräkna evidensbaserad återhämtningsstatus (14 muskler + löpning/RBE på benen)."""
    today = date.today()
    base_hours: Dict[str, float] = {
        "Bröst": 60.0,
        "Främre axlar": 48.0,
        "Sidoaxlar": 48.0,
        "Bakre axlar": 48.0,
        "Traps": 48.0,
        "Rygg": 60.0,
        "Biceps": 48.0,
        "Triceps": 48.0,
        "Underarmar": 36.0,
        "Core": 36.0,
        "Glutes": 66.0,
        "Framsida lår": 72.0,
        "Baksida lår": 72.0,
        "Vader": 60.0,
    }
    run_leg_factors: Dict[str, float] = {
        "Vader": 1.08,
        "Framsida lår": 1.05,
        "Baksida lår": 0.95,
        "Glutes": 0.80,
    }
    sessions = _assign_inferred_strength_muscles(strength_df)
    cutoff_28 = today - timedelta(days=28)
    str_28_dates = {d for d, _ in sessions if d >= cutoff_28}
    n_str_28 = len(str_28_dates)
    str_rbe = 0.82 if n_str_28 >= 8 else (0.95 if n_str_28 >= 4 else 1.20)

    last_trained: Dict[str, Optional[date]] = {m: None for m in MUSCLE_GROUPS}
    for w_date, grps in sessions:
        for grp in grps:
            if grp in last_trained:
                prev = last_trained[grp]
                if prev is None or w_date > prev:
                    last_trained[grp] = w_date

    rbe_run = compute_running_rbe_summary(workouts_df)
    now_local_h = datetime.now().hour + datetime.now().minute / 60.0

    status_map: Dict[str, Dict[str, Any]] = {}
    for muscle in MUSCLE_GROUPS:
        dt_val = last_trained[muscle]
        pct = 100
        days_ago: Optional[int] = None
        detail = "Ej tränad nyligen"

        if dt_val is not None:
            days_ago = max(0, (today - dt_val).days)
            hrs_ago = max(2.0, (days_ago * 24.0) + (now_local_h - 14.0))
            target_h = base_hours[muscle] * str_rbe
            pct = min(100, int(round((hrs_ago / target_h) * 100.0)))
            detail = "Idag" if days_ago == 0 else ("Igår" if days_ago == 1 else f"{days_ago} d sedan")

        if muscle in run_leg_factors and rbe_run["recent_runs"]:
            factor = run_leg_factors[muscle]
            scored_runs = [
                (
                    min(100, int(round((r["hours_ago"] / max(1.0, r["rec_h"] * factor)) * 100.0))),
                    r,
                )
                for r in rbe_run["recent_runs"]
            ]
            adj_run_pct, worst_run = min(scored_runs, key=lambda pair: pair[0])
            if adj_run_pct < pct or dt_val is None:
                pct = adj_run_pct
                r_days = max(0, (today - worst_run["date"]).days)
                r_when = "idag" if r_days == 0 else ("igår" if r_days == 1 else f"{r_days}d sedan")
                detail = f"Löpning {worst_run['km']} km ({r_when})"

        if pct < 50:
            label, color, bg = "Behöver vila", APPLE_RED, "rgba(255, 69, 58, 0.18)"
        elif pct < 85:
            label, color, bg = "Återhämtar sig", APPLE_YELLOW, "rgba(255, 214, 10, 0.18)"
        else:
            label, color, bg = "Redo", APPLE_GREEN, "rgba(48, 209, 88, 0.16)"

        status_map[muscle] = {
            "days_ago": days_ago,
            "pct": pct,
            "label": label,
            "detail": detail,
            "color": color,
            "bg": bg,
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
        raw_pct = int(round(((load_7d - load_28d) / load_28d) * 100.0))
        pct_diff = max(-95, min(150, raw_pct))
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


WORKOUT_UPSERT_KEYS: Tuple[str, ...] = (
    "strava_id",
    "name",
    "sport_type",
    "start_date",
    "distance_m",
    "moving_time_s",
    "elapsed_time_s",
    "total_elevation_gain",
    "average_speed",
    "max_speed",
    "gap_speed",
    "calories",
    "average_heartrate",
    "max_heartrate",
    "average_watts",
    "weighted_average_watts",
    "suffer_score",
    "pr_count",
    "achievement_count",
    "summary_polyline",
    "start_latlng",
    "splits_metric",
    "best_efforts",
    "segment_efforts",
    "streams",
    "updated_at",
)


def _normalize_workout_row(rec: Dict[str, Any]) -> Dict[str, Any]:
    """Säkerställ identiska JSON-nycklar för alla workout-rader inför Supabase-upsert."""
    now_iso = datetime.now(timezone.utc).isoformat()
    norm: Dict[str, Any] = {}
    for key in WORKOUT_UPSERT_KEYS:
        if key in rec and rec[key] is not None:
            norm[key] = rec[key]
        elif key in ("splits_metric", "best_efforts", "segment_efforts"):
            norm[key] = rec.get(key) if isinstance(rec.get(key), list) else []
        elif key == "streams":
            norm[key] = rec.get(key) if isinstance(rec.get(key), dict) else {}
        elif key in ("pr_count", "achievement_count"):
            norm[key] = 0
        elif key == "updated_at":
            norm[key] = now_iso
        else:
            norm[key] = None
    return norm


def _deduplicate_workouts_by_id(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalisera och ta bort dubbla strava_id innan batch-upsert mot PostgREST."""
    best_by_id: Dict[int, Dict[str, Any]] = {}
    for raw in rows:
        norm = _normalize_workout_row(raw)
        sid = safe_int(norm.get("strava_id"))
        if sid is None or sid <= 0:
            continue
        norm["strava_id"] = sid
        existing = best_by_id.get(sid)
        if existing is None:
            best_by_id[sid] = norm
            continue
        cur_score = (
            1 if norm.get("summary_polyline") else 0,
            safe_float(norm.get("distance_m"), 0.0) or 0.0,
            safe_int(norm.get("moving_time_s"), 0) or 0,
        )
        prev_score = (
            1 if existing.get("summary_polyline") else 0,
            safe_float(existing.get("distance_m"), 0.0) or 0.0,
            safe_int(existing.get("moving_time_s"), 0) or 0,
        )
        if cur_score > prev_score:
            best_by_id[sid] = norm
    return list(best_by_id.values())


def _parse_apple_timestamp(raw: str) -> Optional[datetime]:
    """Parsa Apple Hälsa-tidsstämpel (t.ex. '2026-10-14 17:32:10 +0200') till UTC datetime."""
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(s[:25] if "%z" in fmt else s[:19], fmt)
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _map_activity_sport(raw_type: str) -> Tuple[str, str, str]:
    """Översätt Apple Hälsa / Health Auto Export-aktivitet till (visningsnamn, sport_type, kategori)."""
    cleaned = str(raw_type or "").replace("HKWorkoutActivityType", "").strip()
    low = cleaned.lower()
    if any(k in low for k in ("strength", "styrke", "weightlifting", "coretraining")):
        return "Styrketräning (Apple Hälsa)", "Strength", "strength"
    if any(k in low for k in ("cycl", "cykl", "bike", "biking", "spinning")):
        return "Cykling (Apple Watch)", "Ride", "cardio"
    if any(k in low for k in ("run", "löp", "kör", "jog")):
        return "Utomhuslöpning (Apple Watch)", "Run", "cardio"
    nice_map = {
        "Walking": "Promenad (Apple Watch)",
        "Hiking": "Vandring (Apple Watch)",
        "Badminton": "Badminton (Apple Watch)",
        "Tennis": "Tennis (Apple Watch)",
        "Padel": "Padel (Apple Watch)",
        "Swimming": "Simning (Apple Watch)",
        "Rowing": "Rodd (Apple Watch)",
        "StairClimbing": "Trappmaskin (Apple Watch)",
        "HighIntensityIntervalTraining": "HIIT (Apple Watch)",
        "MixedCardio": "Kondition (Apple Watch)",
    }
    label = nice_map.get(cleaned, f"{cleaned or 'Träningspass'} (Apple Watch)")
    return label, "Run", "cardio"


def _merge_interval_hours(intervals: List[Tuple[float, float]]) -> float:
    """Slå ihop överlappande [start, slut]-tidsintervall (sekunder) till exakta timmar."""
    if not intervals:
        return 0.0
    sorted_iv = sorted((min(a, b), max(a, b)) for a, b in intervals if b > a)
    if not sorted_iv:
        return 0.0
    merged: List[Tuple[float, float]] = [sorted_iv[0]]
    for st_t, en_t in sorted_iv[1:]:
        prev_s, prev_e = merged[-1]
        if st_t <= prev_e:
            merged[-1] = (prev_s, max(prev_e, en_t))
        else:
            merged.append((st_t, en_t))
    return sum(e - s for s, e in merged) / 3600.0


def _pick_sleep_stage_totals(
    src_map: Dict[str, Dict[str, List[Tuple[float, float]]]],
) -> Dict[str, float]:
    """Välj primär sömnkälla (Apple Watch / stadieindelad sömn) och undvik dubbelräkning."""
    candidates: List[Tuple[int, int, str, Dict[str, float]]] = []
    for src_name, stages in src_map.items():
        deep = _merge_interval_hours(stages["deep"])
        rem = _merge_interval_hours(stages["rem"])
        core = _merge_interval_hours(stages["core"])
        other = _merge_interval_hours(stages["other"])
        awake = _merge_interval_hours(stages["awake"])

        # Räkna totalen som unionen av aktiva sömnintervall så överlapp aldrig dubbleras
        staged_tot = _merge_interval_hours(stages["deep"] + stages["rem"] + stages["core"])
        is_watch = 1 if "watch" in src_name.lower() else 0
        if staged_tot > 0.2:
            candidates.append(
                (
                    1,
                    is_watch,
                    src_name,
                    {"total": staged_tot, "deep": deep, "rem": rem, "core": core, "awake": awake},
                )
            )
        elif other > 0.2:
            candidates.append(
                (
                    0,
                    is_watch,
                    src_name,
                    {"total": other, "deep": 0.0, "rem": 0.0, "core": other, "awake": awake},
                )
            )
    if not candidates:
        return {"total": 0.0, "deep": 0.0, "rem": 0.0, "core": 0.0, "awake": 0.0}
    candidates.sort(key=lambda item: (item[0], item[1], item[3]["total"] <= 14.0, item[3]["total"]), reverse=True)
    return candidates[0][3]


def _upsert_batched(supabase: Client, table: str, rows: List[Dict[str, Any]], on_conflict: str, chunk: int = 40) -> None:
    """Upserta listor i säkra batchar till Supabase."""
    for i in range(0, len(rows), chunk):
        supabase.table(table).upsert(rows[i : i + chunk], on_conflict=on_conflict).execute()


def import_apple_health_zip(zip_source: Any, days_back: int = 365) -> Dict[str, int]:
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
    sleep_by_day: Dict[str, Dict[str, Dict[str, List[Tuple[float, float]]]]] = defaultdict(
        lambda: defaultdict(lambda: {"deep": [], "rem": [], "core": [], "other": [], "awake": []})
    )
    weight_by_day: Dict[str, float] = {}
    height_by_day: Dict[str, float] = {}
    workout_candidates: List[Dict[str, Any]] = []
    route_gpx_entries: List[Tuple[datetime, str]] = []
    strength_parsed: List[Dict[str, Any]] = []

    if isinstance(zip_source, (bytes, bytearray)):
        zip_stream: Any = io.BytesIO(zip_source)
    else:
        zip_source.seek(0)
        zip_stream = zip_source

    with zipfile.ZipFile(zip_stream) as zf:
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
            root = None
            depth = 0
            context = ET.iterparse(xml_stream, events=("start", "end"))
            for event, elem in context:
                if event == "start":
                    if root is None:
                        root = elem
                    depth += 1
                    continue

                depth -= 1
                tag = elem.tag.rsplit("}", 1)[-1]

                if depth == 1 and tag == "Record":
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
                                    if t2 > t1:
                                        iv = (t1.timestamp(), t2.timestamp())
                                        wake_d = end_raw[:10]
                                        if "AsleepDeep" in val_raw:
                                            sleep_by_day[wake_d][src]["deep"].append(iv)
                                        elif "AsleepREM" in val_raw:
                                            sleep_by_day[wake_d][src]["rem"].append(iv)
                                        elif "AsleepCore" in val_raw:
                                            sleep_by_day[wake_d][src]["core"].append(iv)
                                        elif "Awake" in val_raw:
                                            sleep_by_day[wake_d][src]["awake"].append(iv)
                                        elif "Asleep" in val_raw:
                                            sleep_by_day[wake_d][src]["other"].append(iv)
                                except ValueError:
                                    pass
                    elem.clear()
                    if root is not None:
                        root.clear()

                elif depth == 1 and tag == "WorkoutRoute":
                    route_start_raw = elem.attrib.get("startDate", "")
                    route_dt = _parse_apple_timestamp(route_start_raw)
                    for sub in elem.iter():
                        if sub.tag.rsplit("}", 1)[-1] == "FileReference":
                            ref_p = (sub.attrib.get("path") or "").lstrip("/").lower()
                            matched = gpx_index.get(ref_p) or gpx_index.get(ref_p.rsplit("/", 1)[-1])
                            if matched and route_dt is not None:
                                route_gpx_entries.append((route_dt, matched))
                            break
                    elem.clear()
                    if root is not None:
                        root.clear()

                elif depth == 1 and tag == "Workout":
                    start_raw = elem.attrib.get("startDate", "")
                    end_raw = elem.attrib.get("endDate", "")
                    d_str = start_raw[:10]
                    if len(d_str) == 10 and d_str >= cutoff_str and len(start_raw) >= 19:
                        act_type = elem.attrib.get("workoutActivityType", "HKWorkoutActivityTypeRunning")
                        start_dt = _parse_apple_timestamp(start_raw) or datetime.now(timezone.utc)
                        end_dt = _parse_apple_timestamp(end_raw)

                        dur_val = safe_float(elem.attrib.get("duration"), 0.0) or 0.0
                        dur_unit = elem.attrib.get("durationUnit", "min").lower()
                        if dur_unit in ("s", "sec", "seconds"):
                            dur_min = dur_val / 60.0
                        elif dur_unit in ("h", "hr", "hrs", "hour", "hours"):
                            dur_min = dur_val * 60.0
                        else:
                            dur_min = dur_val
                        if dur_min <= 0 and end_dt is not None:
                            dur_min = max(0.5, (end_dt - start_dt).total_seconds() / 60.0)

                        dist_val = safe_float(elem.attrib.get("totalDistance"), 0.0) or 0.0
                        dist_unit = elem.attrib.get("totalDistanceUnit", "km").lower()
                        if dist_unit == "m":
                            dist_m = dist_val
                        elif dist_unit == "mi":
                            dist_m = dist_val * 1609.344
                        else:
                            dist_m = dist_val * 1000.0

                        cal_val = safe_float(elem.attrib.get("totalEnergyBurned"), 0.0) or 0.0
                        cal_unit = elem.attrib.get("totalEnergyBurnedUnit", "kcal").lower()
                        if cal_unit == "kj":
                            cal_val = cal_val / 4.184

                        avg_hr = None
                        max_hr = None
                        elev_gain_m = 0.0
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
                                    if s_u == "m":
                                        dist_m = s_d
                                    elif s_u == "mi":
                                        dist_m = s_d * 1609.344
                                    else:
                                        dist_m = s_d * 1000.0
                                elif "ActiveEnergyBurned" in st_t and cal_val <= 0:
                                    s_c = safe_float(sub.attrib.get("sum"), 0.0) or 0.0
                                    s_cu = sub.attrib.get("unit", "kcal").lower()
                                    cal_val = (s_c / 4.184) if s_cu == "kj" else s_c
                            elif st_tag == "MetadataEntry":
                                m_key = sub.attrib.get("key", "")
                                if m_key == "HKElevationAscended":
                                    m_val_raw = sub.attrib.get("value", "")
                                    num_match = re.search(r"([0-9]+(?:[.,][0-9]+)?)", m_val_raw)
                                    if num_match:
                                        parsed_el = safe_float(num_match.group(1).replace(",", "."), 0.0) or 0.0
                                        elev_gain_m = (parsed_el / 100.0) if "cm" in m_val_raw.lower() else parsed_el
                            elif st_tag == "FileReference":
                                ref_p = (sub.attrib.get("path") or "").lstrip("/").lower()
                                gpx_path = gpx_index.get(ref_p) or gpx_index.get(ref_p.rsplit("/", 1)[-1]) or gpx_path

                        nice_name, sport_t, category = _map_activity_sport(act_type)
                        if category == "strength":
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
                            workout_candidates.append(
                                {
                                    "start_dt": start_dt,
                                    "gpx_path": gpx_path,
                                    "nice_name": nice_name,
                                    "sport_t": sport_t,
                                    "dur_min": dur_min,
                                    "dist_m": dist_m,
                                    "cal_val": cal_val,
                                    "avg_hr": avg_hr,
                                    "max_hr": max_hr,
                                    "elev_gain_m": elev_gain_m,
                                }
                            )
                    elem.clear()
                    if root is not None:
                        root.clear()

                elif depth == 1:
                    elem.clear()
                    if root is not None:
                        root.clear()

        workouts_parsed: List[Dict[str, Any]] = []
        for cand in workout_candidates:
            start_dt = cand["start_dt"]
            gpx_path = cand["gpx_path"]
            if not gpx_path and route_gpx_entries:
                best_diff = 181.0
                for route_dt, r_path in route_gpx_entries:
                    diff_s = abs((route_dt - start_dt).total_seconds())
                    if diff_s < best_diff:
                        best_diff = diff_s
                        gpx_path = r_path

            nice_name = cand["nice_name"]
            sport_t = cand["sport_t"]
            cal_val = cand["cal_val"]
            avg_hr = cand["avg_hr"]
            max_hr = cand["max_hr"]
            elev_gain_m = cand["elev_gain_m"]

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
                    continue
                except Exception:
                    pass

            moving_s = max(1, int(round(cand["dur_min"] * 60.0)))
            dist_m = cand["dist_m"]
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
                    "total_elevation_gain": round(elev_gain_m, 1),
                    "average_speed": avg_spd,
                    "gap_speed": avg_spd,
                    "calories": round(cal_val) if cal_val > 0 else None,
                    "average_heartrate": round(avg_hr, 1) if avg_hr else None,
                    "max_heartrate": round(max_hr, 1) if max_hr else None,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            )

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

    sleep_rows: List[Dict[str, Any]] = []
    for d_str, src_map in sorted(sleep_by_day.items()):
        picked = _pick_sleep_stage_totals(src_map)
        tot = picked["total"]
        if tot <= 0.2:
            continue
        sc = max(0, min(100, int(round((tot / 8.0) * 100.0))))
        rhr = round(sum(rhr_by_day[d_str]) / len(rhr_by_day[d_str]), 1) if rhr_by_day.get(d_str) else None
        resp = round(sum(resp_by_day[d_str]) / len(resp_by_day[d_str]), 1) if resp_by_day.get(d_str) else None
        sleep_rows.append(
            {
                "sleep_date": d_str,
                "total_hours": round(tot, 2),
                "deep_hours": round(picked["deep"], 2),
                "rem_hours": round(picked["rem"], 2),
                "core_hours": round(picked["core"], 2),
                "awake_hours": round(picked["awake"], 2),
                "sleep_score": sc,
                "resting_hr": rhr,
                "respiratory_rate": resp,
                "source": "apple_health_export",
            }
        )
    if sleep_rows:
        _upsert_batched(supabase, "sleep", sleep_rows, on_conflict="sleep_date")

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

    workouts_clean = _deduplicate_workouts_by_id(workouts_parsed)
    if workouts_clean:
        _upsert_batched(supabase, "workouts", workouts_clean, on_conflict="strava_id", chunk=25)

    inserted_str = 0
    if strength_parsed:
        existing_s = supabase.table("strength_logs").select("workout_date, session_name").execute().data or []
        seen_s = {(str(r.get("workout_date")), str(r.get("session_name"))) for r in existing_s}
        deduped_s: List[Dict[str, Any]] = []
        for row in strength_parsed:
            key_s = (row["workout_date"], row["session_name"])
            if key_s not in seen_s:
                seen_s.add(key_s)
                deduped_s.append(row)
        if deduped_s:
            for i in range(0, len(deduped_s), 40):
                supabase.table("strength_logs").insert(deduped_s[i : i + 40]).execute()
            inserted_str = len(deduped_s)

    return {
        "recovery": len(rec_rows),
        "sleep": len(sleep_rows),
        "workouts": len(workouts_clean),
        "strength": inserted_str,
        "body": len(body_rows),
    }


def _extract_qty_unit(val: Any, default_unit: str = "") -> Tuple[Optional[float], str]:
    """Läs ut (värde, enhet) från Health Auto Export-fält som kan vara dict eller tal."""
    if isinstance(val, dict):
        qty = safe_float(val.get("qty"))
        unit = str(val.get("units") or val.get("unit") or default_unit).strip().lower()
        return qty, unit
    return safe_float(val), default_unit.strip().lower()


def import_health_auto_export_json(raw_bytes: bytes) -> Dict[str, int]:
    """Parsa JSON-export från iOS-appen Health Auto Export och upserta till Supabase."""
    supabase = init_supabase()
    if supabase is None:
        raise RuntimeError("Supabase är inte konfigurerat i Secrets.")

    payload = json.loads(raw_bytes.decode("utf-8"))
    root_data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    raw_workouts = root_data.get("workouts") or []
    raw_metrics = root_data.get("metrics") or []

    workouts_parsed: List[Dict[str, Any]] = []
    strength_parsed: List[Dict[str, Any]] = []

    for w in raw_workouts:
        if not isinstance(w, dict):
            continue
        start_raw = str(w.get("start") or w.get("startDate") or "")
        end_raw = str(w.get("end") or w.get("endDate") or "")
        start_dt = _parse_apple_timestamp(start_raw)
        if start_dt is None:
            continue
        end_dt = _parse_apple_timestamp(end_raw)

        dur_val, dur_unit = _extract_qty_unit(w.get("duration"))
        span_sec = (end_dt - start_dt).total_seconds() if end_dt else None
        if dur_val is None or dur_val <= 0:
            moving_s = max(1, int(round(span_sec or 1800.0)))
        elif "min" in dur_unit:
            moving_s = max(1, int(round(dur_val * 60.0)))
        elif "h" in dur_unit:
            moving_s = max(1, int(round(dur_val * 3600.0)))
        elif "s" in dur_unit:
            moving_s = max(1, int(round(dur_val)))
        elif span_sec and abs(span_sec - dur_val * 60.0) < abs(span_sec - dur_val):
            moving_s = max(1, int(round(dur_val * 60.0)))
        else:
            moving_s = max(1, int(round(dur_val)))

        dist_val, dist_unit = _extract_qty_unit(w.get("distance") if w.get("distance") is not None else w.get("totalDistance"), "km")
        if dist_val is None:
            dist_m = 0.0
        elif dist_unit == "m":
            dist_m = dist_val
        elif dist_unit == "mi":
            dist_m = dist_val * 1609.344
        else:
            dist_m = dist_val * 1000.0

        cal_src = w.get("activeEnergyBurned") if w.get("activeEnergyBurned") is not None else w.get("totalEnergyBurned")
        if cal_src is None:
            cal_src = w.get("activeEnergy")
        cal_val, cal_unit = _extract_qty_unit(cal_src, "kcal")
        if cal_val is not None and cal_unit == "kj":
            cal_val = cal_val / 4.184

        avg_hr, _ = _extract_qty_unit(w.get("avgHeartRate"))
        max_hr, _ = _extract_qty_unit(w.get("maxHeartRate"))
        if isinstance(w.get("heartRate"), dict):
            avg_hr = avg_hr or safe_float(w["heartRate"].get("avg"))
            max_hr = max_hr or safe_float(w["heartRate"].get("max"))
        hr_pts = [safe_float(p.get("qty")) for p in (w.get("heartRateData") or []) if isinstance(p, dict)]
        hr_pts_clean = [h for h in hr_pts if h is not None and h > 0]
        if hr_pts_clean:
            avg_hr = avg_hr or (sum(hr_pts_clean) / len(hr_pts_clean))
            max_hr = max_hr or max(hr_pts_clean)

        elev_val, elev_unit = _extract_qty_unit(w.get("elevationUp") if w.get("elevationUp") is not None else w.get("elevation"), "m")
        elev_m = (elev_val / 100.0) if (elev_val and elev_unit == "cm") else (elev_val or 0.0)

        route_pts = w.get("route") or []
        coords: List[Tuple[float, float]] = []
        for pt in route_pts:
            if not isinstance(pt, dict):
                continue
            lat = safe_float(pt.get("lat") if pt.get("lat") is not None else pt.get("latitude"))
            lon = safe_float(pt.get("lon") if pt.get("lon") is not None else pt.get("longitude"))
            if lat is not None and lon is not None:
                coords.append((lat, lon))
        encoded_poly = None
        start_latlng = None
        if len(coords) >= 2:
            step = max(1, len(coords) // 600)
            sampled = coords[::step]
            if sampled[-1] != coords[-1]:
                sampled.append(coords[-1])
            encoded_poly = polyline.encode(sampled)
            start_latlng = [coords[0][0], coords[0][1]]

        raw_name = str(w.get("name") or w.get("workoutActivityType") or "Workout")
        nice_name, sport_t, category = _map_activity_sport(raw_name)
        if category == "strength":
            hr_txt = f"{int(round(avg_hr))} bpm" if avg_hr else "–"
            strength_parsed.append(
                {
                    "workout_date": start_dt.date().isoformat(),
                    "session_name": raw_name,
                    "muscle_groups": ["Bröst", "Rygg", "Ben/Glutes"],
                    "exercise": "Styrkepass (Apple Hälsa)",
                    "sets": 1,
                    "reps": 1,
                    "weight_kg": 0,
                    "notes": f"{int(round(moving_s / 60.0))} min · Snittpuls {hr_txt}",
                }
            )
        else:
            avg_spd = round(dist_m / float(moving_s), 4) if dist_m > 0 else None
            workouts_parsed.append(
                {
                    "strava_id": int(start_dt.timestamp()),
                    "name": raw_name if len(raw_name) > 2 else nice_name,
                    "sport_type": sport_t,
                    "start_date": start_dt.isoformat(),
                    "distance_m": round(dist_m, 1),
                    "moving_time_s": moving_s,
                    "elapsed_time_s": moving_s,
                    "total_elevation_gain": round(elev_m, 1),
                    "average_speed": avg_spd,
                    "gap_speed": avg_spd,
                    "calories": round(cal_val) if cal_val and cal_val > 0 else None,
                    "average_heartrate": round(avg_hr, 1) if avg_hr else None,
                    "max_heartrate": round(max_hr, 1) if max_hr else None,
                    "summary_polyline": encoded_poly,
                    "start_latlng": start_latlng,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            )

    steps_day: Dict[str, float] = defaultdict(float)
    cal_day: Dict[str, float] = defaultdict(float)
    hrv_day: Dict[str, List[float]] = defaultdict(list)
    rhr_day: Dict[str, List[float]] = defaultdict(list)
    resp_day: Dict[str, List[float]] = defaultdict(list)
    weight_day: Dict[str, float] = {}
    sleep_day: Dict[str, Dict[str, float]] = {}

    for m in raw_metrics:
        if not isinstance(m, dict):
            continue
        m_name = str(m.get("name") or "").strip().lower()
        m_unit = str(m.get("units") or m.get("unit") or "").strip().lower()
        for pt in m.get("data") or []:
            if not isinstance(pt, dict):
                continue
            d_str = str(pt.get("date") or "")[:10]
            if len(d_str) != 10:
                continue
            if "step" in m_name or "steg" in m_name:
                v = safe_float(pt.get("qty"))
                if v and v > 0:
                    steps_day[d_str] += v
            elif "active_energy" in m_name or "aktiv energi" in m_name:
                v = safe_float(pt.get("qty"))
                if v and v > 0:
                    cal_day[d_str] += (v / 4.184) if m_unit == "kj" else v
            elif "heart_rate_variability" in m_name or "hrv" in m_name:
                v = safe_float(pt.get("qty"))
                if v and v > 0:
                    hrv_day[d_str].append(v)
            elif "resting_heart_rate" in m_name or "vilopuls" in m_name:
                v = safe_float(pt.get("qty"))
                if v and v > 0:
                    rhr_day[d_str].append(v)
            elif "respiratory" in m_name or "andning" in m_name:
                v = safe_float(pt.get("qty"))
                if v and v > 0:
                    resp_day[d_str].append(v)
            elif "weight" in m_name or "vikt" in m_name:
                v = safe_float(pt.get("qty"))
                if v and v > 0:
                    weight_day[d_str] = v
            elif "sleep" in m_name or "sömn" in m_name:
                deep = safe_float(pt.get("deep"), 0.0) or 0.0
                rem = safe_float(pt.get("rem"), 0.0) or 0.0
                core = safe_float(pt.get("core"), 0.0) or 0.0
                awake = safe_float(pt.get("awake"), 0.0) or 0.0
                tot = safe_float(pt.get("totalSleep") if pt.get("totalSleep") is not None else pt.get("asleep"), 0.0) or 0.0
                if tot <= 0:
                    tot = deep + rem + core
                if tot > 24 or "min" in m_unit:
                    deep, rem, core, awake, tot = deep / 60.0, rem / 60.0, core / 60.0, awake / 60.0, tot / 60.0
                if tot > 0.2:
                    sleep_day[d_str] = {"total": tot, "deep": deep, "rem": rem, "core": core, "awake": awake}

    all_rec_dates = set(steps_day.keys()) | set(cal_day.keys()) | set(hrv_day.keys()) | set(rhr_day.keys())
    rec_rows: List[Dict[str, Any]] = []
    for d_str in sorted(all_rec_dates):
        day_hrv = round(sum(hrv_day[d_str]) / len(hrv_day[d_str]), 1) if hrv_day.get(d_str) else None
        day_rhr = round(sum(rhr_day[d_str]) / len(rhr_day[d_str]), 1) if rhr_day.get(d_str) else None
        idx_val = None
        if day_hrv is not None or day_rhr is not None:
            idx_val = max(20, min(100, int(round(65.0 + ((day_hrv - 55.0) * 0.6 if day_hrv else 0.0) + ((52.0 - day_rhr) * 1.2 if day_rhr else 0.0)))))
        rec_rows.append(
            {
                "log_date": d_str,
                "steps": int(round(steps_day.get(d_str, 0.0))),
                "active_calories": round(cal_day.get(d_str, 0.0), 1),
                "hrv_ms": day_hrv,
                "resting_hr": day_rhr,
                "recovery_index": idx_val,
                "source": "health_auto_export",
            }
        )
    if rec_rows:
        _upsert_batched(supabase, "recovery", rec_rows, on_conflict="log_date")

    sleep_rows: List[Dict[str, Any]] = []
    for d_str, stg in sorted(sleep_day.items()):
        tot = stg["total"]
        sc = max(0, min(100, int(round((tot / 8.0) * 100.0))))
        sleep_rows.append(
            {
                "sleep_date": d_str,
                "total_hours": round(tot, 2),
                "deep_hours": round(stg["deep"], 2),
                "rem_hours": round(stg["rem"], 2),
                "core_hours": round(stg["core"], 2),
                "awake_hours": round(stg["awake"], 2),
                "sleep_score": sc,
                "resting_hr": round(sum(rhr_day[d_str]) / len(rhr_day[d_str]), 1) if rhr_day.get(d_str) else None,
                "respiratory_rate": round(sum(resp_day[d_str]) / len(resp_day[d_str]), 1) if resp_day.get(d_str) else None,
                "source": "health_auto_export",
            }
        )
    if sleep_rows:
        _upsert_batched(supabase, "sleep", sleep_rows, on_conflict="sleep_date")

    body_rows = [{"measured_date": d, "weight_kg": round(w, 1), "height_cm": None} for d, w in sorted(weight_day.items())]
    if body_rows:
        _upsert_batched(supabase, "body", body_rows, on_conflict="measured_date")

    workouts_clean = _deduplicate_workouts_by_id(workouts_parsed)
    if workouts_clean:
        _upsert_batched(supabase, "workouts", workouts_clean, on_conflict="strava_id", chunk=25)

    inserted_str = 0
    if strength_parsed:
        existing_s = supabase.table("strength_logs").select("workout_date, session_name").execute().data or []
        seen_s = {(str(r.get("workout_date")), str(r.get("session_name"))) for r in existing_s}
        deduped_s: List[Dict[str, Any]] = []
        for row in strength_parsed:
            key_s = (row["workout_date"], row["session_name"])
            if key_s not in seen_s:
                seen_s.add(key_s)
                deduped_s.append(row)
        if deduped_s:
            for i in range(0, len(deduped_s), 40):
                supabase.table("strength_logs").insert(deduped_s[i : i + 40]).execute()
            inserted_str = len(deduped_s)

    return {
        "recovery": len(rec_rows),
        "sleep": len(sleep_rows),
        "workouts": len(workouts_clean),
        "strength": inserted_str,
        "body": len(body_rows),
    }


def get_sync_freshness_items(
    workouts_df: pd.DataFrame,
    strength_df: pd.DataFrame,
    sleep_df: pd.DataFrame,
    recovery_df: pd.DataFrame,
) -> List[Dict[str, Any]]:
    """Beräkna senaste synkdatum och antal dagar sedan för varje datakategori i Supabase."""
    today = date.today()
    items: List[Dict[str, Any]] = []

    def _latest_date(df: pd.DataFrame, col: str) -> Optional[date]:
        if df.empty or col not in df.columns:
            return None
        s = pd.to_datetime(df[col], utc=True, errors="coerce").dropna()
        return s.max().date() if not s.empty else None

    rec_valid = recovery_df
    if not recovery_df.empty and "steps" in recovery_df.columns:
        steps_s = pd.to_numeric(recovery_df["steps"], errors="coerce").fillna(0)
        hrv_s = pd.to_numeric(recovery_df.get("hrv_ms"), errors="coerce")
        rec_nz = recovery_df[(steps_s > 0) | hrv_s.notna()]
        if not rec_nz.empty:
            rec_valid = rec_nz

    specs = [
        ("Löppass", _latest_date(workouts_df, "start_date")),
        ("Styrka", _latest_date(strength_df, "workout_date")),
        ("Sömn", _latest_date(sleep_df, "sleep_date")),
        ("Steg / HRV", _latest_date(rec_valid, "log_date")),
    ]
    for label, dt_val in specs:
        if dt_val is None:
            items.append({"label": label, "date_str": "Saknas", "days_ago": None, "color": STRAVA_ORANGE, "sub": "Ingen data"})
        else:
            days_ago = max(0, (today - dt_val).days)
            if days_ago <= 3:
                col, sub = APPLE_GREEN, "Aktuell"
            elif days_ago <= 14:
                col, sub = APPLE_YELLOW, f"{days_ago} d sedan"
            else:
                col, sub = STRAVA_ORANGE, f"{days_ago} d sedan"
            items.append({"label": label, "date_str": dt_val.isoformat(), "days_ago": days_ago, "color": col, "sub": sub})
    return items


def render_apple_health_zip_importer(key_suffix: str = "main", expanded: bool = False) -> None:
    """Rendera uploader för Apple Hälsa export.zip och Health Auto Export .json."""
    with st.expander("📦 Importera ALL historik (Apple Hälsa .zip / Health Auto Export .json)", expanded=expanded):
        st.caption(
            "På iPhone: Öppna **Apple Hälsa** → tryck på din **profilbild (HK)** → scrolla längst ner → "
            "**Exportera all hälsodata** → ladda upp `export.zip` (eller en `.json`-fil från *Health Auto Export*)."
        )
        c1, c2 = st.columns([2, 1])
        with c1:
            up_file = st.file_uploader(
                "Välj export.zip från Apple Hälsa eller .json från Health Auto Export",
                type=["zip", "json"],
                key=f"ah_zip_{key_suffix}",
            )
        with c2:
            days_choice = st.selectbox(
                "Hur långt bakåt? (.zip)",
                options=[90, 180, 365, 0],
                index=2,
                format_func=lambda d: "Alla år" if d == 0 else f"Senaste {d} dagarna",
                key=f"ah_days_{key_suffix}",
            )

        if st.button("Läs in all historik till Supabase", type="primary", disabled=up_file is None, key=f"ah_btn_{key_suffix}"):
            is_json = str(getattr(up_file, "name", "")).lower().endswith(".json")
            spin_txt = "Läser in Health Auto Export (.json) till Supabase..." if is_json else "Streamar export.xml och synkar steg, sömn, vilopuls, HRV och pass..."
            with st.spinner(spin_txt):
                try:
                    if is_json:
                        stats = import_health_auto_export_json(up_file.getvalue())
                    else:
                        stats = import_apple_health_zip(up_file, days_back=int(days_choice))
                    clear_data_cache()
                    st.success(
                        f"Klart! Synkade {stats['recovery']} dagars steg/HRV, {stats['sleep']} sömnnätter, "
                        f"{stats['workouts']} träningspass och {stats['strength']} styrkepass."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Kunde inte läsa filen: {exc}")


# =============================================================================
# Flik 1: ❤️ Översikt (Apple Hälsa & Fitness utan dubbletter)
# =============================================================================
def render_overview_tab(
    workouts_df: pd.DataFrame,
    strength_df: pd.DataFrame,
    sleep_df: pd.DataFrame,
    recovery_df: pd.DataFrame,
    goals_df: Optional[pd.DataFrame] = None,
    is_mobile: bool = True,
) -> None:
    """Rendera Flik 1: Enhetsanpassad Apple HIG-översikt (2-kolumn dator / stapel iPhone)."""
    st.markdown('<div class="apple-large-title">Översikt</div>', unsafe_allow_html=True)
    today = date.today()
    sync_items = get_sync_freshness_items(workouts_df, strength_df, sleep_df, recovery_df)
    w_days = [it["days_ago"] for it in sync_items if it["label"] in ("Löppass", "Styrka") and it["days_ago"] is not None]
    w_dates = [it["date_str"] for it in sync_items if it["label"] in ("Löppass", "Styrka") and it["days_ago"] is not None]
    if not w_days or min(w_days) > 7:
        latest_w_txt = max(w_dates) if w_dates else "saknas"
        st.markdown(
            "".join(
                [
                    f'<div class="apple-card" style="border-left: 3px solid {STRAVA_ORANGE}; padding: 10px 14px; margin-bottom: 12px;">',
                    '<div style="font-size:0.84rem; font-weight:700; color:#ffffff;">📡 Väntar på nyare träningspass</div>',
                    f'<div style="font-size:0.78rem; color:{MUTED_TEXT}; margin-top:2px;">Senaste träningspasset i Supabase är från <strong>{esc(latest_w_txt)}</strong>. Öppna <strong>👤 Du → Synkstatus &amp; Import</strong> för att läsa in nya pass från Apple Hälsa.</div>',
                    '</div>',
                ]
            ),
            unsafe_allow_html=True,
        )

    today_steps = "–"
    steps_sub = "Väntar på iOS-genväg"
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
            slp_dt = latest_slp.get("sleep_date_dt")
            dt_lbl = f" · {slp_dt.strftime('%d/%m')}" if pd.notna(slp_dt) else ""
            sleep_sub = f"{format_hours_hm(hrs)}{dt_lbl}"

    streak_weeks = compute_training_streak_weeks(workouts_df, strength_df)
    pinned_html = "".join(
        [
            build_kpi_card_html("Steg", today_steps, steps_sub, accent=RING_STAND, icon="👟"),
            build_kpi_card_html("Sömnpoäng", sleep_score_str, sleep_sub, accent=APPLE_PURPLE, icon="🛌"),
            build_kpi_card_html("Återhämtning", recovery_val, recovery_sub, accent=RING_EXERCISE, icon="🔋"),
            build_kpi_card_html("Träningssvit", f"{streak_weeks} v", "Veckor i rad", accent=STRAVA_ORANGE, icon="🔥"),
        ]
    )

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

    def _render_recent_feed() -> None:
        if feed_items:
            st.markdown('<div class="section-title">⚡ Senaste träningspass</div>', unsafe_allow_html=True)
            feed_items.sort(key=lambda x: x["dt"], reverse=True)
            rows_html: List[str] = []
            for item in feed_items[:5]:
                rows_html.append(
                    f'<div class="apple-list-row">'
                    f'<div style="display:flex; align-items:center; gap:12px;">'
                    f'<div class="activity-icon">{item["icon"]}</div>'
                    f'<div>'
                    f'<div style="font-weight:700; color:#ffffff; font-size:0.93rem;">{esc(item["title"])}</div>'
                    f'<div style="font-size:0.75rem; color:#8e8e93;">{esc(item["sub"])}</div>'
                    f'</div>'
                    f'</div>'
                    f'<div style="font-weight:800; color:{STRAVA_ORANGE}; font-size:0.98rem; white-space:nowrap;">'
                    f'{esc(item["metric"])}'
                    f'</div>'
                    f'</div>'
                )
            st.markdown(f'<div class="apple-list">{"".join(rows_html)}</div>', unsafe_allow_html=True)
        else:
            st.caption("Inga pass synkade ännu. Importera via 👤 Du → Synk & Import från iPhone.")

    if is_mobile:
        render_activity_rings_card(workouts_df, strength_df, recovery_df)
        st.markdown(f'<div class="kpi-grid-2">{pinned_html}</div>', unsafe_allow_html=True)
        render_training_load_card(workouts_df, strength_df, recovery_df, sleep_df)
        render_four_week_calendar(workouts_df, strength_df)
        _render_recent_feed()
    else:
        ov_left, ov_right = st.columns([1.15, 1.0])
        with ov_left:
            render_activity_rings_card(workouts_df, strength_df, recovery_df)
            render_training_load_card(workouts_df, strength_df, recovery_df, sleep_df)
        with ov_right:
            st.markdown(
                f'<div class="kpi-grid-2" style="grid-template-columns: repeat(2, minmax(0, 1fr));">{pinned_html}</div>',
                unsafe_allow_html=True,
            )
            render_four_week_calendar(workouts_df, strength_df)
            _render_recent_feed()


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


def render_running_tab(workouts_df: pd.DataFrame, goals_df: pd.DataFrame, is_mobile: bool = True) -> None:
    """Rendera Flik 2: Löpning i Strava-stil med Hero GPS-karta först och import längst ner."""
    if workouts_df.empty:
        st.markdown('<div class="apple-large-title">Löpning</div>', unsafe_allow_html=True)
        render_category_goals(goals_df, "Löpning")
        st.info("Inga löppass finns i Supabase ännu. Importera ett pass nedan.")
        render_iphone_workout_importer(expanded=True)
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
        "Välj pass",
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

    run_dt_str = run["dt"].tz_convert("Europe/Stockholm").strftime("%d %b %Y kl. %H:%M") if pd.notna(run["dt"]) else ""
    run_title = str(run.get("name") or "Löppass")

    splits = parse_json_field(run.get("splits_metric"), [])
    has_splits = isinstance(splits, list) and len(splits) > 0

    encoded_poly = run.get("summary_polyline") or ""
    coords: List[Tuple[float, float]] = []
    if isinstance(encoded_poly, str) and encoded_poly.strip():
        try:
            coords = polyline.decode(encoded_poly.strip())
        except Exception:
            coords = []

    # 1. Hero GPS-karta högst upp i Strava-stil (före all statistik)
    if len(coords) >= 2:
        map_style = st.radio(
            "Kartstil",
            options=["Mörk", "Topografisk", "Satellit"],
            horizontal=True,
            key=f"map_style_{selected_idx}",
        )
        tile_map = {
            "Mörk": ("https://tile.openstreetmap.org/{z}/{x}/{y}.png", "OpenStreetMap"),
            "Topografisk": ("https://tile.opentopomap.org/{z}/{x}/{y}.png", "OpenTopoMap"),
            "Satellit": (
                "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                "Esri World Imagery",
            ),
        }
        tile_url, tile_attr = tile_map[map_style]
        lats = [c[0] for c in coords]
        lons = [c[1] for c in coords]
        center_loc = [(min(lats) + max(lats)) / 2.0, (min(lons) + max(lons)) / 2.0]
        zoom_lvl = compute_map_zoom(coords)
        fmap = folium.Map(
            location=center_loc,
            zoom_start=zoom_lvl,
            tiles=tile_url,
            attr=tile_attr,
            control_scale=False,
        )
        if map_style == "Mörk":
            fmap.get_root().header.add_child(
                folium.Element(
                    "<style>.leaflet-tile-pane { filter: invert(94%) hue-rotate(185deg) saturate(145%) brightness(86%) contrast(104%); } .leaflet-control-attribution { display:none !important; }</style>"
                )
            )
        folium.PolyLine(coords, color="#111111", weight=7.5, opacity=0.85).add_to(fmap)
        folium.PolyLine(coords, color=STRAVA_ORANGE, weight=4.5, opacity=0.98).add_to(fmap)
        folium.CircleMarker(
            location=coords[0],
            radius=7,
            color="#ffffff",
            weight=2,
            fill=True,
            fill_color="#84cc16",
            fill_opacity=1.0,
            tooltip="Start",
        ).add_to(fmap)
        folium.CircleMarker(
            location=coords[-1],
            radius=6,
            color="#ffffff",
            weight=2,
            fill=True,
            fill_color=APPLE_RED,
            fill_opacity=1.0,
            tooltip="Mål",
        ).add_to(fmap)
        fmap.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(24, 24), max_zoom=15)
        st_folium(
            fmap,
            use_container_width=True,
            height=(330 if is_mobile else 440),
            returned_objects=[],
            key=f"run_map_{run.get('strava_id', selected_idx)}_{map_style}",
        )

    # 2. Strava Dark Sheet Card direkt under kartan
    pace_clean = format_pace(avg_speed).replace(" ", "")
    hero_sheet = "".join(
        [
            '<div class="apple-card" style="border-radius: 22px; margin-top: 6px; padding: 16px 18px;">',
            '<div style="width:36px; height:4px; border-radius:999px; background:#3a3a3c; margin: 0 auto 12px auto;"></div>',
            '<div style="display:flex; align-items:center; gap:10px; margin-bottom:10px;">',
            '<div class="hk-avatar" style="width:30px; height:30px; font-size:0.75rem;">HK</div>',
            '<div>',
            '<div style="font-size:0.86rem; font-weight:700; color:#ffffff; line-height:1.15;">Hugo Kinhult</div>',
            f'<div style="font-size:0.74rem; color:{MUTED_TEXT};">🏃 {esc(run_dt_str)}</div>',
            '</div>',
            '</div>',
            f'<div style="font-size:1.38rem; font-weight:800; color:#ffffff; letter-spacing:-0.02em; margin-bottom:14px;">{esc(run_title)}</div>',
            '<div style="display:grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px 12px; text-align:center;">',
            f'<div><div style="font-size:0.74rem; color:{MUTED_TEXT};">Distans</div><div style="font-size:1.25rem; font-weight:800; color:#ffffff;">{dist_km:.2f} km</div></div>',
            f'<div><div style="font-size:0.74rem; color:{MUTED_TEXT};">Genomsnittligt tempo</div><div style="font-size:1.25rem; font-weight:800; color:{STRAVA_ORANGE};">{esc(pace_clean)}</div></div>',
            f'<div><div style="font-size:0.74rem; color:{MUTED_TEXT};">Tid i rörelse</div><div style="font-size:1.25rem; font-weight:800; color:#ffffff;">{esc(format_duration(moving_s))}</div></div>',
            f'<div><div style="font-size:0.74rem; color:{MUTED_TEXT};">Höjdökning</div><div style="font-size:1.25rem; font-weight:800; color:#ffffff;">{elev:.0f} m</div></div>',
            f'<div><div style="font-size:0.74rem; color:{MUTED_TEXT};">Energi</div><div style="font-size:1.25rem; font-weight:800; color:#ffffff;">{f"{calories} kcal" if calories is not None else "–"}</div></div>',
            f'<div><div style="font-size:0.74rem; color:{MUTED_TEXT};">Genomsnittlig puls</div><div style="font-size:1.25rem; font-weight:800; color:{APPLE_RED};">{f"{avg_hr} slag/min" if avg_hr is not None else "–"}</div></div>',
            '</div>',
            '</div>',
        ]
    )
    st.markdown(hero_sheet, unsafe_allow_html=True)

    sec_cards = "".join(
        [
            build_kpi_card_html("GAP-tempo", format_pace(gap_speed), "Lutningsjusterat", accent=APPLE_BLUE),
            build_kpi_card_html("Maxpuls", f"{max_hr} bpm" if max_hr is not None else "–", accent=APPLE_RED),
            build_kpi_card_html("Snittkraft", f"{avg_watts} W" if avg_watts is not None else "–", accent=RING_EXERCISE),
            build_kpi_card_html("Ansträngning", f"{suffer}" if suffer is not None else "–", "Relativ belastning", accent=STRAVA_ORANGE),
        ]
    )
    st.markdown(f'<div class="kpi-grid-2">{sec_cards}</div>', unsafe_allow_html=True)

    render_category_goals(goals_df, "Löpning")

    if has_splits:
        st.markdown('<div class="section-title">⏱️ Deltider per kilometer</div>', unsafe_allow_html=True)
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
            st.dataframe(pd.DataFrame(split_rows), use_container_width=True, hide_index=True, height=(280 if is_mobile else 380))

    # Grafer för Puls, Höjd och Effekt (endast om strömdata finns)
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
    has_hr_s = bool(x_col and "heartrate" in stream_df.columns and stream_df["heartrate"].notna().any())
    has_alt_s = bool(x_col and "altitude" in stream_df.columns and stream_df["altitude"].notna().any())
    has_w_s = bool(x_col and "watts" in stream_df.columns and stream_df["watts"].notna().any())

    if has_hr_s or has_alt_s or has_w_s:
        st.markdown('<div class="section-title">📊 Puls, Höjd & Effekt</div>', unsafe_allow_html=True)
        chart_items: List[Tuple[str, alt.Chart]] = []
        if has_hr_s:
            chart_items.append(
                (
                    "hr",
                    alt.Chart(stream_df)
                    .mark_area(color=APPLE_RED, opacity=0.35, line={"color": APPLE_RED, "strokeWidth": 2})
                    .encode(
                        x=alt.X(f"{x_col}:Q", title=x_title),
                        y=alt.Y("heartrate:Q", title="Puls (bpm)", scale=alt.Scale(zero=False)),
                        tooltip=[alt.Tooltip(f"{x_col}:Q", title=x_title), alt.Tooltip("heartrate:Q", title="Puls")],
                    ),
                )
            )
        if has_alt_s:
            chart_items.append(
                (
                    "alt",
                    alt.Chart(stream_df)
                    .mark_area(color=APPLE_BLUE, opacity=0.35, line={"color": APPLE_BLUE, "strokeWidth": 2})
                    .encode(
                        x=alt.X(f"{x_col}:Q", title=x_title),
                        y=alt.Y("altitude:Q", title="Höjd (m)", scale=alt.Scale(zero=False)),
                        tooltip=[alt.Tooltip(f"{x_col}:Q", title=x_title), alt.Tooltip("altitude:Q", title="Höjd")],
                    ),
                )
            )
        if has_w_s:
            chart_items.append(
                (
                    "watts",
                    alt.Chart(stream_df)
                    .mark_line(color=STRAVA_ORANGE, strokeWidth=2)
                    .encode(
                        x=alt.X(f"{x_col}:Q", title=x_title),
                        y=alt.Y("watts:Q", title="Effekt (W)", scale=alt.Scale(zero=False)),
                        tooltip=[alt.Tooltip(f"{x_col}:Q", title=x_title), alt.Tooltip("watts:Q", title="Watt")],
                    ),
                )
            )
        cols = st.columns(len(chart_items))
        for idx_c, (_, ch) in enumerate(chart_items):
            with cols[idx_c]:
                st.altair_chart(style_altair_dark(ch, height=210), use_container_width=True)

    # Pulszoner för valt pass (använd realistisk maxpuls >= 192 bpm)
    pass_max_hr = max(192, max_hr or 0)
    render_hr_zones_card(
        df.iloc[[selected_idx]],
        max_hr=pass_max_hr,
        title="💓 Pulszoner i passet",
        subtitle=f"Baserat på maxpuls {pass_max_hr} bpm",
    )

    best_efforts = parse_json_field(run.get("best_efforts"), [])
    segment_efforts = parse_json_field(run.get("segment_efforts"), [])
    has_awards = isinstance(best_efforts, list) and any(safe_int(e.get("pr_rank")) in (1, 2, 3) for e in best_efforts if isinstance(e, dict))
    has_segs = isinstance(segment_efforts, list) and len(segment_efforts) > 0

    if has_awards or has_segs:
        st.markdown('<div class="section-title">🏅 Utmärkelser & Segment</div>', unsafe_allow_html=True)
        if has_awards:
            for eff in best_efforts:
                if not isinstance(eff, dict):
                    continue
                pr_rank = safe_int(eff.get("pr_rank"))
                if pr_rank in (1, 2, 3):
                    medal = "🥇 PR #1" if pr_rank == 1 else ("🥈 #2" if pr_rank == 2 else "🥉 #3")
                    t_str = format_duration(eff.get("elapsed_time"))
                    st.markdown(
                        f'<div class="pr-card"><span class="strava-badge">{medal}</span>'
                        f'<strong style="margin-left:8px;">{esc(eff.get("name"))}</strong>'
                        f'<span style="float:right; font-weight:700; color:{STRAVA_ORANGE};">{esc(t_str)}</span></div>',
                        unsafe_allow_html=True,
                    )
        if has_segs:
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

    if not has_splits and not (has_hr_s or has_alt_s or has_w_s):
        st.caption("Deltider per km och detaljerade puls-/höjdgrafer visas automatiskt för pass som importerats från `.gpx` eller `export.zip`.")

    render_iphone_workout_importer(expanded=False)

    with st.expander("🗑️ Ta bort valt löppass"):
        st.caption("Tar bort detta pass permanent från Supabase.")
        if st.button("Bekräfta radering av pass", key=f"del_run_{run.get('strava_id', selected_idx)}"):
            sb = init_supabase()
            if sb and run.get("strava_id") is not None:
                sb.table("workouts").delete().eq("strava_id", int(run["strava_id"])).execute()
                clear_data_cache()
                st.success("Passet raderat.")
                st.rerun()


def _svg_muscle_group(
    muscle_name: str,
    info: Dict[str, Any],
    paths_html: List[str],
    extra_lines: Optional[List[str]] = None,
) -> str:
    """Bygg klick-/hover-vänlig SVG-grupp med återhämtningsfärg för en muskelgrupp."""
    color = info["color"]
    title = esc(f"{muscle_name}: {info['pct']}% ({info['label']})")
    body = [
        f'<g data-muscle="{esc(muscle_name)}" fill="{color}" fill-opacity="0.88" '
        f'stroke="#121216" stroke-width="1.25" stroke-linejoin="round">',
        f'<title>{title}</title>',
    ]
    body.extend(paths_html)
    if extra_lines:
        body.extend(extra_lines)
    body.append("</g>")
    return "".join(body)


def render_anatomical_muscle_svg(recovery_map: Dict[str, Dict[str, Any]]) -> None:
    """Rendera atletisk anatomisk muskelkarta (fram & bak) för alla 14 muskelgrupper."""
    fx, bx = 110.0, 330.0

    def pt(cx: float, s: int, dx: float, y: float) -> str:
        return f"{round(cx + s * dx, 1)},{round(y, 1)}"

    def poly(cx: float, pts: List[Tuple[float, float]]) -> List[str]:
        out: List[str] = []
        for s in (-1, 1):
            coords = " ".join(pt(cx, s, dx, y) for dx, y in pts)
            out.append(f'<polygon points="{coords}"/>')
        return out

    def mir(cx: float, builder: Any) -> List[str]:
        return [f'<path d="{builder(cx, s)}"/>' for s in (-1, 1)]

    def neutral_silhouette(cx: float, is_back: bool) -> str:
        # Neutral strukturell kontur (huvud, nacke, armar, händer, knän, fötter)
        head = (
            f'<path d="M {cx-14},48 C {cx-15},34 {cx-8},27 {cx},27 '
            f'C {cx+8},27 {cx+15},34 {cx+14},48 L {cx+12},62 '
            f'C {cx+9},70 {cx+4},73 {cx},73 C {cx-4},73 {cx-9},70 {cx-12},62 Z" '
            f'fill="#2a2a33" stroke="#52525e" stroke-width="1.2"/>'
        )
        if is_back:
            hair = (
                f'<path d="M {cx-14},49 C {cx-15},34 {cx-8},27 {cx},27 '
                f'C {cx+8},27 {cx+15},34 {cx+14},49 L {cx+10},60 '
                f'C {cx+5},63 {cx-5},63 {cx-10},60 Z" fill="#3f3f4a" stroke="none"/>'
            )
        else:
            hair = (
                f'<path d="M {cx-14},46 C {cx-15},34 {cx-8},27 {cx},27 '
                f'C {cx+8},27 {cx+15},34 {cx+14},46 C {cx+11},38 {cx+6},35 {cx},35 '
                f'C {cx-6},35 {cx-11},38 {cx-14},46 Z" fill="#3f3f4a" stroke="none"/>'
            )
        body_frame = (
            f'<path d="M {cx-11},71 L {cx+11},71 L {cx+13},87 L {cx+34},90 '
            f'L {cx+56},96 L {cx+66},158 L {cx+85},213 L {cx+75},215 '
            f'L {cx+54},162 L {cx+43},120 L {cx+35},126 L {cx+31},184 '
            f'L {cx+36},235 L {cx+32},298 L {cx+29},319 L {cx+29},354 L {cx+20},393 '
            f'L {cx+13},393 L {cx+8},324 L {cx+4},232 L {cx},206 L {cx-4},232 '
            f'L {cx-8},324 L {cx-13},393 L {cx-20},393 L {cx-29},354 L {cx-29},319 '
            f'L {cx-32},298 L {cx-36},235 L {cx-31},184 L {cx-35},126 L {cx-43},120 '
            f'L {cx-54},162 L {cx-75},215 L {cx-85},213 L {cx-66},158 L {cx-56},96 '
            f'L {cx-34},90 L {cx-13},87 Z" '
            f'fill="#222229" stroke="#3f3f4a" stroke-width="1.2" stroke-linejoin="round"/>'
        )
        hands_and_feet = "".join(
            [
                # Händer med fingrar
                f'<path d="M {pt(cx, s, 75, 215)} L {pt(cx, s, 85, 213)} L {pt(cx, s, 91, 224)} '
                f'L {pt(cx, s, 98, 236)} L {pt(cx, s, 95, 238)} L {pt(cx, s, 90, 229)} '
                f'L {pt(cx, s, 94, 244)} L {pt(cx, s, 91, 245)} L {pt(cx, s, 86, 232)} '
                f'L {pt(cx, s, 88, 246)} L {pt(cx, s, 85, 246)} L {pt(cx, s, 82, 233)} '
                f'L {pt(cx, s, 81, 244)} L {pt(cx, s, 78, 244)} L {pt(cx, s, 77, 231)} '
                f'L {pt(cx, s, 71, 236)} L {pt(cx, s, 69, 233)} L {pt(cx, s, 74, 224)} Z" '
                f'fill="#2a2a33" stroke="#52525e" stroke-width="1" stroke-linejoin="round"/>'
                for s in (-1, 1)
            ]
            + [
                # Anklar & fötter
                f'<path d="M {pt(cx, s, 12, 392)} L {pt(cx, s, 21, 392)} L {pt(cx, s, 24, 405)} '
                f'Q {pt(cx, s, 28, 412)} {pt(cx, s, 23, 414)} L {pt(cx, s, 10, 413)} '
                f'Q {pt(cx, s, 7, 409)} {pt(cx, s, 12, 399)} Z" '
                f'fill="#2a2a33" stroke="#52525e" stroke-width="1"/>'
                for s in (-1, 1)
            ]
        )
        joints = ""
        if not is_back:
            joints = "".join(
                f'<ellipse cx="{round(cx + s * 19, 1)}" cy="306" rx="5.5" ry="6.5" '
                f'fill="#2e2e38" stroke="#141418" stroke-width="1"/>'
                for s in (-1, 1)
            )
        return head + hair + body_frame + hands_and_feet + joints

    # Framsida muskelplattor (fx = 110)
    front_traps = _svg_muscle_group(
        "Traps",
        recovery_map["Traps"],
        mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 10, 74)} Q {pt(c, s, 20, 84)} {pt(c, s, 32, 88)} "
                f"L {pt(c, s, 24, 91)} Q {pt(c, s, 13, 89)} {pt(c, s, 8, 86)} Z"
            ),
        ),
    )
    front_lat_delts = _svg_muscle_group(
        "Sidoaxlar",
        recovery_map["Sidoaxlar"],
        mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 40, 89)} Q {pt(c, s, 54, 92)} {pt(c, s, 57, 107)} "
                f"Q {pt(c, s, 54, 120)} {pt(c, s, 46, 118)} Q {pt(c, s, 45, 103)} {pt(c, s, 40, 89)} Z"
            ),
        ),
    )
    front_ant_delts = _svg_muscle_group(
        "Främre axlar",
        recovery_map["Främre axlar"],
        mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 31, 89)} Q {pt(c, s, 41, 89)} {pt(c, s, 45, 103)} "
                f"Q {pt(c, s, 42, 117)} {pt(c, s, 34, 114)} Q {pt(c, s, 31, 102)} {pt(c, s, 31, 89)} Z"
            ),
        ),
    )
    front_chest = _svg_muscle_group(
        "Bröst",
        recovery_map["Bröst"],
        mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 2.5, 94)} Q {pt(c, s, 16, 90)} {pt(c, s, 31, 91)} "
                f"Q {pt(c, s, 34, 104)} {pt(c, s, 33, 116)} "
                f"Q {pt(c, s, 22, 125)} {pt(c, s, 5, 123)} "
                f"Q {pt(c, s, 2, 116)} {pt(c, s, 2.5, 94)} Z"
            ),
        ),
        extra_lines=[
            f'<line x1="{round(fx + s * 6, 1)}" y1="108" x2="{round(fx + s * 28, 1)}" y2="103" '
            f'stroke="#121216" stroke-width="0.9" stroke-opacity="0.35"/>'
            for s in (-1, 1)
        ],
    )
    front_biceps = _svg_muscle_group(
        "Biceps",
        recovery_map["Biceps"],
        mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 45, 119)} Q {pt(c, s, 53, 119)} {pt(c, s, 58, 125)} "
                f"Q {pt(c, s, 63, 141)} {pt(c, s, 61, 158)} "
                f"Q {pt(c, s, 54, 159)} {pt(c, s, 50, 150)} "
                f"Q {pt(c, s, 46, 134)} {pt(c, s, 45, 119)} Z"
            ),
        ),
    )
    front_forearms = _svg_muscle_group(
        "Underarmar",
        recovery_map["Underarmar"],
        mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 54, 161)} Q {pt(c, s, 63, 160)} {pt(c, s, 68, 168)} "
                f"Q {pt(c, s, 77, 188)} {pt(c, s, 83, 212)} L {pt(c, s, 76, 213)} "
                f"Q {pt(c, s, 64, 192)} {pt(c, s, 54, 161)} Z"
            ),
        ),
    )
    front_core = _svg_muscle_group(
        "Core",
        recovery_map["Core"],
        poly(fx, [(2.5, 126), (16, 128), (15.5, 142), (2.5, 142)])
        + poly(fx, [(2.5, 144), (15.5, 144), (15, 158), (2.5, 158)])
        + poly(fx, [(2.5, 160), (15, 160), (14, 174), (2.5, 174)])
        + poly(fx, [(2.5, 176), (14, 176), (10, 197), (2.5, 199)])
        + mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 18, 127)} L {pt(c, s, 30, 126)} "
                f"Q {pt(c, s, 32, 150)} {pt(c, s, 29, 175)} "
                f"L {pt(c, s, 16, 185)} L {pt(c, s, 17, 145)} Z"
            ),
        ),
        extra_lines=[
            f'<line x1="{round(fx + s * 19, 1)}" y1="{y}" x2="{round(fx + s * 29, 1)}" y2="{y + 5}" '
            f'stroke="#121216" stroke-width="1" stroke-opacity="0.5"/>'
            for s in (-1, 1)
            for y in (138, 152, 166)
        ],
    )
    front_quads = _svg_muscle_group(
        "Framsida lår",
        recovery_map["Framsida lår"],
        mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 14, 206)} Q {pt(c, s, 24, 207)} {pt(c, s, 27, 226)} "
                f"Q {pt(c, s, 25, 268)} {pt(c, s, 20, 294)} "
                f"Q {pt(c, s, 14, 286)} {pt(c, s, 12, 248)} Z"
            ),
        )
        + mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 28, 204)} Q {pt(c, s, 36, 224)} {pt(c, s, 34, 260)} "
                f"Q {pt(c, s, 31, 286)} {pt(c, s, 25, 298)} "
                f"L {pt(c, s, 22, 292)} Q {pt(c, s, 27, 252)} {pt(c, s, 28, 204)} Z"
            ),
        )
        + mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 5, 210)} Q {pt(c, s, 12, 214)} {pt(c, s, 13, 250)} "
                f"Q {pt(c, s, 16, 282)} {pt(c, s, 13, 298)} "
                f"L {pt(c, s, 7, 290)} Q {pt(c, s, 3, 252)} {pt(c, s, 5, 210)} Z"
            ),
        ),
    )
    front_calves = _svg_muscle_group(
        "Vader",
        recovery_map["Vader"],
        mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 15, 321)} Q {pt(c, s, 25, 321)} {pt(c, s, 28, 343)} "
                f"Q {pt(c, s, 26, 368)} {pt(c, s, 20, 390)} L {pt(c, s, 15, 390)} Z"
            ),
        )
        + mir(
            fx,
            lambda c, s: (
                f"M {pt(c, s, 8, 325)} L {pt(c, s, 14, 324)} "
                f"L {pt(c, s, 14, 389)} L {pt(c, s, 10, 388)} "
                f"Q {pt(c, s, 6, 355)} {pt(c, s, 8, 325)} Z"
            ),
        ),
    )

    # Baksida muskelplattor (bx = 330)
    back_traps = _svg_muscle_group(
        "Traps",
        recovery_map["Traps"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 2, 72)} L {pt(c, s, 10, 72)} "
                f"Q {pt(c, s, 18, 84)} {pt(c, s, 32, 90)} "
                f"L {pt(c, s, 22, 113)} L {pt(c, s, 2.5, 135)} Z"
            ),
        ),
    )
    back_lat_delts = _svg_muscle_group(
        "Sidoaxlar",
        recovery_map["Sidoaxlar"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 42, 89)} Q {pt(c, s, 56, 93)} {pt(c, s, 58, 107)} "
                f"Q {pt(c, s, 55, 120)} {pt(c, s, 47, 118)} Q {pt(c, s, 46, 103)} {pt(c, s, 42, 89)} Z"
            ),
        ),
    )
    back_post_delts = _svg_muscle_group(
        "Bakre axlar",
        recovery_map["Bakre axlar"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 33, 91)} Q {pt(c, s, 43, 91)} {pt(c, s, 47, 105)} "
                f"Q {pt(c, s, 44, 116)} {pt(c, s, 35, 113)} Q {pt(c, s, 32, 102)} {pt(c, s, 33, 91)} Z"
            ),
        ),
    )
    back_rygg = _svg_muscle_group(
        "Rygg",
        recovery_map["Rygg"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 24, 114)} L {pt(c, s, 34, 112)} "
                f"Q {pt(c, s, 37, 122)} {pt(c, s, 33, 132)} "
                f"Q {pt(c, s, 18, 126)} {pt(c, s, 24, 114)} Z"
            ),
        )
        + mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 3.5, 136)} L {pt(c, s, 23, 122)} "
                f"Q {pt(c, s, 37, 128)} {pt(c, s, 34, 146)} "
                f"Q {pt(c, s, 31, 166)} {pt(c, s, 22, 178)} "
                f"L {pt(c, s, 3.5, 174)} Z"
            ),
        )
        + mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 3, 166)} L {pt(c, s, 15, 170)} "
                f"L {pt(c, s, 13, 186)} L {pt(c, s, 3, 186)} Z"
            ),
        ),
    )
    back_triceps = _svg_muscle_group(
        "Triceps",
        recovery_map["Triceps"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 46, 118)} Q {pt(c, s, 54, 122)} {pt(c, s, 56, 141)} "
                f"L {pt(c, s, 57, 158)} Q {pt(c, s, 50, 155)} {pt(c, s, 47, 142)} Z"
            ),
        )
        + mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 55, 119)} Q {pt(c, s, 64, 127)} {pt(c, s, 65, 145)} "
                f"L {pt(c, s, 62, 158)} Q {pt(c, s, 57, 156)} {pt(c, s, 56, 138)} Z"
            ),
        ),
    )
    back_forearms = _svg_muscle_group(
        "Underarmar",
        recovery_map["Underarmar"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 54, 161)} Q {pt(c, s, 63, 160)} {pt(c, s, 68, 168)} "
                f"Q {pt(c, s, 77, 188)} {pt(c, s, 83, 212)} L {pt(c, s, 76, 213)} "
                f"Q {pt(c, s, 64, 192)} {pt(c, s, 54, 161)} Z"
            ),
        ),
    )
    back_glutes = _svg_muscle_group(
        "Glutes",
        recovery_map["Glutes"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 2.5, 191)} Q {pt(c, s, 19, 184)} {pt(c, s, 32, 194)} "
                f"Q {pt(c, s, 36, 214)} {pt(c, s, 31, 231)} "
                f"Q {pt(c, s, 17, 236)} {pt(c, s, 3, 228)} Z"
            ),
        ),
        extra_lines=[
            f'<path d="M {pt(bx, s, 10, 187)} Q {pt(bx, s, 22, 183)} {pt(bx, s, 31, 191)}" '
            f'fill="none" stroke="#121216" stroke-width="1" stroke-opacity="0.5"/>'
            for s in (-1, 1)
        ],
    )
    back_hams = _svg_muscle_group(
        "Baksida lår",
        recovery_map["Baksida lår"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 20, 235)} Q {pt(c, s, 31, 232)} {pt(c, s, 34, 254)} "
                f"Q {pt(c, s, 32, 282)} {pt(c, s, 27, 302)} L {pt(c, s, 20, 298)} Z"
            ),
        )
        + mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 6, 232)} Q {pt(c, s, 17, 235)} {pt(c, s, 19, 266)} "
                f"L {pt(c, s, 18, 298)} L {pt(c, s, 9, 299)} "
                f"Q {pt(c, s, 5, 268)} {pt(c, s, 6, 232)} Z"
            ),
        ),
    )
    back_calves = _svg_muscle_group(
        "Vader",
        recovery_map["Vader"],
        mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 8, 322)} Q {pt(c, s, 15, 318)} {pt(c, s, 17, 336)} "
                f"Q {pt(c, s, 17, 355)} {pt(c, s, 12, 364)} "
                f"Q {pt(c, s, 6, 352)} {pt(c, s, 8, 322)} Z"
            ),
        )
        + mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 18, 320)} Q {pt(c, s, 27, 320)} {pt(c, s, 29, 340)} "
                f"Q {pt(c, s, 27, 357)} {pt(c, s, 21, 364)} "
                f"Q {pt(c, s, 17, 348)} {pt(c, s, 18, 320)} Z"
            ),
        )
        + mir(
            bx,
            lambda c, s: (
                f"M {pt(c, s, 10, 364)} L {pt(c, s, 24, 364)} "
                f"L {pt(c, s, 19, 391)} L {pt(c, s, 13, 391)} Z"
            ),
        ),
    )

    svg_parts = [
        '<div class="apple-card" style="text-align:center; padding: 14px 10px;">',
        f'<div style="display:flex; justify-content:center; flex-wrap:wrap; gap:12px; font-size:0.74rem; color:{MUTED_TEXT}; margin-bottom:8px;">',
        f'<span><span style="color:{APPLE_GREEN};">●</span> Redo (≥85%)</span>',
        f'<span><span style="color:{APPLE_YELLOW};">●</span> Återhämtar sig</span>',
        f'<span><span style="color:{APPLE_RED};">●</span> Behöver vila (&lt;50%)</span>',
        '</div>',
        '<svg viewBox="0 0 440 426" style="width:100%; max-width:440px; height:auto;">',
        '<text x="110" y="16" text-anchor="middle" fill="#a1a1aa" font-size="11" font-weight="700" letter-spacing="0.06em">FRAMSIDA</text>',
        '<text x="330" y="16" text-anchor="middle" fill="#a1a1aa" font-size="11" font-weight="700" letter-spacing="0.06em">BAKSIDA</text>',
        neutral_silhouette(fx, False),
        front_traps,
        front_lat_delts,
        front_ant_delts,
        front_chest,
        front_biceps,
        front_forearms,
        front_core,
        front_quads,
        front_calves,
        neutral_silhouette(bx, True),
        back_traps,
        back_lat_delts,
        back_post_delts,
        back_rygg,
        back_triceps,
        back_forearms,
        back_glutes,
        back_hams,
        back_calves,
        '</svg>',
        f'<div style="font-size:0.72rem; color:{MUTED_TEXT}; margin-top:4px;">14 muskelgrupper · Hovra över en muskel för exakt % · Framsida &amp; Baksida</div>',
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
def render_strength_tab(
    strength_df: pd.DataFrame,
    goals_df: pd.DataFrame,
    workouts_df: Optional[pd.DataFrame] = None,
    is_mobile: bool = True,
) -> None:
    """Rendera Flik 3: Styrketräning, 14-muskels anatomi, vetenskaplig RBE & loggning."""
    st.markdown(
        '<div class="apple-large-title">Styrka</div>'
        '<div class="apple-subtitle">Muskelåterhämtning (styrka + löpning), 1RM &amp; loggning</div>',
        unsafe_allow_html=True,
    )
    render_category_goals(goals_df, "Styrka")
    render_strength_summary_and_1rm(strength_df)

    st.markdown('<div class="section-title">🔥 Muskelåterhämtning (Anatomi & Status)</div>', unsafe_allow_html=True)
    recovery_map = compute_muscle_recovery(strength_df, workouts_df)
    rbe_run = compute_running_rbe_summary(workouts_df)

    if is_mobile:
        svg_col = st.container()
        chips_col = st.container()
    else:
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
                f'<div style="font-weight:700; font-size:0.86rem;">{esc(muscle)}</div>'
                f'<div class="muscle-status-pill" style="background:{info["bg"]}; color:{info["color"]}; border: 1px solid {info["color"]};">'
                f'{info["pct"]}% · {esc(info["label"])}'
                f'</div>'
                f'<div style="font-size:0.71rem; color:{MUTED_TEXT}; margin-top:5px;">{esc(info["detail"])}</div>'
                f'</div>'
            )
        grid_cols = 2 if is_mobile else 3
        st.markdown(
            f'<div class="kpi-grid-2" style="grid-template-columns: repeat({grid_cols}, minmax(0, 1fr));">{"".join(chips_html)}</div>',
            unsafe_allow_html=True,
        )

    with st.expander("📚 Vetenskaplig återhämtningsmodell (Repeated Bout Effect & studier)", expanded=False):
        st.markdown(
            "\n".join(
                [
                    f"- **Din aktuella löpvana (28 dagar):** `{rbe_run['runs_28d']}` löppass (`{rbe_run['km_28d']} km`) → **{rbe_run['rbe_label']}** (faktor `{rbe_run['rbe_factor']}×`).",
                    "- **Automatiska styrkepass:** Apple Watch-pass utan angiven muskelgrupp alterneras automatiskt **Bröst / Triceps / Främre+Sidoaxlar** ⇄ **Rygg / Traps / Biceps / Bakre+Sidoaxlar / Underarmar**, samt **Framsida & Baksida lår / Glutes / Vader / Core** vid täta pass.",
                    "- **Löpningens effekt på benstyrka (*Khassetarash / Millet et al., J Sport Health Sci, PubMed PMC9189713*):** En van löpare utvecklar stark *Repeated Bout Effect* (RBE) så enskilda pass sliter mindre (fördelat mellan Vader, Framsida lår, Baksida lår och Glutes) än efter ett längre träningsuppehåll.",
                    "- **Muskulär återhämtning efter styrka (*Genovesi et al. 2015; Barbosa et al. 2024*):** Stora flerledslyft och ben kräver ca **60–72 timmar** för full systemisk och lokal återhämtning, medelstora grupper **48 timmar** och Core/Underarmar **36 timmar** — justerat efter hur ofta du styrketränat de senaste 28 dagarna.",
                ]
            )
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
            exercise_options = list(suggested_exercises) if suggested_exercises else [
                "Bänkpress",
                "Knäböj",
                "Marklyft",
                "Militärpress",
                "Chins",
                "Skivstångsrodd",
            ]
            selected_exercise = st.selectbox(
                "Övning",
                options=exercise_options + ["Annan övning..."],
            )
            custom_exercise = st.text_input(
                "Egen övning (om du valde Annan övning...)",
                placeholder="T.ex. Kabelrodd, Bulgarian split squat...",
            )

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
            resolved_exercise = (
                custom_exercise.strip()
                if selected_exercise == "Annan övning..."
                else selected_exercise.strip()
            )
            if supabase is None:
                st.error("Supabase är inte konfigurerat i Secrets.")
            elif not resolved_exercise:
                st.warning("Välj en övning eller fyll i namnet under Egen övning innan du sparar.")
            else:
                payload = {
                    "workout_date": workout_date.isoformat(),
                    "session_name": session_name.strip() or template_name,
                    "muscle_groups": selected_muscles if selected_muscles else ["Core"],
                    "exercise": resolved_exercise,
                    "sets": int(sets),
                    "reps": int(reps),
                    "weight_kg": float(weight_kg),
                    "notes": notes.strip() or None,
                }
                try:
                    supabase.table("strength_logs").insert(payload).execute()
                    clear_data_cache()
                    st.success(f"Sparade {resolved_exercise} ({sets}x{reps} @ {weight_kg:g} kg)!")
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
    st.markdown(
        '<div class="apple-large-title">Sömn</div>'
        '<div class="apple-subtitle">Sömnstadier, vitalparametrar &amp; historik</div>',
        unsafe_allow_html=True,
    )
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
        hist_rows: List[Dict[str, Any]] = []
        for _, row in df.iterrows():
            tot_h = safe_float(row.get("total_hours"))
            deep_h = safe_float(row.get("deep_hours"))
            rem_h = safe_float(row.get("rem_hours"))
            core_h = safe_float(row.get("core_hours"))
            s_score = safe_int(row.get("sleep_score"))
            if s_score is None and tot_h is not None and tot_h > 0:
                s_score = max(0, min(100, int(round((tot_h / 8.0) * 100))))
            rhr_v = safe_float(row.get("resting_hr"))
            resp_v = safe_float(row.get("respiratory_rate"))
            hist_rows.append(
                {
                    "Datum": str(row.get("sleep_date") or "")[:10],
                    "Total": f"{tot_h:.1f} h" if tot_h is not None else "–",
                    "Djup": f"{deep_h:.1f} h" if deep_h is not None else "–",
                    "REM": f"{rem_h:.1f} h" if rem_h is not None else "–",
                    "Bas": f"{core_h:.1f} h" if core_h is not None else "–",
                    "Poäng": f"{s_score}/100" if s_score is not None else "–",
                    "Vilopuls": f"{int(round(rhr_v))} bpm" if rhr_v is not None else "–",
                    "Andning": f"{resp_v:.1f} /min" if resp_v is not None else "–",
                }
            )
        st.dataframe(pd.DataFrame(hist_rows), use_container_width=True, hide_index=True)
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

    # Muskelåterhämtning (9 muskler + löpning RBE) & styrka
    muscle_map = compute_muscle_recovery(strength_df, workouts_df)
    rbe_info = compute_running_rbe_summary(workouts_df)
    muscle_summary = ", ".join(
        f"{m}: {info['pct']}% ({info['label']}, {info['detail']})" for m, info in muscle_map.items()
    )
    lines.append(f"Löpvana (28 d RBE): {rbe_info['runs_28d']} pass, {rbe_info['km_28d']} km ({rbe_info['rbe_label']})")
    lines.append(f"Muskelåterhämtning: {muscle_summary}")
    lines.append("")
    lines.append(
        "COACHREGLER: Anpassa alltid rekommenderade pass efter användarens aktiva Mål, sömn, HRV och ben-/muskelåterhämtning ovan. "
        "Om användaren har löpmål eller frågar om löppass, föreslå ett konkret löppass med upplägg (uppvärmning, intervaller/tröskel/distans/återhämtningsjogg, antal minuter/km samt rikttempo eller pulszon) "
        "och förklara kort varför baserat på senaste veckans löpning och RBE."
    )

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
    is_mobile: bool = True,
) -> None:
    """Rendera Flik 5: Du, Mål & AI-Coach."""
    st.markdown(
        '<div class="apple-large-title">Du &amp; AI-Coach</div>'
        '<div class="apple-subtitle">Personlig coach, mål, kroppsdata &amp; Apple Hälsa-synk</div>',
        unsafe_allow_html=True,
    )
    supabase = init_supabase()
    if is_mobile:
        col_right = st.container()
        col_left = st.container()
    else:
        col_right, col_left = st.columns([1.15, 1.05])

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

            if len(b_sorted) >= 2:
                w_df = b_sorted.copy()
                w_df["dt"] = pd.to_datetime(w_df["measured_date"], errors="coerce")
                w_df["weight_num"] = pd.to_numeric(w_df["weight_kg"], errors="coerce")
                w_df = w_df.dropna(subset=["dt", "weight_num"]).sort_values("dt", ascending=True)
                if len(w_df) >= 2:
                    w_df["Datum"] = w_df["dt"].dt.strftime("%d %b")
                    w_chart = (
                        alt.Chart(w_df)
                        .mark_line(point=True, color=APPLE_BLUE, strokeWidth=2.5)
                        .encode(
                            x=alt.X("Datum:N", sort=list(w_df["Datum"]), title="Datum"),
                            y=alt.Y("weight_num:Q", title="Vikt (kg)", scale=alt.Scale(zero=False)),
                            tooltip=["Datum", alt.Tooltip("weight_num:Q", format=".1f", title="kg")],
                        )
                    )
                    st.altair_chart(style_altair_dark(w_chart, height=190), use_container_width=True)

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

        st.markdown('<div class="section-title">📡 Synkstatus &amp; Import (längst ner)</div>', unsafe_allow_html=True)
        freshness = get_sync_freshness_items(workouts_df, strength_df, sleep_df, recovery_df)
        sync_cards = "".join(
            [
                build_kpi_card_html(it["label"], it["date_str"], it["sub"], accent=it["color"])
                for it in freshness
            ]
        )
        st.markdown(f'<div class="kpi-grid-2">{sync_cards}</div>', unsafe_allow_html=True)
        if st.button("⚡ Kontrollera ny synk nu", use_container_width=True, key="check_sync_now_btn"):
            clear_data_cache()
            st.rerun()

        render_apple_health_zip_importer(key_suffix="profile", expanded=False)
        base_sb_url = get_secret("SUPABASE_URL").rstrip("/") or "https://jtflphwokogvcrnejqja.supabase.co"
        with st.expander("📲 Apple Genvägar & Actions (Minimal iPhone-synk)", expanded=False):
            st.markdown(
                "\n".join(
                    [
                        "**Databasen hanterar nu svenska enheter, datum & styrkepass automatiskt — du slipper formatering i Genvägar:**",
                        "- **All gammal historik + GPS-kartor:** Ladda upp `export.zip` från *Apple Hälsa → Profilbild → Exportera all hälsodata* i rutan ovan.",
                        "- **Daglig hälsa (1 enda POST):** Skicka Steg, Aktiv energi, HRV, Vilopuls, Sömn & Vikt direkt (utan att konvertera `kJ`, `tim/min` eller `,`) med `?apikey=<din anon-nyckel>` till:",
                    ]
                )
            )
            st.code(f"{base_sb_url}/rest/v1/rpc/sync_daily", language=None)
            st.markdown(
                "- **Alla träningspass (Actions `Sök Workout`):** Ta bort datumfiltret i Actions om du får felmeddelande (välj *Sortera: Startdatum Senaste först*, *Begränsa: 5* och kör automatiseringen när iPhone är upplåst). Skicka direkt med `?apikey=<din anon-nyckel>` till *(styrkepass hamnar automatiskt under 💪 Styrka, kondition under 🏃 Löpning)*:"
            )
            st.code(f"{base_sb_url}/rest/v1/rpc/sync_workout", language=None)

        st.markdown('<div class="section-title">🔐 Konto &amp; Enhetsvy</div>', unsafe_allow_html=True)
        cur_override = str(st.session_state.get("device_view_override") or "")
        view_options = ["auto", "mobile", "desktop"]
        view_labels = {
            "auto": "Automatisk (känner av enhet)",
            "mobile": "📱 iPhone-vy (docka längst ner)",
            "desktop": "💻 Dator-vy (bred 2-kolumn + toppmeny)",
        }
        cur_idx = view_options.index(cur_override) if cur_override in view_options else 0
        chosen_view = st.selectbox(
            "Visningsläge",
            options=view_options,
            index=cur_idx,
            format_func=lambda k: view_labels[k],
            key="device_view_select",
        )
        if chosen_view != (cur_override or "auto"):
            st.session_state["device_view_override"] = "" if chosen_view == "auto" else chosen_view
            try:
                if chosen_view == "auto":
                    st.query_params.pop("view", None)
                else:
                    st.query_params["view"] = chosen_view
            except Exception:
                pass
            st.rerun()

        expected_pw = get_secret("APP_PASSWORD")
        if expected_pw:
            rem_tok = derive_remember_token(expected_pw)
            st.caption("Bokmärk länken nedan (eller lägg till på iPhone-hemskärmen) så loggas du alltid in automatiskt utan lösenord:")
            st.code(f"https://traningsdashboard-s9vwtdxf9xdp6ka7wvrg26.streamlit.app/?auth={rem_tok}", language=None)

        if st.button("🚪 Logga ut", use_container_width=True, key="profile_logout_btn"):
            logout_user()

    with col_right:
        st.markdown('<div class="section-title">🤖 AI-Coach (Groq)</div>', unsafe_allow_html=True)
        groq_key = get_secret("GROQ_API_KEY")
        if not groq_key:
            st.warning("Lägg till `GROQ_API_KEY` i Streamlit Secrets för att aktivera AI-coachen.")
        else:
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

            q1, q2 = st.columns(2)
            q3, q4 = st.columns(2)
            quick_prompt: Optional[str] = None
            with q1:
                if st.button("Vad ska jag träna idag?", use_container_width=True):
                    quick_prompt = "Baserat på min muskelåterhämtning, sömn och senaste löppass — vad bör jag träna idag?"
            with q2:
                if st.button("🏃 Föreslå löppass", use_container_width=True):
                    quick_prompt = (
                        "Föreslå ett konkret rekommenderat löppass idag utifrån mina aktiva mål, min löpvana (RBE), "
                        "benåterhämtning och sömn — ange distans/tid, tempo eller pulszon och kort motivering."
                    )
            with q3:
                if st.button("Analysera min sömn", use_container_width=True):
                    quick_prompt = "Analysera min sömndata och återhämtning den senaste veckan och ge 3 konkreta tips."
            with q4:
                if st.button("Rensa chatt", use_container_width=True):
                    st.session_state["coach_messages"] = st.session_state["coach_messages"][:1]
                    st.rerun()

            chat_box = st.container(height=(320 if is_mobile else 500))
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
                            reply = ""
                            last_err: Optional[Exception] = None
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
                                candidate_models = [
                                    "openai/gpt-oss-120b",
                                    "qwen/qwen3.8-27b",
                                    "llama-3.3-70b-versatile",
                                    "openai/gpt-oss-20b",
                                ]
                                for model_id in candidate_models:
                                    try:
                                        kwargs: Dict[str, Any] = {
                                            "model": model_id,
                                            "messages": api_messages,
                                            "temperature": 0.6,
                                            "max_tokens": 1000,
                                        }
                                        if "gpt-oss" in model_id:
                                            kwargs["extra_body"] = {"reasoning_effort": "low"}
                                        completion = client.chat.completions.create(**kwargs)
                                        content_txt = (completion.choices[0].message.content or "").strip()
                                        if content_txt:
                                            reply = content_txt
                                            break
                                    except Exception as m_exc:
                                        last_err = m_exc
                                        continue
                                if not reply:
                                    reply = f"Kunde inte få svar från Groq API: {last_err or 'Tomt svar från modellen.'}"
                            except Exception as exc:
                                reply = f"Kunde inte kontakta Groq API: {exc}"
                            st.markdown(reply)
                st.session_state["coach_messages"].append({"role": "assistant", "content": reply})
                st.rerun()


# =============================================================================
# Flik 6: 📈 Statistik (Strava Profilstatistik)
# =============================================================================
def extract_best_efforts_pr(workouts_df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """Hitta snabbaste registrerade tid för varje standarddistans across all runs."""
    prs: Dict[str, Dict[str, Any]] = {}
    if workouts_df.empty:
        return prs

    target_meters: Dict[str, float] = {
        "400 m": 400.0,
        "1 km": 1000.0,
        "5 km": 5000.0,
        "10 km": 10000.0,
        "15 km": 15000.0,
        "20 km": 20000.0,
        "Halvmaraton": 21097.5,
    }

    for _, run in workouts_df.iterrows():
        run_date = str(run.get("start_date") or "")[:10]
        run_name = run.get("name") or "Löppass"
        sport_raw = str(run.get("sport_type") or run.get("type") or "").strip().lower()
        is_run = (not sport_raw) or any(k in sport_raw for k in ("run", "löp", "jog"))

        efforts = parse_json_field(run.get("best_efforts"), []) if "best_efforts" in workouts_df.columns else []
        if isinstance(efforts, list):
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

        if is_run:
            dist_m = safe_float(run.get("distance_m")) or 0.0
            run_sec = safe_int(run.get("moving_time_s")) or safe_int(run.get("elapsed_time_s")) or 0
            if dist_m >= 400.0 and run_sec > 0 and (run_sec / (dist_m / 1000.0)) >= 120.0:
                for display_label, tgt_m in target_meters.items():
                    if dist_m >= tgt_m:
                        est_sec = int(round(run_sec * (tgt_m / dist_m)))
                        current = prs.get(display_label)
                        if current is None or est_sec < current["elapsed_time"]:
                            prs[display_label] = {
                                "elapsed_time": est_sec,
                                "date": run_date,
                                "run_name": run_name,
                            }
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
    st.markdown(
        '<div class="apple-large-title">Statistik</div>'
        '<div class="apple-subtitle">Personbästa, träningszoner &amp; årsöversikt</div>',
        unsafe_allow_html=True,
    )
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
        default_max_hr = max(192, int(obs_max)) if pd.notna(obs_max) else 192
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
    is_mobile = detect_is_mobile()
    inject_custom_css(is_mobile=is_mobile)
    if not check_authentication():
        return

    mode_badge = "📱 iPhone" if is_mobile else "💻 Dator"
    if is_mobile:
        h_left, h_right = st.columns([4.4, 1.1])
        h_mid = None
    else:
        h_left, h_mid, h_right = st.columns([5.2, 0.9, 0.9])

    with h_left:
        st.markdown(
            "".join(
                [
                    '<div class="ios-header-bar" style="margin-bottom:0;">',
                    '<div style="display:flex; align-items:center; gap:8px;">',
                    '<div class="hk-avatar" style="width:28px; height:28px; font-size:0.72rem;">HK</div>',
                    f'<span style="font-size:0.76rem; font-weight:700; color:#8e8e93;">{esc(mode_badge)}</span>',
                    '</div>',
                    '</div>',
                ]
            ),
            unsafe_allow_html=True,
        )
    if h_mid is not None:
        with h_mid:
            if st.button("🔄", help="Uppdatera data", use_container_width=True, key="desk_refresh_btn"):
                clear_data_cache()
                st.rerun()
        with h_right:
            if st.button("Logga ut", use_container_width=True, key="desk_logout_btn"):
                logout_user()
    else:
        with h_right:
            if st.button("🔄", help="Uppdatera data", use_container_width=True, key="mob_refresh_btn"):
                clear_data_cache()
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
        render_overview_tab(workouts_df, strength_df, sleep_df, recovery_df, goals_df, is_mobile=is_mobile)
    with tab2:
        render_running_tab(workouts_df, goals_df, is_mobile=is_mobile)
    with tab3:
        render_strength_tab(strength_df, goals_df, workouts_df=workouts_df, is_mobile=is_mobile)
    with tab4:
        render_sleep_tab(sleep_df)
    with tab5:
        render_profile_goals_coach_tab(
            workouts_df, strength_df, sleep_df, recovery_df, body_df, goals_df, is_mobile=is_mobile
        )
    with tab6:
        render_statistics_tab(workouts_df, strength_df)


if __name__ == "__main__":
    main()
