# -*- coding: utf-8 -*-
import datetime
import csv
import hmac
import logging
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests
import streamlit as st
from groq import Groq
from cloud_memory import get_google_service_account_info

import os
import html

try:
    import gspread
    from google.oauth2.service_account import Credentials
    GSHEETS_READY = True
except ImportError:
    gspread = None
    Credentials = None
    GSHEETS_READY = False

def get_secret(key_name, default=""):
    env_val = os.environ.get(key_name)
    if env_val and str(env_val).strip():
        return str(env_val).strip()
    try:
        if key_name in st.secrets:
            val = st.secrets[key_name]
            if val and str(val).strip():
                return str(val).strip()
    except Exception:
        pass
    return default

def sanitize_user_text(raw_text, max_len=2000):
    if raw_text is None:
        return ""
    text = re.sub(r"<[^>]*>", " ", str(raw_text).replace("\x00", ""))
    return html.unescape(text)[:max_len].strip()

if GSHEETS_READY:
    import gspread
    from google.oauth2.service_account import Credentials

import traceback
from urllib.parse import urlunsplit

def run_self_diagnostics():
    """Auto-checks API keys, Google Sheets headers, and Supabase REST connectivity."""
    checks = []
    groq_ok = bool(get_secret("GROQ_API_KEY", "").strip())
    serper_ok = bool(get_secret("SERPER_API_KEY", "").strip())
    sheet_id = get_secret("GOOGLE_SHEET_ID", "").strip()
    supa_url = get_secret("SUPABASE_URL", "").strip().rstrip("/")
    supa_key = get_secret("SUPABASE_KEY", "").strip()

    checks.append(("Groq AI Key", groq_ok, "Ready" if groq_ok else "Missing GROQ_API_KEY"))
    checks.append(("Serper Search Key", serper_ok, "Ready" if serper_ok else "Missing SERPER_API_KEY"))

    if GSHEETS_READY and sheet_id:
        try:
            host = "www." + "googleapis.com"
            scopes = [
                urlunsplit(("https", host, "/auth/spreadsheets", "", "")),
                urlunsplit(("https", host, "/auth/drive", "", "")),
            ]
            service_account_info = get_google_service_account_info()
            if not service_account_info:
                raise RuntimeError("Google service-account credentials are not configured.")
            creds = Credentials.from_service_account_info(service_account_info, scopes=scopes)
            ss = gspread.authorize(creds).open_by_key(sheet_id)
            try:
                ws = ss.worksheet(GROWTH_SHEET_TAB)
            except Exception:
                ws = ss.add_worksheet(title=GROWTH_SHEET_TAB, rows=300, cols=len(GROWTH_HEADERS))
            if ws.row_values(1)[:len(GROWTH_HEADERS)] != GROWTH_HEADERS:
                ws.update(range_name="A1", values=[GROWTH_HEADERS])
            checks.append(("Google Sheets ('Product Campaigns')", True, "Connected & Headers Verified"))
        except Exception as exc:
            logging.warning("Growth Google Sheets diagnostics failed: %s", exc)
            checks.append(("Google Sheets", False, f"Connection failed ({type(exc).__name__})."))

    if supa_url and supa_key:
        try:
            r = requests.get(
                f"{supa_url}/rest/v1/product_campaigns?select=id&limit=1",
                headers=_supabase_headers(supa_key),
                timeout=6,
            )
            if r.status_code == 200:
                checks.append(("Supabase ('product_campaigns')", True, "Connected & Table Ready"))
            else:
                checks.append(("Supabase ('product_campaigns')", False, f"HTTP {r.status_code} - Check RLS/Permissions"))
        except Exception as exc:
            checks.append(("Supabase", False, f"Connection note: {exc}"))
    return checks

