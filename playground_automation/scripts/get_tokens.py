"""
Intuit Developer Playground automation -- ONE file, does everything:

  - Connects a company via browser (persistent profile, manual login/MFA/CAPTCHA
    only when actually needed -- never bypassed or automated).
  - Stores access_token / refresh_token / realm_id / expiry / status for every
    connected company in data/companies.json.
  - Auto-refreshes access tokens via Intuit's official OAuth refresh API
    (no browser, no MFA) every time one is close to expiring.
  - Prints a simple status table: Connected / Session Expired /
    Token Refresh Required / Reauthentication Required.
  - Loops forever so you never have to run anything by hand again, except
    when manual reauthentication is truly required (refresh_token expired).

Run it with:
    python scripts/get_tokens.py

Credentials come from .env: INTUIT_EMAIL, INTUIT_PASSWORD, INTUIT_WORKSPACE,
INTUIT_APP, INTUIT_CLIENT_ID, INTUIT_CLIENT_SECRET.
"""

import base64
import argparse
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv, set_key
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

load_dotenv()

# ---------------------------------------------------------------------------
# Paths / constants
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = ROOT_DIR / "browser_profile"          # persistent browser login session
DATA_DIR = ROOT_DIR / "data"
COMPANIES_PATH = DATA_DIR / "companies.json"         # per-company tokens (gitignored)
BROWSER_SESSION_PATH = DATA_DIR / "browser_session.json"
DEBUG_DIR = ROOT_DIR / "debug"
ENV_PATH = ROOT_DIR / ".env"

CHECK_INTERVAL_SECONDS = 60          # how often to check token expiry
# Access tokens last 60 minutes; refresh once 20 minutes of life remain, i.e.
# ~40 minutes after the token was issued/last refreshed.
ACCESS_TOKEN_SAFETY_MARGIN = timedelta(minutes=20)
TOKEN_ENDPOINT = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"

# All timestamps (stored + displayed) use IST, not UTC.
IST = timezone(timedelta(hours=5, minutes=30))

STATUS_CONNECTED = "Connected"
STATUS_SESSION_EXPIRED = "Session Expired"
STATUS_TOKEN_REFRESH_REQUIRED = "Token Refresh Required"
STATUS_REAUTH_REQUIRED = "Reauthentication Required"

# Keep downloaded browser binaries inside the project folder, not C:\ms-playwright.
# Force (not setdefault) -- a persisted Windows user env var can otherwise
# override this and silently launch Chromium from C: instead.
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(ROOT_DIR / "ms-playwright")

SIGN_IN_URL = (
    "https://accounts.intuit.com/app/sign-in?"
    "redirect_uri=https%3A%2F%2Fdeveloper.intuit.com%2Fapp%2Fdeveloper%2Fplayground"
    "&single_sign_on=false&app_group=ExternalDeveloperPortal"
    "&asset_alias=Intuit.devx.devx&partner_uid_button=google&appfabric=true"
)

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def mask(secret: str | None) -> str:
    """Never print full secrets to the console."""
    if not secret:
        return "<none>"
    if len(secret) <= 10:
        return "*" * len(secret)
    return f"{secret[:6]}...{secret[-4:]}"


def _lock_for(realm_id: str) -> threading.Lock:
    with _locks_guard:
        if realm_id not in _locks:
            _locks[realm_id] = threading.Lock()
        return _locks[realm_id]


def visible_within(locator, timeout: int = 8012) -> bool:
    """Waits up to `timeout` ms for the locator to become visible instead of
    checking instantly -- Intuit's pages are SPAs that render asynchronously.
    """
    try:
        locator.first.wait_for(state="visible", timeout=timeout)
        return True
    except PlaywrightTimeoutError:
        return False


def enabled_within(locator, timeout: int = 8012) -> bool:
    """Waits up to `timeout` ms for the locator to become visible AND enabled.
    Used for the scope checkboxes, which render disabled until the selected
    app's keys/scopes finish loading asynchronously.
    """
    if not visible_within(locator, timeout=timeout):
        return False
    deadline = time.monotonic() + (timeout / 1000)
    while time.monotonic() < deadline:
        try:
            if locator.first.is_enabled():
                return True
        except Exception:
            pass
        time.sleep(0.2)
    return False


