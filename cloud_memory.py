import datetime
import json
import logging
import os
import tempfile
import threading
import urllib.parse
import urllib.request
from collections.abc import Mapping

import requests

try:
    import streamlit as st
except ImportError:  # the module also works outside Streamlit, using environment variables
    st = None

try:
    import mysql.connector

    MYSQL_READY = True
except ImportError:
    mysql = None
    MYSQL_READY = False

try:
    import gspread
    from google.oauth2.service_account import Credentials

    GSHEETS_READY = True
except ImportError:
    gspread = None
    Credentials = None
    GSHEETS_READY = False

LOGGER = logging.getLogger("cloud_memory")

# The local backup sits next to this file (not in whatever folder the app was started from),
# unless LOCAL_MEMORY_FILE says otherwise.
LOCAL_FALLBACK_FILE = os.environ.get("LOCAL_MEMORY_FILE") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "agency_learned_memory.json"
)

MAX_CONTENT_CHARS = 8000
MAX_CLIENT_CHARS = 100
MAX_TYPE_CHARS = 60
MAX_LOCAL_ENTRIES = 2000
MAX_LIMIT = 200
SHEET_NAME = "Shared_Memory"
SHEETS_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

_LOCAL_LOCK = threading.Lock()
_SHEETS_LOCK = threading.Lock()
_SHEETS_CACHE = {}
_MYSQL_TABLE_READY = False


def _get_secret(name, default=""):
    """Reads a setting from the environment first, then from Streamlit secrets."""
    val = os.environ.get(name)
    if val and str(val).strip():
        return str(val).strip()
    if st is not None:
        try:
            if name in st.secrets:
                secret = str(st.secrets[name]).strip()
                if secret:
                    return secret
        except Exception:  # no secrets file
            pass
    return default


def _clean_limit(limit, default=20):
    try:
        number = int(limit)
    except (TypeError, ValueError):
        number = default
    return max(1, min(number, MAX_LIMIT))


# --- MYSQL ---
def _mysql_configured():
    return MYSQL_READY and bool(_get_secret("MYSQL_USER"))


def _ensure_mysql_table(conn):
    """Creates the table the first time, so a fresh database does not silently fail."""
    global _MYSQL_TABLE_READY
    if _MYSQL_TABLE_READY:
        return
    cursor = conn.cursor()
    try:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS agent_memory ("
            "id INT AUTO_INCREMENT PRIMARY KEY, "
            "client_id VARCHAR(100) NOT NULL, "
            "memory_type VARCHAR(60) NOT NULL, "
            "content TEXT NOT NULL, "
            "metadata TEXT NULL, "
            "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, "
            "INDEX idx_client_type (client_id, memory_type)"
            ") CHARACTER SET utf8mb4"
        )
        conn.commit()
    finally:
        cursor.close()
    _MYSQL_TABLE_READY = True


def _get_mysql_connection():
    """Connects to MySQL when mysql-connector-python and credentials are present."""
    if not _mysql_configured():
        return None
    conn = None
    try:
        conn = mysql.connector.connect(
            host=_get_secret("MYSQL_HOST", "localhost"),
            port=int(_get_secret("MYSQL_PORT", "3306")),
            user=_get_secret("MYSQL_USER"),
            password=_get_secret("MYSQL_PASSWORD"),
            database=_get_secret("MYSQL_DATABASE", "asm_agency_db"),
            connection_timeout=5,
            charset="utf8mb4",
        )
        _ensure_mysql_table(conn)
        return conn
    except Exception as error:
        LOGGER.warning("MySQL connection failed: %s", error)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        return None


# --- SUPABASE ---
def _supabase_settings():
    """Returns (project_url, key) or (None, None) when Supabase is not set up."""
    url = _get_secret("SUPABASE_URL").rstrip("/")
    key = _get_secret("SUPABASE_KEY")
    if not url or not key:
        return None, None
    return url, key


