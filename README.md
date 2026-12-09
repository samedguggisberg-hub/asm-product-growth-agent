# 📈 ASM DigPro — Spamless Product Growth & Ad Copy Agent

Research live buyer demand in Ghana & globally, generate channel-specific campaigns (`X/Twitter`, `LinkedIn`, `WhatsApp Status`, `Facebook`, `SEO Blog`, or `All Channels`) with automatic UTM tracking links, and log campaigns to Supabase & Google Sheets.

## Quick Setup
1. `pip install -r requirements.txt`
2. Add `GROQ_API_KEY`, `SERPER_API_KEY`, `SUPABASE_URL`, `SUPABASE_KEY`, and `GOOGLE_SHEET_ID` (when using Sheets) to `.streamlit/secrets.toml` or the deployment secret store. For paid deployments, also configure `GROWTH_ACCESS_CODE`; until it is set, the access-code gate is disabled.
3. Run: `streamlit run product_growth_agent.py`

Enter an `http://` or `https://` website or checkout URL before generating a campaign.
UTM parameters are merged with existing query parameters and URL fragments are retained.
The app reports the configured AI and storage backends. Campaigns are saved to
Supabase or Google Sheets when available, with a local `campaigns_backup.csv`
fallback if both cloud writes fail.
