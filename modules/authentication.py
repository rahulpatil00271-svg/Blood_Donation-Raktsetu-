"""Authentication, registration, role guards, and session management."""

import hmac
import threading
import time
from typing import Dict, List, Optional, Tuple

import streamlit as st
from sqlalchemy import or_

from config import IS_POSTGRES, SETUP_TOKEN
from database.db import get_db
from database.models import DonorAvailability, Users
from utils.security import hash_password, verify_password
from utils.validators import (
    normalize_email,
    normalize_mobile,
    validate_email,
    validate_full_name,
    validate_mobile,
    validate_password,
)

# Simple in-process rate limiter for login attempts (per normalized email)
_MAX_FAILED_LOGINS = 5
_LOCKOUT_SECONDS = 300
_LOGIN_LOCK = threading.Lock()
_FAILED_LOGINS: Dict[str, List[float]] = {}

# Session keys cleared on logout so shared browsers never leak prior user state
_USER_SESSION_KEYS = (
    "auth_user_id",
    "auth_user_name",
    "auth_user_email",
    "auth_user_role",
    "selected_request_id",
    "ask_chat_history",
    "fd_osm_results",
    "fd_osm_status",
    "fd_osm_query_sig",
    "fd_lat",
    "fd_lon",
    "fd_last_city",
    "selected_provider_map",
    "map_override_lat",
    "map_override_lon",
    "map_override_label",
    "profile_found_lat",
    "profile_found_lon",
    "req_lat",
    "req_lon",
    "find_to_map_bg",
    "find_to_map_city",
    "find_to_map_radius",
    "last_req_success",
    "flash_msg",
)


def _is_login_locked(email: str) -> Tuple[bool, int]:
    now = time.monotonic()
    with _LOGIN_LOCK:
        attempts = [t for t in _FAILED_LOGINS.get(email, []) if now - t < _LOCKOUT_SECONDS]
        _FAILED_LOGINS[email] = attempts
        if len(attempts) >= _MAX_FAILED_LOGINS:
            retry_in = int(_LOCKOUT_SECONDS - (now - attempts[0]))
            return True, max(1, retry_in)
    return False, 0


def _record_failed_login(email: str) -> None:
    now = time.monotonic()
    with _LOGIN_LOCK:
        attempts = [t for t in _FAILED_LOGINS.get(email, []) if now - t < _LOCKOUT_SECONDS]
        attempts.append(now)
        _FAILED_LOGINS[email] = attempts


def _clear_failed_logins(email: str) -> None:
    with _LOGIN_LOCK:
        _FAILED_LOGINS.pop(email, None)


def set_flash(kind: str, message: str) -> None:
    """Persist a one-shot status alert across st.rerun()."""
    st.session_state["flash_msg"] = (kind, message)


def consume_flash() -> None:
    """Render and clear any pending flash message from the prior rerun."""
    item = st.session_state.pop("flash_msg", None)
    if not item:
        return
    kind, message = item
    if kind == "success":
        st.success(message)
    elif kind == "error":
        st.error(message)
    elif kind == "warning":
        st.warning(message)
    else:
        st.info(message)


