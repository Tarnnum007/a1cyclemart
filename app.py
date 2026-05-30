"""
A-1 Cycle Mart - Flask + SQLite Backend
Features: Chatbot, Service Status Tracker, Admin Charts,
          Product Reviews, Invoice PDF, WhatsApp Confirmation
Run: python app.py
Visit: http://localhost:5000
"""

from flask import Flask, render_template, request, jsonify, send_file, session
import sqlite3, os, json, io, urllib.request, hashlib
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.secret_key = "a1cyclemart-secret-2025"
DB_PATH = "cyclemart.db"

# ── Admin credentials (change these!) ──
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin123"

# ── API Keys (set via environment variables) ──────────────
TWILIO_SID     = os.environ.get("TWILIO_ACCOUNT_SID", "")
TWILIO_TOKEN   = os.environ.get("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM    = os.environ.get("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")




# ─────────────────────────────────────────────
# AUTH HELPERS
# ─────────────────────────────────────────────

def hash_password(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return jsonify({"error": "Admin login required"}), 401
        return f(*args, **kwargs)
    return decorated

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Login required"}), 401
        return f(*args, **kwargs)
    return decorated


# ─────────────────────────────────────────────
# AUTH ROUTES
# ─────────────────────────────────────────────

@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.get_json()
    for f in ["username", "password", "full_name"]:
        if not data.get(f):
            return jsonify({"error": f"Missing: {f}"}), 400
    conn = get_db()
    existing = conn.execute("SELECT id FROM users WHERE username=?", (data["username"],)).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": "Username already taken"}), 400
    conn.execute(
        "INSERT INTO users (username, password_hash, full_name, phone, email) VALUES (?,?,?,?,?)",
        (data["username"], hash_password(data["password"]),
         data["full_name"], data.get("phone",""), data.get("email",""))
    )
    conn.commit()
    user = conn.execute("SELECT * FROM users WHERE username=?", (data["username"],)).fetchone()
    conn.close()
    session["user_id"]   = user["id"]
    session["user_name"] = user["full_name"]
    session["username"]  = user["username"]
    return jsonify({"success": True, "full_name": user["full_name"]}), 201


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json()
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username=? AND password_hash=?",
        (data.get("username",""), hash_password(data.get("password","")))
    ).fetchone()
    conn.close()
    if not user:
        return jsonify({"error": "Invalid username or password"}), 401
    session["user_id"]   = user["id"]
    session["user_name"] = user["full_name"]
    session["username"]  = user["username"]
    return jsonify({"success": True, "full_name": user["full_name"]})


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.pop("user_id",   None)
    session.pop("user_name", None)
    session.pop("username",  None)
    return jsonify({"success": True})


@app.route("/api/auth/admin/login", methods=["POST"])
def api_admin_login():
    data = request.get_json()
    if data.get("username") == ADMIN_USERNAME and data.get("password") == ADMIN_PASSWORD:
        session["admin_logged_in"] = True
        return jsonify({"success": True})
    return jsonify({"error": "Invalid admin credentials"}), 401


@app.route("/api/auth/admin/logout", methods=["POST"])
def api_admin_logout():
    session.pop("admin_logged_in", None)
    return jsonify({"success": True})


@app.route("/api/auth/me", methods=["GET"])
def api_me():
    return jsonify({
        "user_id":       session.get("user_id"),
        "user_name":     session.get("user_name"),
        "username":      session.get("username"),
        "admin":         session.get("admin_logged_in", False)
    })


@app.route("/api/user/orders", methods=["GET"])
@login_required
def api_user_orders():
    """Get orders for logged-in customer by contact matching username."""
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    orders = conn.execute(
        "SELECT * FROM orders WHERE contact=? OR customer_name=? ORDER BY created_at DESC",
        (user["username"], user["full_name"])
    ).fetchall()
    result = []
    for o in orders:
        items = conn.execute("""
            SELECT oi.*, p.name as product_name, p.icon
            FROM order_items oi JOIN products p ON oi.product_id=p.id
            WHERE oi.order_id=?""", (o["id"],)).fetchall()
        d = dict(o); d["items"] = [dict(i) for i in items]
        result.append(d)
    conn.close()
    return jsonify(result)


@app.route("/api/user/bookings", methods=["GET"])
@login_required
def api_user_bookings():
    """Get bookings for logged-in customer."""
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    rows = conn.execute("""
        SELECT b.*, s.name as service_name, s.price as service_price, s.icon as service_icon
        FROM bookings b JOIN services s ON b.service_id=s.id
        WHERE b.phone=? OR b.customer_name=?
        ORDER BY b.created_at DESC""",
        (user["phone"] or "", user["full_name"])
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

# ─────────────────────────────────────────────
# DATABASE SETUP
# ─────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, category TEXT NOT NULL,
        description TEXT, price REAL NOT NULL,
        stock INTEGER DEFAULT 10, icon TEXT DEFAULT '🚲',
        featured INTEGER DEFAULT 0,
        discount_pct REAL DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now'))
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS services (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, description TEXT,
        price REAL NOT NULL, duration TEXT, icon TEXT DEFAULT '🔧'
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL, phone TEXT NOT NULL,
        service_id INTEGER REFERENCES services(id),
        cycle_model TEXT, booking_date TEXT NOT NULL,
        notes TEXT, status TEXT DEFAULT 'pending',
        status_message TEXT DEFAULT '',
        created_at TEXT DEFAULT (datetime('now'))
    )""")

    # Add status_message column if upgrading existing DB
    try:
        c.execute("ALTER TABLE bookings ADD COLUMN status_message TEXT DEFAULT ''")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE products ADD COLUMN featured INTEGER DEFAULT 0")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE products ADD COLUMN discount_pct REAL DEFAULT 0")
    except Exception:
        pass

    c.execute("""CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL, contact TEXT NOT NULL,
        address TEXT, payment_method TEXT NOT NULL,
        subtotal REAL NOT NULL, discount REAL DEFAULT 0,
        total REAL NOT NULL, status TEXT DEFAULT 'pending',
        created_at TEXT DEFAULT (datetime('now'))
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER REFERENCES orders(id),
        product_id INTEGER REFERENCES products(id),
        quantity INTEGER NOT NULL, unit_price REAL NOT NULL
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER REFERENCES orders(id),
        booking_id INTEGER REFERENCES bookings(id),
        amount REAL NOT NULL, method TEXT NOT NULL,
        transaction_ref TEXT, status TEXT DEFAULT 'success',
        paid_at TEXT DEFAULT (datetime('now'))
    )""")

    # Reviews table
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        phone TEXT,
        email TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER REFERENCES products(id),
        customer_name TEXT NOT NULL,
        rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
        comment TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    )""")

    conn.commit()
    _seed_data(c, conn)
    conn.close()
    print("✅ Database initialised:", DB_PATH)


