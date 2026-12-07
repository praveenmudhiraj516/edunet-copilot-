import json
import streamlit as st
import pandas as pd
from database.db_manager import fetch_all, execute_write
from services.rag_service import save_and_register_resource, get_course_resources
from services.copilot_service import generate_lesson_draft, generate_quiz_draft
from services.quiz_service import create_quiz, get_quizzes_for_course, publish_quiz, get_course_analytics


def render_faculty_view(user: dict, api_key: str = "", provider: str = "") -> None:
    st.header("Faculty Teaching & Review Studio")

    courses = fetch_all("SELECT course_id, course_code, title, semester FROM courses ORDER BY course_code")
    with st.expander("Create New Course"):
        with st.form("new_course_form"):
            c_code = st.text_input("Course Code", placeholder="e.g., CS405")
            c_title = st.text_input("Course Title", placeholder="e.g., Generative AI Systems")
            c_sem = st.text_input("Semester", value="Fall 2026")
            if st.form_submit_button("Add Course") and c_code.strip() and c_title.strip():
                execute_write(
                    "INSERT INTO courses (faculty_id, course_code, title, semester) VALUES (?, ?, ?, ?)",
                    (user["user_id"], c_code.strip().upper(), c_title.strip(), c_sem.strip()),
                )
                st.success(f"Course {c_code.strip().upper()} created.")
                st.rerun()

    if not courses:
        st.warning("Create a course first to manage resources and AI drafts.")
        return

    course_map = {f"{c['course_code']} - {c['title']}": c["course_id"] for c in courses}
    selected_label = st.selectbox("Active Course", list(course_map.keys()))
    course_id = course_map[selected_label]

    tab1, tab2, tab3, tab4 = st.tabs([
        "1. Course Resources",
        "2. Lesson Draft & Review",
        "3. Quiz Generator & Publisher",
        "4. Learning Analytics",
    ])

    # --- TAB 1: RESOURCE UPLOAD ---
    with tab1:
        st.subheader("Upload Approved Course Materials (PDF / TXT / MD)")
        uploaded = st.file_uploader("Upload lecture notes, syllabus, or slides", type=["pdf", "txt", "md"])
        if uploaded is not None:
            if st.button("Save & Index Resource", type="primary"):
                res = save_and_register_resource(course_id, uploaded.name, uploaded.getvalue())
                st.success(f"Indexed '{res['title']}' into the course knowledge base.")
                st.rerun()

        st.markdown("**Indexed Course Files**")
        resources = get_course_resources(course_id)
        if resources:
            st.dataframe(
                pd.DataFrame(resources)[["resource_id", "title", "resource_type", "uploaded_at"]],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No resources uploaded for this course yet.")

    # --- TAB 2: LESSON PLAN DRAFT & HUMAN-IN-THE-LOOP REVIEW ---
    with tab2:
        col1, col2 = st.columns([1, 1.4])
        with col1:
            st.subheader("Generate AI Lesson Draft")
            topic = st.text_input("Lesson Topic", value="Normalization in Relational Databases")
            if st.button("Generate Draft from Course Notes"):
                with st.spinner("Generating grounded draft..."):
                    draft_text, cites = generate_lesson_draft(course_id, topic, api_key=api_key, provider=provider)
                st.session_state["faculty_draft_title"] = f"Lesson Plan: {topic}"
                st.session_state["faculty_draft_body"] = draft_text
                st.toast(f"Draft generated (Sources: {cites})")

        with col2:
            st.subheader("Review, Edit & Approve Before Publishing")
            draft_title = st.text_input(
                "Note Title",
                value=st.session_state.get("faculty_draft_title", f"Lesson Plan: {topic}"),
            )
            edited_body = st.text_area(
                "Edit AI-generated draft (students cannot see this until approved):",
                value=st.session_state.get("faculty_draft_body", ""),
                height=260,
            )
            c_save, c_pub = st.columns(2)
            if c_save.button("Save as Draft") and edited_body.strip():
                execute_write(
                    "INSERT INTO lesson_notes (course_id, created_by, title, content, is_published) VALUES (?, ?, ?, ?, 0)",
                    (course_id, user["user_id"], draft_title.strip(), edited_body.strip()),
                )
                st.info("Saved as internal draft.")
            if c_pub.button("Approve & Publish to Students", type="primary") and edited_body.strip():
                execute_write(
                    "INSERT INTO lesson_notes (course_id, created_by, title, content, is_published) VALUES (?, ?, ?, ?, 1)",
                    (course_id, user["user_id"], draft_title.strip(), edited_body.strip()),
                )
                st.success("Approved and published! Students can now view this note.")

    # --- TAB 3: QUIZ GENERATOR & PUBLISHER ---
    with tab3:
        st.subheader("AI Quiz Draft Generator")
        q_topic = st.text_input("Quiz Topic", value="Database Normalization")
        num_q = st.slider("Number of Questions", min_value=2, max_value=5, value=3)
        if st.button("Generate Quiz Draft"):
            with st.spinner("Generating structured MCQs..."):
                qs = generate_quiz_draft(course_id, q_topic, num_questions=num_q, api_key=api_key, provider=provider)
            st.session_state["quiz_draft_json"] = json.dumps(qs, indent=2)
            st.session_state["quiz_draft_title"] = f"Quiz: {q_topic}"

        if "quiz_draft_json" in st.session_state:
            q_title = st.text_input("Quiz Title", value=st.session_state.get("quiz_draft_title", "New Quiz"))
            q_json_edit = st.text_area("Review & Edit Quiz JSON before publishing:", value=st.session_state["quiz_draft_json"], height=260)
            if st.button("Approve & Publish Quiz", type="primary"):
                try:
                    parsed = json.loads(q_json_edit)
                    create_quiz(course_id, user["user_id"], q_title, parsed, is_published=True)
                    st.success(f"Quiz '{q_title}' published to students!")
                    del st.session_state["quiz_draft_json"]
                    st.rerun()
                except Exception as e:
                    st.error(f"Invalid JSON format: {e}")

        st.divider()
        st.markdown("**Existing Course Quizzes**")
        all_quizzes = get_quizzes_for_course(course_id, published_only=False)
        for q in all_quizzes:
            col_l, col_r = st.columns([3, 1])
            status_lbl = "Published" if q["is_published"] else "Draft"
            col_l.write(f"**{q['title']}** — {len(q['questions'])} questions ({status_lbl})")
            if not q["is_published"]:
                if col_r.button("Publish", key=f"pub_{q['quiz_id']}"):
                    publish_quiz(q["quiz_id"], True)
                    st.rerun()

    # --- TAB 4: LEARNING ANALYTICS ---
    with tab4:
        st.subheader("Course Learning-Activity Analytics")
        stats = get_course_analytics(course_id)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Quiz Attempts", stats["total_attempts"])
        m2.metric("Average Quiz Score", f"{stats['avg_score']}%")
        m3.metric("AI Tutor Questions", stats["total_chats"])
        m4.metric("Active Learners", stats["active_learners"])

        if stats["attempts"]:
            st.markdown("**Student Quiz Performance**")
            st.dataframe(pd.DataFrame(stats["attempts"]), use_container_width=True, hide_index=True)
        else:
            st.info("No student quiz submissions recorded for this course yet.")
