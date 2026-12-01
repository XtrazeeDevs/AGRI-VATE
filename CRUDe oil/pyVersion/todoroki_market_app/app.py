import os
import sqlite3
import uuid
from functools import wraps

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
app.secret_key = os.environ.get("AGRIVATE_SECRET", "change-this-secret-key")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
CATEGORIES = ["Crops", "Livestock", "Seeds", "Farm Tools", "Fertilizer & Supplies", "Other"]
ORDER_ITEM_STATUSES = ["Processing", "On the way", "Completed", "Cancelled"]


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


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
            FOREIGN KEY(seller_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyer_id INTEGER NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'Processing',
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
        """)

        # Safe upgrades for databases created by earlier AGRIVATE versions.
        columns = {row[1] for row in con.execute("PRAGMA table_info(order_items)").fetchall()}
        if "seller_id" not in columns:
            con.execute("ALTER TABLE order_items ADD COLUMN seller_id INTEGER")
            con.execute("""
                UPDATE order_items
                SET seller_id = (
                    SELECT seller_id FROM products WHERE products.id = order_items.product_id
                )
                WHERE seller_id IS NULL
            """)
        if "status" not in columns:
            con.execute("ALTER TABLE order_items ADD COLUMN status TEXT NOT NULL DEFAULT 'Processing'")


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    with db() as con:
        return con.execute(
            "SELECT id, name, email FROM users WHERE id=?", (uid,)
        ).fetchone()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in first.", "error")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def get_cart():
    return session.get("cart", {})


def cart_details():
    cart = get_cart()
    if not cart:
        return [], 0

    ids = [int(i) for i in cart.keys()]
    marks = ",".join("?" for _ in ids)

    with db() as con:
        rows = con.execute(
            f"SELECT * FROM products WHERE id IN ({marks})", ids
        ).fetchall()

    items = []
    total = 0
    for product in rows:
        qty = int(cart.get(str(product["id"]), 0))
        if qty > 0:
            line = product["price"] * qty
            items.append({"product": product, "qty": qty, "line": line})
            total += line
    return items, total


@app.context_processor
def inject_globals():
    return {
        "user": current_user(),
        "cart_count": sum(int(v) for v in get_cart().values()),
        "categories": CATEGORIES,
    }


@app.route("/")
def shop():
    q = request.args.get("q", "").strip()
    cat = request.args.get("cat", "").strip()

    sql = """
        SELECT p.*, u.name AS seller
        FROM products p
        JOIN users u ON u.id = p.seller_id
        WHERE p.stock > 0
    """
    args = []
    if q:
        sql += " AND (p.name LIKE ? OR p.description LIKE ?)"
        args.extend([f"%{q}%", f"%{q}%"])
    if cat in CATEGORIES:
        sql += " AND p.category=?"
        args.append(cat)
    sql += " ORDER BY p.created_at DESC"

    with db() as con:
        products = con.execute(sql, args).fetchall()
    return render_template("shop.html", title="Shop", products=products, q=q)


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
                    con.execute(
                        "INSERT INTO users(name,email,password) VALUES(?,?,?)",
                        (name, email, generate_password_hash(password)),
                    )
                flash("Account created. You can now log in.")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That email is already registered.", "error")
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
            if not next_url.startswith("/") or next_url.startswith("//"):
                next_url = url_for("shop")
            session.clear()
            session["user_id"] = user["id"]
            session["cart"] = {}
            return redirect(next_url)
        flash("Invalid email or password.", "error")
    return render_template("login.html", title="Login")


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
                con.execute(
                    """INSERT INTO products
                    (seller_id,name,category,price,stock,description,photo)
                    VALUES(?,?,?,?,?,?,?)""",
                    (session["user_id"], name, category, price, stock, description, filename),
                )
            flash("Your product has been published.")
            return redirect(url_for("sell"))

    with db() as con:
        listings = con.execute(
            "SELECT * FROM products WHERE seller_id=? ORDER BY id DESC",
            (session["user_id"],),
        ).fetchall()
    return render_template("sell.html", title="Sell", listings=listings)


@app.route("/product/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    with db() as con:
        product = con.execute(
            "SELECT * FROM products WHERE id=? AND seller_id=?",
            (product_id, session["user_id"]),
        ).fetchone()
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
            new_photo = product["photo"]
            old_photo = product["photo"]
            if remove_photo:
                new_photo = ""
            if photo and photo.filename:
                ext = secure_filename(photo.filename).rsplit(".", 1)[1].lower()
                new_photo = uuid.uuid4().hex + "." + ext
                photo.save(os.path.join(UPLOAD_DIR, new_photo))

            with db() as con:
                con.execute(
                    """UPDATE products
                    SET name=?, category=?, price=?, stock=?, description=?, photo=?
                    WHERE id=? AND seller_id=?""",
                    (name, category, price, stock, description, new_photo,
                     product_id, session["user_id"]),
                )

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
        product = con.execute(
            "SELECT * FROM products WHERE id=? AND seller_id=?",
            (product_id, session["user_id"]),
        ).fetchone()
        if not product:
            abort(404)

        # Keep products that already appear in an order so historical orders remain valid.
        ordered = con.execute(
            "SELECT COUNT(*) AS n FROM order_items WHERE product_id=?", (product_id,)
        ).fetchone()["n"]
        if ordered:
            flash("This listing cannot be deleted because it already has an order. You can edit its stock to 0 instead.", "error")
            return redirect(url_for("sell"))

        con.execute("DELETE FROM products WHERE id=? AND seller_id=?", (product_id, session["user_id"]))

    if product["photo"]:
        path = os.path.join(UPLOAD_DIR, product["photo"])
        if os.path.exists(path):
            os.remove(path)
    cart = get_cart()
    cart.pop(str(product_id), None)
    session["cart"] = cart
    flash("Listing deleted.")
    return redirect(url_for("sell"))


@app.route("/cart/add/<int:product_id>", methods=["POST"])
@login_required
def add_cart(product_id):
    with db() as con:
        product = con.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not product or product["stock"] <= 0:
        flash("This product is unavailable.", "error")
        return redirect(url_for("shop"))
    cart = get_cart()
    key = str(product_id)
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
    try:
        qty = int(request.form.get("qty", "0"))
    except ValueError:
        qty = 0
    with db() as con:
        product = con.execute("SELECT stock FROM products WHERE id=?", (product_id,)).fetchone()
    cart = get_cart()
    if product and qty > 0:
        cart[str(product_id)] = min(qty, product["stock"])
    else:
        cart.pop(str(product_id), None)
    session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/cart/remove/<int:product_id>", methods=["POST"])
@login_required
def remove_cart(product_id):
    cart = get_cart()
    cart.pop(str(product_id), None)
    session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["POST"])
@login_required
def checkout():
    items, total = cart_details()
    if not items:
        flash("Your cart is empty.", "error")
        return redirect(url_for("cart"))
    try:
        with db() as con:
            for item in items:
                current = con.execute("SELECT stock FROM products WHERE id=?", (item["product"]["id"],)).fetchone()
                if not current or current["stock"] < item["qty"]:
                    raise ValueError(f"Not enough stock for {item['product']['name']}.")

            cur = con.execute("INSERT INTO orders(buyer_id,total) VALUES(?,?)", (session["user_id"], total))
            order_id = cur.lastrowid
            for item in items:
                product = item["product"]
                con.execute(
                    """INSERT INTO order_items
                    (order_id,product_id,seller_id,product_name,price,quantity,status)
                    VALUES(?,?,?,?,?,?,?)""",
                    (order_id, product["id"], product["seller_id"], product["name"],
                     product["price"], item["qty"], "Processing"),
                )
                con.execute("UPDATE products SET stock=stock-? WHERE id=?", (item["qty"], product["id"]))
        session["cart"] = {}
        flash(f"Order #{order_id} placed successfully.")
        return redirect(url_for("orders"))
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("cart"))


@app.route("/orders")
@login_required
def orders():
    with db() as con:
        rows = con.execute("SELECT * FROM orders WHERE buyer_id=? ORDER BY id DESC", (session["user_id"],)).fetchall()
        details = {
            order["id"]: con.execute(
                "SELECT * FROM order_items WHERE order_id=? ORDER BY id", (order["id"],)
            ).fetchall() for order in rows
        }
    return render_template("orders.html", title="Orders", orders=rows, details=details)


@app.route("/seller/orders")
@login_required
def seller_orders():
    with db() as con:
        rows = con.execute("""
            SELECT oi.*, o.created_at, o.buyer_id, u.name AS buyer_name, u.email AS buyer_email
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            JOIN users u ON u.id = o.buyer_id
            WHERE oi.seller_id=?
            ORDER BY oi.id DESC
        """, (session["user_id"],)).fetchall()
    return render_template("seller_orders.html", title="Seller Orders", seller_orders=rows)


@app.route("/seller/order-item/<int:item_id>/status", methods=["POST"])
@login_required
def update_seller_order_status(item_id):
    new_status = request.form.get("status", "").strip()
    if new_status not in {"Processing", "On the way", "Completed", "Cancelled"}:
        flash("Invalid order status.", "error")
        return redirect(url_for("seller_orders"))

    with db() as con:
        item = con.execute(
            "SELECT id, order_id FROM order_items WHERE id=? AND seller_id=?",
            (item_id, session["user_id"]),
        ).fetchone()
        if not item:
            abort(404)
        con.execute("UPDATE order_items SET status=? WHERE id=? AND seller_id=?", (new_status, item_id, session["user_id"]))

        # Overall order status is derived from seller item statuses.
        statuses = [r["status"] for r in con.execute("SELECT status FROM order_items WHERE order_id=?", (item["order_id"],)).fetchall()]
        if statuses and all(s == "Completed" for s in statuses):
            order_status = "Completed"
        elif any(s == "On the way" for s in statuses):
            order_status = "On the way"
        elif statuses and all(s == "Cancelled" for s in statuses):
            order_status = "Cancelled"
        else:
            order_status = "Processing"
        con.execute("UPDATE orders SET status=? WHERE id=?", (order_status, item["order_id"]))

    flash("Order item status updated.")
    return redirect(url_for("seller_orders"))


@app.errorhandler(413)
def too_large(_):
    flash("The uploaded photo is too large. Maximum size is 5 MB.", "error")
    return redirect(request.referrer or url_for("sell"))


if __name__ == "__main__":
    init_db()
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    print(f"AGRIVATE (this PC): http://127.0.0.1:{port}")
    print("For phones on the same Wi-Fi, open http://YOUR-PC-IP:" + str(port))
    app.run(host=host, port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
