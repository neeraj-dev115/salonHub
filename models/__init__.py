import hashlib
import hmac
import secrets
import sqlite3
from pathlib import Path

from config import Config

PBKDF2_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iterations_str, salt, expected_digest = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iterations_str)
    except (ValueError, AttributeError):
        return False

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(actual_digest, expected_digest)


def get_db(db_path: Path | None = None) -> sqlite3.Connection:
    target = Path(db_path or Config.DATABASE_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone TEXT DEFAULT '',
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('customer', 'owner', 'admin')) DEFAULT 'customer',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS salons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    tagline TEXT DEFAULT '',
    description TEXT DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Hair & Styling',
    city TEXT NOT NULL,
    address TEXT NOT NULL,
    phone TEXT DEFAULT '',
    opening_time TEXT NOT NULL DEFAULT '09:00',
    closing_time TEXT NOT NULL DEFAULT '20:00',
    rating REAL NOT NULL DEFAULT 4.8,
    review_count INTEGER NOT NULL DEFAULT 0,
    image_url TEXT DEFAULT 'salon-lumiere.svg',
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')) DEFAULT 'pending',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (owner_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    salon_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    description TEXT DEFAULT '',
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
    price REAL NOT NULL CHECK (price >= 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (salon_id) REFERENCES salons (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    salon_id INTEGER NOT NULL,
    service_id INTEGER NOT NULL,
    booking_date TEXT NOT NULL,
    booking_time TEXT NOT NULL,
    total_price REAL NOT NULL,
    notes TEXT DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('pending', 'confirmed', 'completed', 'cancelled')) DEFAULT 'pending',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (customer_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (salon_id) REFERENCES salons (id) ON DELETE CASCADE,
    FOREIGN KEY (service_id) REFERENCES services (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_salons_status_city ON salons (status, city);
CREATE INDEX IF NOT EXISTS idx_services_salon ON services (salon_id);
CREATE INDEX IF NOT EXISTS idx_bookings_salon_date ON bookings (salon_id, booking_date);
CREATE INDEX IF NOT EXISTS idx_bookings_customer ON bookings (customer_id);
"""


def init_db(db_path: Path | None = None, seed: bool = True) -> None:
    conn = get_db(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
        if seed:
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT COUNT(*) AS count FROM users").fetchone()
                if row["count"] == 0:
                    _seed_db(conn)
                else:
                    conn.commit()
            except sqlite3.IntegrityError:
                conn.rollback()
    finally:
        conn.close()


def _seed_db(conn: sqlite3.Connection) -> None:
    users = [
        ("Aria Mehta", "admin@salonhub.com", "+91 98200 00001", hash_password("Admin@123"), "admin"),
        ("Priya Kapoor", "priya@salonhub.com", "+91 98201 11223", hash_password("Owner@123"), "owner"),
        ("Marcus D'Souza", "marcus@salonhub.com", "+91 98450 22334", hash_password("Owner@123"), "owner"),
        ("Elena Rao", "elena@salonhub.com", "+91 98111 33445", hash_password("Owner@123"), "owner"),
        ("Maya Sharma", "maya@salonhub.com", "+91 98205 44556", hash_password("Customer@123"), "customer"),
        ("Liam Nair", "liam@salonhub.com", "+91 98455 55667", hash_password("Customer@123"), "customer"),
    ]
    conn.executemany(
        "INSERT INTO users (name, email, phone, password_hash, role) VALUES (?, ?, ?, ?, ?)",
        users,
    )

    user_ids = {
        row["email"]: row["id"]
        for row in conn.execute("SELECT id, email FROM users").fetchall()
    }

    salons = [
        (
            user_ids["priya@salonhub.com"],
            "Atelier Lumière",
            "Bespoke cuts, luminous color & silk blowouts",
            "An architectural hair studio in Jaitipur, Nalanda combining precision cutting with botanical bond-repair treatments. Every appointment begins with a relaxed scalp and texture consultation.",
            "Hair & Styling",
            "Jaitipur, Nalanda, Bihar",
            "Main Market Road, Near Chandi More",
            "+91 22 2600 4120",
            "09:30",
            "20:00",
            4.9,
            184,
            "salon-lumiere.jpg",
            "approved",
        ),
        (
            user_ids["marcus@salonhub.com"],
            "Velvet & Brass Grooming",
            "Tailored haircuts, hot-towel shaves & skin rituals",
            "A modern gentlemen's lounge offering classic scissor work, sharp fades, straight-razor beard sculpting, and charcoal recovery facials in a calm walnut-and-brass space.",
            "Men's Grooming",
            "Bihar Sharif, Nalanda, Bihar",
            "Station Road, Near Bus Stand",
            "+91 80 4112 7890",
            "09:00",
            "21:00",
            4.8,
            142,
            "salon-velvet.jpg",
            "approved",
        ),
        (
            user_ids["elena@salonhub.com"],
            "Botanica Skin & Spa",
            "Clinical facials, slow massage & herbal rituals",
            "Designed as a quiet reset from the city, Botanica pairs dermatologist-formulated actives with restorative facial sculpting and aromatic full-body therapies.",
            "Spa & Facial",
            "Rajgir, Nalanda, Bihar",
            "Hospital Road, Main Bazaar",
            "+91 11 4309 5510",
            "10:00",
            "20:00",
            4.9,
            216,
            "salon-botanica.jpg",
            "approved",
        ),
        (
            user_ids["priya@salonhub.com"],
            "Rosewater Nail Lounge",
            "Minimalist nail art, gel care & botanical pedicures",
            "An airy, sunlit manicure bar specializing in clean cuticle care, builder gels, bespoke hand-painted nail art, and soothing rosewater spa pedicures.",
            "Nails",
            "Harnaut, Nalanda, Bihar",
            "College Mor, Near Main Chowk",
            "+91 20 2615 8832",
            "10:00",
            "19:30",
            4.7,
            98,
            "salon-rosewater.svg",
            "approved",
        ),
        (
            user_ids["elena@salonhub.com"],
            "Maison Élan Bridal Studio",
            "Editorial makeup, draping & bridal prep suites",
            "Private suites curated for brides and celebratory occasions, with HD and airbrush artistry, custom hair styling, and pre-wedding radiance programs.",
            "Bridal & Makeup",
            "Hilsa, Nalanda, Bihar",
            "Bypass Road, Near Block Office",
            "+91 40 2355 9912",
            "09:00",
            "20:30",
            4.9,
            129,
            "salon-elan.jpg",
            "approved",
        ),
        (
            user_ids["marcus@salonhub.com"],
            "Sage & Cedar Retreat",
            "Holistic scalp therapy & aromatherapy sanctuary",
            "A newly opened wellness sanctuary offering Japanese head-spa rituals, cedarwood steam sessions, and organic scalp rejuvenation therapies.",
            "Spa & Facial",
            "Chandi, Nalanda, Bihar",
            "Harnaut Link Road, Near Temple Gate",
            "+91 22 4012 7740",
            "10:00",
            "20:00",
            4.8,
            31,
            "salon-sage.jpg",
            "pending",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO salons (
            owner_id, name, tagline, description, category, city, address,
            phone, opening_time, closing_time, rating, review_count, image_url, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        salons,
    )

    salon_ids = {
        row["name"]: row["id"]
        for row in conn.execute("SELECT id, name FROM salons").fetchall()
    }

    services = [
        # Atelier Lumiere
        (salon_ids["Atelier Lumière"], "Signature Haircut & Blowout", "Hair", "Consultation, precision cut, aromatic wash, and styled blowout.", 60, 1400),
        (salon_ids["Atelier Lumière"], "Balayage & Gloss Finish", "Color", "Hand-painted dimensional highlights with bond protector and shine gloss.", 150, 5200),
        (salon_ids["Atelier Lumière"], "Keratin Silk Treatment", "Treatment", "Formaldehyde-free smoothing treatment for humidity control and shine.", 120, 4800),
        (salon_ids["Atelier Lumière"], "Botanical Scalp Ritual", "Treatment", "Exfoliating scalp detox, warm oil massage, and hydrating steam mask.", 45, 1800),
        (salon_ids["Atelier Lumière"], "Global Root Touch-Up", "Color", "Ammonia-free color refresh for seamless root coverage.", 75, 2400),
        # Velvet & Brass
        (salon_ids["Velvet & Brass Grooming"], "Executive Haircut", "Hair", "Tailored scissor or clipper cut with hot towel neck finish.", 45, 950),
        (salon_ids["Velvet & Brass Grooming"], "Classic Hot-Towel Shave", "Beard", "Traditional straight-razor shave with eucalyptus steam and balm.", 30, 750),
        (salon_ids["Velvet & Brass Grooming"], "Cut & Beard Sculpt", "Combo", "Full haircut paired with precision beard shaping and conditioning oil.", 60, 1450),
        (salon_ids["Velvet & Brass Grooming"], "Charcoal Detox Facial", "Skincare", "Deep pore cleansing facial targeting fatigue and urban buildup.", 45, 1600),
        # Botanica Skin & Spa
        (salon_ids["Botanica Skin & Spa"], "Radiance Hydra Facial", "Facial", "Multi-step gentle resurfacing, infusion, and LED glow therapy.", 60, 3200),
        (salon_ids["Botanica Skin & Spa"], "Sculpting Gua Sha Ritual", "Facial", "Lymphatic drainage and facial massage to lift and brighten.", 60, 2600),
        (salon_ids["Botanica Skin & Spa"], "Aromatherapy Full Body Massage", "Massage", "Slow restorative massage with custom-blended essential oils.", 75, 3400),
        (salon_ids["Botanica Skin & Spa"], "Deep Tissue Recovery", "Massage", "Focused pressure release for shoulders, neck, and lower back.", 60, 2900),
        # Rosewater Nail Lounge
        (salon_ids["Rosewater Nail Lounge"], "Russian Builder Gel Manicure", "Manicure", "Clean e-file cuticle work with structured, long-wear gel finish.", 60, 1850),
        (salon_ids["Rosewater Nail Lounge"], "Minimalist Nail Art Set", "Nail Art", "Gel manicure with bespoke fine-line, chrome, or French accents.", 75, 2300),
        (salon_ids["Rosewater Nail Lounge"], "Rosewater Spa Pedicure", "Pedicure", "Petal soak, sugar polish, callus care, massage, and gel color.", 60, 1750),
        (salon_ids["Rosewater Nail Lounge"], "Express Classic Polish", "Manicure", "Shape, buff, cuticle oil, and glossy traditional lacquer.", 30, 750),
        # Maison Elan Bridal Studio
        (salon_ids["Maison Élan Bridal Studio"], "Signature Party Makeup", "Makeup", "Luminous soft-glam makeup tailored to your outfit and lighting.", 90, 4500),
        (salon_ids["Maison Élan Bridal Studio"], "Bridal Airbrush Trial", "Bridal", "Full bridal look trial with lash customization and drape consultation.", 120, 6500),
        (salon_ids["Maison Élan Bridal Studio"], "Editorial Hair Styling", "Hair", "Romantic waves, sleek chignon, or intricate braided updo.", 60, 2200),
        (salon_ids["Maison Élan Bridal Studio"], "Complete Bridal Booking", "Bridal", "Private suite bridal makeup, hair styling, lashes, and saree draping.", 180, 18500),
        # Sage & Cedar (pending)
        (salon_ids["Sage & Cedar Retreat"], "Japanese Head Spa", "Scalp Therapy", "Micro-mist steam, waterfall rinse, and deep meridian scalp massage.", 75, 3100),
        (salon_ids["Sage & Cedar Retreat"], "Cedarwood Steam Reset", "Wellness", "Herbal steam lounge session followed by cooling botanical mask.", 45, 1900),
    ]
    conn.executemany(
        """
        INSERT INTO services (salon_id, name, category, description, duration_minutes, price)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        services,
    )

    service_lookup = {}
    for row in conn.execute("SELECT id, salon_id, name, price FROM services").fetchall():
        service_lookup[(row["salon_id"], row["name"])] = (row["id"], row["price"])

    maya_id = user_ids["maya@salonhub.com"]
    liam_id = user_ids["liam@salonhub.com"]
    lumiere = salon_ids["Atelier Lumière"]
    velvet = salon_ids["Velvet & Brass Grooming"]
    botanica = salon_ids["Botanica Skin & Spa"]
    rosewater = salon_ids["Rosewater Nail Lounge"]

    s1_id, s1_p = service_lookup[(lumiere, "Signature Haircut & Blowout")]
    s2_id, s2_p = service_lookup[(velvet, "Cut & Beard Sculpt")]
    s3_id, s3_p = service_lookup[(botanica, "Radiance Hydra Facial")]
    s4_id, s4_p = service_lookup[(rosewater, "Rosewater Spa Pedicure")]
    s5_id, s5_p = service_lookup[(lumiere, "Botanical Scalp Ritual")]

    bookings = [
        (maya_id, lumiere, s1_id, "2027-01-05", "11:00", s1_p, "Prefer soft face-framing layers.", "confirmed"),
        (maya_id, botanica, s3_id, "2027-01-12", "15:00", s3_p, "Sensitive skin around cheeks.", "pending"),
        (maya_id, rosewater, s4_id, "2026-12-18", "14:00", s4_p, "Neutral sheer pink shade.", "completed"),
        (liam_id, velvet, s2_id, "2027-01-04", "17:30", s2_p, "Keep beard sharp along the jawline.", "confirmed"),
        (liam_id, lumiere, s5_id, "2027-01-08", "12:30", s5_p, "First time trying scalp detox.", "pending"),
        (liam_id, velvet, s2_id, "2026-12-10", "18:00", s2_p, "", "completed"),
    ]
    conn.executemany(
        """
        INSERT INTO bookings (
            customer_id, salon_id, service_id, booking_date, booking_time,
            total_price, notes, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        bookings,
    )
    conn.commit()
    ensure_city_salons(conn)


CITY_SALON_TEMPLATES = [
    (
        "Hair & Styling",
        "salon-lumiere.jpg",
        [
            "{short} Hair Studio",
            "Crown & Comb {short}",
            "Silk & Shine Atelier {short}",
            "Trendz Hair Lounge {short}",
        ],
        "Modern cuts, smoothing treatments & vibrant color",
        "A contemporary hair studio in {city} offering precision styling, nourishing hair spas, and ammonia-free coloring tailored for every texture.",
        [
            ("Signature Haircut & Styling", "Hair", "Consultation, wash, tailored cut, and blow-dry finish.", 45, 550),
            ("Keratin Smooth Therapy", "Treatment", "Frizz-control smoothing ritual with shine serum.", 120, 3200),
            ("Hair Spa & Scalp Massage", "Treatment", "Deep conditioning mask with relaxing steam massage.", 60, 1100),
        ],
    ),
    (
        "Men's Grooming",
        "salon-velvet.jpg",
        [
            "Royal Cutz Men's Lounge {short}",
            "Gentleman's Chair {short}",
            "Urban Fade Barbers {short}",
            "Classic Trim Studio {short}",
        ],
        "Sharp fades, beard sculpting & hot-towel shaves",
        "Dedicated men's grooming space in {city} blending classic scissor work, modern skin fades, beard care, and refreshing detox facials.",
        [
            ("Executive Haircut", "Hair", "Tailored cut with styling finish.", 35, 350),
            ("Cut & Beard Sculpt Combo", "Combo", "Fresh fade or scissor cut with precision beard trim.", 50, 550),
            ("Charcoal Detox Facial", "Skincare", "Deep pore cleansing facial for instant freshness.", 45, 950),
        ],
    ),
    (
        "Spa & Facial",
        "salon-botanica.jpg",
        [
            "Lotus Glow Skin & Spa {short}",
            "Serene Touch Wellness {short}",
            "Herbal Aura Facial Studio {short}",
            "Radiance Retreat {short}",
        ],
        "Glow facials, de-tan rituals & herbal therapies",
        "Calm skincare and wellness studio in {city} specializing in hydrating facials, gentle de-tan treatments, and aromatic relaxation massages.",
        [
            ("Hydra Glow Facial", "Facial", "Deep hydration, gentle exfoliation, and brightening mask.", 60, 1800),
            ("Herbal De-Tan Cleanup", "Facial", "Soothing fruit-enzyme cleanup to restore natural tone.", 45, 850),
            ("Aromatherapy Body Massage", "Massage", "Full-body relaxation therapy with warm herbal oils.", 60, 2100),
        ],
    ),
    (
        "Nails",
        "salon-rosewater.svg",
        [
            "Blush & Polish Nail Bar {short}",
            "Gloss Studio {short}",
            "Velvet Tips Nail Lounge {short}",
            "Petal Care Nails {short}",
        ],
        "Gel manicures, nail art & spa pedicures",
        "Bright, hygienic nail studio in {city} offering long-wear gel polish, delicate nail art, clean cuticle care, and soothing spa pedicures.",
        [
            ("Gel Polish Manicure", "Manicure", "Nail shaping, cuticle care, and glossy gel color.", 45, 750),
            ("Minimal Nail Art Set", "Nail Art", "Custom fine-line, French, or subtle chrome accents.", 60, 1200),
            ("Botanical Spa Pedicure", "Pedicure", "Warm soak, exfoliating scrub, massage, and polish.", 50, 950),
        ],
    ),
    (
        "Bridal & Makeup",
        "salon-elan.jpg",
        [
            "Shringar Bridal Studio {short}",
            "Aarohi Makeup Atelier {short}",
            "Kaya Celebration Beauty {short}",
            "Grace & Glow Makeover {short}",
        ],
        "HD bridal makeup, draping & party makeovers",
        "Trusted makeover and bridal studio in {city} offering HD & airbrush artistry, hairstyling, saree draping, and pre-event glow packages.",
        [
            ("Party Glam Makeup", "Makeup", "Soft luminous makeup matched to outfit and lighting.", 75, 2800),
            ("Bridal Trial & Consultation", "Bridal", "Full look preview with lash and draping guidance.", 90, 3500),
            ("Complete Bridal Package", "Bridal", "HD bridal makeup, hair styling, lashes, and draping.", 180, 12500),
        ],
    ),
]

LOCAL_LANDMARKS = [
    "Main Market Road",
    "Station Road, Near Bus Stand",
    "Hospital Road, Near Main Chowk",
    "College Road, Near Bazaar",
    "Bypass Road, Near Block Office",
    "Gandhi Chowk, Upper Floor",
]


def ensure_city_salons(conn: sqlite3.Connection | None = None, min_per_city: int = 5) -> dict[str, int]:
    """Ensure every city in Config.CITIES has at least `min_per_city` approved salons with services."""
    own_conn = conn is None
    if own_conn:
        conn = get_db()

    added_salons = 0
    added_services = 0
    try:
        owners = [
            row["id"]
            for row in conn.execute("SELECT id FROM users WHERE role = 'owner' ORDER BY id").fetchall()
        ]
        if not owners:
            return {"salons_added": 0, "services_added": 0}

        for city_idx, city in enumerate(Config.CITIES):
            short_name = city.split(",")[0].strip()
            existing_rows = conn.execute(
                "SELECT category FROM salons WHERE city = ? AND status = 'approved'",
                (city,),
            ).fetchall()
            existing_count = len(existing_rows)
            existing_categories = {r["category"] for r in existing_rows}

            needed = max(0, min_per_city - existing_count)
            if needed == 0:
                continue

            # Prefer missing categories first so each city has a balanced mix
            ordered_templates = [t for t in CITY_SALON_TEMPLATES if t[0] not in existing_categories]
            ordered_templates += [t for t in CITY_SALON_TEMPLATES if t[0] in existing_categories]

            for slot_idx in range(needed):
                category, image_url, name_patterns, tagline, desc_tpl, svc_list = ordered_templates[slot_idx % len(ordered_templates)]
                salon_name = name_patterns[(city_idx + slot_idx) % len(name_patterns)].format(short=short_name)

                # Avoid accidental exact duplicate name
                if conn.execute("SELECT 1 FROM salons WHERE name = ?", (salon_name,)).fetchone():
                    salon_name = f"{salon_name} Plus"

                owner_id = owners[(city_idx + slot_idx) % len(owners)]
                address = LOCAL_LANDMARKS[(city_idx + slot_idx) % len(LOCAL_LANDMARKS)]
                phone = f"+91 9835{(city_idx + slot_idx) % 10} {11000 + city_idx * 137 + slot_idx * 41:05d}"
                rating = round(4.5 + ((city_idx + slot_idx) % 5) * 0.1, 1)
                review_count = 38 + ((city_idx * 17 + slot_idx * 23) % 140)
                opening_time = "09:00" if slot_idx % 2 == 0 else "09:30"
                closing_time = "20:00" if slot_idx % 3 != 0 else "20:30"

                cur = conn.execute(
                    """
                    INSERT INTO salons (
                        owner_id, name, tagline, description, category, city, address,
                        phone, opening_time, closing_time, rating, review_count, image_url, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'approved')
                    """,
                    (
                        owner_id,
                        salon_name,
                        tagline,
                        desc_tpl.format(city=city),
                        category,
                        city,
                        address,
                        phone,
                        opening_time,
                        closing_time,
                        rating,
                        review_count,
                        image_url,
                    ),
                )
                salon_id = cur.lastrowid
                added_salons += 1

                for svc_name, svc_cat, svc_desc, duration, price in svc_list:
                    conn.execute(
                        """
                        INSERT INTO services (salon_id, name, category, description, duration_minutes, price)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (salon_id, svc_name, svc_cat, svc_desc, duration, price),
                    )
                    added_services += 1

        conn.commit()
        return {"salons_added": added_salons, "services_added": added_services}
    finally:
        if own_conn:
            conn.close()