def get_google_service_account_info():
    """Loads service-account credentials from standard Streamlit or JSON settings."""
    candidates = []
    for key in ("GCP_SERVICE_ACCOUNT", "GOOGLE_SERVICE_ACCOUNT_JSON"):
        value = os.environ.get(key, "").strip()
        if value:
            candidates.append(value)

    if st is not None:
        for key in (
            "gcp_service_account",
            "GCP_SERVICE_ACCOUNT",
            "GOOGLE_SERVICE_ACCOUNT_JSON",
        ):
            try:
                value = st.secrets.get(key)
            except Exception:
                continue
            if isinstance(value, Mapping):
                return dict(value)
            if isinstance(value, str) and value.strip():
                candidates.append(value.strip())

    credentials_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    if credentials_path:
        try:
            with open(credentials_path, encoding="utf-8") as credentials_file:
                candidates.append(credentials_file.read())
        except OSError as error:
            LOGGER.warning("Could not read Google service-account file: %s", error)

    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(value, dict):
            return value
    return None


def _api_headers(key):
    # New-style keys (publishable or secret) must go in the apikey header ONLY: Supabase rejects
    # them in the Authorization header. Old JWT-style keys are accepted in both.
    headers = {"apikey": key, "Content-Type": "application/json"}
    if key.startswith("e" + "yJ"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _client_token():
    """A client app holds a public key plus this token, which only opens that client's own data."""
    return _get_secret("CLIENT_MEMORY_TOKEN")


def memory_mode():
    """'client' (public key + client token), 'admin' (secret key, the studio), or 'none'."""
    url, key = _supabase_settings()
    if not url:
        return "none"
    return "client" if _client_token() else "admin"


def holds_secret_key():
    """True when this app holds a Supabase master key and no client token. A deployed client app should never do that."""
    url, key = _supabase_settings()
    if not url or _client_token():
        return False
    if key.startswith("sb_" + "secret_"):
        return True
    if key.startswith("e" + "yJ"):  # old-style key: role is embedded in the key
        try:
            import base64

            payload = key.split(".")[1]
            payload += "=" * (-len(payload) % 4)
            return json.loads(base64.urlsafe_b64decode(payload)).get("role") == "service_role"
        except Exception:
            return False
    return False


def _supabase_save(url, key, client_id, memory_type, content, metadata):
    """Saves one memory to Supabase. Returns True when it was stored."""
    token = _client_token()
    if token:
        res = requests.post(
            f"{url}/rest/v1/rpc/memory_save",
            headers=_api_headers(key),
            json={
                "p_client_id": client_id,
                "p_token": token,
                "p_memory_type": memory_type,
                "p_content": content,
                "p_metadata": metadata or {},
            },
            timeout=10,
        )
        if res.status_code == 200 and res.json() is True:
            return True
        LOGGER.warning("Supabase save (client key) returned HTTP %s", res.status_code)
        return False
    res = requests.post(
        f"{url}/rest/v1/agent_memory",
        headers={**_api_headers(key), "Prefer": "return=minimal"},
        json={
            "client_id": client_id,
            "memory_type": memory_type,
            "content": content,
            "metadata": metadata or {},
        },
        timeout=10,
    )
    if res.status_code in (200, 201, 204):
        return True
    LOGGER.warning("Supabase save returned HTTP %s", res.status_code)
    return False


def _supabase_load(url, key, client_id, memory_type, limit):
    """Returns a list of memory texts (newest first), or None when Supabase could not answer."""
    token = _client_token()
    if token:
        res = requests.post(
            f"{url}/rest/v1/rpc/memory_load",
            headers=_api_headers(key),
            json={
                "p_client_id": client_id,
                "p_token": token,
                "p_memory_type": memory_type,
                "p_limit": limit,
            },
            timeout=10,
        )
    else:
        params = {
            "client_id": f"eq.{client_id}",
            "order": "created_at.desc",
            "limit": str(limit),
        }
        if memory_type:
            params["memory_type"] = f"eq.{memory_type}"
        res = requests.get(
            f"{url}/rest/v1/agent_memory",
            headers=_api_headers(key),
            params=params,
            timeout=10,
        )
    if res.status_code != 200:
        LOGGER.warning("Supabase load returned HTTP %s", res.status_code)
        return None
    rows = res.json()
    if not isinstance(rows, list):
        LOGGER.warning("Supabase load returned an unexpected answer")
        return None
    return [r["content"] for r in rows if isinstance(r, dict) and r.get("content")]


def issue_client_token(client_id):
    """Studio only (needs the secret key). Makes a new token for one client, replacing any old one.
    Returns (True, token) or (False, reason). The token is shown once and is not stored anywhere readable."""
    url, key = _supabase_settings()
    if not url:
        return False, "Supabase is not configured in this app."
    if _client_token():
        return False, "This app is running with a client token, so it cannot make new tokens."
    cid = str(client_id or "").strip()[:MAX_CLIENT_CHARS]
    if not cid:
        return False, "Client id is empty."
    try:
        res = requests.post(
            f"{url}/rest/v1/rpc/issue_client_token",
            headers=_api_headers(key),
            json={"p_client_id": cid},
            timeout=10,
        )
        token = res.json() if res.status_code == 200 else None
    except Exception as error:
        LOGGER.warning("Token request failed: %s", type(error).__name__)
        return False, f"Could not reach Supabase ({type(error).__name__})."
    if isinstance(token, str) and token.startswith("cmt_"):
        return True, token
    return False, f"Supabase refused (HTTP {res.status_code}). The studio needs the secret (service_role) key."


def revoke_client_token(client_id):
    """Studio only. Switches off one client's token. Returns (True/False, message)."""
    url, key = _supabase_settings()
    if not url or _client_token():
        return False, "Needs the studio's secret key."
    try:
        res = requests.post(
            f"{url}/rest/v1/rpc/revoke_client_token",
            headers=_api_headers(key),
            json={"p_client_id": str(client_id or "").strip()[:MAX_CLIENT_CHARS]},
            timeout=10,
        )
    except Exception as error:
        return False, f"Could not reach Supabase ({type(error).__name__})."
    if res.status_code == 200:
        return True, "Token switched off." if res.json() is True else "That client had no active token."
    return False, f"Supabase refused (HTTP {res.status_code})."


# --- GOOGLE SHEETS ---
def _get_memory_worksheet(sheet_id):
    """Returns the Shared_Memory worksheet. The connection is kept between saves."""
    with _SHEETS_LOCK:
        cached = _SHEETS_CACHE.get(sheet_id)
        if cached is not None:
            return cached
        if st is None:
            raise RuntimeError("Streamlit secrets are not available")
        service_account_info = get_google_service_account_info()
        if not service_account_info:
            raise RuntimeError("Google service-account credentials are not configured.")
        creds = Credentials.from_service_account_info(
            service_account_info, scopes=SHEETS_SCOPES
        )
        client = gspread.authorize(creds)
        client.set_timeout(10)
        spreadsheet = client.open_by_key(sheet_id)
        try:
            worksheet = spreadsheet.worksheet(SHEET_NAME)
        except gspread.exceptions.WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(title=SHEET_NAME, rows=500, cols=4)
            worksheet.append_row(
                ["Timestamp", "Client_ID", "Type", "Content"], value_input_option="RAW"
            )
        _SHEETS_CACHE[sheet_id] = worksheet
        return worksheet


def _mirror_to_google_sheets(client_id, memory_type, content):
    sheet_id = _get_secret("GOOGLE_SHEET_ID")
    if not GSHEETS_READY or not sheet_id:
        return False
    try:
        worksheet = _get_memory_worksheet(sheet_id)
        # RAW stores the text as typed, so a value that starts with "=" is never run as a formula.
        worksheet.append_row(
            [
                datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                str(client_id),
                str(memory_type),
                str(content)[:4000],
            ],
            value_input_option="RAW",
        )
        return True
    except Exception as error:
        LOGGER.warning("Google Sheets mirror failed: %s", error)
        with _SHEETS_LOCK:
            _SHEETS_CACHE.pop(sheet_id, None)  # reconnect next time
        return False


# --- LOCAL JSON BACKUP ---
def _read_local():
    """Reads the backup list. A damaged file is set aside so saving keeps working."""
    if not os.path.exists(LOCAL_FALLBACK_FILE):
        return []
    with open(LOCAL_FALLBACK_FILE, "r", encoding="utf-8") as f:
        try:
            loaded = json.load(f)
        except ValueError:
            loaded = None
    if isinstance(loaded, list):
        return loaded
    try:
        os.replace(LOCAL_FALLBACK_FILE, LOCAL_FALLBACK_FILE + ".corrupt")
        LOGGER.warning("Memory backup was damaged and was moved to .corrupt")
    except OSError:
        pass
    return []


def _append_local(entry):
    """Adds one entry. Safe for several visitors at once, and the file is never half-written."""
    with _LOCAL_LOCK:
        data = _read_local()
        data.append(entry)
        folder = os.path.dirname(os.path.abspath(LOCAL_FALLBACK_FILE))
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w", dir=folder, suffix=".tmp", delete=False, encoding="utf-8"
            ) as tmp:
                tmp_path = tmp.name
                json.dump(data[-MAX_LOCAL_ENTRIES:], tmp, indent=2, ensure_ascii=False)
            os.replace(tmp_path, LOCAL_FALLBACK_FILE)
            tmp_path = None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)


