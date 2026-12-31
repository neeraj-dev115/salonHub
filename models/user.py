import sqlite3

from models import get_db, hash_password, verify_password


class User:
    ALLOWED_ROLES = {"customer", "owner", "admin"}

    @staticmethod
    def create(name: str, email: str, password: str, phone: str = "", role: str = "customer") -> tuple[int | None, str | None]:
        name = (name or "").strip()
        email = (email or "").strip().lower()
        phone = (phone or "").strip()
        role = (role or "customer").strip().lower()

        if not name or len(name) < 2:
            return None, "Please enter your full name."
        if not email or "@" not in email or "." not in email.split("@")[-1]:
            return None, "Please enter a valid email address."
        if not password or len(password) < 6:
            return None, "Password must be at least 6 characters."
        if role not in {"customer", "owner"}:
            role = "customer"

        conn = get_db()
        try:
            cur = conn.execute(
                """
                INSERT INTO users (name, email, phone, password_hash, role)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, email, phone, hash_password(password), role),
            )
            conn.commit()
            return cur.lastrowid, None
        except sqlite3.IntegrityError:
            return None, "An account with this email already exists."
        finally:
            conn.close()

    @staticmethod
    def get_by_id(user_id: int):
        conn = get_db()
        try:
            return conn.execute(
                "SELECT id, name, email, phone, role, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        finally:
            conn.close()

    @staticmethod
    def get_by_email(email: str):
        conn = get_db()
        try:
            return conn.execute(
                "SELECT * FROM users WHERE email = ?",
                ((email or "").strip().lower(),),
            ).fetchone()
        finally:
            conn.close()

    @staticmethod
    def authenticate(email: str, password: str):
        user = User.get_by_email(email)
        if not user or not verify_password(password or "", user["password_hash"]):
            return None
        return {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "phone": user["phone"],
            "role": user["role"],
            "created_at": user["created_at"],
        }

    @staticmethod
    def list_all(role: str | None = None):
        conn = get_db()
        try:
            if role and role in User.ALLOWED_ROLES:
                return conn.execute(
                    """
                    SELECT id, name, email, phone, role, created_at
                    FROM users
                    WHERE role = ?
                    ORDER BY created_at DESC
                    """,
                    (role,),
                ).fetchall()
            return conn.execute(
                """
                SELECT id, name, email, phone, role, created_at
                FROM users
                ORDER BY
                    CASE role WHEN 'admin' THEN 1 WHEN 'owner' THEN 2 ELSE 3 END,
                    created_at DESC
                """
            ).fetchall()
        finally:
            conn.close()

    @staticmethod
    def delete(user_id: int) -> bool:
        conn = get_db()
        try:
            cur = conn.execute("DELETE FROM users WHERE id = ? AND role != 'admin'", (user_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @staticmethod
    def count_by_role() -> dict[str, int]:
        conn = get_db()
        try:
            rows = conn.execute("SELECT role, COUNT(*) AS cnt FROM users GROUP BY role").fetchall()
            counts = {"total": 0, "customer": 0, "owner": 0, "admin": 0}
            for row in rows:
                counts[row["role"]] = row["cnt"]
                counts["total"] += row["cnt"]
            return counts
        finally:
            conn.close()