def log_to_supabase_campaign(product_name, market, channel, utm_link, hook_preview):
    """Dual-writes campaign record to Supabase REST API using SUPABASE_URL & SUPABASE_KEY."""
    supa_url = get_secret("SUPABASE_URL", "").strip().rstrip("/")
    supa_key = get_secret("SUPABASE_KEY", "").strip()
    if not supa_url or not supa_key:
        return False
    try:
        res = requests.post(
            f"{supa_url}/rest/v1/product_campaigns",
            headers=_supabase_headers(supa_key),
            json={
                "product_name": product_name,
                "target_market": market,
                "channel": channel,
                "utm_link": utm_link,
                "hook_preview": hook_preview,
            },
            timeout=8,
        )
        return res.status_code in (200, 201, 204)
    except Exception:
        return False

import traceback
from urllib.parse import urlunsplit

def run_app_diagnostics(sheet_specs, supabase_tables):
    """Auto-checks API keys, repairs missing Google Sheets tabs/headers, and verifies Supabase tables."""
    results = []
    groq_ok = bool(get_secret("GROQ_API_KEY", "").strip())
    serper_ok = bool(get_secret("SERPER_API_KEY", "").strip())
    sheet_id = get_secret("GOOGLE_SHEET_ID", "").strip()
    supa_url = get_secret("SUPABASE_URL", "").strip().rstrip("/")
    supa_key = get_secret("SUPABASE_KEY", "").strip()

    results.append(("Groq AI Key", groq_ok, "Ready" if groq_ok else "Missing GROQ_API_KEY in secrets.toml"))
    results.append(("Serper Search Key", serper_ok, "Ready" if serper_ok else "Missing SERPER_API_KEY in secrets.toml"))

    if GSHEETS_READY and sheet_id:
        try:
            host = "www." + "googleapis.com"
            scopes = [
                urlunsplit(("https", host, "/auth/spreadsheets", "", "")),
                urlunsplit(("https", host, "/auth/drive", "", "")),
            ]
            service_account_info = get_google_service_account_info()
            if not service_account_info:
                raise RuntimeError("Google service-account credentials are not configured.")
            creds = Credentials.from_service_account_info(service_account_info, scopes=scopes)
            ss = gspread.authorize(creds).open_by_key(sheet_id)
            existing = {ws.title: ws for ws in ss.worksheets()}
            for tab_name, headers in sheet_specs.items():
                if tab_name in existing:
                    ws = existing[tab_name]
                else:
                    ws = ss.add_worksheet(title=tab_name, rows=300, cols=len(headers))
                if ws.row_values(1)[:len(headers)] != headers:
                    ws.update(range_name="A1", values=[headers])
                results.append((f"Sheets: {tab_name}", True, "Connected & Headers Verified"))
        except Exception as exc:
            logging.warning("Growth spreadsheet diagnostic failed: %s", exc)
            results.append(("Google Sheets", False, f"Connection failed ({type(exc).__name__})."))
    else:
        results.append(("Google Sheets", False, "Not configured (running in local mode)"))

    if supa_url and supa_key:
        for tbl in supabase_tables:
            try:
                r = requests.get(
                    f"{supa_url}/rest/v1/{tbl}?select=id&limit=1",
                    headers=_supabase_headers(supa_key),
                    timeout=6,
                )
                if r.status_code == 200:
                    results.append((f"Supabase: {tbl}", True, "Connected & Table Ready"))
                else:
                    results.append((f"Supabase: {tbl}", False, f"HTTP {r.status_code} (check RLS/table)"))
            except Exception as exc:
                logging.warning("Growth cloud database diagnostic failed: %s", exc)
                results.append((f"Supabase: {tbl}", False, f"Connection failed ({type(exc).__name__})."))
    else:
        results.append(("Supabase", False, "SUPABASE_URL or SUPABASE_KEY not set"))

    return results

GROWTH_SHEET_TAB = "Product Campaigns"
SELAR_CHECKOUT_URL = "https://selar.com/growth_agent"
GROWTH_HEADERS = [
    "Timestamp",
    "Product_Name",
    "Target_Market",
    "Channel",
    "UTM_Link",
    "Hook_Preview",
]
GROWTH_BACKUP_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "campaigns_backup.csv"
)


