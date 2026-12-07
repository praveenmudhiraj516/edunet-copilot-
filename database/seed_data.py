import json
import config
from database.db_manager import init_db, fetch_one, execute_write
from services.auth_service import hash_password


SAMPLE_DBMS_NOTES = """Unit 3: Normalization in Relational Databases
Normalization is the systematic process of organizing relational database tables to minimize data redundancy and eliminate insertion, update, and deletion anomalies.

First Normal Form (1NF):
A relation is in 1NF if every attribute contains only atomic (indivisible) values and each column holds values of a single domain. Repeating groups or multi-valued attributes must be split into separate rows or tables.

Second Normal Form (2NF):
A relation is in 2NF if it is already in 1NF and every non-prime attribute is fully functionally dependent on the entire primary key. Partial dependencies (where a non-key column depends on only part of a composite primary key) are removed by decomposing the table.
---
Third Normal Form (3NF):
A relation is in 3NF if it is in 2NF and has no transitive dependencies. In 3NF, every non-prime attribute must depend only on the primary key and not transitively through another non-key attribute. For example, if Student_ID -> Dept_ID and Dept_ID -> Dept_Head, then Dept_Head transitively depends on Student_ID and should be moved to a separate Department table.

Boyce-Codd Normal Form (BCNF):
BCNF is a stricter version of 3NF where for every non-trivial functional dependency X -> Y, X must be a superkey of the relation.
"""

SAMPLE_ML_NOTES = """Unit 2: Supervised Learning & Model Evaluation
Supervised learning trains a model on labeled input-output pairs (X, y) to predict outcomes for unseen data. Main tasks include regression (continuous target) and classification (discrete class labels).

Overfitting and Bias-Variance Tradeoff:
Overfitting occurs when a model memorizes training noise, achieving low training error but high validation error. Regularization techniques such as L1 (Lasso) and L2 (Ridge) penalize large weights to improve generalization.
---
Evaluation Metrics for Classification:
Accuracy measures overall correct predictions, but can be misleading on imbalanced datasets. Precision = TP / (TP + FP) measures how many predicted positives are truly positive. Recall = TP / (TP + FN) measures how many actual positives were captured. The F1-Score is the harmonic mean of Precision and Recall.
"""


