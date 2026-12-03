"""ASM DigPro Local Browser & Port Router.
Automatically routes local desktop launches to dedicated ports (Chrome -> 8501, Edge -> 8502)
and safely bypasses routing when running on Streamlit Community Cloud.
"""

import os, socket, subprocess, sys, time

def _detect_browser_and_port():
    if os.name != "nt":
        return "msedge.exe", 8502, "Default"
    try:
        tasks = subprocess.check_output(
            ["tasklist", "/FO", "CSV", "/NH"],
            text=True,
            creationflags=0x08000000
        ).lower()
        if "chrome.exe" in tasks:
            return "chrome.exe", 8501, "Google Chrome"
        if "msedge.exe" in tasks:
            return "msedge.exe", 8502, "Microsoft Edge"
    except Exception:
        pass
    return "msedge.exe", 8502, "Microsoft Edge"

def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0

def ensure_browser_port(script_file: str):
    if os.environ.get("ASM_PORT_ROUTED") == "1":
        return
    if os.environ.get("STREAMLIT_SHARING_MODE") or os.path.exists("/mount/src"):
        return

    browser_exe, port, label = _detect_browser_and_port()
    url = f"http://localhost:{port}"
    print(f"[Browser Port Router] Detected {label} -> routing to {url}")

    if not _port_open(port):
        env = os.environ.copy()
        env["ASM_PORT_ROUTED"] = "1"
        subprocess.Popen(
            [
                sys.executable, "-m", "streamlit", "run", os.path.abspath(script_file),
                "--server.port", str(port),
                "--server.headless", "true",
            ],
            env=env,
        )
        for _ in range(25):
            if _port_open(port):
                break
            time.sleep(0.3)

    if os.name == "nt":
        subprocess.Popen(["cmd", "/c", "start", browser_exe, url], creationflags=0x08000000)
    sys.exit(0)