@st.cache_resource(ttl=3600, show_spinner=False)
def _growth_client(api_key):
    return Groq(api_key=api_key, timeout=30.0)


@st.cache_data(ttl=1800, show_spinner=False)
def _growth_model_ids(api_key):
    try:
        return [
            model.id
            for model in _growth_client(api_key).models.list().data
            if getattr(model, "id", None)
        ]
    except Exception as error:
        logging.warning(
            "Growth model discovery failed (%s); using configured model choices.",
            type(error).__name__,
        )
        return []


def _is_valid_growth_access_code(entered_code, configured_code):
    if isinstance(configured_code, str):
        codes = (configured_code,)
    else:
        codes = tuple(configured_code or ())
    entered_bytes = str(entered_code).encode("utf-8")
    matched = False
    for code in codes:
        if code:
            matched = hmac.compare_digest(
                entered_bytes, str(code).encode("utf-8")
            ) or matched
    return matched


def configured_growth_access_codes():
    """Loads unique customer codes while retaining the legacy single-code setting."""
    configured = get_secret("GROWTH_ACCESS_CODES")
    codes = [
        code.strip()
        for code in re.split(r"[\r\n,]+", configured)
        if code.strip()
    ]
    legacy_code = get_secret("GROWTH_ACCESS_CODE").strip()
    if legacy_code:
        codes.append(legacy_code)
    return tuple(dict.fromkeys(codes))


def clear_growth_access_query_params():
    """Removes bearer-like access values without consuming campaign tracking params."""
    for key in ("access", "unlock"):
        if st.query_params.get(key):
            del st.query_params[key]


def render_whats_new():
    if not st.session_state.get("growth_updates_visible", True):
        return
    notice_col, dismiss_col = st.columns([8, 1])
    notice_col.markdown(
        '<div style="padding:10px 14px;border:1px solid rgba(13,148,136,.45);'
        'border-radius:12px;background:#090d16;color:#cbd5e1;">'
        '<strong style="color:#5eead4;">What\'s new</strong> '
        'A clearer purchase-to-access flow and a smoother mobile experience.</div>',
        unsafe_allow_html=True,
    )
    if dismiss_col.button("Dismiss", key="growth_updates_dismiss"):
        st.session_state["growth_updates_visible"] = False
        st.rerun()


def save_growth_campaign_backup(row):
    """Writes a campaign to the local CSV backup when cloud logging is unavailable."""
    try:
        needs_header = (
            not os.path.exists(GROWTH_BACKUP_PATH)
            or os.path.getsize(GROWTH_BACKUP_PATH) == 0
        )
        with open(GROWTH_BACKUP_PATH, "a", newline="", encoding="utf-8") as backup:
            writer = csv.writer(backup)
            if needs_header:
                writer.writerow(GROWTH_HEADERS)
            writer.writerow(row)
    except OSError:
        return False
    return True


def build_utm_link(base_url, source, medium, campaign_slug):
    """Appends clean UTM tracking parameters to your product, website, or checkout URL."""
    clean_base = (base_url or "").strip()
    if not clean_base:
        return ""
    if "://" not in clean_base:
        clean_base = f"https://{clean_base}"
    try:
        parsed = urlsplit(clean_base)
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    if parsed.username or parsed.password:
        return ""
    try:
        parsed.port
    except ValueError:
        return ""
    utm_params = {
        "utm_source": re.sub(r"[^a-z0-9_-]", "", str(source or "").lower()) or "social",
        "utm_medium": re.sub(r"[^a-z0-9_-]", "", str(medium or "").lower()) or "organic",
        "utm_campaign": re.sub(
            r"[^a-z0-9_-]", "_", str(campaign_slug or "").lower()
        )[:40]
        or "launch",
    }
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key not in utm_params
    ]
    query.extend(utm_params.items())
    return urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment)
    )


