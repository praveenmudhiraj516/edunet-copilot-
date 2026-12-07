import streamlit as st
import pandas as pd
from database.db_manager import fetch_all
from services.copilot_service import ask_course_tutor, summarize_course_materials, get_user_chat_history
from services.quiz_service import get_quizzes_for_course, submit_quiz_attempt, get_student_attempts


def render_student_view(user: dict, api_key: str = "", provider: str = "") -> None:
    st.header("Student Learning Workspace")
    courses = fetch_all("SELECT course_id, course_code, title FROM courses ORDER BY course_code")
    if not courses:
        st.info("No courses are available yet. Please check back later.")
        return

    course_map = {f"{c['course_code']} - {c['title']}": c["course_id"] for c in courses}
    selected_label = st.selectbox("Select Enrolled Course", list(course_map.keys()))
    course_id = course_map[selected_label]

    tab1, tab2, tab3 = st.tabs(["AI Course Tutor", "Approved Notes & Summary", "Practice Quizzes & Scores"])

    # --- TAB 1: AI COURSE TUTOR ---
    with tab1:
        st.subheader("Ask Your Syllabus-Grounded AI Copilot")
        question = st.text_input(
            "Ask a question based on faculty-approved lecture notes:",
            placeholder="e.g., What is 3NF and how does it remove transitive dependencies?",
        )
        if st.button("Ask Copilot", type="primary") and question.strip():
            with st.spinner("Retrieving approved course materials and generating answer..."):
                result = ask_course_tutor(
                    user_id=user["user_id"],
                    course_id=course_id,
                    question=question.strip(),
                    api_key=api_key,
                    provider=provider,
                )
            st.success(result["answer"])
            st.caption(f"Source Citations: {result['citations']}  |  Engine: {result['mode']}")

        history = get_user_chat_history(user["user_id"], course_id, limit=6)
        if history:
            st.divider()
            st.markdown("**Recent Q&A History**")
            for item in history:
                with st.expander(f"Q: {item['prompt']}  ({item['created_at']})"):
                    st.write(item["response"])
                    st.caption(f"Citations: {item['citations']}")

    # --- TAB 2: APPROVED NOTES & SUMMARIZER ---
    with tab2:
        col_a, col_b = st.columns([1.2, 1])
        with col_a:
            st.subheader("Faculty-Approved Study Notes")
            notes = fetch_all(
                "SELECT title, content, updated_at FROM lesson_notes WHERE course_id = ? AND is_published = 1 ORDER BY updated_at DESC",
                (course_id,),
            )
            if notes:
                for n in notes:
                    with st.expander(f"{n['title']} (Published {n['updated_at']})", expanded=True):
                        st.write(n["content"])
            else:
                st.info("No faculty-published study notes for this course yet.")

        with col_b:
            st.subheader("One-Click Course Summarizer")
            if st.button("Summarize Approved Materials"):
                with st.spinner("Summarizing uploaded course files..."):
                    res = summarize_course_materials(course_id, api_key=api_key, provider=provider)
                st.markdown(res["summary"])
                if res["sources"]:
                    st.caption("Sources: " + ", ".join(res["sources"]))

    # --- TAB 3: PRACTICE QUIZZES & SCORES ---
    with tab3:
        st.subheader("Published Practice Quizzes")
        quizzes = get_quizzes_for_course(course_id, published_only=True)
        if not quizzes:
            st.info("No published quizzes for this course yet.")
        else:
            quiz_map = {q["title"]: q for q in quizzes}
            chosen_title = st.selectbox("Select Quiz", list(quiz_map.keys()))
            quiz = quiz_map[chosen_title]

            with st.form(f"quiz_form_{quiz['quiz_id']}"):
                answers = {}
                for idx, q in enumerate(quiz["questions"]):
                    st.markdown(f"**Q{idx + 1}. {q['question']}**")
                    answers[idx] = st.radio(
                        label=f"Select answer for Q{idx + 1}",
                        options=q["options"],
                        index=None,
                        key=f"q_{quiz['quiz_id']}_{idx}",
                        label_visibility="collapsed",
                    )
                submitted = st.form_submit_button("Submit Quiz", type="primary")

            if submitted:
                outcome = submit_quiz_attempt(quiz["quiz_id"], user["user_id"], answers)
                st.metric("Your Score", f"{outcome['score']}% ({outcome['correct']}/{outcome['total']})")
                for idx, fb in enumerate(outcome["feedback"], start=1):
                    if fb["is_correct"]:
                        st.success(f"Q{idx}: Correct! {fb['explanation']}")
                    else:
                        st.error(
                            f"Q{idx}: Incorrect. Your answer: {fb['chosen']} | "
                            f"Correct answer: {fb['correct_answer']}. {fb['explanation']}"
                        )

        st.divider()
        st.subheader("My Past Quiz Attempts")
        attempts = get_student_attempts(user["user_id"])
        if attempts:
            st.dataframe(pd.DataFrame(attempts), use_container_width=True, hide_index=True)
        else:
            st.caption("No quiz attempts recorded yet.")
