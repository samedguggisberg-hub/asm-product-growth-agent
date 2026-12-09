import datetime
import os
import re
import smtplib
from email.message import EmailMessage
from urllib.parse import quote, urlunsplit
import streamlit as st


def normalize_international_phone(phone_str, default_country_code="233"):
    """Normalizes local Ghana (055...) or international (+1..., +44..., +233...) numbers."""
    raw = str(phone_str or "").strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return ""
    if raw.startswith("+"):
        normalized = digits
    elif digits.startswith("00") and len(digits) > 4:
        normalized = digits[2:]
    elif digits.startswith("0") and len(digits) == 10:
        normalized = f"{default_country_code}{digits[1:]}"
    else:
        normalized = digits
    return normalized if 8 <= len(normalized) <= 15 else ""


def build_whatsapp_link(phone_number, message_text):
    digits = normalize_international_phone(phone_number)
    if not digits:
        return ""
    return urlunsplit(
        (
            "https",
            "wa.me",
            "/" + digits,
            "text=" + quote(str(message_text or ""), safe=""),
            "",
        )
    )


def build_google_calendar_link(
    title, start_dt, duration_mins=45, location="", details=""
):
    """Generates a universal 1-click 'Add to Google Calendar' URL (works worldwide)."""
    end_dt = start_dt + datetime.timedelta(minutes=duration_mins)
    fmt = "%Y%m%dT%H%M%S"
    dates_param = f"{start_dt.strftime(fmt)}/{end_dt.strftime(fmt)}"
    query_str = (
        f"action=TEMPLATE"
        f"&text={quote(title)}"
        f"&dates={dates_param}"
        f"&location={quote(location)}"
        f"&details={quote(details)}"
    )
    return urlunsplit(
        ("https", "calendar.google.com", "/calendar/render", query_str, "")
    )


def _setting(name, default=""):
    """Reads a setting from the environment first, then from Streamlit secrets."""
    value = os.getenv(name, "")
    if not value:
        try:
            value = str(st.secrets.get(name, "")).strip()
        except Exception:
            value = ""
    return value or default


def send_owner_email_alert(owner_email, subject, body_text):
    """Sends an instant booking notification email when SMTP credentials are configured.
    Settings (environment or secrets): SMTP_USER, SMTP_PASS, SMTP_HOST (default smtp.gmail.com), SMTP_PORT (default 587).
    Gmail needs an App Password, not the normal account password. Returns (sent, message) and never raises."""
    smtp_user = _setting("SMTP_USER")
    smtp_pass = _setting("SMTP_PASS")
    smtp_host = _setting("SMTP_HOST", "smtp.gmail.com")
    try:
        smtp_port = int(_setting("SMTP_PORT", "587"))
    except ValueError:
        smtp_port = 587

    if not owner_email or not smtp_user or not smtp_pass:
        return False, "Email credentials not configured (skipped)."
    if not re.fullmatch(r"[A-Za-z0-9.-]+", smtp_host) or "." not in smtp_host:
        return False, "SMTP_HOST is not a valid host name (skipped)."

    try:
        msg = EmailMessage()
        msg["From"] = smtp_user
        msg["To"] = owner_email
        # one line only: a line break in a header would be refused (or abused) by the mail library
        msg["Subject"] = re.sub(r"\s+", " ", str(subject or "New booking"))[:150]
        msg.set_content(str(body_text or ""))

        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.starttls()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        return True, "Owner notified via email."
    except Exception as err:
        return False, f"Email alert skipped ({type(err).__name__})."


def render_global_confirmation_actions(
    business_name,
    business_whatsapp,
    location,
    customer_name,
    customer_phone,
    service_summary,
    appointment_dt,
):
    """Displays side-by-side Calendar & WhatsApp confirmation buttons after saving a lead."""
    clean_biz_wa = normalize_international_phone(business_whatsapp)
    cal_url = build_google_calendar_link(
        title=f"{business_name} — {service_summary}",
        start_dt=appointment_dt,
        location=location,
        details=f"Booked by {customer_name} ({customer_phone})",
    )
    wa_msg = (
        f"Hello {business_name}, my name is {customer_name} ({customer_phone}). "
        f"I just booked: {service_summary} for {appointment_dt.strftime('%Y-%m-%d at %I:%M %p')}."
    )
    wa_url = build_whatsapp_link(clean_biz_wa, wa_msg)

    col_cal, col_wa = st.columns(2)
    with col_cal:
        st.link_button("📅 Add to Google Calendar", cal_url, width="stretch")
    with col_wa:
        if 8 <= len(clean_biz_wa) <= 15:
            st.link_button("💬 Confirm on WhatsApp", wa_url, width="stretch")
