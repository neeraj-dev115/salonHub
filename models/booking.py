from datetime import datetime

from models import get_db


class Booking:
    ALLOWED_STATUSES = {"pending", "confirmed", "completed", "cancelled"}

    @staticmethod
    def create(
        customer_id: int,
        salon_id: int,
        service_id: int,
        booking_date: str,
        booking_time: str,
        notes: str = "",
    ) -> tuple[int | None, str | None]:
        booking_date = (booking_date or "").strip()
        booking_time = (booking_time or "").strip()
        if not booking_date or not booking_time:
            return None, "Please select both a date and a time slot."

        try:
            datetime.strptime(booking_date, "%Y-%m-%d")
        except ValueError:
            return None, "Please choose a valid appointment date."

        conn = get_db()
        try:
            service = conn.execute(
                """
                SELECT sv.id, sv.price, s.status AS salon_status
                FROM services sv
                JOIN salons s ON s.id = sv.salon_id
                WHERE sv.id = ? AND sv.salon_id = ?
                """,
                (service_id, salon_id),
            ).fetchone()
            if not service or service["salon_status"] != "approved":
                return None, "Selected service is not available for booking."

            conflict = conn.execute(
                """
                SELECT id FROM bookings
                WHERE salon_id = ? AND booking_date = ? AND booking_time = ?
                  AND status IN ('pending', 'confirmed')
                """,
                (salon_id, booking_date, booking_time),
            ).fetchone()
            if conflict:
                return None, "That time slot was just reserved. Please pick another time."

            cur = conn.execute(
                """
                INSERT INTO bookings (
                    customer_id, salon_id, service_id, booking_date, booking_time,
                    total_price, notes, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
                """,
                (customer_id, salon_id, service_id, booking_date, booking_time, service["price"], (notes or "").strip()),
            )
            conn.commit()
            return cur.lastrowid, None
        finally:
            conn.close()

    @staticmethod
    def get_by_id(booking_id: int):
        conn = get_db()
        try:
            return conn.execute(
                """
                SELECT b.*,
                       u.name AS customer_name, u.email AS customer_email, u.phone AS customer_phone,
                       s.name AS salon_name, s.city AS salon_city, s.address AS salon_address,
                       s.owner_id, s.image_url AS salon_image,
                       sv.name AS service_name, sv.duration_minutes, sv.category AS service_category
                FROM bookings b
                JOIN users u ON u.id = b.customer_id
                JOIN salons s ON s.id = b.salon_id
                JOIN services sv ON sv.id = b.service_id
                WHERE b.id = ?
                """,
                (booking_id,),
            ).fetchone()
        finally:
            conn.close()

    @staticmethod
    def get_booked_slots(salon_id: int, booking_date: str) -> list[str]:
        conn = get_db()
        try:
            rows = conn.execute(
                """
                SELECT booking_time FROM bookings
                WHERE salon_id = ? AND booking_date = ?
                  AND status IN ('pending', 'confirmed')
                """,
                (salon_id, booking_date),
            ).fetchall()
            return [row["booking_time"] for row in rows]
        finally:
            conn.close()

    @staticmethod
    def list_by_customer(customer_id: int):
        conn = get_db()
        try:
            return conn.execute(
                """
                SELECT b.*,
                       s.name AS salon_name, s.city AS salon_city, s.address AS salon_address,
                       s.phone AS salon_phone, s.image_url AS salon_image,
                       sv.name AS service_name, sv.duration_minutes
                FROM bookings b
                JOIN salons s ON s.id = b.salon_id
                JOIN services sv ON sv.id = b.service_id
                WHERE b.customer_id = ?
                ORDER BY b.booking_date DESC, b.booking_time DESC
                """,
                (customer_id,),
            ).fetchall()
        finally:
            conn.close()

    @staticmethod
    def list_by_owner(owner_id: int):
        conn = get_db()
        try:
            return conn.execute(
                """
                SELECT b.*,
                       u.name AS customer_name, u.email AS customer_email, u.phone AS customer_phone,
                       s.name AS salon_name, s.city AS salon_city,
                       sv.name AS service_name, sv.duration_minutes
                FROM bookings b
                JOIN users u ON u.id = b.customer_id
                JOIN salons s ON s.id = b.salon_id
                JOIN services sv ON sv.id = b.service_id
                WHERE s.owner_id = ?
                ORDER BY
                    CASE b.status WHEN 'pending' THEN 1 WHEN 'confirmed' THEN 2 WHEN 'completed' THEN 3 ELSE 4 END,
                    b.booking_date DESC, b.booking_time DESC
                """,
                (owner_id,),
            ).fetchall()
        finally:
            conn.close()

    @staticmethod
    def list_all():
        conn = get_db()
        try:
            return conn.execute(
                """
                SELECT b.*,
                       u.name AS customer_name, u.email AS customer_email,
                       s.name AS salon_name, s.city AS salon_city,
                       sv.name AS service_name, sv.duration_minutes
                FROM bookings b
                JOIN users u ON u.id = b.customer_id
                JOIN salons s ON s.id = b.salon_id
                JOIN services sv ON sv.id = b.service_id
                ORDER BY b.booking_date DESC, b.booking_time DESC
                """
            ).fetchall()
        finally:
            conn.close()

    @staticmethod
    def update_status(booking_id: int, status: str) -> bool:
        if status not in Booking.ALLOWED_STATUSES:
            return False
        conn = get_db()
        try:
            cur = conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, booking_id))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @staticmethod
    def stats_for_owner(owner_id: int) -> dict:
        conn = get_db()
        try:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN b.status = 'pending' THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN b.status = 'confirmed' THEN 1 ELSE 0 END) AS confirmed,
                    SUM(CASE WHEN b.status = 'completed' THEN 1 ELSE 0 END) AS completed,
                    COALESCE(SUM(CASE WHEN b.status IN ('confirmed', 'completed') THEN b.total_price ELSE 0 END), 0) AS revenue
                FROM bookings b
                JOIN salons s ON s.id = b.salon_id
                WHERE s.owner_id = ?
                """,
                (owner_id,),
            ).fetchone()
            return {
                "total": row["total"] or 0,
                "pending": row["pending"] or 0,
                "confirmed": row["confirmed"] or 0,
                "completed": row["completed"] or 0,
                "revenue": float(row["revenue"] or 0),
            }
        finally:
            conn.close()

    @staticmethod
    def platform_stats() -> dict:
        conn = get_db()
        try:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN status = 'confirmed' THEN 1 ELSE 0 END) AS confirmed,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed,
                    COALESCE(SUM(CASE WHEN status IN ('confirmed', 'completed') THEN total_price ELSE 0 END), 0) AS revenue
                FROM bookings
                """
            ).fetchone()
            return {
                "total": row["total"] or 0,
                "pending": row["pending"] or 0,
                "confirmed": row["confirmed"] or 0,
                "completed": row["completed"] or 0,
                "revenue": float(row["revenue"] or 0),
            }
        finally:
            conn.close()
