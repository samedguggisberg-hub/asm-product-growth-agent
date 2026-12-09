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
