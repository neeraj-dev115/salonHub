from models import get_db


class Service:
    @staticmethod
    def create(
        salon_id: int,
        name: str,
        duration_minutes: int,
        price: float,
        category: str = "General",
        description: str = "",
    ) -> tuple[int | None, str | None]:
        name = (name or "").strip()
        if not name:
            return None, "Service name is required."
        try:
            duration_minutes = int(duration_minutes)
            price = float(price)
        except (TypeError, ValueError):
            return None, "Duration and price must be valid numbers."
        if duration_minutes <= 0:
            return None, "Duration must be greater than 0 minutes."
        if price < 0:
            return None, "Price cannot be negative."

        conn = get_db()
        try:
            cur = conn.execute(
                """
                INSERT INTO services (salon_id, name, category, description, duration_minutes, price)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    salon_id,
                    name,
                    (category or "General").strip(),
                    (description or "").strip(),
                    duration_minutes,
                    round(price, 2),
                ),
            )
            conn.commit()
            return cur.lastrowid, None
        finally:
            conn.close()

    @staticmethod
    def get_by_id(service_id: int):
        conn = get_db()
        try:
            return conn.execute(
                """
                SELECT sv.*, s.name AS salon_name, s.owner_id, s.status AS salon_status
                FROM services sv
                JOIN salons s ON s.id = sv.salon_id
                WHERE sv.id = ?
                """,
                (service_id,),
            ).fetchone()
        finally:
            conn.close()

    @staticmethod
    def list_by_salon(salon_id: int):
        conn = get_db()
        try:
            return conn.execute(
                """
                SELECT * FROM services
                WHERE salon_id = ?
                ORDER BY category ASC, price ASC
                """,
                (salon_id,),
            ).fetchall()
        finally:
            conn.close()

    @staticmethod
    def update(service_id: int, owner_id: int, name: str, category: str, description: str, duration_minutes: int, price: float) -> bool:
        try:
            duration_minutes = int(duration_minutes)
            price = round(float(price), 2)
        except (TypeError, ValueError):
            return False
        if not name or duration_minutes <= 0 or price < 0:
            return False

        conn = get_db()
        try:
            cur = conn.execute(
                """
                UPDATE services
                SET name = ?, category = ?, description = ?, duration_minutes = ?, price = ?
                WHERE id = ?
                  AND salon_id IN (SELECT id FROM salons WHERE owner_id = ?)
                """,
                (name.strip(), (category or "General").strip(), (description or "").strip(), duration_minutes, price, service_id, owner_id),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @staticmethod
    def delete(service_id: int, owner_id: int) -> bool:
        conn = get_db()
        try:
            cur = conn.execute(
                """
                DELETE FROM services
                WHERE id = ?
                  AND salon_id IN (SELECT id FROM salons WHERE owner_id = ?)
                """,
                (service_id, owner_id),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()