def check_scope(locator, label: str, attempts: int = 4) -> None:
    """Checks a scope checkbox, retrying with a forced click.

    Intuit's checkbox is a custom component (visually-hidden native <input>
    driven by React state); its `checked` property doesn't always flip on the
    first native click, so `Locator.check()` is too strict here. We instead
    click + re-verify, retrying a few times, and only warn (never crash) if it
    still didn't take -- the OAuth call will simply fail later for a clearer
    reason if a required scope is genuinely missing.
    """
    for _ in range(attempts):
        try:
            if locator.first.is_checked():
                return
        except Exception:
            pass
        try:
            locator.first.click(force=True, timeout=5000)
        except PlaywrightTimeoutError:
            pass
        time.sleep(0.4)

    try:
        if not locator.first.is_checked():
            print(f"Warning: could not confirm '{label}' scope checkbox is checked.")
    except Exception:
        pass


def read_token_field(page, label: str) -> str | None:
    """Extracts a labelled token field's value from the results screen.

    Targets the specific <h4> field label (e.g. "Access token", "Realm ID")
    and reads the <input> inside that same input-group -- a broad text search
    across div/span/p would also match large outer containers and grab an
    unrelated input elsewhere on the page (e.g. a checkbox's default
    value="on"), which is why this is scoped to the heading element.
    """
    heading = page.get_by_role("heading", name=label).first
    try:
        if heading.count():
            value = heading.locator("xpath=following::input[1]").input_value()
            if value:
                return value
    except Exception:
        pass
    return None


def wait_for_token_field(page, label: str, timeout_ms: int = 20000) -> str | None:
    """Polls read_token_field() until it returns a non-empty value or times out.
    The token exchange after "Get tokens" is an async call -- the field starts
    empty and only fills in once it completes.
    """
    deadline = time.monotonic() + (timeout_ms / 1000)
    value = None
    while time.monotonic() < deadline:
        value = read_token_field(page, label)
        if value:
            return value
        time.sleep(0.5)
    return value


# ---------------------------------------------------------------------------
# Company token store (data/companies.json)
# ---------------------------------------------------------------------------
def save_oauth_keys_if_missing(client_id: str | None, client_secret: str | None) -> None:
    """Writes INTUIT_CLIENT_ID / INTUIT_CLIENT_SECRET to .env if they're
    currently blank -- captured directly from the OAuth Playground page so the
    user doesn't need to look them up separately in the Intuit dashboard.
    """
    if client_id and not os.environ.get("INTUIT_CLIENT_ID"):
        set_key(str(ENV_PATH), "INTUIT_CLIENT_ID", client_id)
        os.environ["INTUIT_CLIENT_ID"] = client_id
        print("Saved INTUIT_CLIENT_ID to .env (captured from the OAuth Playground page).")
    if client_secret and not os.environ.get("INTUIT_CLIENT_SECRET"):
        set_key(str(ENV_PATH), "INTUIT_CLIENT_SECRET", client_secret)
        os.environ["INTUIT_CLIENT_SECRET"] = client_secret
        print("Saved INTUIT_CLIENT_SECRET to .env (captured from the OAuth Playground page).")


def load_companies() -> dict:
    if not COMPANIES_PATH.exists():
        return {}
    return json.loads(COMPANIES_PATH.read_text(encoding="utf-8"))


