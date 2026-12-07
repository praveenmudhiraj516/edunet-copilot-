import streamlit as st
from database.seed_data import seed_database
from services.auth_service import authenticate_user, register_user
from views.student_view import render_student_view
from views.faculty_view import render_faculty_view
from views.admin_view import render_admin_view

st.set_page_config(
    page_title="EduPilot | AI Teaching Copilot & Event Budget Manager",
    page_icon="🎓",
    layout="wide",
)

# Custom CSS matching EduPilot UI specification
st.markdown(
    """
    <style>
        .metric-card {
            background-color: #f4f7fa;
            border-left: 4px solid #1f3a52;
            padding: 14px 18px;
            border-radius: 6px;
            margin-bottom: 10px;
        }
        .alert-over {
            background-color: #fdecea;
            border-left: 4px solid #d93025;
            padding: 10px 14px;
            border-radius: 4px;
            color: #a50e0e;
            font-weight: 600;
            margin-bottom: 10px;
        }
        .role-badge {
            display: inline-block;
            padding: 4px 10px;
            border-radius: 12px;
            font-size: 0.8rem;
            font-weight: 600;
            background-color: #e8f0fe;
            color: #1a56db;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# Initialize SQLite database and seed demo records on first launch
seed_database()

if "user" not in st.session_state:
    st.session_state.user = None


def render_auth_screen() -> None:
    col1, col2, col3 = st.columns([1, 1.4, 1])
    with col2:
        st.title("🎓 EduPilot")
        st.caption("LLM-Powered Teaching & Learning Copilot with Event Budget Management")

        login_tab, reg_tab = st.tabs(["Sign In", "Create Account"])
        with login_tab:
            with st.form("login_form"):
                email = st.text_input("Institutional Email", value="student@edupilot.edu")
                password = st.text_input("Password", type="password", value="student123")
                submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)
            if submitted:
                user = authenticate_user(email, password)
                if user:
                    st.session_state.user = user
                    st.rerun()
                else:
                    st.error("Invalid email or password.")

            st.info(
                "**Demo Accounts (Pre-Seeded):**\n"
                "- **Student:** `student@edupilot.edu` / `student123`\n"
                "- **Faculty:** `faculty@edupilot.edu` / `faculty123`\n"
                "- **Admin / Coordinator:** `admin@edupilot.edu` / `admin123`"
            )

        with reg_tab:
            with st.form("register_form"):
                full_name = st.text_input("Full Name")
                reg_email = st.text_input("Email")
                reg_pass = st.text_input("Password", type="password")
                reg_role = st.selectbox("Role", ["student", "faculty", "admin"])
                reg_submit = st.form_submit_button("Register", use_container_width=True)
            if reg_submit:
                if not full_name.strip() or not reg_email.strip() or len(reg_pass) < 6:
                    st.warning("Provide full name, valid email, and password (min 6 chars).")
                else:
                    ok, msg = register_user(full_name, reg_email, reg_pass, reg_role)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)


if st.session_state.user is None:
    render_auth_screen()
else:
    user = st.session_state.user
    with st.sidebar:
        st.title("🎓 EduPilot")
        st.markdown(f"**{user['full_name']}**")
        st.markdown(f"<span class='role-badge'>Role: {user['role'].upper()}</span>", unsafe_allow_html=True)
        st.caption(user["email"])
        st.divider()

        st.subheader("LLM Settings (Optional)")
        provider = st.selectbox("LLM Provider", ["gemini", "openai"], index=0)
        api_key = st.text_input(
            f"{provider.upper()} API Key",
            type="password",
            help="Leave blank to run in Grounded Local Retrieval Mode using uploaded course notes.",
        )
        st.divider()

        if st.button("Sign Out", use_container_width=True):
            st.session_state.user = None
            st.rerun()

    # Role-Based Routing (RBAC)
    if user["role"] == "student":
        render_student_view(user, api_key=api_key, provider=provider)
    elif user["role"] == "faculty":
        render_faculty_view(user, api_key=api_key, provider=provider)
    else:
        render_admin_view(user)
