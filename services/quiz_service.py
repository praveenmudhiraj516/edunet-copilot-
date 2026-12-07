import json
from typing import Any
from database.db_manager import execute_write, fetch_all, fetch_one


def create_quiz(course_id: int, created_by: int, title: str, questions: list[dict[str, Any]], is_published: bool = False) -> int:
    return execute_write(
        """
        INSERT INTO quizzes (course_id, created_by, title, questions_json, is_published)
        VALUES (?, ?, ?, ?, ?)
        """,
        (course_id, created_by, title.strip(), json.dumps(questions), 1 if is_published else 0),
    )


def publish_quiz(quiz_id: int, is_published: bool = True) -> None:
    execute_write("UPDATE quizzes SET is_published = ? WHERE quiz_id = ?", (1 if is_published else 0, quiz_id))


def get_quizzes_for_course(course_id: int, published_only: bool = True) -> list[dict[str, Any]]:
    if published_only:
        rows = fetch_all(
            "SELECT * FROM quizzes WHERE course_id = ? AND is_published = 1 ORDER BY created_at DESC",
            (course_id,),
        )
    else:
        rows = fetch_all(
            "SELECT * FROM quizzes WHERE course_id = ? ORDER BY created_at DESC",
            (course_id,),
        )
    for r in rows:
        r["questions"] = json.loads(r["questions_json"])
    return rows


def submit_quiz_attempt(quiz_id: int, student_id: int, submitted_answers: dict[int, str]) -> dict[str, Any]:
    quiz = fetch_one("SELECT * FROM quizzes WHERE quiz_id = ?", (quiz_id,))
    if not quiz:
        raise ValueError("Quiz not found.")

    questions = json.loads(quiz["questions_json"])
    total = len(questions)
    correct = 0
    feedback = []

    for idx, q in enumerate(questions):
        chosen = submitted_answers.get(idx)
        is_right = chosen == q["answer"]
        if is_right:
            correct += 1
        feedback.append({
            "question": q["question"],
            "chosen": chosen,
            "correct_answer": q["answer"],
            "is_correct": is_right,
            "explanation": q.get("explanation", ""),
        })

    score = round((correct / total) * 100, 2) if total > 0 else 0.0
    execute_write(
        """
        INSERT INTO quiz_attempts (quiz_id, student_id, answers_json, score)
        VALUES (?, ?, ?, ?)
        """,
        (quiz_id, student_id, json.dumps(submitted_answers), score),
    )
    return {"score": score, "correct": correct, "total": total, "feedback": feedback}


def get_student_attempts(student_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT qa.attempt_id, q.title AS quiz_title, c.course_code, qa.score, qa.submitted_at
        FROM quiz_attempts qa
        JOIN quizzes q ON qa.quiz_id = q.quiz_id
        JOIN courses c ON q.course_id = c.course_id
        WHERE qa.student_id = ?
        ORDER BY qa.submitted_at DESC
        """,
        (student_id,),
    )


def get_course_analytics(course_id: int) -> dict[str, Any]:
    attempts = fetch_all(
        """
        SELECT u.full_name AS student_name, q.title AS quiz_title, qa.score, qa.submitted_at
        FROM quiz_attempts qa
        JOIN quizzes q ON qa.quiz_id = q.quiz_id
        JOIN users u ON qa.student_id = u.user_id
        WHERE q.course_id = ?
        ORDER BY qa.submitted_at DESC
        """,
        (course_id,),
    )
    chat_stats = fetch_one(
        "SELECT COUNT(*) AS total_chats, COUNT(DISTINCT user_id) AS active_learners FROM ai_chats WHERE course_id = ?",
        (course_id,),
    ) or {"total_chats": 0, "active_learners": 0}

    avg_score = round(sum(float(a["score"]) for a in attempts) / len(attempts), 2) if attempts else 0.0
    return {
        "attempts": attempts,
        "avg_score": avg_score,
        "total_attempts": len(attempts),
        "total_chats": chat_stats["total_chats"],
        "active_learners": chat_stats["active_learners"],
    }