def init_session_state() -> None:
    """Initialize Streamlit session keys without overwriting existing state."""
    defaults = {
        "auth_user_id": None,
        "auth_user_name": None,
        "auth_user_email": None,
        "auth_user_role": None,
        "current_page": "landing",
        "auth_tab": "login",
        "pending_intent_role": "donor",
        "selected_request_id": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def is_authenticated() -> bool:
    return bool(st.session_state.get("auth_user_id"))


def get_current_user() -> Optional[Users]:
    """Fetch the currently authenticated active user from SQLite."""
    user_id = st.session_state.get("auth_user_id")
    if not user_id:
        return None
    with get_db() as db:
        user = db.query(Users).filter(Users.id == user_id, Users.is_active.is_(True)).first()
        if not user:
            logout_user()
            return None
        return user


def has_admin_account() -> bool:
    """Return True if at least one active admin user exists in the database."""
    with get_db() as db:
        return (
            db.query(Users.id)
            .filter(Users.role == "admin", Users.is_active.is_(True))
            .first()
            is not None
        )


def register_user(
    full_name: str,
    email: str,
    mobile_number: str,
    password: str,
    confirm_password: str,
    role: str = "donor",
) -> Tuple[bool, str, Optional[Users]]:
    """Validate and register a new user account with salted password hashing."""
    if role not in {"patient", "donor", "healthcare_provider"}:
        return False, "Invalid account type selected.", None

    ok, msg = validate_full_name(full_name)
    if not ok:
        return False, msg, None
    ok, msg = validate_email(email)
    if not ok:
        return False, msg, None
    ok, msg = validate_mobile(mobile_number)
    if not ok:
        return False, msg, None
    ok, msg = validate_password(password, confirm_password)
    if not ok:
        return False, msg, None

    clean_email = normalize_email(email)
    clean_mobile = normalize_mobile(mobile_number)
    clean_name = full_name.strip()

    with get_db() as db:
        existing = (
            db.query(Users)
            .filter(or_(Users.email == clean_email, Users.mobile_number == clean_mobile))
            .first()
        )
        if existing:
            return False, "An account with this email address or mobile number already exists.", None

        user = Users(
            full_name=clean_name,
            email=clean_email,
            mobile_number=clean_mobile,
            password_hash=hash_password(password),
            role=role,
            is_active=True,
        )
        db.add(user)
        db.flush()

        if role == "donor":
            availability = DonorAvailability(
                donor_user_id=user.id,
                status="Available",
                max_distance_km=25,
            )
            db.add(availability)

        db.flush()
        db.refresh(user)

    return True, "Account created. Please complete your profile next.", user


def bootstrap_first_admin(
    full_name: str,
    email: str,
    mobile_number: str,
    password: str,
    confirm_password: str,
    setup_token: str = "",
) -> Tuple[bool, str, Optional[Users]]:
    """One-time admin creation when no admin exists yet (prevents hardcoded creds)."""
    if has_admin_account():
        return False, "An administrator account is already configured.", None

    if IS_POSTGRES and not SETUP_TOKEN:
        return (
            False,
            "Hosted deployments require RAKTASETU_SETUP_TOKEN to be configured before creating the first admin account.",
            None,
        )
    if SETUP_TOKEN and not hmac.compare_digest((setup_token or "").strip(), SETUP_TOKEN):
        return False, "Invalid administrator setup token.", None

    ok, msg = validate_full_name(full_name)
    if not ok:
        return False, msg, None
    ok, msg = validate_email(email)
    if not ok:
        return False, msg, None
    ok, msg = validate_mobile(mobile_number)
    if not ok:
        return False, msg, None
    ok, msg = validate_password(password, confirm_password)
    if not ok:
        return False, msg, None

    clean_email = normalize_email(email)
    clean_mobile = normalize_mobile(mobile_number)

    with get_db() as db:
        if (
            db.query(Users)
            .filter(or_(Users.email == clean_email, Users.mobile_number == clean_mobile))
            .first()
        ):
            return False, "Email or mobile number is already registered.", None

        admin_user = Users(
            full_name=full_name.strip(),
            email=clean_email,
            mobile_number=clean_mobile,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )
        db.add(admin_user)
        db.flush()
        db.refresh(admin_user)

    return True, "Administrator account created successfully.", admin_user


def authenticate_user(email: str, password: str) -> Tuple[bool, str, Optional[Users]]:
    """Authenticate an account by email and password with brute-force throttling."""
    clean_email = normalize_email(email)
    if not clean_email or not password:
        return False, "Please enter both email and password.", None

    locked, retry_sec = _is_login_locked(clean_email)
    if locked:
        mins = max(1, (retry_sec + 59) // 60)
        return False, f"Too many failed login attempts. Try again in about {mins} minute(s).", None

    with get_db() as db:
        user = db.query(Users).filter(Users.email == clean_email).first()
        if not user or not verify_password(password, user.password_hash):
            _record_failed_login(clean_email)
            return False, "Invalid email address or password.", None
        if not user.is_active:
            return (
                False,
                "This account has been deactivated by an administrator.",
                None,
            )
        _clear_failed_logins(clean_email)
        return True, "Signed in successfully.", user


def start_user_session(user: Users, destination: Optional[str] = None) -> None:
    """Populate Streamlit session state for the signed-in user."""
    st.session_state["auth_user_id"] = user.id
    st.session_state["auth_user_name"] = user.full_name
    st.session_state["auth_user_email"] = user.email
    st.session_state["auth_user_role"] = user.role
    if destination:
        st.session_state["current_page"] = destination


def logout_user() -> None:
    """Clear authentication and user-scoped state, then return to the landing page."""
    for key in _USER_SESSION_KEYS:
        if key in {"auth_user_id", "auth_user_name", "auth_user_email", "auth_user_role", "selected_request_id"}:
            st.session_state[key] = None
        else:
            st.session_state.pop(key, None)
    st.session_state["current_page"] = "landing"


def require_auth(allowed_roles: Optional[set] = None) -> Optional[Users]:
    """Protect dashboard pages from unauthenticated or unauthorized access."""
    user = get_current_user()
    if not user:
        set_flash("warning", "Please log in to access this page.")
        st.session_state["current_page"] = "auth"
        st.rerun()
        return None
    if allowed_roles and user.role not in allowed_roles:
        set_flash("error", "You do not have permission to view that page.")
        if user.role == "admin":
            st.session_state["current_page"] = "admin_dashboard"
        elif user.role == "patient":
            st.session_state["current_page"] = "patient_dashboard"
        elif user.role == "healthcare_provider":
            st.session_state["current_page"] = "find_doctors"
        else:
            st.session_state["current_page"] = "donor_dashboard"
        st.rerun()
        return None
    return user
