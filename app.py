import os
import re
import secrets
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from models import init_db
from models.booking import Booking
from models.salon import Salon
from models.service import Service
from models.user import User


app = Flask(__name__)
app.config.from_object(Config)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Ensure database exists and is seeded on startup
init_db(Config.DATABASE_PATH, seed=True)


# ---------------------------------------------------------------------------
# Helpers & Security
# ---------------------------------------------------------------------------

CATEGORY_IMAGES = {
    "Hair & Styling": "salon-lumiere.jpg",
    "Men's Grooming": "salon-velvet.jpg",
    "Spa & Facial": "salon-botanica.jpg",
    "Nails": "salon-rosewater.svg",
    "Bridal & Makeup": "salon-elan.jpg",
}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS


def safe_save_upload(file_storage, fallback_image: str) -> str:
    if not file_storage or not file_storage.filename:
        return fallback_image
    if not allowed_file(file_storage.filename):
        return fallback_image
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(file_storage.filename).stem).strip("-")[:32] or "salon"
    filename = f"{stem}-{secrets.token_hex(4)}.{ext}"
    upload_dir = Path(Config.UPLOAD_FOLDER)
    upload_dir.mkdir(parents=True, exist_ok=True)
    file_storage.save(str(upload_dir / filename))
    return filename


def generate_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


@app.before_request
def check_csrf():
    if request.method == "POST":
        expected = session.get("_csrf_token")
        submitted = request.form.get("_csrf_token") or request.headers.get("X-CSRF-Token")
        if not expected or not submitted or not secrets.compare_digest(expected, submitted):
            flash("Your session expired or the form token was invalid. Please try again.", "error")
            return redirect(request.referrer or url_for("index"))


@app.context_processor
def inject_globals():
    user = None
    if session.get("user_id"):
        user = User.get_by_id(session["user_id"])
    return {
        "current_user": user,
        "csrf_token": generate_csrf_token(),
        "salon_categories": Salon.CATEGORIES,
        "city_options": Config.CITIES,
        "today_iso": date.today().isoformat(),
    }


@app.template_filter("currency")
def currency_filter(value) -> str:
    try:
        return f"₹{float(value):,.0f}"
    except (TypeError, ValueError):
        return "₹0"


@app.template_filter("format_date")
def format_date_filter(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d %b %Y")
    except (TypeError, ValueError):
        return value or ""


@app.template_filter("format_time")
def format_time_filter(value: str) -> str:
    try:
        return datetime.strptime(value, "%H:%M").strftime("%I:%M %p").lstrip("0")
    except (TypeError, ValueError):
        return value or ""


def dashboard_url_for(role: str) -> str:
    if role == "admin":
        return url_for("admin_dashboard")
    if role == "owner":
        return url_for("owner_dashboard")
    return url_for("customer_dashboard")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please sign in to continue.", "info")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please sign in to access this page.", "info")
                return redirect(url_for("login", next=request.path))
            if session.get("user_role") not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def compute_slots_for_salon(salon_row, booking_date: str) -> list[dict]:
    open_time = salon_row["opening_time"]
    close_time = salon_row["closing_time"]
    booked = set(Booking.get_booked_slots(salon_row["id"], booking_date))
    slots = []
    for slot in Config.TIME_SLOTS:
        if open_time <= slot < close_time:
            slots.append({
                "value": slot,
                "label": format_time_filter(slot),
                "booked": slot in booked,
            })
    return slots


# ---------------------------------------------------------------------------
# Public Routes
# ---------------------------------------------------------------------------

@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/")
def index():
    featured_salons = Salon.list_approved(sort="rating", limit=4)
    cities = Salon.distinct_cities()
    salon_counts = Salon.count_by_status()
    return render_template(
        "index.html",
        featured_salons=featured_salons,
        cities=cities,
        approved_count=salon_counts["approved"],
    )


@app.route("/salons")
def salons():
    search = request.args.get("q", "").strip()
    city = request.args.get("city", "").strip()
    category = request.args.get("category", "").strip()
    sort = request.args.get("sort", "rating").strip()

    salon_list = Salon.list_approved(search=search, city=city, category=category, sort=sort)
    cities = Salon.distinct_cities()
    return render_template(
        "salons.html",
        salons=salon_list,
        cities=cities,
        search=search,
        selected_city=city,
        selected_category=category,
        selected_sort=sort,
    )