# --- PUBLIC FUNCTIONS ---
def save_shared_memory(
    client_id, memory_type, content, metadata=None, mirror_sheets=True
):
    """Saves memory to Supabase, MySQL, Google Sheets and a local JSON backup.

    Returns (True, "where it was saved") or (False, "why it was not saved").
    Backends that are configured but failed are named in the message.
    """
    clean_client = str(client_id or "default_agency").strip()[:MAX_CLIENT_CHARS]
    clean_client = clean_client or "default_agency"
    clean_type = str(memory_type or "general").strip()[:MAX_TYPE_CHARS] or "general"
    clean_content = str(content or "").strip()
    if not clean_content:
        return False, "Content is empty."
    if len(clean_content) > MAX_CONTENT_CHARS:
        return False, (
            f"Content is too long ({len(clean_content)} characters). "
            f"The limit is {MAX_CONTENT_CHARS}."
        )

    saved, failed = [], []

    # 1. Cloud: Supabase (PostgreSQL REST)
    sb_url, sb_key = _supabase_settings()
    if sb_url:
        try:
            if _supabase_save(sb_url, sb_key, clean_client, clean_type, clean_content, metadata):
                saved.append("Supabase")
            else:
                failed.append("Supabase")
        except Exception as error:
            LOGGER.warning("Supabase save failed: %s", type(error).__name__)
            failed.append("Supabase")

    # 2. Local: MySQL
    if _mysql_configured():
        conn = _get_mysql_connection()
        if conn is None:
            failed.append("MySQL")
        else:
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO agent_memory (client_id, memory_type, content, metadata) "
                    "VALUES (%s, %s, %s, %s)",
                    (
                        clean_client,
                        clean_type,
                        clean_content,
                        json.dumps(metadata or {}),
                    ),
                )
                conn.commit()
                cursor.close()
                saved.append("MySQL")
            except Exception as error:
                LOGGER.warning("MySQL save failed: %s", error)
                failed.append("MySQL")
            finally:
                conn.close()

    # 3. Optional Google Sheets mirror
    if mirror_sheets and _get_secret("GOOGLE_SHEET_ID"):
        if _mirror_to_google_sheets(clean_client, clean_type, clean_content):
            saved.append("Google Sheets")
        else:
            failed.append("Google Sheets")

    # 4. Always keep a local JSON backup
    local_ok = False
    try:
        _append_local(
            {
                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                "client_id": clean_client,
                "memory_type": clean_type,
                "content": clean_content,
            }
        )
        local_ok = True
    except Exception as error:
        LOGGER.warning("Local backup failed: %s", error)

    if not saved and not local_ok:
        reason = ", ".join(failed + ["Local JSON backup"])
        return False, f"Could not save anywhere. Failed: {reason}."
    label = " + ".join(saved) if saved else "Local JSON Fallback"
    if failed:
        label += " (" + ", ".join(f"{name} failed" for name in failed) + ")"
    return True, label


