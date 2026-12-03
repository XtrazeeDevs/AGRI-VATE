import os
import sqlite3
import uuid
from functools import wraps
from urllib.parse import urlparse

from flask import (
    Flask, abort, flash, redirect, render_template, request,
    send_from_directory, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "agrivate.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)


def load_secret_key():
    """Use AGRIVATE_SECRET if set; otherwise create a random key once and keep it in secret.key.
    (A fixed, public default key would let strangers forge login cookies once the app is online.)"""
    env_key = os.environ.get("AGRIVATE_SECRET")
    if env_key:
        return env_key
    path = os.path.join(BASE_DIR, "secret.key")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            key = fh.read().strip()
        if key:
            return key
    except OSError:
        pass
    key = uuid.uuid4().hex + uuid.uuid4().hex
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(key)
    except OSError:
        pass
    return key


app.secret_key = load_secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Set AGRIVATE_SECURE_COOKIES=1 when the site is only served over HTTPS.
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("AGRIVATE_SECURE_COOKIES") == "1"
# Behind a tunnel or hosting proxy (Cloudflare, Render, ...), trust its forwarded headers.
if os.environ.get("AGRIVATE_BEHIND_PROXY") == "1":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
CATEGORIES = ["Crops", "Livestock", "Seeds", "Meat", "Animal Produce", "Other"]
REMOVED_CATEGORIES = ("Farm Tools", "Fertilizer & Supplies")
ORDER_ITEM_STATUSES = ["Processing", "On the way", "Completed", "Cancelled"]

# Quick replies are whitelisted on the server; the browser only sends the key.
QUICK_REPLIES = {
    "buyer": [
        ("b_available", "Is this still available?"),
        ("b_where", "Where can we meet up?"),
        ("b_when", "What time works for you?"),
        ("b_otw", "I'm on my way."),
        ("b_arrived", "I've arrived at the meetup spot."),
        ("b_thanks", "Thank you! Received the item."),
    ],
    "seller": [
        ("s_available", "Yes, it's still available."),
        ("s_soldout", "Sorry, this item is sold out."),
        ("s_where", "Let's meet at a public place. Where is good for you?"),
        ("s_ready", "Your order is ready for meetup."),
        ("s_otw", "I'm on my way."),
        ("s_thanks", "Thanks for buying!"),
    ],
}


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def add_column_if_missing(con, table, column, definition):
    columns = {row[1] for row in con.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seller_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL,
            description TEXT DEFAULT '',
            photo TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(seller_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyer_id INTEGER NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'Processing',
            fulfillment_method TEXT NOT NULL DEFAULT 'Meetup',
            delivery_address TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(buyer_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            seller_id INTEGER,
            product_name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Processing',
            FOREIGN KEY(order_id) REFERENCES orders(id),
            FOREIGN KEY(product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyer_id INTEGER NOT NULL,
            seller_id INTEGER NOT NULL,
            product_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(buyer_id, seller_id),
            FOREIGN KEY(buyer_id) REFERENCES users(id),
            FOREIGN KEY(seller_id) REFERENCES users(id),
            FOREIGN KEY(product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            read_at TEXT,
            kind TEXT NOT NULL DEFAULT 'text',
            order_id INTEGER,
            deleted_at TEXT,
            FOREIGN KEY(conversation_id) REFERENCES conversations(id),
            FOREIGN KEY(sender_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            link TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        """)

        add_column_if_missing(con, "products", "updated_at", "TEXT")
        # Retired categories: move those listings to "Other" so they stay visible and editable.
        con.execute("UPDATE products SET category='Other' WHERE category IN (?,?)", REMOVED_CATEGORIES)
        con.execute("UPDATE products SET updated_at=created_at WHERE updated_at IS NULL")
        add_column_if_missing(con, "order_items", "seller_id", "INTEGER")
        add_column_if_missing(con, "order_items", "status", "TEXT NOT NULL DEFAULT 'Processing'")
        add_column_if_missing(con, "orders", "fulfillment_method", "TEXT NOT NULL DEFAULT 'Meetup'")
        add_column_if_missing(con, "orders", "delivery_address", "TEXT DEFAULT ''")
        add_column_if_missing(con, "messages", "kind", "TEXT NOT NULL DEFAULT 'text'")
        add_column_if_missing(con, "messages", "order_id", "INTEGER")
        add_column_if_missing(con, "messages", "deleted_at", "TEXT")

        con.execute("""
            UPDATE order_items
            SET seller_id = (
                SELECT seller_id FROM products WHERE products.id = order_items.product_id
            )
            WHERE seller_id IS NULL
        """)


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    with db() as con:
        return con.execute("SELECT id, name, email FROM users WHERE id=?", (uid,)).fetchone()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in first.", "error")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_cart():
    return session.get("cart", {})


def cart_details():
    cart = get_cart()
    if not cart:
        return [], 0
    ids = [int(i) for i in cart.keys()]
    marks = ",".join("?" for _ in ids)
    with db() as con:
        rows = con.execute(f"SELECT * FROM products WHERE id IN ({marks})", ids).fetchall()
    items = []
    total = 0
    for product in rows:
        qty = int(cart.get(str(product["id"]), 0))
        if qty > 0:
            available = product["stock"]
            line = product["price"] * qty
            items.append({"product": product, "qty": qty, "line": line, "available": available, "insufficient": available < qty, "is_owner": product["seller_id"] == session.get("user_id")})
            total += line
    return items, total


def create_notification(user_id, kind, title, body, link):
    with db() as con:
        con.execute(
            "INSERT INTO notifications(user_id,kind,title,body,link) VALUES(?,?,?,?,?)",
            (user_id, kind, title, body, link),
        )


def unread_notification_count(user_id):
    if not user_id:
        return 0
    with db() as con:
        return con.execute("SELECT COUNT(*) AS n FROM notifications WHERE user_id=? AND is_read=0", (user_id,)).fetchone()["n"]


def get_or_create_conversation(buyer_id, seller_id, product_id=None):
    if buyer_id == seller_id:
        return None
    with db() as con:
        # Reuse an existing thread between the two people, whichever of them started it.
        row = con.execute(
            "SELECT * FROM conversations WHERE (buyer_id=? AND seller_id=?) OR (buyer_id=? AND seller_id=?) ORDER BY id LIMIT 1",
            (buyer_id, seller_id, seller_id, buyer_id),
        ).fetchone()
        if row:
            if product_id and not row["product_id"]:
                con.execute("UPDATE conversations SET product_id=? WHERE id=?", (product_id, row["id"]))
            return row["id"]
        cur = con.execute(
            "INSERT INTO conversations(buyer_id,seller_id,product_id) VALUES(?,?,?)",
            (buyer_id, seller_id, product_id),
        )
        return cur.lastrowid


def chat_role(con, conversation, uid):
    """Return 'buyer' or 'seller' for this person in this chat.
    The latest order card in the thread decides; otherwise whoever started the chat is the buyer."""
    row = con.execute(
        "SELECT o.buyer_id FROM messages m JOIN orders o ON o.id=m.order_id "
        "WHERE m.conversation_id=? AND m.kind='order' ORDER BY m.id DESC LIMIT 1",
        (conversation["id"],),
    ).fetchone()
    if row:
        return "buyer" if row["buyer_id"] == uid else "seller"
    return "buyer" if conversation["buyer_id"] == uid else "seller"


def post_message(con, conversation, sender_id, body, kind="text", order_id=None, notify=True):
    con.execute(
        "INSERT INTO messages(conversation_id,sender_id,body,kind,order_id) VALUES(?,?,?,?,?)",
        (conversation["id"], sender_id, body, kind, order_id),
    )
    if notify:
        recipient = conversation["seller_id"] if sender_id == conversation["buyer_id"] else conversation["buyer_id"]
        sender = con.execute("SELECT name FROM users WHERE id=?", (sender_id,)).fetchone()["name"]
        con.execute(
            "INSERT INTO notifications(user_id,kind,title,body,link) VALUES(?,?,?,?,?)",
            (recipient, "message", "New message", f"{sender}: {body[:80]}",
             url_for("chat", conversation_id=conversation["id"])),
        )


@app.context_processor
def inject_globals():
    user = current_user()
    return {
        "user": user,
        "cart_count": sum(int(v) for v in get_cart().values()),
        "categories": CATEGORIES,
        "unread_notifications": unread_notification_count(user["id"] if user else None),
    }


@app.route("/")
def shop():
    q = request.args.get("q", "").strip()
    cat = request.args.get("cat", "").strip()
    sql = """
        SELECT p.*, u.name AS seller
        FROM products p JOIN users u ON u.id = p.seller_id
        WHERE 1=1
    """
    args = []
    if q:
        sql += " AND (p.name LIKE ? OR p.description LIKE ?)"
        args.extend([f"%{q}%", f"%{q}%"])
    if cat in CATEGORIES:
        sql += " AND p.category=?"
        args.append(cat)
    sql += " ORDER BY CASE WHEN p.stock > 0 THEN 0 ELSE 1 END, p.created_at DESC"
    with db() as con:
        products = con.execute(sql, args).fetchall()
    return render_template("shop.html", title="Shop", products=products, q=q)


@app.route("/product/<int:product_id>")
def product_detail(product_id):
    with db() as con:
        product = con.execute("""
            SELECT p.*, u.name AS seller
            FROM products p JOIN users u ON u.id=p.seller_id
            WHERE p.id=?
        """, (product_id,)).fetchone()
    if not product:
        abort(404)
    return render_template("product.html", title=product["name"], product=product)


@app.route("/profile/<int:user_id>")
def profile(user_id):
    with db() as con:
        profile_user = con.execute("SELECT id, name FROM users WHERE id=?", (user_id,)).fetchone()
        if not profile_user:
            abort(404)
        listings = con.execute("SELECT * FROM products WHERE seller_id=? ORDER BY id DESC", (user_id,)).fetchall()
    return render_template("profile.html", title=profile_user["name"] + "'s Profile", profile_user=profile_user, listings=listings, is_self=(session.get("user_id") == user_id))


@app.route("/api/notification-count")
@login_required
def notification_count():
    uid = session["user_id"]
    with db() as con:
        unread = con.execute("SELECT COUNT(*) AS n FROM notifications WHERE user_id=? AND is_read=0", (uid,)).fetchone()["n"]
        unread_messages = con.execute("SELECT COUNT(*) AS n FROM messages m JOIN conversations c ON c.id=m.conversation_id WHERE m.sender_id!=? AND m.read_at IS NULL AND m.deleted_at IS NULL AND (c.buyer_id=? OR c.seller_id=?)", (uid, uid, uid)).fetchone()["n"]
    return {"notifications": unread, "messages": unread_messages}


@app.route("/api/activity")
@login_required
def activity_status():
    """Return a compact activity signature for live page refreshes."""
    uid = session["user_id"]
    with db() as con:
        listing = con.execute(
            "SELECT COALESCE(MAX(id),0) AS id, COALESCE(MAX(updated_at),'') AS updated "
            "FROM products"
        ).fetchone()
        message = con.execute(
            "SELECT COALESCE(MAX(m.id),0) AS id, COUNT(m.deleted_at) AS unsent FROM messages m "
            "JOIN conversations c ON c.id=m.conversation_id "
            "WHERE c.buyer_id=? OR c.seller_id=?", (uid, uid)
        ).fetchone()
        notification = con.execute(
            "SELECT COALESCE(MAX(id),0) AS id FROM notifications WHERE user_id=?", (uid,)
        ).fetchone()
    return {"listings": f"{listing['id']}:{listing['updated']}",
            "messages": f"{message['id']}:{message['unsent']}", "notifications": notification["id"]}


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Enter your name and email, and use a password with at least 6 characters.", "error")
        else:
            try:
                with db() as con:
                    cur = con.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)", (name, email, generate_password_hash(password)))
                    new_user_id = cur.lastrowid
                # Log the new account in right away.
                session.clear()
                session["user_id"] = new_user_id
                session["cart"] = {}
                flash(f"Welcome to AGRIVATE, {name}! Your account is ready and you are logged in.")
                return redirect(url_for("shop"))
            except sqlite3.IntegrityError:
                flash("This account is already made. Please log in instead.", "error")
    return render_template("register.html", title="Register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            next_url = request.form.get("next") or request.args.get("next") or url_for("shop")
            parsed = urlparse(next_url)
            if parsed.scheme or parsed.netloc or not next_url.startswith("/"):
                next_url = url_for("shop")
            session.clear()
            session["user_id"] = user["id"]
            session["cart"] = {}
            return redirect(next_url)
        flash("Invalid email or password.", "error")
    return render_template("login.html", title="Login", next=request.args.get("next", ""))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.")
    return redirect(url_for("shop"))


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "Other")
        description = request.form.get("description", "").strip()
        try:
            price = float(request.form.get("price", "0"))
            stock = int(request.form.get("stock", "-1"))
        except ValueError:
            price, stock = 0, -1
        photo = request.files.get("photo")
        if not name or category not in CATEGORIES or price <= 0 or stock < 0:
            flash("Please enter a valid name, category, price, and stock.", "error")
        elif photo and photo.filename and not allowed_file(photo.filename):
            flash("Photo must be JPG, JPEG, PNG, or WEBP.", "error")
        else:
            filename = ""
            if photo and photo.filename:
                ext = secure_filename(photo.filename).rsplit(".", 1)[1].lower()
                filename = uuid.uuid4().hex + "." + ext
                photo.save(os.path.join(UPLOAD_DIR, filename))
            with db() as con:
                cur = con.execute("INSERT INTO products(seller_id,name,category,price,stock,description,photo) VALUES(?,?,?,?,?,?,?)",
                            (session["user_id"], name, category, price, stock, description, filename))
                product_id = cur.lastrowid
                seller_name = con.execute("SELECT name FROM users WHERE id=?", (session["user_id"],)).fetchone()["name"]
                # Notify other registered users that a new listing is available.
                users = con.execute("SELECT id FROM users WHERE id != ?", (session["user_id"],)).fetchall()
                for row in users:
                    con.execute("INSERT INTO notifications(user_id,kind,title,body,link) VALUES(?,?,?,?,?)",
                                (row["id"], "listing", "New listing", f"{seller_name} listed {name}.", url_for("product_detail", product_id=product_id)))
            flash("Your product has been published.")
            return redirect(url_for("sell"))
    with db() as con:
        listings = con.execute("SELECT * FROM products WHERE seller_id=? ORDER BY id DESC", (session["user_id"],)).fetchall()
    return render_template("sell.html", title="Sell", listings=listings)


@app.route("/product/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    with db() as con:
        product = con.execute("SELECT * FROM products WHERE id=? AND seller_id=?", (product_id, session["user_id"])).fetchone()
    if not product:
        abort(404)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "Other")
        description = request.form.get("description", "").strip()
        try:
            price = float(request.form.get("price", "0"))
            stock = int(request.form.get("stock", "-1"))
        except ValueError:
            price, stock = 0, -1
        photo = request.files.get("photo")
        remove_photo = request.form.get("remove_photo") == "1"
        if not name or category not in CATEGORIES or price <= 0 or stock < 0:
            flash("Please enter a valid name, category, price, and stock.", "error")
        elif photo and photo.filename and not allowed_file(photo.filename):
            flash("Photo must be JPG, JPEG, PNG, or WEBP.", "error")
        else:
            new_photo = "" if remove_photo else product["photo"]
            old_photo = product["photo"]
            if photo and photo.filename:
                ext = secure_filename(photo.filename).rsplit(".", 1)[1].lower()
                new_photo = uuid.uuid4().hex + "." + ext
                photo.save(os.path.join(UPLOAD_DIR, new_photo))
            with db() as con:
                con.execute("UPDATE products SET name=?,category=?,price=?,stock=?,description=?,photo=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND seller_id=?",
                            (name, category, price, stock, description, new_photo, product_id, session["user_id"]))
            if old_photo and old_photo != new_photo:
                old_path = os.path.join(UPLOAD_DIR, old_photo)
                if os.path.exists(old_path):
                    os.remove(old_path)
            flash("Listing updated successfully.")
            return redirect(url_for("sell"))
    return render_template("edit_product.html", title="Edit Listing", product=product)


@app.route("/product/<int:product_id>/delete", methods=["POST"])
@login_required
def delete_product(product_id):
    with db() as con:
        product = con.execute("SELECT * FROM products WHERE id=? AND seller_id=?", (product_id, session["user_id"])).fetchone()
        if not product:
            abort(404)
        ordered = con.execute("SELECT COUNT(*) AS n FROM order_items WHERE product_id=?", (product_id,)).fetchone()["n"]
        if ordered:
            flash("This listing cannot be deleted because it already has an order. You can edit its stock to 0 instead.", "error")
            return redirect(url_for("sell"))
        con.execute("DELETE FROM products WHERE id=? AND seller_id=?", (product_id, session["user_id"]))
    if product["photo"]:
        path = os.path.join(UPLOAD_DIR, product["photo"])
        if os.path.exists(path): os.remove(path)
    cart = get_cart(); cart.pop(str(product_id), None); session["cart"] = cart
    flash("Listing deleted.")
    return redirect(url_for("sell"))


@app.route("/cart/add/<int:product_id>", methods=["POST"])
@login_required
def add_cart(product_id):
    with db() as con:
        product = con.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not product:
        flash("Product not found.", "error")
        return redirect(request.referrer or url_for("shop"))
    if product["seller_id"] == session["user_id"]:
        flash("You cannot buy your own listing.", "error")
        return redirect(request.referrer or url_for("shop"))
    if product["stock"] <= 0:
        flash("This product is sold out.", "error")
        return redirect(request.referrer or url_for("shop"))
    cart = get_cart(); key = str(product_id)
    cart[key] = min(int(cart.get(key, 0)) + 1, product["stock"])
    session["cart"] = cart
    flash("Product added to cart.")
    return redirect(request.referrer or url_for("shop"))


@app.route("/cart")
@login_required
def cart():
    items, total = cart_details()
    return render_template("cart.html", title="Cart", items=items, total=total)


@app.route("/cart/update/<int:product_id>", methods=["POST"])
@login_required
def update_cart(product_id):
    try: qty = int(request.form.get("qty", "0"))
    except ValueError: qty = 0
    with db() as con:
        product = con.execute("SELECT stock FROM products WHERE id=?", (product_id,)).fetchone()
    cart = get_cart()
    if product and qty > 0 and product["stock"] > 0:
        cart[str(product_id)] = min(qty, product["stock"])
    else:
        cart.pop(str(product_id), None)
    session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/cart/remove/<int:product_id>", methods=["POST"])
@login_required
def remove_cart(product_id):
    cart = get_cart(); cart.pop(str(product_id), None); session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items, total = cart_details()
    if not items:
        flash("Your cart is empty.", "error")
        return redirect(url_for("cart"))
    if request.method == "GET":
        if any(item["is_owner"] for item in items):
            flash("You cannot buy your own listing. Remove it from your cart first.", "error")
            return redirect(url_for("cart"))
        if any(item["insufficient"] or item["available"] <= 0 for item in items):
            flash("Please remove sold-out items or reduce quantities before checkout.", "error")
            return redirect(url_for("cart"))
        return render_template("checkout.html", title="Checkout", items=items, total=total)

    method = request.form.get("fulfillment_method", "Meetup")
    address = request.form.get("delivery_address", "").strip()
    if method not in {"Meetup", "Delivery"}:
        flash("Choose Meetup or Delivery.", "error")
        return redirect(url_for("checkout"))
    if method == "Delivery" and len(address) < 5:
        flash("Please enter the buyer's delivery location/address.", "error")
        return redirect(url_for("checkout"))
    if method == "Meetup": address = ""

    try:
        with db() as con:
            fresh = []
            for item in items:
                current = con.execute("SELECT * FROM products WHERE id=?", (item["product"]["id"],)).fetchone()
                if not current:
                    raise ValueError(f"Product {item['product']['name']} is no longer available.")
                if current["seller_id"] == session["user_id"]:
                    raise ValueError(f"You cannot buy your own listing: {item['product']['name']}.")
                if current["stock"] < item["qty"]:
                    raise ValueError(f"Not enough stock for {item['product']['name']}.")
                fresh.append(current)

            cur = con.execute("INSERT INTO orders(buyer_id,total,fulfillment_method,delivery_address) VALUES(?,?,?,?)",
                              (session["user_id"], total, method, address))
            order_id = cur.lastrowid
            seller_ids = set()
            for item, product in zip(items, fresh):
                con.execute("INSERT INTO order_items(order_id,product_id,seller_id,product_name,price,quantity,status) VALUES(?,?,?,?,?,?,?)",
                            (order_id, product["id"], product["seller_id"], product["name"], product["price"], item["qty"], "Processing"))
                con.execute("UPDATE products SET stock=stock-? WHERE id=?", (item["qty"], product["id"]))
                seller_ids.add(product["seller_id"])
            for seller_id in seller_ids:
                con.execute("INSERT INTO notifications(user_id,kind,title,body,link) VALUES(?,?,?,?,?)",
                             (seller_id, "order", "New order received", f"Order #{order_id} has a new item for you.", url_for("seller_orders")))
        session["cart"] = {}

        if method == "Meetup":
            with db() as con:
                seller_rows = con.execute("SELECT DISTINCT seller_id FROM order_items WHERE order_id=? ORDER BY seller_id", (order_id,)).fetchall()
                buyer_name = con.execute("SELECT name FROM users WHERE id=?", (session["user_id"],)).fetchone()["name"]
            conversation_ids = []
            for row in seller_rows:
                conversation_id = get_or_create_conversation(session["user_id"], row["seller_id"])
                with db() as con:
                    conversation = con.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
                    # The order card in the chat shows exactly which items this buyer is buying.
                    post_message(con, conversation, session["user_id"], f"Meetup order #{order_id}", kind="order", order_id=order_id, notify=False)
                    con.execute("INSERT INTO notifications(user_id,kind,title,body,link) VALUES(?,?,?,?,?)",
                                (row["seller_id"], "message", "Meetup purchase", f"{buyer_name} placed meetup order #{order_id}. Open chat to arrange the meetup.", url_for("chat", conversation_id=conversation_id)))
                conversation_ids.append(conversation_id)
            if len(conversation_ids) > 1:
                flash(f"Order #{order_id} placed. Your items come from {len(conversation_ids)} sellers, so each has its own chat in Messages.")
            else:
                flash(f"Order #{order_id} placed. Chat with the seller to arrange your meetup.")
            return redirect(url_for("chat", conversation_id=conversation_ids[0]))

        flash(f"Order #{order_id} placed for delivery.")
        return redirect(url_for("orders"))
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("cart"))


@app.route("/orders")
@login_required
def orders():
    with db() as con:
        rows = con.execute("SELECT * FROM orders WHERE buyer_id=? ORDER BY id DESC", (session["user_id"],)).fetchall()
        details = {o["id"]: con.execute("SELECT * FROM order_items WHERE order_id=? ORDER BY id", (o["id"],)).fetchall() for o in rows}
    return render_template("orders.html", title="Purchases", orders=rows, details=details)


@app.route("/seller/orders")
@login_required
def seller_orders():
    with db() as con:
        rows = con.execute("""
            SELECT oi.*, o.created_at, o.buyer_id, o.fulfillment_method, o.delivery_address,
                   u.name AS buyer_name
            FROM order_items oi
            JOIN orders o ON o.id=oi.order_id
            JOIN users u ON u.id=o.buyer_id
            WHERE oi.seller_id=? ORDER BY oi.id DESC
        """, (session["user_id"],)).fetchall()
    return render_template("seller_orders.html", title="Orders", seller_orders=rows)


@app.route("/seller/order-item/<int:item_id>/status", methods=["POST"])
@login_required
def update_seller_order_status(item_id):
    new_status = request.form.get("status", "").strip()
    if new_status not in set(ORDER_ITEM_STATUSES):
        flash("Invalid order status.", "error")
        return redirect(url_for("seller_orders"))
    with db() as con:
        item = con.execute("SELECT id,order_id,buyer_id,product_name FROM order_items WHERE id=? AND seller_id=?", (item_id, session["user_id"])).fetchone()
        if not item: abort(404)
        con.execute("UPDATE order_items SET status=? WHERE id=? AND seller_id=?", (new_status, item_id, session["user_id"]))
        statuses = [r["status"] for r in con.execute("SELECT status FROM order_items WHERE order_id=?", (item["order_id"],)).fetchall()]
        if statuses and all(s == "Completed" for s in statuses): order_status = "Completed"
        elif any(s == "On the way" for s in statuses): order_status = "On the way"
        elif statuses and all(s == "Cancelled" for s in statuses): order_status = "Cancelled"
        else: order_status = "Processing"
        con.execute("UPDATE orders SET status=? WHERE id=?", (order_status, item["order_id"]))
        con.execute("INSERT INTO notifications(user_id,kind,title,body,link) VALUES(?,?,?,?,?)",
                     (item["buyer_id"], "order", "Order status updated", f"{item['product_name']} is now {new_status}.", url_for("orders")))
    flash("Order item status updated.")
    return redirect(url_for("seller_orders"))


@app.route("/chat/start/<int:seller_id>")
@login_required
def start_chat(seller_id):
    if seller_id == session["user_id"]:
        flash("You cannot chat with yourself.", "error")
        return redirect(url_for("shop"))
    with db() as con:
        seller = con.execute("SELECT id FROM users WHERE id=?", (seller_id,)).fetchone()
        if not seller: abort(404)
    conversation_id = get_or_create_conversation(session["user_id"], seller_id, request.args.get("product_id", type=int))
    return redirect(url_for("chat", conversation_id=conversation_id))


@app.route("/chat")
@login_required
def chats():
    uid = session["user_id"]
    with db() as con:
        conversations = con.execute("""
            SELECT c.*, b.name AS buyer_name, s.name AS seller_name,
                   (SELECT CASE WHEN m.deleted_at IS NOT NULL THEN 'Message unsent' WHEN m.kind='order' THEN '🛒 Meetup order' ELSE m.body END FROM messages m WHERE m.conversation_id=c.id ORDER BY m.id DESC LIMIT 1) AS last_message,
                   (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id AND m.sender_id != ? AND m.read_at IS NULL AND m.deleted_at IS NULL) AS unread
            FROM conversations c
            JOIN users b ON b.id=c.buyer_id JOIN users s ON s.id=c.seller_id
            WHERE c.buyer_id=? OR c.seller_id=?
            ORDER BY c.id DESC
        """, (uid, uid, uid)).fetchall()
    return render_template("chats.html", title="Messages", conversations=conversations)


@app.route("/chat/<int:conversation_id>", methods=["GET", "POST"])
@login_required
def chat(conversation_id):
    uid = session["user_id"]
    with db() as con:
        conversation = con.execute("""
            SELECT c.*, b.name AS buyer_name, s.name AS seller_name, p.name AS product_name
            FROM conversations c
            JOIN users b ON b.id=c.buyer_id JOIN users s ON s.id=c.seller_id
            LEFT JOIN products p ON p.id=c.product_id
            WHERE c.id=? AND (c.buyer_id=? OR c.seller_id=?)
        """, (conversation_id, uid, uid)).fetchone()
        if not conversation: abort(404)
        role = chat_role(con, conversation, uid)
        if request.method == "POST":
            body = request.form.get("body", "").strip()[:1000]
            quick_key = request.form.get("quick", "")
            if quick_key:
                body = dict(QUICK_REPLIES[role]).get(quick_key, "")
            if body:
                post_message(con, conversation, uid, body)
            return redirect(url_for("chat", conversation_id=conversation_id))
        con.execute("UPDATE messages SET read_at=CURRENT_TIMESTAMP WHERE conversation_id=? AND sender_id!=? AND read_at IS NULL", (conversation_id, uid))
        messages = con.execute("SELECT m.*, u.name AS sender_name FROM messages m JOIN users u ON u.id=m.sender_id WHERE m.conversation_id=? ORDER BY m.id", (conversation_id,)).fetchall()

        # Build the order cards (item photo, name, quantity, price) for meetup purchases.
        order_cards = {}
        for m in messages:
            if m["kind"] != "order" or not m["order_id"]:
                continue
            order = con.execute("SELECT * FROM orders WHERE id=?", (m["order_id"],)).fetchone()
            if not order:
                continue
            seller_pid = conversation["seller_id"] if order["buyer_id"] == conversation["buyer_id"] else conversation["buyer_id"]
            items = con.execute("""
                SELECT oi.*, p.photo AS photo
                FROM order_items oi LEFT JOIN products p ON p.id=oi.product_id
                WHERE oi.order_id=? AND oi.seller_id=? ORDER BY oi.id
            """, (order["id"], seller_pid)).fetchall()
            order_cards[m["id"]] = {
                "order": order,
                "items": items,
                "subtotal": sum(i["price"] * i["quantity"] for i in items),
                "viewer_is_buyer": order["buyer_id"] == uid,
            }
    return render_template("chat.html", title="Chat", conversation=conversation, messages=messages,
                           order_cards=order_cards, quick_replies=QUICK_REPLIES[role], role=role)


@app.route("/chat/<int:conversation_id>/message/<int:message_id>/unsend", methods=["POST"])
@login_required
def unsend_message(conversation_id, message_id):
    uid = session["user_id"]
    with db() as con:
        conversation = con.execute(
            "SELECT * FROM conversations WHERE id=? AND (buyer_id=? OR seller_id=?)",
            (conversation_id, uid, uid),
        ).fetchone()
        if not conversation: abort(404)
        message = con.execute(
            "SELECT * FROM messages WHERE id=? AND conversation_id=? AND sender_id=?",
            (message_id, conversation_id, uid),
        ).fetchone()
        if not message: abort(404)
        if message["kind"] != "text":
            flash("Order cards cannot be unsent.", "error")
        elif not message["deleted_at"]:
            recipient = conversation["seller_id"] if uid == conversation["buyer_id"] else conversation["buyer_id"]
            sender = con.execute("SELECT name FROM users WHERE id=?", (uid,)).fetchone()["name"]
            # Remove the text itself and the notification preview that quoted it.
            con.execute(
                "DELETE FROM notifications WHERE id=(SELECT MAX(id) FROM notifications WHERE user_id=? AND kind='message' AND body=? AND link=?)",
                (recipient, f"{sender}: {message['body'][:80]}", url_for("chat", conversation_id=conversation_id)),
            )
            con.execute(
                "UPDATE messages SET body='', deleted_at=CURRENT_TIMESTAMP, read_at=COALESCE(read_at, CURRENT_TIMESTAMP) WHERE id=?",
                (message_id,),
            )
    return redirect(url_for("chat", conversation_id=conversation_id))


@app.route("/notifications")
@login_required
def notifications():
    uid = session["user_id"]
    with db() as con:
        rows = con.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100", (uid,)).fetchall()
        con.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (uid,))
    return render_template("notifications.html", title="Notifications", notifications=rows)


@app.errorhandler(413)
def too_large(_):
    flash("The uploaded photo is too large. Maximum size is 5 MB.", "error")
    return redirect(request.referrer or url_for("sell"))


if __name__ == "__main__":
    init_db()
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    print(f"AGRIVATE (this PC only): http://127.0.0.1:{port}")
    print("To use it from phones and other devices, start it with run_pc.py (online mode).")
    app.run(host=host, port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
