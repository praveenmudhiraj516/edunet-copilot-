import hashlib
from typing import Optional
from database.db_manager import fetch_one, execute_write


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def authenticate_user(email: str, password: str) -> Optional[dict]:
    user = fetch_one(
        "SELECT user_id, full_name, email, password_hash, role FROM users WHERE LOWER(email) = LOWER(?)",
        (email.strip(),),
    )
    if not user:
        return None
    if user["password_hash"] != hash_password(password):
        return None
    return {
        "user_id": user["user_id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
    }


def register_user(full_name: str, email: str, password: str, role: str = "student") -> tuple[bool, str]:
    if role not in ("student", "faculty", "admin"):
        return False, "Invalid role selected."
    existing = fetch_one("SELECT user_id FROM users WHERE LOWER(email) = LOWER(?)", (email.strip(),))
    if existing:
        return False, "An account with this email already exists."
    execute_write(
        "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        (full_name.strip(), email.strip().lower(), hash_password(password), role),
    )
    return True, "Account created successfully. You can now log in."


def get_user_by_id(user_id: int) -> Optional[dict]:
    return fetch_one(
        "SELECT user_id, full_name, email, role FROM users WHERE user_id = ?",
        (user_id,),
    )