def load_shared_memory(client_id, memory_type=None, limit=20):
    """Loads the latest client memory from Supabase, then MySQL, then the JSON backup.

    Returns (list_of_texts_newest_first, source_name).
    """
    clean_client = str(client_id or "default_agency").strip()[:MAX_CLIENT_CHARS]
    clean_client = clean_client or "default_agency"
    limit = _clean_limit(limit)

    # 1. Supabase (cloud)
    sb_url, sb_key = _supabase_settings()
    if sb_url:
        try:
            texts = _supabase_load(sb_url, sb_key, clean_client, memory_type, limit)
            if texts is not None:
                return texts, "Supabase (Cloud)"
        except Exception as error:
            LOGGER.warning("Supabase load failed: %s", type(error).__name__)

    # 2. MySQL (local PC)
    conn = _get_mysql_connection()
    if conn is not None:
        try:
            cursor = conn.cursor()
            if memory_type:
                cursor.execute(
                    "SELECT content FROM agent_memory WHERE client_id = %s "
                    "AND memory_type = %s ORDER BY id DESC LIMIT %s",
                    (clean_client, memory_type, limit),
                )
            else:
                cursor.execute(
                    "SELECT content FROM agent_memory WHERE client_id = %s "
                    "ORDER BY id DESC LIMIT %s",
                    (clean_client, limit),
                )
            rows = cursor.fetchall()
            cursor.close()
            return [row[0] for row in rows if row and row[0]], "MySQL (Local)"
        except Exception as error:
            LOGGER.warning("MySQL load failed: %s", error)
        finally:
            conn.close()

    # 3. Local JSON backup
    try:
        with _LOCAL_LOCK:
            local_data = _read_local()
        filtered = [
            item["content"]
            for item in reversed(local_data)
            if isinstance(item, dict)
            and item.get("content")
            and item.get("client_id") == clean_client
            and (not memory_type or item.get("memory_type") == memory_type)
        ]
        if filtered or os.path.exists(LOCAL_FALLBACK_FILE):
            return filtered[:limit], "Local JSON Fallback"
    except Exception as error:
        LOGGER.warning("Local backup read failed: %s", error)

    return [], "Empty"