@st.cache_data(ttl=1800, show_spinner=False)
def research_buyer_pain_points(product_topic, market="Ghana"):
    """Finds real questions and trends buyers are searching for via Serper."""
    serper_key = get_secret("SERPER_API_KEY", "").strip()
    if not serper_key:
        return []
    geo = {"gl": "gh", "location": "Kumasi, Ghana"} if market == "Ghana" else {}
    query = f'"{product_topic}" (how to OR template OR software OR problems OR tips)'
    try:
        res = requests.post(
            "https://" + "google.serper.dev/search",
            headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
            json={"q": query, "num": 6, **geo},
            timeout=10,
        )
        if res.status_code != 200:
            return []
        return [
            f"{item.get('title', '')}: {item.get('snippet', '')}"
            for item in (res.json().get("organic", []) or [])
        ]
    except Exception:
        return []


def log_growth_campaign(row):
    """Logs generated campaigns to a dedicated 'Product Campaigns' tab in Google Sheets."""
    sheet_id = get_secret("GOOGLE_SHEET_ID", "").strip()
    if not GSHEETS_READY or not sheet_id:
        return False
    try:
        service_account_info = get_google_service_account_info()
        if not service_account_info:
            return False
        creds = Credentials.from_service_account_info(
            service_account_info,
            scopes=[
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/drive",
            ],
        )
        client = gspread.authorize(creds)
        spreadsheet = client.open_by_key(sheet_id)
        try:
            ws = spreadsheet.worksheet(GROWTH_SHEET_TAB)
        except Exception:
            ws = spreadsheet.add_worksheet(
                title=GROWTH_SHEET_TAB, rows=300, cols=len(GROWTH_HEADERS)
            )
            ws.update(range_name="A1", values=[GROWTH_HEADERS])
        ws.append_row(row)
        return True
    except Exception as error:
        logging.warning("Growth campaign sheet save failed: %s", error)
        return False


def _supabase_headers(supa_key):
    headers = {
        "apikey": supa_key,
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }
    if supa_key.startswith("e" + "yJ"):
        headers["Authorization"] = f"Bearer {supa_key}"
    return headers


