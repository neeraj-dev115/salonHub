from models import get_db


class Salon:
    CATEGORIES = [
        "Hair & Styling",
        "Men's Grooming",
        "Spa & Facial",
        "Nails",
        "Bridal & Makeup",
    ]
    ALLOWED_STATUSES = {"pending", "approved", "rejected"}

    @staticmethod
    def create(
        owner_id: int,
        name: str,
        city: str,
        address: str,
        category: str = "Hair & Styling",
        tagline: str = "",
        description: str = "",
        phone: str = "",
        opening_time: str = "09:00",
        closing_time: str = "20:00",
        image_url: str = "salon-lumiere.jpg",
        status: str = "pending",
    ) -> tuple[int | None, str | None]:
        name = (name or "").strip()
        city = (city or "").strip()
        address = (address or "").strip()
        if not name or not city or not address:
            return None, "Salon name, city, and address are required."
        if status not in Salon.ALLOWED_STATUSES:
            status = "pending"

        conn = get_db()
        try:
            cur = conn.execute(
                """
                INSERT INTO salons (
                    owner_id, name, tagline, description, category, city, address,
                    phone, opening_time, closing_time, rating, review_count, image_url, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 4.8, 0, ?, ?)
                """,
                (
                    owner_id,
                    name,
                    (tagline or "").strip(),
                    (description or "").strip(),
                    (category or "Hair & Styling").strip(),
                    city,
                    address,
                    (phone or "").strip(),
                    (opening_time or "09:00").strip(),
                    (closing_time or "20:00").strip(),
                    image_url or "salon-lumiere.svg",
                    status,
                ),
            )
            conn.commit()
            return cur.lastrowid, None
        finally:
            conn.close()

    @staticmethod
    def get_by_id(salon_id: int):
        conn = get_db()
        try:
            return conn.execute(
                """
                SELECT s.*, u.name AS owner_name, u.email AS owner_email,
                       (SELECT MIN(price) FROM services sv WHERE sv.salon_id = s.id) AS starting_price,
                       (SELECT COUNT(*) FROM services sv WHERE sv.salon_id = s.id) AS service_count
                FROM salons s
                JOIN users u ON u.id = s.owner_id
                WHERE s.id = ?
                """,
                (salon_id,),
            ).fetchone()
        finally:
            conn.close()

    @staticmethod
    def list_approved(search: str = "", city: str = "", category: str = "", sort: str = "rating", limit: int | None = None):
        clauses = ["s.status = 'approved'"]
        params: list = []

        if search:
            term = f"%{search.strip()}%"
            clauses.append(
                """(
                    s.name LIKE ? OR s.city LIKE ? OR s.address LIKE ?
                    OR s.category LIKE ? OR s.tagline LIKE ?
                    OR EXISTS (
                        SELECT 1 FROM services sv
                        WHERE sv.salon_id = s.id AND (sv.name LIKE ? OR sv.category LIKE ?)
                    )
                )"""
            )
            params.extend([term, term, term, term, term, term, term])
        if city:
            clauses.append("s.city = ?")
            params.append(city.strip())
        if category:
            clauses.append("s.category = ?")
            params.append(category.strip())

        order_map = {
            "rating": "s.rating DESC, s.review_count DESC",
            "price_low": "COALESCE(starting_price, 999999) ASC, s.rating DESC",
            "price_high": "COALESCE(starting_price, 0) DESC, s.rating DESC",
            "newest": "s.created_at DESC",
        }
        order_by = order_map.get(sort, order_map["rating"])
        where_sql = " AND ".join(clauses)
        limit_sql = f" LIMIT {int(limit)}" if limit else ""

        conn = get_db()
        try:
            return conn.execute(
                f"""
                SELECT s.*,
                       (SELECT MIN(price) FROM services sv WHERE sv.salon_id = s.id) AS starting_price,
                       (SELECT COUNT(*) FROM services sv WHERE sv.salon_id = s.id) AS service_count
                FROM salons s
                WHERE {where_sql}
                ORDER BY {order_by}
                {limit_sql}
                """,
                params,
            ).fetchall()
        finally:
            conn.close()

    @staticmethod
    def list_by_owner(owner_id: int):
        conn = get_db()
        try:
            return conn.execute(
                """
                SELECT s.*,
                       (SELECT COUNT(*) FROM services sv WHERE sv.salon_id = s.id) AS service_count,
                       (SELECT COUNT(*) FROM bookings b WHERE b.salon_id = s.id) AS booking_count
                FROM salons s
                WHERE s.owner_id = ?
                ORDER BY s.created_at DESC
                """,
                (owner_id,),
            ).fetchall()
        finally:
            conn.close()

    @staticmethod
    def list_all(status: str | None = None):
        conn = get_db()
        try:
            if status and status in Salon.ALLOWED_STATUSES:
                return conn.execute(
                    """
                    SELECT s.*, u.name AS owner_name, u.email AS owner_email,
                           (SELECT COUNT(*) FROM services sv WHERE sv.salon_id = s.id) AS service_count,
                           (SELECT COUNT(*) FROM bookings b WHERE b.salon_id = s.id) AS booking_count
                    FROM salons s
                    JOIN users u ON u.id = s.owner_id
                    WHERE s.status = ?
                    ORDER BY s.created_at DESC
                    """,
                    (status,),
                ).fetchall()
            return conn.execute(
                """
                SELECT s.*, u.name AS owner_name, u.email AS owner_email,
                       (SELECT COUNT(*) FROM services sv WHERE sv.salon_id = s.id) AS service_count,
                       (SELECT COUNT(*) FROM bookings b WHERE b.salon_id = s.id) AS booking_count
                FROM salons s
                JOIN users u ON u.id = s.owner_id
                ORDER BY
                    CASE s.status WHEN 'pending' THEN 1 WHEN 'approved' THEN 2 ELSE 3 END,
                    s.created_at DESC
                """
            ).fetchall()
        finally:
            conn.close()

    @staticmethod
    def update(salon_id: int, owner_id: int, **fields) -> bool:
        allowed = {
            "name", "tagline", "description", "category", "city",
            "address", "phone", "opening_time", "closing_time", "image_url",
        }
        updates = {k: (v.strip() if isinstance(v, str) else v) for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return False
        set_sql = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [salon_id, owner_id]
        conn = get_db()
        try:
            cur = conn.execute(f"UPDATE salons SET {set_sql} WHERE id = ? AND owner_id = ?", params)
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @staticmethod
    def set_status(salon_id: int, status: str) -> bool:
        if status not in Salon.ALLOWED_STATUSES:
            return False
        conn = get_db()
        try:
            cur = conn.execute("UPDATE salons SET status = ? WHERE id = ?", (status, salon_id))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @staticmethod
    def delete(salon_id: int, owner_id: int | None = None) -> bool:
        conn = get_db()
        try:
            if owner_id is not None:
                cur = conn.execute("DELETE FROM salons WHERE id = ? AND owner_id = ?", (salon_id, owner_id))
            else:
                cur = conn.execute("DELETE FROM salons WHERE id = ?", (salon_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @staticmethod
    def distinct_cities() -> list[str]:
        conn = get_db()
        try:
            rows = conn.execute(
                "SELECT DISTINCT city FROM salons WHERE status = 'approved' ORDER BY city ASC"
            ).fetchall()
            return [row["city"] for row in rows]
        finally:
            conn.close()

    @staticmethod
    def count_by_status() -> dict[str, int]:
        conn = get_db()
        try:
            rows = conn.execute("SELECT status, COUNT(*) AS cnt FROM salons GROUP BY status").fetchall()
            counts = {"total": 0, "pending": 0, "approved": 0, "rejected": 0}
            for row in rows:
                counts[row["status"]] = row["cnt"]
                counts["total"] += row["cnt"]
            return counts
        finally:
            conn.close()