def seed_database() -> None:
    init_db()
    existing = fetch_one("SELECT COUNT(*) AS cnt FROM users")
    if existing and existing["cnt"] > 0:
        return

    # 1. Seed Users (Student, Faculty, Admin / Event Coordinator)
    student_id = execute_write(
        "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        ("Ananya Sharma", "student@edupilot.edu", hash_password("student123"), "student"),
    )
    faculty_id = execute_write(
        "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        ("Prof. Reddaboina Praveen", "faculty@edupilot.edu", hash_password("faculty123"), "faculty"),
    )
    admin_id = execute_write(
        "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        ("Dr. Kiran Kumar", "admin@edupilot.edu", hash_password("admin123"), "admin"),
    )

    # 2. Seed Courses
    cs301_id = execute_write(
        "INSERT INTO courses (faculty_id, course_code, title, semester) VALUES (?, ?, ?, ?)",
        (faculty_id, "CS301", "Database Management Systems", "Fall 2026"),
    )
    ai204_id = execute_write(
        "INSERT INTO courses (faculty_id, course_code, title, semester) VALUES (?, ?, ?, ?)",
        (faculty_id, "AI204", "Applied Machine Learning", "Fall 2026"),
    )

    # 3. Seed Approved Course Resource Files on disk + DB
    dbms_file = config.COURSE_FILES_DIR / "CS301_Unit3_Normalization_Notes.txt"
    dbms_file.write_text(SAMPLE_DBMS_NOTES, encoding="utf-8")
    execute_write(
        "INSERT INTO resources (course_id, title, file_uri, resource_type, is_indexed) VALUES (?, ?, ?, ?, 1)",
        (cs301_id, "Unit_3_Normalization_Notes.txt", str(dbms_file), "txt"),
    )

    ml_file = config.COURSE_FILES_DIR / "AI204_Unit2_Supervised_Learning.txt"
    ml_file.write_text(SAMPLE_ML_NOTES, encoding="utf-8")
    execute_write(
        "INSERT INTO resources (course_id, title, file_uri, resource_type, is_indexed) VALUES (?, ?, ?, ?, 1)",
        (ai204_id, "Unit_2_Supervised_Learning.txt", str(ml_file), "txt"),
    )

    # 4. Seed Faculty-Approved Study Note
    execute_write(
        """
        INSERT INTO lesson_notes (course_id, created_by, title, content, is_published)
        VALUES (?, ?, ?, ?, 1)
        """,
        (
            cs301_id,
            faculty_id,
            "Lesson Summary: Normalization (1NF to 3NF)",
            "1. Objective: Understand 1NF, 2NF, and 3NF with practical update anomalies.\n"
            "2. Key Rule for 3NF: Every non-prime attribute must depend directly on the primary key, eliminating transitive dependencies.\n"
            "3. Practice Exercise: Decompose Student(Student_ID, Dept_ID, Dept_Head) into two 3NF tables.",
        ),
    )

    # 5. Seed Published Quiz + Sample Attempt
    norm_questions = [
        {
            "question": "Which normal form specifically removes transitive dependencies?",
            "options": ["1NF", "2NF", "3NF", "UNF"],
            "answer": "3NF",
            "explanation": "Third Normal Form (3NF) requires 2NF plus no transitive functional dependencies.",
        },
        {
            "question": "What does Second Normal Form (2NF) eliminate?",
            "options": [
                "Partial dependencies on a composite primary key",
                "All foreign keys in a schema",
                "Atomic column values",
                "Primary keys",
            ],
            "answer": "Partial dependencies on a composite primary key",
            "explanation": "2NF ensures every non-prime attribute depends on the full primary key.",
        },
        {
            "question": "In 1NF, every attribute in a table must contain:",
            "options": [
                "Only atomic (indivisible) values",
                "Nested JSON arrays",
                "Duplicate column names",
                "Null primary keys",
            ],
            "answer": "Only atomic (indivisible) values",
            "explanation": "1NF forbids multi-valued attributes and repeating groups.",
        },
    ]
    quiz_id = execute_write(
        "INSERT INTO quizzes (course_id, created_by, title, questions_json, is_published) VALUES (?, ?, ?, ?, 1)",
        (cs301_id, faculty_id, "Unit 3 Self-Check Quiz: Normalization", json.dumps(norm_questions)),
    )
    execute_write(
        "INSERT INTO quiz_attempts (quiz_id, student_id, answers_json, score) VALUES (?, ?, ?, ?)",
        (quiz_id, student_id, json.dumps({"0": "3NF", "1": "Partial dependencies on a composite primary key", "2": "Only atomic (indivisible) values"}), 100.0),
    )

    # 6. Seed Events, Planned Budgets, Actual Expenses & Approvals
    ev1_id = execute_write(
        "INSERT INTO events (organizer_id, event_name, event_date, status) VALUES (?, ?, ?, ?)",
        (admin_id, "Annual AI & Tech Symposium 2026", "2026-12-10", "approved"),
    )
    b1 = execute_write("INSERT INTO budget_items (event_id, category, planned_amount) VALUES (?, ?, ?)", (ev1_id, "Venue & AV", 15000.00))
    b2 = execute_write("INSERT INTO budget_items (event_id, category, planned_amount) VALUES (?, ?, ?)", (ev1_id, "Catering", 12000.00))
    b3 = execute_write("INSERT INTO budget_items (event_id, category, planned_amount) VALUES (?, ?, ?)", (ev1_id, "Printing & Kits", 5000.00))
    b4 = execute_write("INSERT INTO budget_items (event_id, category, planned_amount) VALUES (?, ?, ?)", (ev1_id, "Guest Travel", 8000.00))

    execute_write(
        "INSERT INTO expenses (event_id, item_id, actual_amount, description, receipt_uri) VALUES (?, ?, ?, ?, ?)",
        (ev1_id, b1, 14500.00, "Auditorium projector & sound rental", "INV-101.pdf"),
    )
    execute_write(
        "INSERT INTO expenses (event_id, item_id, actual_amount, description, receipt_uri) VALUES (?, ?, ?, ?, ?)",
        (ev1_id, b2, 13200.00, "Lunch & high tea for 180 attendees", "INV-104.pdf"),
    )
    execute_write(
        "INSERT INTO expenses (event_id, item_id, actual_amount, description, receipt_uri) VALUES (?, ?, ?, ?, ?)",
        (ev1_id, b3, 4200.00, "Certificates, badges, and brochures", "INV-109.pdf"),
    )
    execute_write(
        "INSERT INTO approvals (event_id, approver_id, decision, remarks) VALUES (?, ?, ?, ?)",
        (ev1_id, admin_id, "approved", "Budget aligned with annual department allocation."),
    )

    # Second event pending approval
    ev2_id = execute_write(
        "INSERT INTO events (organizer_id, event_name, event_date, status) VALUES (?, ?, ?, ?)",
        (admin_id, "National Hackathon & Workshop", "2026-12-22", "pending"),
    )
    execute_write("INSERT INTO budget_items (event_id, category, planned_amount) VALUES (?, ?, ?)", (ev2_id, "Venue & AV", 10000.00))
    execute_write("INSERT INTO budget_items (event_id, category, planned_amount) VALUES (?, ?, ?)", (ev2_id, "Catering", 15000.00))
    execute_write("INSERT INTO budget_items (event_id, category, planned_amount) VALUES (?, ?, ?)", (ev2_id, "Prizes & Certificates", 12000.00))