def generate_growth_pack(product_name, product_type, problem_solved, market, utm_url, trends):
    """Generates compliant, value-first marketing copy using Groq."""
    groq_key = get_secret("GROQ_API_KEY", "").strip()
    if not groq_key:
        raise RuntimeError("Campaign generation is not configured.")

    market_context = (
        "Target buyers in Ghana (Accra, Kumasi, Takoradi, Tamale). Mention Mobile Money (MTN MoMo / Telecel Cash) convenience and practical local business realities."
        if market == "Ghana"
        else "Target international buyers (US, UK, Europe, Africa). Emphasize global USD card checkout, time saved, and ROI."
    )
    trend_context = "\n".join(trends[:4]) if trends else "General small business & career productivity."

    prompt = f"""
You are a senior digital product marketer. Write an educational, value-first, high-converting promotional pack for:
- Product Name: {product_name}
- Category: {product_type}
- Core Problem Solved: {problem_solved}
- Checkout / Storefront Link: {utm_url}
- Market Localization: {market_context}
- Live Buyer Search Context:
{trend_context}

Create 4 clearly separated sections:
1. **X (Twitter) Value Thread (3 short posts)**: Start with a relatable problem hook, share 2 actionable tips, and end with a soft call-to-action linking to {utm_url}.
2. **LinkedIn Authority Post**: Story-driven, practical post for professionals/founders with bullet points and link {utm_url}.
3. **WhatsApp Status / Broadcast Promo (Under 300 chars)**: Punchy, friendly status update for existing contacts/customers with {utm_url}.
4. **SEO Mini-Article Outline & Intro (300 words)**: Ready to paste onto a blog or Medium/LinkedIn article to attract Google search traffic.

Rules: Zero spammy hype, zero fake income guarantees, natural helpful tone.
"""
    client = _growth_client(groq_key)
    api_key_clean = str(getattr(client, "api_key", "") or "").strip().strip('"').strip("'")
    if api_key_clean:
        client.api_key = api_key_clean
    candidates = ["llama-3.1-8b-instant", "llama3-8b-8192", "gemma2-9b-it", "llama-3.3-70b-versatile"]
    live_ids = _growth_model_ids(groq_key)
    preferred = [m for m in candidates if m in live_ids]
    others = [m for m in live_ids if m not in preferred and "whisper" not in m and "guard" not in m]
    candidates = preferred + others if (preferred or others) else candidates
    import urllib.parse as _up
    _qs = _up.parse_qs(_up.urlparse(utm_url).query)
    selected_channel = (_qs.get("utm_source", ["all_channels"])[0] or "all_channels").strip()
    channel_focus = (
        "Generate ALL 4 sections: 1) X (Twitter) 3-post thread, 2) LinkedIn Authority Post, 3) WhatsApp Status Promo (<300 chars), and 4) SEO Mini-Article Outline."
        if selected_channel == "all_channels"
        else f"Generate ONLY high-converting campaign copy tailored specifically for the selected channel: `{selected_channel}` (do NOT generate posts for other social platforms). Include 2 strong variations plus a clear call-to-action."
    )
    prompt = (
        f"{channel_focus}\n"
        f"IMPORTANT: Do NOT call the product 'free' unless the user explicitly states it is free in the description.\n"
        + prompt
    )
    resp = None
    last_err = None
    for candidate_model in candidates[:5]:
        try:
            resp = client.chat.completions.create(
                model=candidate_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.4,
            )
            break
        except Exception as exc:
            last_err = exc
    if resp is None:
        raise RuntimeError("The campaign service could not complete this request.") from last_err
    content = resp.choices[0].message.content
    if not content or not content.strip():
        raise RuntimeError("The campaign service returned an empty response.")
    return content.strip()