def _seed_data(c, conn):
    if c.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        products = [
            ('Hero Sprint 26"',       'cycle',     'City commuter, 21-speed gears',              6499,  15, '🚲'),
            ('Firefox Bolt MTB',      'cycle',     'Mountain trail beast, disc brakes',          14999, 8,  '🚵'),
            ('Atlas Goldline Kids',   'cycle',     'Ages 5-10, safe & sturdy training wheels',   3999,  12, '🛴'),
            ('Trek FX3 Hybrid',       'cycle',     'Sport hybrid, lightweight aluminium frame',  28999, 5,  '🚴'),
            ('Leather Saddle',        'accessory', 'Comfort gel seat cover, universal fit',      599,   30, '🪑'),
            ('Smart Helmet',          'accessory', 'LED rear light built-in, size M/L',          1299,  20, '⛑️'),
            ('Water Bottle Cage',     'accessory', 'Alloy cage, fits all frame sizes',           199,   50, '🍶'),
            ('Disc Brake Set',        'part',      'Front + rear hydraulic brakes',              2499,  10, '⚙️'),
            ('KMC X9 Chain',          'part',      '9-speed, 116 links, anti-rust coating',      649,   25, '🔗'),
            ('Tyre 26x1.95"',         'part',      'Puncture-resistant all-terrain tyre',        449,   40, '⭕'),
        ]
        c.executemany("INSERT INTO products (name,category,description,price,stock,icon) VALUES (?,?,?,?,?,?)", products)

    if c.execute("SELECT COUNT(*) FROM services").fetchone()[0] == 0:
        services = [
            ('Basic Service',       'Air check, brake adjustment, chain lube & inspection',    149,  '30 min',  '🔧'),
            ('Standard Service',    'Full tune-up, gear adjustment, brake cable replacement',  399,  '1-2 hrs', '⚙️'),
            ('Premium Service',     'Complete overhaul — bearings, drivetrain, full clean',    799,  '3-4 hrs', '🛠️'),
            ('Puncture Repair',     'Fast tube repair or replacement, all tyre sizes',          80,   '20 min',  '🔩'),
            ('Custom Paint & Wrap', 'Frame repainting and custom vinyl wrap, your style',      1299, '2-3 days','🎨'),
            ('E-Bike Service',      'Battery health, motor calibration, firmware update',      1099, '2-3 hrs', '🔋'),
        ]
        c.executemany("INSERT INTO services (name,description,price,duration,icon) VALUES (?,?,?,?,?)", services)

    conn.commit()