def delete_shared_memory(client_id, content):
    """Deletes a matching entry and reports whether a backend confirmed the change."""
    cid = (client_id or "asm_digpro").strip().lower()
    target = str(content or "").strip()
    removed, failed = [], []
    if not target:
        return False, "Empty content."

    url, key = _supabase_settings()
    if url and key:
        try:
            q_cid = urllib.parse.quote(cid, safe="")
            q_txt = urllib.parse.quote(target, safe="")
            headers = _api_headers(key)
            headers["Prefer"] = "return=representation"
            req = urllib.request.Request(
                f"{url}/rest/v1/agent_memory?client_id=eq.{q_cid}&content=eq.{q_txt}",
                headers=headers,
                method="DELETE",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                if resp.read():
                    removed.append("Supabase")
        except Exception as error:
            LOGGER.warning("Supabase memory delete failed: %s", type(error).__name__)
            failed.append("Supabase")

    conn = None
    cur = None
    try:
        if _mysql_configured():
            conn = _get_mysql_connection()
            if conn is not None:
                cur = conn.cursor()
                cur.execute(
                    "DELETE FROM agent_memory WHERE client_id = %s AND content = %s",
                    (cid, target),
                )
                affected = cur.rowcount
                conn.commit()
                if affected:
                    removed.append("MySQL")
    except Exception as error:
        LOGGER.warning("MySQL memory delete failed: %s", type(error).__name__)
        failed.append("MySQL")
    finally:
        if cur is not None:
            try:
                cur.close()
            except Exception as error:
                LOGGER.warning("Could not close MySQL memory cursor: %s", type(error).__name__)
        if conn is not None:
            try:
                conn.close()
            except Exception as error:
                LOGGER.warning("Could not close MySQL memory connection: %s", type(error).__name__)

    try:
        if os.path.exists(LOCAL_FALLBACK_FILE):
            with _LOCAL_LOCK:
                entries = _read_local()
                kept = [
                    entry for entry in entries
                    if not (
                        isinstance(entry, dict)
                        and str(entry.get("client_id", "")).strip().lower() == cid
                        and str(entry.get("content", "")).strip() == target
                    )
                ]
                if len(kept) < len(entries):
                    temp_path = None
                    try:
                        folder = os.path.dirname(os.path.abspath(LOCAL_FALLBACK_FILE))
                        with tempfile.NamedTemporaryFile(
                            "w",
                            dir=folder,
                            suffix=".tmp",
                            delete=False,
                            encoding="utf-8",
                        ) as temp_file:
                            temp_path = temp_file.name
                            json.dump(kept, temp_file, indent=2, ensure_ascii=False)
                        os.replace(temp_path, LOCAL_FALLBACK_FILE)
                        temp_path = None
                    finally:
                        if temp_path and os.path.exists(temp_path):
                            os.remove(temp_path)
                    removed.append("Local JSON")
    except Exception as error:
        LOGGER.warning("Local JSON memory delete failed: %s", type(error).__name__)
        failed.append("Local JSON")

    if removed:
        return True, ", ".join(removed)
    if failed:
        return False, "Delete failed in: " + ", ".join(failed)
    return False, "No matching memory was found."
