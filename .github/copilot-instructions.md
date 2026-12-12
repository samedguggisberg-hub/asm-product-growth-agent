# ASM DigPro — Permanent Engineering, Security, HCI & Testing Rules

Apply these rules automatically to every task in this workspace:

## 1. Architecture & File Structure
- Read `ASM_DigPro_Line_By_Line_Blueprint.md` (when present) before modifying cross-repo files.
- Keep `Deploy_Lead_Engine/app_agent.py` as a single file until post-launch; do not split it into multiple modules unless explicitly requested.
- Verify that `CLIENT_AGENT_TEMPLATE`, `FULL_SUITE_TEMPLATE`, and `CHART_ANALYST_TEMPLATE` in `Deploy_Agency_Studio/asm_agency_studio.py` parse cleanly via `ast.parse` with zero nested triple-quote collisions.

## 2. Visitor Privacy & Secret Protection (Zero Internal Leaks)
- Never hardcode API keys, PINs, tokens, or passwords; read credentials strictly from `st.secrets` or `os.environ`.
- Never display internal backend vendor names, model names, secret key names, local file paths, or raw exception tracebacks on visitor/client-facing pages (hide strings such as `Anthropic`, `Groq`, `Ollama`, `Supabase`, `Google Sheets Cloud`, `CSV fallback`, `secrets.toml`, or `GOOGLE_SHEET_ID` from public UIs).
- Show visitors a clean, reassuring brand status line (e.g., `● ASM DigPro AI Assistant • Ready`). Keep detailed engine/storage diagnostics strictly inside PIN-protected Owner/Admin portals or server logs.
- Silence optional integration warnings (such as unconfigured Google Sheets) on public UIs when local/cloud fallback storage is working.

## 3. Modern HCI & Responsive Design (Desktop 1440x900 & Mobile 390x844)
- Maintain the dark navy (`#090d16`), slate (`#0f172a`), and emerald/teal (`#0d9488`) visual palette with accessible contrast.
- Enforce `<= 768px` mobile responsiveness: single-column stacking, zero horizontal overflow at `390px` width, `>= 44x44px` touch targets, and `16px` input font-size lock to prevent iOS/Android auto-zoom.

## 4. Safe Smoke-Testing & Process/Environment Isolation
- Run any local integration or Playwright browser smoke tests in an **isolated child PowerShell/Python subshell** (`pwsh -NoProfile -Command ...` or `subprocess.run(..., env=isolated_env)`) so parent terminal environment variables (`PYTHONPATH`, `ASM_PORT_ROUTED`, `LOCAL_MEMORY_FILE`, or cleared API keys) are never mutated.
- Always clean up in a `finally` block: terminate both recorded PIDs and any child/listening processes bound to test ports (`8510–8514` or `8782`), and remove temporary test artifacts when complete.
- Before finishing any edit, run `python -m py_compile` on every modified `.py` file and run the repository unit tests (`test_*.py`).
## 5. Mobile Layout, Template Integrity & Targeted Verification Rules
- **Solid Mobile Header:** Keep `[data-testid="stHeader"]` styled with solid `background: #090d16 !important` and `.block-container` `padding-top: 3.4rem !important` across all Streamlit apps so scrolled form labels never overlap top toolbar icons on mobile screens.
- **Template Generator Safety:** Define `CLIENT_AGENT_TEMPLATE`, `FULL_SUITE_TEMPLATE`, and `CHART_ANALYST_TEMPLATE` at module level before any UI generator code in `asm_agency_studio.py`, and verify all 3 modes (`Standard`, `Full Business Suite`, `Chart & Data Analyst`) compile via `ast.parse`.
- **Mobile Receipts & Media Hygiene:** Never render duplicate `st.audio` widgets for a single response, never show unused `Attachments` expanders in `kumasi_care_pharmacy_mart_agent.py`, and use a mobile-friendly `window.print()` button instead of desktop-only `Ctrl+P` instructions on HTML receipts.
- **Targeted Place Verification:** Always verify the exact line/function where a bug occurs before editing, and run a targeted unit test exercising that exact code path after applying the fix.
- **AST-Safe Code Edits:** Never use regex to replace multi-argument or parenthesized Python function calls; always locate exact `lineno` and `end_lineno` bounds via Python `ast` and run `py_compile` immediately.

## 6. Permanent Perfection, HCI, Software Engineering & System Analysis Guardrails
- **Exact-Location & AST-First Verification:** Before modifying any file, inspect and verify the exact line numbers or AST node boundaries (`lineno` to `end_lineno`). Never use regex across multi-line parenthesized calls or template blocks, and run `py_compile` immediately after every edit.
- **Generated Client App Parity & White-Labeling:** Every fix applied to `kumasi_care_pharmacy_mart_agent.py` or `global_booking.py` (solid `#090d16` mobile header with `3.4rem` top padding, single `st.audio` player per reply, active `Attachments` uploader, and white-labeled client business name on receipts with zero `ASM DigPro` branding) must also be enforced inside `asm_agency_studio.py` generator templates (`CLIENT_AGENT_TEMPLATE`, `FULL_SUITE_TEMPLATE`, `CHART_ANALYST_TEMPLATE`).
- **Modern HCI & Ergonomics:** Enforce dark mode (`#090d16` + `#0d9488`), single-column responsive reflow (`<= 768px`), `>= 44x44px` touch targets, `16px` input font lock (preventing iOS/Android auto-zoom), and zero horizontal overflow.
- **Software Engineering & System Analysis Integrity:** Maintain strict separation of concerns, keep `Deploy_Lead_Engine/app_agent.py` single-file, protect secrets (`st.secrets` / `os.environ` only), preserve silent cloud-to-local fallbacks, and verify zero anomalies across all 4 repositories and storefront assets before delivering any update.