# ─────────────────────────────────────────────
# PAGE ROUTE
# ─────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")





# ─────────────────────────────────────────────
# PRODUCTS
# ─────────────────────────────────────────────

@app.route("/api/products", methods=["GET"])
def api_products():
    category  = request.args.get("category", "all")
    search    = request.args.get("search", "").strip()
    min_price = request.args.get("min_price", "")
    max_price = request.args.get("max_price", "")
    featured  = request.args.get("featured", "")

    query  = "SELECT * FROM products WHERE 1=1"
    params = []

    if category and category != "all":
        query += " AND category=?"; params.append(category)
    if search:
        query += " AND (name LIKE ? OR description LIKE ?)"; params += [f"%{search}%", f"%{search}%"]
    if min_price:
        query += " AND price >= ?"; params.append(float(min_price))
    if max_price:
        query += " AND price <= ?"; params.append(float(max_price))
    if featured == "1":
        query += " AND featured=1"

    query += " ORDER BY featured DESC, id"

    conn = get_db()
    rows = conn.execute(query, params).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        stats = conn.execute(
            "SELECT ROUND(AVG(rating),1) as avg_rating, COUNT(*) as review_count FROM reviews WHERE product_id=?",
            (d["id"],)
        ).fetchone()
        d["avg_rating"]   = stats["avg_rating"] or 0
        d["review_count"] = stats["review_count"] or 0
        # Compute sale price
        if d.get("discount_pct", 0) > 0:
            d["sale_price"] = round(d["price"] * (1 - d["discount_pct"] / 100), 0)
        else:
            d["sale_price"] = None
        result.append(d)
    conn.close()
    return jsonify(result)


@app.route("/api/products/<int:pid>", methods=["GET"])
def api_product_detail(pid):
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Not found"}), 404
    d = dict(row)
    reviews = conn.execute(
        "SELECT * FROM reviews WHERE product_id=? ORDER BY created_at DESC", (pid,)
    ).fetchall()
    d["reviews"] = [dict(r) for r in reviews]
    conn.close()
    return jsonify(d)


# ─────────────────────────────────────────────
# REVIEWS
# ─────────────────────────────────────────────

@app.route("/api/reviews", methods=["POST"])
def api_add_review():
    data = request.get_json()
    required = ["product_id", "customer_name", "rating"]
    for f in required:
        if not data.get(f):
            return jsonify({"error": f"Missing: {f}"}), 400
    rating = int(data["rating"])
    if not 1 <= rating <= 5:
        return jsonify({"error": "Rating must be 1-5"}), 400

    conn = get_db()
    conn.execute(
        "INSERT INTO reviews (product_id,customer_name,rating,comment) VALUES (?,?,?,?)",
        (data["product_id"], data["customer_name"], rating, data.get("comment",""))
    )
    conn.commit()
    conn.close()
    return jsonify({"success": True}), 201


@app.route("/api/reviews/<int:pid>", methods=["GET"])
def api_get_reviews(pid):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM reviews WHERE product_id=? ORDER BY created_at DESC", (pid,)
    ).fetchall()
    avg = conn.execute(
        "SELECT ROUND(AVG(rating),1) as avg FROM reviews WHERE product_id=?", (pid,)
    ).fetchone()["avg"] or 0
    conn.close()
    return jsonify({"reviews": [dict(r) for r in rows], "avg_rating": avg})