def main():
    st.set_page_config(page_title="ASM DigPro Growth Agent", page_icon="📈", layout="wide")
    st.markdown(
        '''<style>
        :root, html, body, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
            color-scheme: dark !important;
            -webkit-text-size-adjust: 100%;
        }
        @media (max-width: 768px) {
            .block-container { padding-left: 0.75rem !important; padding-right: 0.75rem !important; max-width: 100% !important; min-width: 0 !important; }
            input:not([type="checkbox"]):not([type="radio"]), textarea, select { font-size: 16px !important; min-height: 44px !important; }
            button, [role="tab"], .stLinkButton > a, summary { min-width: 44px !important; min-height: 44px !important; }
            [data-testid="stLinkButton"] a, [data-testid="stExpander"] summary { box-sizing: border-box !important; min-height: 44px !important; }
            .stCheckbox label, .stRadio label { min-height: 44px !important; }
            [data-testid="stHorizontalBlock"] { flex-direction: column !important; } [data-testid="stColumn"] { width: 100% !important; flex: 1 1 100% !important; }
        }
        
[data-testid="stHeader"] {
    background: #090d16 !important;
    border-bottom: 1px solid rgba(148, 163, 184, 0.14) !important;
    z-index: 999 !important;
}
.block-container {
    padding-top: 3.4rem !important;
}

</style>''',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div style="display:flex;align-items:center;gap:14px;margin:4px 0 16px;">
          <svg width="48" height="48" viewBox="0 0 48 48" role="img"
               aria-label="Growth marketing engine">
            <rect x="1" y="1" width="46" height="46" rx="13" fill="#090d16"
                  stroke="#0d9488" stroke-width="2"/>
            <path d="M11 35V26h6v9m4 0V19h6v16m4 0V13h6v22"
                  fill="none" stroke="#5eead4" stroke-width="3"
                  stroke-linecap="round" stroke-linejoin="round"/>
            <path d="m12 20 8-5 6 2 10-8m-7 0h7v7"
                  fill="none" stroke="#0d9488" stroke-width="2.5"
                  stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <div>
            <div style="color:#5eead4;font-size:12px;font-weight:700;letter-spacing:.08em;">
              ASM DIGPRO · GROWTH ENGINE
            </div>
            <div style="color:#f8fafc;font-size:24px;font-weight:750;">
              Product Growth &amp; Ad Copy Agent
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    render_whats_new()
    access_codes = configured_growth_access_codes()
    clear_growth_access_query_params()

    if access_codes and not st.session_state.get("asm_growth_unlocked", False):
        with st.container(border=True):
            st.markdown(
                '<section style="padding:18px 4px 12px;'
                'background:linear-gradient(145deg,#090d16,#0f172a);">'
                '<div style="color:#5eead4;font-size:12px;font-weight:700;letter-spacing:.08em;">'
                'INSTANT DIGITAL ACCESS</div>'
                '<h2 style="margin:8px 0;color:#f8fafc;">Your next campaign starts here</h2>'
                '<p style="margin:0;color:#cbd5e1;">Get secure access to buyer research, campaign copy, and tracking tools.</p>'
                '</section>',
                unsafe_allow_html=True,
            )
            st.link_button(
                "Get Instant Access on Selar",
                SELAR_CHECKOUT_URL,
                type="primary",
                width="stretch",
            )
            with st.expander("Already purchased? Enter your access code"):
                with st.form("growth_access_form", clear_on_submit=True):
                    entered_code = st.text_input(
                        "Receipt code",
                        type="password",
                    )
                    submitted = st.form_submit_button("Unlock Growth Agent")
                if submitted:
                    if _is_valid_growth_access_code(entered_code, access_codes):
                        st.session_state["asm_growth_unlocked"] = True
                        st.rerun()
                    st.error("That access code is not valid. Please check it and try again.")
        st.stop()

    st.caption("Research buyer demand, generate Ghana & Global campaigns with UTM tracking, and drive traffic to any product, service, or website.")
    admin_code = get_secret("GROWTH_ADMIN_CODE").strip()
    if admin_code:
        with st.sidebar:
            with st.form("growth_admin_unlock_form", clear_on_submit=True):
                entered_admin_code = st.text_input(
                    "Owner diagnostics code", type="password"
                )
                admin_submitted = st.form_submit_button("Unlock owner diagnostics")
            if admin_submitted:
                if _is_valid_growth_access_code(entered_admin_code, admin_code):
                    st.session_state["growth_admin_unlocked"] = True
                    st.rerun()
                st.error("The owner code was not accepted.")
            if st.session_state.get("growth_admin_unlocked") is True:
                st.subheader("Owner diagnostics")
                if st.button("Run connection checks", key="diag_growth"):
                    specs = {GROWTH_SHEET_TAB: GROWTH_HEADERS}
                    for label, ok, msg in run_app_diagnostics(
                        specs, ["product_campaigns"]
                    ):
                        (st.success if ok else st.warning)(f"{label}: {msg}")
    col1, col2 = st.columns(2)
    with col1:
        product_name = st.text_input(
            "Product Name:",
            value="", placeholder="e.g. Small Business Inventory & Sales Tracker",
        )
        product_type = st.selectbox(
            "Product Category:",
            [
                "Excel & Google Sheets Template",
                "AI Agent & Automation Script",
                "E-Book / Action Guide",
            ],
        )
        problem_solved = st.text_area(
            "What specific problem does it solve?",
            value="", placeholder="Describe the exact problem your product solves...",
            height=95,
        )
    with col2:
        storefront_url = st.text_input(
            "Product, Website, or Checkout URL:",
            value="", placeholder="https://example.com",
        )
        target_market = st.radio(
            "Target Audience:",
            ["Ghana", "Global / International"],
            horizontal=True,
        )
        channel_map = {
            "All channels": "all_channels",
            "X (Twitter)": "x_twitter",
            "LinkedIn": "linkedin",
            "WhatsApp Status": "whatsapp_status",
            "Facebook": "facebook",
            "SEO Blog": "seo_blog",
        }
        channel_label = st.selectbox("Primary Campaign Channel:", list(channel_map.keys()))
        channel_source = channel_map[channel_label]

    utm_link = build_utm_link(storefront_url, channel_source, "organic", product_name)
    if utm_link:
        st.info(f"🔗 Auto-Generated Tracking Link: `{utm_link}`")

    if st.button("✨ Research Trends & Generate Campaign Pack", type="primary"):
        st.session_state.pop("last_growth_pack", None)
        clean_name = sanitize_user_text(product_name, max_len=150)
        clean_problem = sanitize_user_text(problem_solved, max_len=600)
        if not clean_name or not clean_problem:
            st.error("Enter a product name and problem description first.")
        elif not utm_link:
            st.error("Enter a valid website or checkout URL using http:// or https://.")
        elif not get_secret("GROQ_API_KEY", "").strip():
            st.error("Campaign generation is temporarily unavailable. Please try again later.")
        else:
            try:
                with st.spinner("Researching live buyer questions and drafting copy..."):
                    trends = research_buyer_pain_points(clean_name, target_market)
                    pack = generate_growth_pack(
                        clean_name,
                        product_type,
                        clean_problem,
                        target_market,
                        utm_link,
                        trends,
                    )
                st.session_state["last_growth_pack"] = pack
            except RuntimeError as error:
                logging.warning("Growth campaign generation failed: %s", error)
                st.error("We couldn't create your campaign just now. Please try again.")
            else:
                st.success("✅ Campaign generated.")
                supabase_configured = bool(
                    get_secret("SUPABASE_URL", "").strip()
                    and get_secret("SUPABASE_KEY", "").strip()
                )
                supabase_logged = log_to_supabase_campaign(
                    clean_name,
                    target_market,
                    channel_source,
                    utm_link,
                    pack[:120].replace("\n", " "),
                )
                persisted_backends = []
                if supabase_logged:
                    persisted_backends.append("Supabase Cloud")
                elif supabase_configured:
                    logging.warning("Growth campaign could not be saved to the configured cloud database.")

                sheets_configured = bool(get_secret("GOOGLE_SHEET_ID", "").strip())
                sheets_logged = log_growth_campaign(
                    [
                        datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                        clean_name,
                        target_market,
                        channel_source,
                        utm_link,
                        pack[:120].replace("\n", " "),
                    ]
                )
                if sheets_logged:
                    persisted_backends.append("Google Sheets Cloud")
                elif sheets_configured:
                    logging.warning("Growth campaign could not be saved to the configured spreadsheet.")
                if not supabase_logged and not sheets_logged:
                    backup_saved = save_growth_campaign_backup(
                        [
                            datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                            clean_name,
                            target_market,
                            channel_source,
                            utm_link,
                            pack[:120].replace("\n", " "),
                        ]
                    )
                    if backup_saved:
                        persisted_backends.append("Local CSV Backup")
                    else:
                        logging.error("Growth campaign could not be saved to any configured destination.")
                st.session_state["growth_storage_runtime"] = (
                    " + ".join(persisted_backends)
                    if persisted_backends
                    else "Persistence unavailable (cloud and local writes failed)"
                )
                if persisted_backends:
                    st.success("Your campaign is ready and saved.")
                else:
                    st.warning(
                        "Your campaign is ready, but couldn't be saved. Copy or download it before leaving."
                    )

    if st.session_state.get("last_growth_pack"):
        st.markdown("---")
        st.markdown(st.session_state["last_growth_pack"])


if __name__ == "__main__":
    main()



