"""RAKTASETU — Complete Python & Streamlit Blood Donation & Emergency Donor Platform.

Tagline: Every Drop Connects a Life.
Run locally: streamlit run app.py
"""

import streamlit as st

from config import (
    APP_HEADING,
    APP_NAME,
    APP_TAGLINE,
    IMAGES_DIR,
    IS_POSTGRES,
    MEDICAL_DISCLAIMER,
    SETUP_TOKEN,
    STYLES_DIR,
)
from database.db import init_db
from modules.admin import get_public_platform_stats
from modules.authentication import (
    authenticate_user,
    bootstrap_first_admin,
    consume_flash,
    get_current_user,
    has_admin_account,
    init_session_state,
    is_authenticated,
    logout_user,
    register_user,
    set_flash,
    start_user_session,
)
from modules.donor import touch_donor_presence
from modules.notifications import get_unread_count
from modules.profile import is_profile_complete
from pages.admin_dashboard import render_admin_dashboard
from pages.ask_raktasetu import render_ask_raktasetu_page
from pages.dashboard import render_overview_dashboard
from pages.donor_dashboard import render_donor_dashboard
from pages.find_blood import render_find_blood_page
from pages.find_doctors import render_find_doctors_page
from pages.history_page import render_history_page
from pages.live_donor_map import render_live_donor_map_page
from pages.my_records import render_my_records_page
from pages.notifications_page import render_notifications_page
from pages.patient_dashboard import render_patient_dashboard
from pages.profile_page import render_profile_page
from pages.settings_page import render_settings_page