@app.route("/api/reviews/all", methods=["GET"])
def api_all_reviews():
    """Admin: all reviews joined with product names."""
    conn = get_db()
    rows = conn.execute("""
        SELECT r.*, p.name as product_name
        FROM reviews r LEFT JOIN products p ON r.product_id = p.id
        ORDER BY r.created_at DESC
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ─────────────────────────────────────────────
# SERVICES
# ─────────────────────────────────────────────

@app.route("/api/services", methods=["GET"])
def api_services():
    conn = get_db()
    rows = conn.execute("SELECT * FROM services ORDER BY id").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ─────────────────────────────────────────────
# BOOKINGS + SERVICE STATUS
# ─────────────────────────────────────────────

@app.route("/api/bookings", methods=["POST"])
def api_create_booking():
    data = request.get_json()
    for f in ["customer_name","phone","service_id","booking_date"]:
        if not data.get(f):
            return jsonify({"error": f"Missing: {f}"}), 400

    conn = get_db()
    svc = conn.execute("SELECT * FROM services WHERE id=?", (data["service_id"],)).fetchone()
    if not svc:
        conn.close()
        return jsonify({"error": "Invalid service_id"}), 400

    c = conn.cursor()
    c.execute(
        "INSERT INTO bookings (customer_name,phone,service_id,cycle_model,booking_date,notes) VALUES (?,?,?,?,?,?)",
        (data["customer_name"], data["phone"], data["service_id"],
         data.get("cycle_model",""), data["booking_date"], data.get("notes",""))
    )
    booking_id = c.lastrowid
    conn.commit()

    # WhatsApp confirmation
    _send_whatsapp(
        data["phone"],
        f"🚲 *A-1 Cycle Mart*\n\nNameste {data['customer_name']}!\n\nYour booking is confirmed ✅\n"
        f"• Service: {svc['name']}\n• Date: {data['booking_date']}\n• Booking ID: #{booking_id}\n\n"
        f"We'll keep you updated on your service status. See you soon!"
    )
    conn.close()
    return jsonify({"success": True, "booking_id": booking_id, "service": dict(svc)}), 201


@app.route("/api/bookings", methods=["GET"])
def api_list_bookings():
    conn = get_db()
    rows = conn.execute("""
        SELECT b.*, s.name as service_name, s.price as service_price
        FROM bookings b JOIN services s ON b.service_id=s.id
        ORDER BY b.created_at DESC
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/bookings/<int:bid>", methods=["GET"])
def api_booking_detail(bid):
    conn = get_db()
    row = conn.execute("""
        SELECT b.*, s.name as service_name, s.price as service_price, s.icon as service_icon
        FROM bookings b JOIN services s ON b.service_id=s.id
        WHERE b.id=?
    """, (bid,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Booking not found"}), 404
    return jsonify(dict(row))


@app.route("/api/bookings/<int:bid>/status", methods=["PATCH"])
def api_update_booking_status(bid):
    """Admin: update service status"""
    data = request.get_json()
    valid = ["pending", "confirmed", "in_progress", "ready", "completed"]
    status = data.get("status")
    if status not in valid:
        return jsonify({"error": f"Invalid status. Must be one of: {valid}"}), 400

    conn = get_db()
    booking = conn.execute(
        "SELECT b.*, s.name as service_name FROM bookings b JOIN services s ON b.service_id=s.id WHERE b.id=?", (bid,)
    ).fetchone()
    if not booking:
        conn.close()
        return jsonify({"error": "Booking not found"}), 404

    msg = data.get("message", "")
    conn.execute("UPDATE bookings SET status=?, status_message=? WHERE id=?", (status, msg, bid))
    conn.commit()

    # WhatsApp status update
    status_labels = {
        "confirmed":   "✅ Confirmed",
        "in_progress": "🔧 In Progress",
        "ready":       "🎉 Ready for Pickup",
        "completed":   "✅ Completed"
    }
    if status in status_labels:
        wa_msg = (
            f"🚲 *A-1 Cycle Mart — Service Update*\n\n"
            f"Hi {booking['customer_name']}!\n\n"
            f"Your {booking['service_name']} (Booking #{bid}) is now:\n"
            f"*{status_labels[status]}*\n"
        )
        if msg:
            wa_msg += f"\nNote: {msg}\n"
        if status == "ready":
            wa_msg += "\nPlease visit us to collect your cycle. Thank you! 🙏"
        _send_whatsapp(booking["phone"], wa_msg)

    conn.close()
    return jsonify({"success": True, "status": status})


# ─────────────────────────────────────────────
# ORDERS
# ─────────────────────────────────────────────

@app.route("/api/orders", methods=["POST"])
def api_create_order():
    data = request.get_json()
    for f in ["customer_name","contact","payment_method","items"]:
        if not data.get(f):
            return jsonify({"error": f"Missing: {f}"}), 400

    items = data["items"]
    if not items:
        return jsonify({"error": "Cart is empty"}), 400

    conn = get_db()
    c = conn.cursor()
    subtotal = 0.0
    line_items = []
    for item in items:
        row = conn.execute("SELECT * FROM products WHERE id=?", (item["product_id"],)).fetchone()
        if not row:
            conn.close()
            return jsonify({"error": f"Product {item['product_id']} not found"}), 400
        if row["stock"] < item["quantity"]:
            conn.close()
            return jsonify({"error": f"Insufficient stock for {row['name']}"}), 400
        subtotal += row["price"] * item["quantity"]
        line_items.append((row, item["quantity"]))

    promo    = data.get("promo_code","").upper()
    discount = round(subtotal * 0.10, 2) if promo == "CYCLE10" else 0.0
    total    = round(subtotal - discount, 2)

    c.execute(
        "INSERT INTO orders (customer_name,contact,address,payment_method,subtotal,discount,total) VALUES (?,?,?,?,?,?,?)",
        (data["customer_name"], data["contact"], data.get("address",""),
         data["payment_method"], subtotal, discount, total)
    )
    order_id = c.lastrowid

    for row, qty in line_items:
        c.execute("INSERT INTO order_items (order_id,product_id,quantity,unit_price) VALUES (?,?,?,?)",
                  (order_id, row["id"], qty, row["price"]))
        c.execute("UPDATE products SET stock=stock-? WHERE id=?", (qty, row["id"]))

    txn_ref = f"TXN{datetime.now().strftime('%Y%m%d%H%M%S')}{order_id}"
    c.execute("INSERT INTO payments (order_id,amount,method,transaction_ref,status) VALUES (?,?,?,?,'success')",
              (order_id, total, data["payment_method"], txn_ref))
    c.execute("UPDATE orders SET status='paid' WHERE id=?", (order_id,))
    conn.commit()
    conn.close()

    return jsonify({"success": True, "order_id": order_id, "transaction_ref": txn_ref, "total": total}), 201


@app.route("/api/orders", methods=["GET"])
def api_list_orders():
    conn = get_db()
    orders = conn.execute("SELECT * FROM orders ORDER BY created_at DESC").fetchall()
    result = []
    for o in orders:
        items = conn.execute("""
            SELECT oi.*, p.name as product_name FROM order_items oi
            JOIN products p ON oi.product_id=p.id WHERE oi.order_id=?
        """, (o["id"],)).fetchall()
        d = dict(o)
        d["items"] = [dict(i) for i in items]
        result.append(d)
    conn.close()
    return jsonify(result)


# ─────────────────────────────────────────────
# INVOICE PDF
# ─────────────────────────────────────────────

@app.route("/api/invoice/<int:order_id>", methods=["GET"])
def api_invoice(order_id):
    conn = get_db()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        conn.close()
        return jsonify({"error": "Order not found"}), 404

    items = conn.execute("""
        SELECT oi.quantity, oi.unit_price, p.name, p.icon
        FROM order_items oi JOIN products p ON oi.product_id=p.id
        WHERE oi.order_id=?
    """, (order_id,)).fetchall()
    payment = conn.execute(
        "SELECT * FROM payments WHERE order_id=? ORDER BY paid_at DESC LIMIT 1", (order_id,)
    ).fetchone()
    conn.close()

    pdf_buf = _generate_invoice_pdf(dict(order), [dict(i) for i in items], dict(payment) if payment else {})
    return send_file(
        pdf_buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"A1CycleMart_Invoice_{order_id}.pdf"
    )


def _generate_invoice_pdf(order, items, payment):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_RIGHT, TA_CENTER

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=20*mm, rightMargin=20*mm,
                            topMargin=18*mm, bottomMargin=18*mm)

    styles = getSampleStyleSheet()
    dark   = colors.HexColor("#2C2C2A")
    red    = colors.HexColor("#D85A30")
    amber  = colors.HexColor("#EF9F27")
    gray   = colors.HexColor("#888780")
    bgGray = colors.HexColor("#F1EFE8")

    title_style  = ParagraphStyle("title",  fontName="Helvetica-Bold", fontSize=26, textColor=amber,  letterSpacing=3)
    sub_style    = ParagraphStyle("sub",    fontName="Helvetica",      fontSize=9,  textColor=gray)
    head_style   = ParagraphStyle("head",   fontName="Helvetica-Bold", fontSize=11, textColor=dark)
    normal_style = ParagraphStyle("normal", fontName="Helvetica",      fontSize=9,  textColor=dark)
    right_style  = ParagraphStyle("right",  fontName="Helvetica",      fontSize=9,  textColor=dark, alignment=TA_RIGHT)
    total_style  = ParagraphStyle("total",  fontName="Helvetica-Bold", fontSize=13, textColor=red,  alignment=TA_RIGHT)

    story = []

    # Header
    header_data = [[
        Paragraph("A-1 CYCLE MART", title_style),
        Paragraph(f"<b>INVOICE</b><br/><font color='#888780'>#{order['id']:04d}</font>", ParagraphStyle("inv", fontName="Helvetica-Bold", fontSize=18, textColor=dark, alignment=TA_RIGHT))
    ]]
    header_tbl = Table(header_data, colWidths=[100*mm, 70*mm])
    header_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), dark),
        ("PADDING",    (0,0), (-1,-1), 10),
        ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
    ]))
    story.append(header_tbl)

    story.append(Spacer(1, 4*mm))
    story.append(Paragraph("Shop No. 12, FC Road, Shivajinagar, Pune – 411005 | +91-98765-43210", sub_style))
    story.append(Spacer(1, 6*mm))
    story.append(HRFlowable(width="100%", thickness=2, color=red))
    story.append(Spacer(1, 5*mm))

    # Bill to / Date
    date_str = order.get("created_at","")[:10]
    txn_ref  = payment.get("transaction_ref","N/A")
    bill_data = [[
        Paragraph(f"<b>Bill To:</b><br/>{order['customer_name']}<br/>{order['contact']}<br/>{order.get('address') or '—'}", normal_style),
        Paragraph(f"<b>Date:</b> {date_str}<br/><b>Payment:</b> {order['payment_method']}<br/><b>Txn Ref:</b> {txn_ref}<br/><b>Status:</b> {order['status'].upper()}", right_style)
    ]]
    bill_tbl = Table(bill_data, colWidths=[95*mm, 75*mm])
    bill_tbl.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP")]))
    story.append(bill_tbl)

    story.append(Spacer(1, 6*mm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#D0CEC7")))
    story.append(Spacer(1, 4*mm))

    # Items table
    tbl_data = [["#", "Item", "Qty", "Unit Price", "Total"]]
    for i, item in enumerate(items, 1):
        line_total = item["quantity"] * item["unit_price"]
        tbl_data.append([
            str(i),
            item["name"],
            str(item["quantity"]),
            f"Rs. {item['unit_price']:,.0f}",
            f"Rs. {line_total:,.0f}"
        ])

    items_tbl = Table(tbl_data, colWidths=[10*mm, 85*mm, 15*mm, 30*mm, 30*mm])
    items_tbl.setStyle(TableStyle([
        ("BACKGROUND",   (0,0), (-1,0),  dark),
        ("TEXTCOLOR",    (0,0), (-1,0),  colors.white),
        ("FONTNAME",     (0,0), (-1,0),  "Helvetica-Bold"),
        ("FONTSIZE",     (0,0), (-1,-1), 9),
        ("FONTNAME",     (0,1), (-1,-1), "Helvetica"),
        ("ROWBACKGROUNDS",(0,1),(-1,-1), [colors.white, bgGray]),
        ("GRID",         (0,0), (-1,-1), 0.3, colors.HexColor("#D0CEC7")),
        ("ALIGN",        (2,0), (-1,-1), "RIGHT"),
        ("PADDING",      (0,0), (-1,-1), 6),
        ("VALIGN",       (0,0), (-1,-1), "MIDDLE"),
    ]))
    story.append(items_tbl)
    story.append(Spacer(1, 4*mm))

    # Totals
    subtotal   = order["subtotal"]
    discount   = order["discount"]
    total      = order["total"]
    totals = [
        ["Subtotal:", f"Rs. {subtotal:,.0f}"],
        ["Discount:", f"- Rs. {discount:,.0f}"],
    ]
    totals_tbl = Table(totals, colWidths=[145*mm, 25*mm])
    totals_tbl.setStyle(TableStyle([
        ("FONTNAME",  (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE",  (0,0), (-1,-1), 9),
        ("TEXTCOLOR", (0,0), (0,-1),  gray),
        ("ALIGN",     (1,0), (1,-1),  "RIGHT"),
        ("PADDING",   (0,0), (-1,-1), 3),
    ]))
    story.append(totals_tbl)
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#D0CEC7")))
    story.append(Spacer(1, 2*mm))
    story.append(Paragraph(f"TOTAL: Rs. {total:,.0f}", total_style))
    story.append(Spacer(1, 8*mm))

    # Footer
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#D0CEC7")))
    story.append(Spacer(1, 3*mm))
    story.append(Paragraph("Thank you for choosing A-1 Cycle Mart! 🚲 Keep riding.", ParagraphStyle("footer", fontName="Helvetica", fontSize=9, textColor=gray, alignment=TA_CENTER)))

    doc.build(story)
    buf.seek(0)
    return buf


# ─────────────────────────────────────────────
# PAYMENTS
# ─────────────────────────────────────────────

@app.route("/api/payments/booking", methods=["POST"])
def api_pay_booking():
    data = request.get_json()
    for f in ["booking_id","payment_method"]:
        if not data.get(f):
            return jsonify({"error": f"Missing: {f}"}), 400

    conn = get_db()
    booking = conn.execute(
        "SELECT b.*, s.price FROM bookings b JOIN services s ON b.service_id=s.id WHERE b.id=?",
        (data["booking_id"],)
    ).fetchone()
    if not booking:
        conn.close()
        return jsonify({"error": "Booking not found"}), 404

    txn_ref = f"SVC{datetime.now().strftime('%Y%m%d%H%M%S')}{booking['id']}"
    conn.execute("INSERT INTO payments (booking_id,amount,method,transaction_ref,status) VALUES (?,?,?,?,'success')",
                 (booking["id"], booking["price"], data["payment_method"], txn_ref))
    conn.execute("UPDATE bookings SET status='confirmed' WHERE id=?", (booking["id"],))
    conn.commit()
    conn.close()
    return jsonify({"success": True, "transaction_ref": txn_ref, "amount": booking["price"]}), 201


# ─────────────────────────────────────────────
# ADMIN STATS + CHARTS
# ─────────────────────────────────────────────

@app.route("/api/admin/stats", methods=["GET"])
def api_stats():
    conn = get_db()
    stats = {
        "total_orders":    conn.execute("SELECT COUNT(*) FROM orders WHERE status='paid'").fetchone()[0],
        "total_revenue":   conn.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status='paid'").fetchone()[0],
        "total_bookings":  conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
        "pending_service": conn.execute("SELECT COUNT(*) FROM bookings WHERE status='pending'").fetchone()[0],
        "low_stock":       conn.execute("SELECT COUNT(*) FROM products WHERE stock < 3").fetchone()[0],
        "total_reviews":   conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],
    }
    conn.close()
    return jsonify(stats)


@app.route("/api/admin/charts", methods=["GET"])
def api_charts():
    conn = get_db()

    # Revenue last 7 days
    revenue_7d = conn.execute("""
        SELECT DATE(created_at) as day, COALESCE(SUM(total),0) as revenue
        FROM orders WHERE status='paid'
          AND created_at >= DATE('now','-6 days')
        GROUP BY day ORDER BY day
    """).fetchall()

    # Top 5 products by quantity sold
    top_products = conn.execute("""
        SELECT p.name, SUM(oi.quantity) as qty_sold
        FROM order_items oi JOIN products p ON oi.product_id=p.id
        GROUP BY p.id ORDER BY qty_sold DESC LIMIT 5
    """).fetchall()

    # Bookings by status
    booking_status = conn.execute("""
        SELECT status, COUNT(*) as count FROM bookings GROUP BY status
    """).fetchall()

    # Revenue by category
    revenue_by_cat = conn.execute("""
        SELECT p.category, COALESCE(SUM(oi.quantity*oi.unit_price),0) as revenue
        FROM order_items oi JOIN products p ON oi.product_id=p.id
        GROUP BY p.category
    """).fetchall()

    conn.close()
    return jsonify({
        "revenue_7d":       [dict(r) for r in revenue_7d],
        "top_products":     [dict(r) for r in top_products],
        "booking_status":   [dict(r) for r in booking_status],
        "revenue_by_cat":   [dict(r) for r in revenue_by_cat],
    })


# ─────────────────────────────────────────────
# WHATSAPP HELPER
# ─────────────────────────────────────────────

def _send_whatsapp(phone, message):
    """Send WhatsApp via Twilio. Silently skips if not configured."""
    if not TWILIO_SID or not TWILIO_TOKEN or TWILIO_SID == "":
        print(f"[WhatsApp skipped — Twilio not configured] To: {phone}\n{message}")
        return
    try:
        from twilio.rest import Client
        client = Client(TWILIO_SID, TWILIO_TOKEN)
        # Normalise phone to international format
        to_num = phone.strip().replace(" ","")
        if not to_num.startswith("+"):
            to_num = "+91" + to_num.lstrip("0")
        client.messages.create(
            from_=TWILIO_FROM,
            to=f"whatsapp:{to_num}",
            body=message
        )
        print(f"[WhatsApp sent] To: {to_num}")
    except Exception as e:
        print(f"[WhatsApp error] {e}")




# ─────────────────────────────────────────────
# ADMIN — FEATURED & DISCOUNT
# ─────────────────────────────────────────────

@app.route("/api/products/<int:pid>/feature", methods=["PATCH"])
def api_toggle_feature(pid):
    data = request.get_json()
    conn = get_db()
    conn.execute("UPDATE products SET featured=? WHERE id=?", (1 if data.get("featured") else 0, pid))
    conn.commit(); conn.close()
    return jsonify({"success": True})


@app.route("/api/products/<int:pid>/discount", methods=["PATCH"])
def api_set_discount(pid):
    data = request.get_json()
    pct = float(data.get("discount_pct", 0))
    if not 0 <= pct <= 90:
        return jsonify({"error": "Discount must be 0–90%"}), 400
    conn = get_db()
    conn.execute("UPDATE products SET discount_pct=? WHERE id=?", (pct, pid))
    conn.commit(); conn.close()
    return jsonify({"success": True})


# ─────────────────────────────────────────────
# EXPORT TO EXCEL
# ─────────────────────────────────────────────

@app.route("/api/export/orders", methods=["GET"])
def export_orders():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        return jsonify({"error": "openpyxl not installed. Run: pip install openpyxl"}), 500

    conn = get_db()
    orders = conn.execute("SELECT * FROM orders ORDER BY created_at DESC").fetchall()
    conn.close()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Orders"

    header_fill = PatternFill("solid", fgColor="2C2C2A")
    header_font = Font(color="FFFFFF", bold=True)
    headers = ["Order #", "Customer", "Contact", "Address", "Payment", "Subtotal", "Discount", "Total", "Status", "Date"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill; cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
        ws.column_dimensions[cell.column_letter].width = 16

    for row_i, o in enumerate(orders, 2):
        ws.append([o["id"], o["customer_name"], o["contact"], o["address"] or "",
                   o["payment_method"], o["subtotal"], o["discount"], o["total"],
                   o["status"], (o["created_at"] or "")[:10]])
        if o["status"] == "paid":
            for col in range(1, 11):
                ws.cell(row=row_i, column=col).fill = PatternFill("solid", fgColor="DCFCE7")

    buf = io.BytesIO()
    wb.save(buf); buf.seek(0)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name="A1CycleMart_Orders.xlsx")


@app.route("/api/export/bookings", methods=["GET"])
def export_bookings():
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        return jsonify({"error": "openpyxl not installed. Run: pip install openpyxl"}), 500

    conn = get_db()
    rows = conn.execute("""
        SELECT b.*, s.name as service_name, s.price as service_price
        FROM bookings b JOIN services s ON b.service_id=s.id
        ORDER BY b.created_at DESC
    """).fetchall()
    conn.close()

    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Bookings"
    header_fill = PatternFill("solid", fgColor="2C2C2A")
    header_font = Font(color="FFFFFF", bold=True)
    headers = ["Booking #", "Customer", "Phone", "Service", "Price", "Cycle Model", "Date", "Status", "Notes"]
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill; cell.font = header_font
        ws.column_dimensions[cell.column_letter].width = 16

    for o in rows:
        ws.append([o["id"], o["customer_name"], o["phone"], o["service_name"],
                   o["service_price"], o["cycle_model"] or "", o["booking_date"],
                   o["status"], o["notes"] or ""])

    buf = io.BytesIO()
    wb.save(buf); buf.seek(0)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name="A1CycleMart_Bookings.xlsx")

# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    print("🚲 A-1 Cycle Mart running at http://localhost:5000")
    app.run(debug=True, port=5000)