@app.route("/salons/<int:salon_id>")
def salon_details(salon_id: int):
    salon = Salon.get_by_id(salon_id)
    if not salon:
        abort(404)

    is_privileged = session.get("user_role") == "admin" or session.get("user_id") == salon["owner_id"]
    if salon["status"] != "approved" and not is_privileged:
        abort(404)

    services = Service.list_by_salon(salon_id)
    grouped_services: dict[str, list] = {}
    for svc in services:
        grouped_services.setdefault(svc["category"], []).append(svc)

    return render_template(
        "salon_details.html",
        salon=salon,
        services=services,
        grouped_services=grouped_services,
    )


# ---------------------------------------------------------------------------
# Authentication Routes
# ---------------------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(dashboard_url_for(session.get("user_role", "customer")))

    if request.method == "POST":
        name = request.form.get("name", "")
        email = request.form.get("email", "")
        phone = request.form.get("phone", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        role = request.form.get("role", "customer")

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("register.html", form_data=request.form), 400

        user_id, error = User.create(name=name, email=email, password=password, phone=phone, role=role)
        if error:
            flash(error, "error")
            return render_template("register.html", form_data=request.form), 400

        user = User.get_by_id(user_id)
        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        session["user_role"] = user["role"]
        flash(f"Welcome to SalonHub, {user['name']}!", "success")
        return redirect(dashboard_url_for(user["role"]))

    return render_template("register.html", form_data={})


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(dashboard_url_for(session.get("user_role", "customer")))

    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        user = User.authenticate(email, password)
        if not user:
            flash("Invalid email or password. Please try again.", "error")
            return render_template("login.html", email=email), 401

        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        session["user_role"] = user["role"]
        flash(f"Welcome back, {user['name']}.", "success")

        next_url = request.args.get("next", "")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(dashboard_url_for(user["role"]))

    return render_template("login.html", email="")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Booking Routes & API
# ---------------------------------------------------------------------------

@app.route("/api/slots/<int:salon_id>")
def api_slots(salon_id: int):
    salon = Salon.get_by_id(salon_id)
    if not salon or salon["status"] != "approved":
        return jsonify({"error": "Salon not found"}), 404

    booking_date = request.args.get("date", "").strip()
    try:
        datetime.strptime(booking_date, "%Y-%m-%d")
    except ValueError:
        return jsonify({"error": "Invalid date"}), 400

    return jsonify({"date": booking_date, "slots": compute_slots_for_salon(salon, booking_date)})


@app.route("/booking/<int:salon_id>", methods=["GET", "POST"])
@login_required
def booking(salon_id: int):
    salon = Salon.get_by_id(salon_id)
    if not salon or salon["status"] != "approved":
        abort(404)

    services = Service.list_by_salon(salon_id)
    if not services:
        flash("This salon has not listed any services yet.", "info")
        return redirect(url_for("salon_details", salon_id=salon_id))

    default_date = (date.today() + timedelta(days=1)).isoformat()
    selected_service_id = request.values.get("service_id", type=int) or services[0]["id"]
    selected_date = request.values.get("booking_date", default_date).strip() or default_date
    selected_time = request.form.get("booking_time", "").strip()
    notes = request.form.get("notes", "").strip()

    if request.method == "POST":
        if selected_date < date.today().isoformat():
            flash("Please choose today or a future date.", "error")
        else:
            booking_id, error = Booking.create(
                customer_id=session["user_id"],
                salon_id=salon_id,
                service_id=selected_service_id,
                booking_date=selected_date,
                booking_time=selected_time,
                notes=notes,
            )
            if error:
                flash(error, "error")
            else:
                flash("Appointment requested! You can track its confirmation in your dashboard.", "success")
                return redirect(url_for("customer_dashboard"))

    slots = compute_slots_for_salon(salon, selected_date)
    return render_template(
        "booking.html",
        salon=salon,
        services=services,
        selected_service_id=selected_service_id,
        selected_date=selected_date,
        selected_time=selected_time,
        notes=notes,
        slots=slots,
    )


@app.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id: int):
    bkg = Booking.get_by_id(booking_id)
    if not bkg:
        abort(404)

    uid = session["user_id"]
    role = session["user_role"]
    if uid not in {bkg["customer_id"], bkg["owner_id"]} and role != "admin":
        abort(403)

    if bkg["status"] == "completed":
        flash("Completed appointments cannot be cancelled.", "error")
    else:
        Booking.update_status(booking_id, "cancelled")
        flash("Appointment cancelled.", "info")

    return redirect(dashboard_url_for(role))


