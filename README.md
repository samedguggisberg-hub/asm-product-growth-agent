# 📈 ASM DigPro — Spamless Product Growth & Ad Copy Agent

A human-in-the-loop AI marketing and demand-research engine that turns live buyer search trends in Ghana and globally into compliant, value-first promotional campaigns.

---

## ✨ Key Capabilities
- **Live Buyer Demand Research (`Serper`):** Queries real questions and pain points buyers are searching for in **Ghana** (`gl: gh`) or **Global / International** markets.
- **4-in-1 Spamless Campaign Generator (`Groq`):**
  1. **X (Twitter) Value Thread (3 posts):** Problem hook, actionable tips, and a soft call-to-action.
  2. **LinkedIn Authority Post:** Structured, story-driven post for founders and professionals.
  3. **WhatsApp Status / Broadcast Copy (<300 chars):** Concise, non-spammy update tailored for Mobile Money or global card buyers.
  4. **SEO Mini-Article Outline & Intro:** Ready-to-publish search content.
- **Automatic UTM Link Builder:** Appends `utm_source`, `utm_medium`, and `utm_campaign` tags pointing directly to your storefront (`https://github.io`).
- **Dual Cloud Logging & Auto-Diagnostics:** Logs campaigns to both **Google Sheets (`Product Campaigns`)** and **Supabase (`product_campaigns`)**, with a built-in sidebar **🩺 Auto-Debug & Health** panel that auto-repairs missing sheet headers.

## 🚀 Local Setup & Run
```bash
pip install -r requirements.txt
streamlit run product_growth_agent.py
```

## 🔐 Required Secrets (`.streamlit/secrets.toml`)
- `GROQ_API_KEY`
- `SERPER_API_KEY`
- `GOOGLE_SHEET_ID` & `[gcp_service_account]` (optional for Google Sheets sync)
- `SUPABASE_URL` & `SUPABASE_KEY` (optional for Supabase sync)