st.set_page_config(
    page_title=f"{APP_NAME} — {APP_TAGLINE}",
    page_icon=str(IMAGES_DIR / "raktasetu_logo.svg") if (IMAGES_DIR / "raktasetu_logo.svg").exists() else ":material/water_drop:",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(ttl="60s", max_entries=4, show_spinner=False)
def _cached_public_stats() -> dict:
    return get_public_platform_stats()


def _load_css() -> None:
    css_file = STYLES_DIR / "main.css"
    if css_file.exists():
        st.markdown(f"<style>{css_file.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def _render_brand_logo(height: int = 38) -> None:
    svg_path = IMAGES_DIR / "raktasetu_logo.svg"
    if svg_path.exists():
        svg_text = svg_path.read_text(encoding="utf-8")
        st.markdown(
            f"""
            <div class="rs-brand-lockup">
              <div style="width:{height}px;height:{height}px;display:flex;align-items:center;">{svg_text}</div>
              <div class="rs-brand-name">{APP_NAME}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(f'<div class="rs-brand-name">{APP_NAME}</div>', unsafe_allow_html=True)


def _navigate(page: str, auth_tab: str = "login", intent_role: str = "donor") -> None:
    st.session_state["current_page"] = page
    st.session_state["auth_tab"] = auth_tab
    st.session_state["pending_intent_role"] = intent_role
    st.rerun()


def _render_sidebar() -> None:
    """Role-aware persistent navigation sidebar for authenticated users."""
    user = get_current_user()
    if not user:
        return
    unread = get_unread_count(user.id)
    current = st.session_state.get("current_page", "dashboard")

    def _nav_btn(label: str, target: str, key: str, icon: str) -> None:
        is_active = current == target or (target == "dashboard" and current in {"patient_dashboard", "donor_dashboard", "admin_dashboard"})
        if st.button(
            label,
            width="stretch",
            key=key,
            icon=icon,
            type="primary" if is_active else "secondary",
        ):
            _navigate(target)

    with st.sidebar:
        _render_brand_logo(34)
        st.caption(f"{user.full_name} · {user.role.replace('_', ' ').title()}")
        st.divider()

        _nav_btn("Overview", "dashboard", "sb_dash", ":material/dashboard:")
        _nav_btn("Unified Healthcare Map", "live_map", "sb_map", ":material/map:")
        _nav_btn("Find Blood", "find_blood", "sb_find", ":material/bloodtype:")
        _nav_btn("Find Doctors & Help", "find_doctors", "sb_docs", ":material/local_hospital:")
        _nav_btn("Ask Raktasetu", "ask_raktasetu", "sb_ask", ":material/chat:")

        if user.role in {"patient", "admin"}:
            _nav_btn("Create Blood Request", "create_request", "sb_create", ":material/add_circle:")
            _nav_btn("My Requests", "my_requests", "sb_reqs", ":material/list_alt:")

        _nav_btn("My Records", "my_records", "sb_records", ":material/folder_shared:")
        _nav_btn(
            "Donation History" if user.role == "donor" else "Request History",
            "history",
            "sb_hist",
            ":material/history:",
        )

        notif_lbl = f"Notifications ({unread})" if unread else "Notifications"
        _nav_btn(notif_lbl, "notifications", "sb_notif", ":material/notifications:")
        if unread > 0:
            st.badge(f"{unread} unread alert{'s' if unread > 1 else ''}", color="red")

        _nav_btn("My Profile", "profile", "sb_prof", ":material/person:")
        _nav_btn("Settings & Privacy", "settings", "sb_settings", ":material/settings:")

        st.divider()
        if st.button("Logout", width="stretch", key="sb_logout", icon=":material/logout:"):
            logout_user()
            st.rerun()


def _render_public_header() -> None:
    current = st.session_state.get("current_page", "landing")
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        _render_brand_logo()
        with st.container(horizontal=True, vertical_alignment="center"):
            if current != "landing":
                if st.button("Home", key="top_home", icon=":material/home:"):
                    _navigate("landing")
            if current != "find_doctors":
                if st.button("Find Doctors", key="top_docs", icon=":material/local_hospital:"):
                    _navigate("find_doctors")
            if current != "ask_raktasetu":
                if st.button("Ask Raktasetu", key="top_ask", icon=":material/chat:"):
                    _navigate("ask_raktasetu")
            if st.button("Login", key="top_login", icon=":material/login:"):
                _navigate("auth", auth_tab="login")
            if st.button("Register", type="primary", key="top_reg"):
                _navigate("auth", auth_tab="register", intent_role="donor")
    st.divider()


def _render_footer() -> None:
    st.markdown(
        f"""
        <div class="rs-footer">
          <div><strong>{APP_NAME}</strong> — {APP_TAGLINE}</div>
          <div>Preliminary donor discovery only · Final compatibility confirmed by blood bank professionals</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_landing_page() -> None:
    stats = _cached_public_stats()

    hero_left, hero_right = st.columns([1.08, 1.0], gap="large")
    with hero_left:
        st.markdown(f'<p class="rs-tagline">{APP_TAGLINE}</p>', unsafe_allow_html=True)
        st.markdown(f'<h1 class="rs-hero-heading">{APP_HEADING}</h1>', unsafe_allow_html=True)
        st.markdown(
            '<p class="rs-hero-copy">'
            "RAKTASETU connects patients who urgently need blood with willing nearby "
            "donors using a real persistent database, Live Donor Map discovery, consent-first "
            "contact sharing, and verified hospital coordination—100% pure Python."
            "</p>",
            unsafe_allow_html=True,
        )
        with st.container(horizontal=True):
            if st.button("I Need Blood", type="primary", key="hero_need", icon=":material/bloodtype:"):
                _navigate("auth", auth_tab="register", intent_role="patient")
            if st.button("I Want to Donate", key="hero_donate", icon=":material/volunteer_activism:"):
                _navigate("auth", auth_tab="register", intent_role="donor")
            if st.button("Explore Healthcare", key="hero_health", icon=":material/local_hospital:"):
                _navigate("find_doctors")

        with st.container(horizontal=True):
            if st.button("Login", key="hero_login", icon=":material/login:"):
                _navigate("auth", auth_tab="login")
            if st.button("Register", key="hero_register", icon=":material/person_add:"):
                _navigate("auth", auth_tab="register", intent_role="donor")
            if st.button("Ask Raktasetu", key="hero_ask", icon=":material/chat:"):
                _navigate("ask_raktasetu")

    with hero_right:
        hero_img = IMAGES_DIR / "hero_blood_connection.jpg"
        if hero_img.exists():
            st.image(
                str(hero_img),
                width="stretch",
                alt="Illustration representing RAKTASETU connecting blood donors, patients, and hospitals",
            )

    # Live Database Statistics Strip (zero hardcoded numbers)
    st.markdown(
        f"""
        <div class="rs-kpi-grid" style="margin-top:2rem;">
          <div class="rs-kpi-card">
            <div class="rs-kpi-label">Registered Users</div>
            <div class="rs-kpi-value">{stats['registered_users']}</div>
          </div>
          <div class="rs-kpi-card">
            <div class="rs-kpi-label">Available Donors</div>
            <div class="rs-kpi-value accent">{stats['available_donors']}</div>
          </div>
          <div class="rs-kpi-card">
            <div class="rs-kpi-label">Active Blood Requests</div>
            <div class="rs-kpi-value">{stats['active_requests']}</div>
          </div>
          <div class="rs-kpi-card">
            <div class="rs-kpi-label">Verified Hospitals</div>
            <div class="rs-kpi-value">{stats['verified_hospitals']}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("Live counts calculated directly from the RAKTASETU database.")

    st.markdown('<h2 class="rs-section-heading">Built for Two People Who Need Each Other</h2>', unsafe_allow_html=True)
    p_col, d_col = st.columns(2, gap="large")
    with p_col:
        patient_img = IMAGES_DIR / "cartoon_patient.jpg"
        if patient_img.exists():
            st.image(str(patient_img), width=200, alt="Patient requesting blood support")
        st.markdown(
            """
            <div class="rs-card">
              <div class="rs-step-num">01. Patient Support</div>
              <h3 style="margin-top:0;">I Need Blood</h3>
              <p style="color:#475569;">Submit an urgent request with blood group, units, hospital location, and priority. Explore consenting nearby donors on the Live Donor Map and track full request history.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with d_col:
        donor_img = IMAGES_DIR / "cartoon_donor.jpg"
        if donor_img.exists():
            st.image(str(donor_img), width=200, alt="Voluntary blood donor ready to help")
        st.markdown(
            """
            <div class="rs-card">
              <div class="rs-step-num">02. Donor Community</div>
              <h3 style="margin-top:0;">I Want to Donate</h3>
              <p style="color:#475569;">Toggle AVAILABLE / UNAVAILABLE anytime, filter nearby blood requests across 5 to 50 km, control privacy settings, and maintain your real donation history log.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<h2 class="rs-section-heading">How It Works</h2>', unsafe_allow_html=True)
    s1, s2, s3 = st.columns(3, gap="medium")
    with s1:
        st.markdown(
            """
            <div class="rs-card">
              <div class="rs-step-num">Step 1</div>
              <h4>Register & Complete Profile</h4>
              <p style="color:#475569;">Create an account with secure password hashing, then add Age, Gender, Blood Group, and consent-based approximate location.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with s2:
        st.markdown(
            """
            <div class="rs-card">
              <div class="rs-step-num">Step 2</div>
              <h4>Preliminary Smart Matching</h4>
              <p style="color:#475569;">RAKTASETU filters consenting available donors by blood group, distance radius, and notification preferences—closest matches first.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with s3:
        st.markdown(
            """
            <div class="rs-card">
              <div class="rs-step-num">Step 3</div>
              <h4>Respond & Confirm at Hospital</h4>
              <p style="color:#475569;">Accept or decline through in-app notifications. Final compatibility and eligibility are always confirmed by licensed blood bank professionals.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<h2 class="rs-section-heading">Why Raktasetu</h2>', unsafe_allow_html=True)
    w1, w2, w3 = st.columns(3, gap="medium")
    with w1:
        st.markdown(
            """
            <div class="rs-card-dark">
              <h4>Privacy & Consent First</h4>
              <p>Approximate public map coordinates only. Opt-in donor discovery, no continuous tracking, and mutual-consent contact sharing.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with w2:
        st.markdown(
            """
            <div class="rs-card-dark">
              <h4>Real Persistent Database</h4>
              <p>SQLite locally out of the box, with seamless PostgreSQL support via DATABASE_URL and safe non-destructive schema updates.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with w3:
        st.markdown(
            """
            <div class="rs-card-dark">
              <h4>Verified Safety Controls</h4>
              <p>Admin hospital verification, request verification, suspicious request reporting, and zero paid API requirements.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.info(MEDICAL_DISCLAIMER)
    _render_footer()


def _render_auth_page() -> None:
    st.markdown('<h2 class="rs-page-title">Account Access</h2>', unsafe_allow_html=True)
    if st.button("Back to Home"):
        _navigate("landing")

    tabs_labels = ["Login", "Register"]
    admin_exists = has_admin_account()
    if not admin_exists:
        tabs_labels.append("First-Run Admin Setup")

    tabs = st.tabs(tabs_labels)

    with tabs[0]:
        with st.form("login_form"):
            email = st.text_input("Email Address", placeholder="you@example.com")
            password = st.text_input("Password", type="password")
            login_btn = st.form_submit_button("Sign In", type="primary", width="stretch")
        if login_btn:
            ok, msg, user = authenticate_user(email, password)
            if ok and user:
                if user.role == "admin":
                    dest = "admin_dashboard"
                elif not is_profile_complete(user.id):
                    dest = "profile_onboarding"
                elif user.role == "patient":
                    dest = "patient_dashboard"
                elif user.role == "healthcare_provider":
                    dest = "find_doctors"
                else:
                    dest = "donor_dashboard"
                start_user_session(user, dest)
                set_flash("success", msg)
                st.rerun()
            else:
                st.error(msg)

    with tabs[1]:
        default_role = st.session_state.get("pending_intent_role", "donor")
        role_opts = ["patient", "donor", "healthcare_provider"]
        role_labels = {
            "patient": "Patient (Need Blood)",
            "donor": "Donor (Want to Donate)",
            "healthcare_provider": "Healthcare Provider",
        }
        with st.form("register_form"):
            role = st.segmented_control(
                "I am registering as",
                options=role_opts,
                default=default_role if default_role in role_opts else "donor",
                format_func=lambda r: role_labels[r],
            )
            full_name = st.text_input("Full Name *")
            email = st.text_input("Email Address *", placeholder="you@example.com")
            mobile = st.text_input("Mobile Number *", placeholder="+91 9876543210")
            pw1 = st.text_input("Password * (min 8 chars, include letter & number)", type="password")
            pw2 = st.text_input("Confirm Password *", type="password")
            reg_btn = st.form_submit_button("Create Account", type="primary", width="stretch")
        if reg_btn:
            chosen_role = role or "donor"
            ok, msg, user = register_user(full_name, email, mobile, pw1, pw2, role=chosen_role)
            if ok and user:
                start_user_session(user, destination="profile_onboarding")
                set_flash("success", msg)
                st.rerun()
            else:
                st.error(msg)

    if not admin_exists and len(tabs) > 2:
        with tabs[2]:
            st.caption(
                "No administrator account exists yet. Create the initial admin account once. "
                "This tab disappears automatically after setup."
            )
            if IS_POSTGRES and not SETUP_TOKEN:
                st.warning(
                    "Hosted PostgreSQL deployments require setting `RAKTASETU_SETUP_TOKEN` "
                    "in the server environment before creating the first administrator."
                )
            with st.form("admin_setup_form"):
                a_name = st.text_input("Admin Full Name *")
                a_email = st.text_input("Admin Email *")
                a_mobile = st.text_input("Admin Mobile *")
                a_pw1 = st.text_input("Admin Password *", type="password")
                a_pw2 = st.text_input("Confirm Admin Password *", type="password")
                a_tok = (
                    st.text_input("Setup Token *", type="password")
                    if (SETUP_TOKEN or IS_POSTGRES)
                    else ""
                )
                setup_btn = st.form_submit_button("Create Administrator", type="primary", width="stretch")
            if setup_btn:
                ok, msg, admin_user = bootstrap_first_admin(
                    a_name, a_email, a_mobile, a_pw1, a_pw2, setup_token=a_tok
                )
                if ok and admin_user:
                    start_user_session(admin_user, destination="admin_dashboard")
                    set_flash("success", msg)
                    st.rerun()
                else:
                    st.error(msg)


def main() -> None:
    init_db()
    init_session_state()
    _load_css()

    if is_authenticated():
        active_user = get_current_user()
        if active_user and active_user.role == "donor":
            touch_donor_presence(active_user.id)
        _render_sidebar()
    else:
        _render_public_header()

    consume_flash()
    page = st.session_state.get("current_page", "landing")

    if page == "landing":
        _render_landing_page()
    elif page == "auth":
        _render_auth_page()
    elif page == "profile_onboarding":
        render_profile_page(onboarding=True)
    elif page == "profile":
        render_profile_page(onboarding=False)
    elif page == "dashboard":
        render_overview_dashboard()
    elif page == "patient_dashboard":
        render_patient_dashboard(mode="overview")
    elif page == "create_request":
        render_patient_dashboard(mode="create")
    elif page == "my_requests":
        render_patient_dashboard(mode="requests")
    elif page == "donor_dashboard":
        render_donor_dashboard()
    elif page == "live_map":
        render_live_donor_map_page()
    elif page == "find_blood":
        render_find_blood_page()
    elif page == "find_doctors":
        render_find_doctors_page()
    elif page == "ask_raktasetu":
        render_ask_raktasetu_page()
    elif page == "my_records":
        render_my_records_page()
    elif page == "history":
        render_history_page()
    elif page == "notifications":
        render_notifications_page()
    elif page == "settings":
        render_settings_page()
    elif page == "admin_dashboard":
        render_admin_dashboard()
    else:
        _render_landing_page()


if __name__ == "__main__":
    main()