# ---------------------------------------------------------------------------
# Customer Dashboard
# ---------------------------------------------------------------------------

@app.route("/dashboard/customer")
@role_required("customer", "owner", "admin")
def customer_dashboard():
    bookings = Booking.list_by_customer(session["user_id"])
    upcoming = [b for b in bookings if b["status"] in ("pending", "confirmed")]
    past = [b for b in bookings if b["status"] in ("completed", "cancelled")]
    total_spent = sum(b["total_price"] for b in bookings if b["status"] in ("confirmed", "completed"))
    return render_template(
        "customer_dashboard.html",
        upcoming=upcoming,
        past=past,
        total_bookings=len(bookings),
        total_spent=total_spent,
    )


# ---------------------------------------------------------------------------
# Owner Dashboard & Management Routes
# ---------------------------------------------------------------------------

@app.route("/dashboard/owner")
@role_required("owner", "admin")
def owner_dashboard():
    owner_id = session["user_id"]
    salons_list = Salon.list_by_owner(owner_id)
    services_by_salon = {s["id"]: Service.list_by_salon(s["id"]) for s in salons_list}
    bookings = Booking.list_by_owner(owner_id)
    stats = Booking.stats_for_owner(owner_id)
    return render_template(
        "owner_dashboard.html",
        salons=salons_list,
        services_by_salon=services_by_salon,
        bookings=bookings,
        stats=stats,
    )


@app.route("/owner/salons/add", methods=["POST"])
@role_required("owner", "admin")
def owner_add_salon():
    category = request.form.get("category", "Hair & Styling")
    fallback_img = CATEGORY_IMAGES.get(category, "salon-lumiere.svg")
    image_url = safe_save_upload(request.files.get("image"), fallback_img)
    initial_status = "approved" if session.get("user_role") == "admin" else "pending"

    selected_city = request.form.get("city", "").strip()
    if selected_city not in Config.CITIES:
        selected_city = Config.CITIES[0]

    salon_id, error = Salon.create(
        owner_id=session["user_id"],
        name=request.form.get("name", ""),
        tagline=request.form.get("tagline", ""),
        description=request.form.get("description", ""),
        category=category,
        city=selected_city,
        address=request.form.get("address", ""),
        phone=request.form.get("phone", ""),
        opening_time=request.form.get("opening_time", "09:00"),
        closing_time=request.form.get("closing_time", "20:00"),
        image_url=image_url,
        status=initial_status,
    )
    if error:
        flash(error, "error")
    elif initial_status == "pending":
        flash("Salon submitted! It will appear in public search once approved by an admin.", "success")
    else:
        flash("Salon created and published.", "success")
    return redirect(url_for("owner_dashboard"))


@app.route("/owner/salons/<int:salon_id>/edit", methods=["POST"])
@role_required("owner", "admin")
def owner_edit_salon(salon_id: int):
    salon = Salon.get_by_id(salon_id)
    if not salon or salon["owner_id"] != session["user_id"]:
        abort(403)

    image_url = salon["image_url"]
    if request.files.get("image") and request.files["image"].filename:
        image_url = safe_save_upload(request.files["image"], salon["image_url"])

    selected_city = request.form.get("city", "").strip()
    if selected_city not in Config.CITIES:
        selected_city = salon["city"]

    updated = Salon.update(
        salon_id,
        session["user_id"],
        name=request.form.get("name"),
        tagline=request.form.get("tagline"),
        description=request.form.get("description"),
        category=request.form.get("category"),
        city=selected_city,
        address=request.form.get("address"),
        phone=request.form.get("phone"),
        opening_time=request.form.get("opening_time"),
        closing_time=request.form.get("closing_time"),
        image_url=image_url,
    )
    flash("Salon details updated." if updated else "No changes were saved.", "success" if updated else "info")
    return redirect(url_for("owner_dashboard"))


@app.route("/owner/salons/<int:salon_id>/delete", methods=["POST"])
@role_required("owner", "admin")
def owner_delete_salon(salon_id: int):
    deleted = Salon.delete(salon_id, owner_id=session["user_id"])
    flash("Salon removed." if deleted else "Unable to remove salon.", "info" if deleted else "error")
    return redirect(url_for("owner_dashboard"))