def save_companies(companies: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    COMPANIES_PATH.write_text(json.dumps(companies, indent=2), encoding="utf-8")


def set_browser_session_status(status: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BROWSER_SESSION_PATH.write_text(
        json.dumps(
            {"status": status, "checked_at": datetime.now(IST).isoformat()}, indent=2
        ),
        encoding="utf-8",
    )


def get_browser_session_status() -> str:
    if not BROWSER_SESSION_PATH.exists():
        return STATUS_SESSION_EXPIRED
    return json.loads(BROWSER_SESSION_PATH.read_text(encoding="utf-8")).get(
        "status", STATUS_SESSION_EXPIRED
    )


def upsert_company(
    realm_id: str,
    company_name: str,
    access_token: str,
    refresh_token: str,
    expires_in: int = 3600,
    refresh_token_expires_in: int | None = None,
) -> dict:
    companies = load_companies()
    now = datetime.now(IST)
    record = {
        "company_name": company_name,
        "realm_id": realm_id,
        "client_id": os.environ.get("INTUIT_CLIENT_ID", ""),
        "environment": os.environ.get("INTUIT_ENVIRONMENT", ""),
        "access_token": access_token,
        "refresh_token": refresh_token,
        "access_token_expires_at": (now + timedelta(seconds=expires_in)).isoformat(),
        "refresh_token_expires_at": (
            (now + timedelta(seconds=refresh_token_expires_in)).isoformat()
            if refresh_token_expires_in
            else None
        ),
        "last_refreshed_at": now.isoformat(),
        "status": STATUS_CONNECTED,
    }
    companies[realm_id] = record
    save_companies(companies)
    return record


def get_status(record: dict) -> str:
    now = datetime.now(IST)

    refresh_exp_raw = record.get("refresh_token_expires_at")
    if refresh_exp_raw and now >= datetime.fromisoformat(refresh_exp_raw):
        return STATUS_REAUTH_REQUIRED

    if record.get("status") == STATUS_REAUTH_REQUIRED:
        return STATUS_REAUTH_REQUIRED

    access_exp_raw = record.get("access_token_expires_at")
    if access_exp_raw:
        access_exp = datetime.fromisoformat(access_exp_raw)
        if now >= access_exp - ACCESS_TOKEN_SAFETY_MARGIN:
            return STATUS_TOKEN_REFRESH_REQUIRED

    return STATUS_CONNECTED


def print_status() -> None:
    print(f"\nIntuit portal browser session: {get_browser_session_status()}")
    companies = load_companies()
    if not companies:
        print("No companies connected yet.\n")
        return
    header = f"{'Company':<22} {'Realm ID':<18} {'Status':<14} {'Access expires':<32}"
    print(header)
    print("-" * len(header))
    for record in companies.values():
        print(
            f"{record.get('company_name', '')[:22]:<22} "
            f"{record.get('realm_id', '')[:18]:<18} "
            f"{get_status(record):<14} "
            f"{record.get('access_token_expires_at', ''):<32}"
        )
    print()


# ---------------------------------------------------------------------------
# No-browser OAuth refresh (requirement: official Intuit refresh_token grant)
# ---------------------------------------------------------------------------
def refresh_access_token(realm_id: str) -> dict | None:
    """Refreshes one company's access_token via Intuit's OAuth API (no browser).
    Returns None if a refresh for this realm_id is already in progress
    (prevents concurrent refresh requests for the same company).
    """
    lock = _lock_for(realm_id)
    if not lock.acquire(blocking=False):
        print(f"[{realm_id}] Refresh already in progress -- skipping duplicate request.")
        return None

    try:
        companies = load_companies()
        record = companies.get(realm_id)
        if not record:
            raise ValueError(f"Unknown company/realm_id: {realm_id}")

        client_id = os.environ.get("INTUIT_CLIENT_ID")
        client_secret = os.environ.get("INTUIT_CLIENT_SECRET")
        if not client_id or not client_secret:
            raise RuntimeError(
                "INTUIT_CLIENT_ID / INTUIT_CLIENT_SECRET are not set in .env. "
                "Find them in the Intuit Developer dashboard under your app's "
                "'Keys & OAuth' page."
            )

        basic_auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        response = requests.post(
            TOKEN_ENDPOINT,
            headers={
                "Authorization": f"Basic {basic_auth}",
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={"grant_type": "refresh_token", "refresh_token": record["refresh_token"]},
            timeout=15,
        )

        if response.status_code != 200:
            record["status"] = STATUS_REAUTH_REQUIRED
            companies[realm_id] = record
            save_companies(companies)
            raise RuntimeError(
                f"[{realm_id}] Refresh token rejected ({response.status_code}): "
                f"{response.text}. Manual reauthentication is required."
            )

        payload = response.json()
        now = datetime.now(IST)
        record.update(
            {
                "access_token": payload["access_token"],
                # Intuit rotates the refresh_token every call -- always keep the newest.
                "refresh_token": payload["refresh_token"],
                "access_token_expires_at": (
                    now + timedelta(seconds=payload["expires_in"])
                ).isoformat(),
                "refresh_token_expires_at": (
                    now + timedelta(seconds=payload["x_refresh_token_expires_in"])
                ).isoformat(),
                "last_refreshed_at": now.isoformat(),
                "status": STATUS_CONNECTED,
            }
        )
        companies[realm_id] = record
        save_companies(companies)
        print(
            f"[{realm_id}] access_token refreshed "
            f"(valid until {record['access_token_expires_at']})"
        )
        return record
    finally:
        lock.release()


# ---------------------------------------------------------------------------
# Browser-based connect flow (manual login/MFA/CAPTCHA, persistent profile)
# ---------------------------------------------------------------------------
def connect_company() -> None:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        # Persistent profile: cookies / local storage / "remembered device"
        # survive across restarts so this doesn't need to run every time.
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR), headless=False
        )
        page = context.pages[0] if context.pages else context.new_page()

        try:
            page.goto(SIGN_IN_URL)

            user_id_input = page.get_by_test_id("UsernamePasswordSignInUserIdInput")
            needs_login = visible_within(user_id_input, timeout=20000)

            if needs_login:
                set_browser_session_status(STATUS_SESSION_EXPIRED)
                print(
                    "Intuit portal session expired/not found -- please complete "
                    "login and any MFA/CAPTCHA challenge in the browser window."
                )

                user_id_input.fill(os.environ["INTUIT_EMAIL"])
                page.get_by_test_id("UsernamePasswordSignInPasswordInput").fill(
                    os.environ["INTUIT_PASSWORD"]
                )
                page.get_by_test_id("UsernamePasswordSignInSubmitButton").click()

                # CAPTCHA (if shown) and OTP must be solved by hand -- never
                # automated or bypassed.
                otp_option = page.get_by_test_id("challengePickerOption_SMS_OTP")
                if visible_within(otp_option, timeout=8012):
                    otp_option.click()

                otp_input = page.get_by_test_id("VerifyOtpInput")
                if visible_within(otp_input, timeout=8012):
                    otp = input("Enter the verification code sent to your phone: ").strip()
                    otp_input.fill(otp)
                    otp_input.press("Enter")
                else:
                    print(
                        "Please solve any CAPTCHA/verification step manually in the "
                        "browser now -- this will automatically resume once you're "
                        "back on the developer playground."
                    )

                # Automatically resume once authentication completes.
                page.wait_for_url(re.compile(r"developer\.intuit\.com"), timeout=180120)

            set_browser_session_status(STATUS_CONNECTED)

            # Select workspace / app (only present if not already pre-selected).
            workspace_picker = page.get_by_role("combobox", name="Select workspace")
            if visible_within(workspace_picker, timeout=15000):
                workspace_picker.click()
                page.get_by_role("option", name=os.environ["INTUIT_WORKSPACE"]).click()

            app_picker = page.get_by_role("combobox", name="Select app")
            if visible_within(app_picker, timeout=10000):
                app_picker.click()
                app_option = page.get_by_role("option", name=os.environ["INTUIT_APP"])
                if visible_within(app_option, timeout=8012):
                    app_option.click()
                else:
                    # Fallback: some renders use plain text instead of role=option.
                    page.get_by_text(os.environ["INTUIT_APP"]).first.click()

                # Confirm the app actually got selected (Client ID populates once it has).
                # This is async like the scope checkboxes, so poll for the value
                # instead of checking it once right after the field becomes enabled.
                client_id_value = wait_for_token_field(page, "Client ID", timeout_ms=15000)
                if not client_id_value:
                    print(
                        "Warning: app selection may not have completed -- Client ID is still empty. "
                        "Check that INTUIT_APP in .env exactly matches the app name shown in the dropdown."
                    )
                else:
                    # Auto-capture Client ID / Client Secret from the page itself so
                    # the user doesn't have to hunt for them in the dashboard.
                    client_secret_value = wait_for_token_field(page, "Client Secret", timeout_ms=5000)
                    save_oauth_keys_if_missing(client_id_value, client_secret_value)

            accounting_scope = page.get_by_role(
                "checkbox", name="com.intuit.quickbooks.accounting"
            )
            if enabled_within(accounting_scope, timeout=20000):
                check_scope(accounting_scope, "com.intuit.quickbooks.accounting")

            payment_scope = page.get_by_role("checkbox", name="com.intuit.quickbooks.payment")
            if enabled_within(payment_scope, timeout=20000):
                check_scope(payment_scope, "com.intuit.quickbooks.payment")

            auth_button = page.get_by_role("button", name="Get authorization code")
            auth_button.scroll_into_view_if_needed()
            auth_button.wait_for(state="visible", timeout=15000)
            with page.expect_navigation(url=re.compile(r"OAuth2Playground/RedirectUrl"), timeout=30000):
                auth_button.click()

            page.get_by_role("button", name="Get tokens").click()

            access_token = wait_for_token_field(page, "Access token")
            refresh_token = wait_for_token_field(page, "Refresh token")
            realm_id = read_token_field(page, "Realm ID")

            if not access_token or not refresh_token:
                DEBUG_DIR.mkdir(parents=True, exist_ok=True)
                (DEBUG_DIR / "tokens_page.html").write_text(page.content(), encoding="utf-8")
                page.screenshot(path=str(DEBUG_DIR / "tokens_page.png"), full_page=True)
                raise RuntimeError(
                    "Token exchange did not return an access_token/refresh_token -- "
                    "saved debug/tokens_page.html and tokens_page.png for inspection."
                )

            match = re.search(r"[?&]realmId=([^&]+)", page.url)
            realm_id = realm_id or (match.group(1) if match else None)

            company_name = os.environ.get("INTUIT_APP") or os.environ.get("INTUIT_WORKSPACE") or realm_id

            record = upsert_company(
                realm_id=realm_id,
                company_name=company_name,
                access_token=access_token,
                refresh_token=refresh_token,
                expires_in=3600,
                refresh_token_expires_in=100 * 24 * 60 * 60,  # Intuit default: 100 days
            )

            print(f"Connected company saved: realm_id={realm_id}")
            print(
                f"access_token={mask(access_token)} refresh_token={mask(refresh_token)} "
                f"expires_at={record['access_token_expires_at']}"
            )
        except Exception:
            DEBUG_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(IST).strftime("%Y%m%d-%H%M%S")
            try:
                page.screenshot(path=str(DEBUG_DIR / f"error-{stamp}.png"), full_page=True)
                (DEBUG_DIR / f"error-{stamp}.html").write_text(page.content(), encoding="utf-8")
                print(f"Saved failure screenshot/html to {DEBUG_DIR} (error-{stamp}.*)")
            except Exception as capture_err:
                print(f"Could not capture debug artifacts: {capture_err}")
            raise
        finally:
            context.close()


# ---------------------------------------------------------------------------
# Main loop: connect once if needed, then auto-refresh forever
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--connect-only', action='store_true', help='Authorize/export once, then hand token refresh to the Transfer Desk backend.')
    parser.add_argument('--connect', action='store_true', help='Open the browser to authorize an additional company or reauthorize an existing one.')
    args = parser.parse_args()
    if args.connect or not load_companies():
        print("No companies connected yet -- starting browser login...")
        connect_company()

    if args.connect_only:
        print('Token export ready. Import it into Transfer Desk; the backend will manage subsequent refreshes.')
        return

    while True:
        backend_config=ROOT_DIR.parent/'backend/customers.json'
        if backend_config.is_file():
            try:
                configured=json.loads(backend_config.read_text(encoding='utf-8'))
                for customer in configured.get('customers',{}).values():
                    for company in customer.get('companies',{}).values():
                        source=company.get('oauth',{}).get('token_file')
                        if source:
                            target=Path(source)
                            if not target.is_absolute():target=backend_config.parent/target
                            if target.resolve()==COMPANIES_PATH.resolve():
                                print('Transfer Desk is configured to own these tokens. Stopping the standalone refresh loop; import/confirm the authorization in Settings.')
                                return
            except (ValueError,OSError):
                print('Backend configuration could not be checked. Stopping to avoid competing token refreshes.')
                return
        print_status()
        for realm_id, record in load_companies().items():
            status = get_status(record)

            if status == STATUS_TOKEN_REFRESH_REQUIRED:
                try:
                    refresh_access_token(realm_id)
                except Exception as err:
                    print(err)

            elif status == STATUS_REAUTH_REQUIRED:
                print(f"[{realm_id}] Reauthentication required -- opening browser...")
                connect_company()

        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