@app.route("/owner/salons/<int:salon_id>/services/add", methods=["POST"])
@role_required("owner", "admin")
def owner_add_service(salon_id: int):
    salon = Salon.get_by_id(salon_id)
    if not salon or salon["owner_id"] != session["user_id"]:
        abort(403)

    _, error = Service.create(
        salon_id=salon_id,
        name=request.form.get("name", ""),
        category=request.form.get("category", "General"),
        description=request.form.get("description", ""),
        duration_minutes=request.form.get("duration_minutes", 60),
        price=request.form.get("price", 0),
    )
    flash(error if error else "Service added to your menu.", "error" if error else "success")
    return redirect(url_for("owner_dashboard"))


@app.route("/owner/services/<int:service_id>/edit", methods=["POST"])
@role_required("owner", "admin")
def owner_edit_service(service_id: int):
    ok = Service.update(
        service_id=service_id,
        owner_id=session["user_id"],
        name=request.form.get("name", ""),
        category=request.form.get("category", "General"),
        description=request.form.get("description", ""),
        duration_minutes=request.form.get("duration_minutes", 60),
        price=request.form.get("price", 0),
    )
    flash("Service updated." if ok else "Unable to update service.", "success" if ok else "error")
    return redirect(url_for("owner_dashboard"))


@app.route("/owner/services/<int:service_id>/delete", methods=["POST"])
@role_required("owner", "admin")
def owner_delete_service(service_id: int):
    ok = Service.delete(service_id=service_id, owner_id=session["user_id"])
    flash("Service deleted." if ok else "Unable to delete service.", "info" if ok else "error")
    return redirect(url_for("owner_dashboard"))


@app.route("/owner/bookings/<int:booking_id>/status", methods=["POST"])
@role_required("owner", "admin")
def owner_update_booking_status(booking_id: int):
    bkg = Booking.get_by_id(booking_id)
    if not bkg or (bkg["owner_id"] != session["user_id"] and session["user_role"] != "admin"):
        abort(403)
    new_status = request.form.get("status", "").strip()
    if Booking.update_status(booking_id, new_status):
        flash(f"Booking #{booking_id} marked as {new_status}.", "success")
    else:
        flash("Invalid booking status.", "error")
    return redirect(url_for("owner_dashboard"))


# ---------------------------------------------------------------------------
# Admin Dashboard & Moderation Routes
# ---------------------------------------------------------------------------

@app.route("/dashboard/admin")
@role_required("admin")
def admin_dashboard():
    salon_counts = Salon.count_by_status()
    user_counts = User.count_by_role()
    booking_stats = Booking.platform_stats()
    pending_salons = Salon.list_all(status="pending")
    all_salons = Salon.list_all()
    all_users = User.list_all()
    all_bookings = Booking.list_all()
    return render_template(
        "admin_dashboard.html",
        salon_counts=salon_counts,
        user_counts=user_counts,
        booking_stats=booking_stats,
        pending_salons=pending_salons,
        all_salons=all_salons,
        all_users=all_users,
        all_bookings=all_bookings,
    )


@app.route("/admin/salons/<int:salon_id>/status", methods=["POST"])
@role_required("admin")
def admin_update_salon_status(salon_id: int):
    status = request.form.get("status", "").strip()
    if Salon.set_status(salon_id, status):
        flash(f"Salon status updated to {status}.", "success")
    else:
        flash("Could not update salon status.", "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/salons/<int:salon_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_salon(salon_id: int):
    ok = Salon.delete(salon_id)
    flash("Salon deleted." if ok else "Salon not found.", "info" if ok else "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@role_required("admin")
def admin_delete_user(user_id: int):
    if user_id == session.get("user_id"):
        flash("You cannot delete your own admin account.", "error")
    elif User.delete(user_id):
        flash("User account removed.", "info")
    else:
        flash("Admin accounts cannot be deleted.", "error")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/bookings/<int:booking_id>/status", methods=["POST"])
@role_required("admin")
def admin_update_booking_status(booking_id: int):
    status = request.form.get("status", "").strip()
    if Booking.update_status(booking_id, status):
        flash(f"Booking #{booking_id} updated to {status}.", "success")
    else:
        flash("Invalid status.", "error")
    return redirect(url_for("admin_dashboard"))


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------

@app.errorhandler(403)
def forbidden(_error):
    return render_template("index.html", featured_salons=Salon.list_approved(limit=4), cities=Salon.distinct_cities(), approved_count=Salon.count_by_status()["approved"], error_banner="You don't have permission to view that page."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("index.html", featured_salons=Salon.list_approved(limit=4), cities=Salon.distinct_cities(), approved_count=Salon.count_by_status()["approved"], error_banner="We couldn't find the page you were looking for."), 404


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "1") == "1", port=5000)
