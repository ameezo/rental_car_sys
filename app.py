import os
import secrets
import time
from contextlib import closing, contextmanager
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps

import click
import psycopg2
import psycopg2.extras
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ["SECRET_KEY"],
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SECURE_COOKIES", "false").lower() == "true",
)
DATABASE_URL = os.getenv("DATABASE_URL", "")


@app.template_global()
def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


@app.before_request
def protect_forms():
    if request.method == "POST":
        token = request.form.get("csrf_token", "")
        if not token.isascii() or not token or not secrets.compare_digest(token, session.get("csrf_token", "")):
            abort(400, "This form expired. Reload the page and try again.")


def connect_db():
    """Use DATABASE_URL if supplied, otherwise use the PostgreSQL PG* settings."""
    return psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)


@contextmanager
def transaction():
    with closing(connect_db()) as connection:
        with connection, connection.cursor() as cursor:
            yield cursor


def execute(query, params=None, *, fetchone=False, fetchall=False):
    with transaction() as cursor:
        cursor.execute(query, params)
        if fetchone:
            return cursor.fetchone()
        if fetchall:
            return cursor.fetchall()


def log_action(cursor, action, details=""):
    cursor.execute(
        "INSERT INTO audit_logs (actor_id, action, details) VALUES (%s, %s, %s)",
        (session["user_id"], action, details),
    )


def initialize_database():
    schema = """
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        full_name VARCHAR(120) NOT NULL,
        email VARCHAR(160) UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role VARCHAR(20) NOT NULL DEFAULT 'customer',
        status VARCHAR(20) NOT NULL DEFAULT 'active',
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS cars (
        id SERIAL PRIMARY KEY,
        make VARCHAR(80) NOT NULL,
        model VARCHAR(80) NOT NULL,
        year INTEGER NOT NULL,
        category VARCHAR(40) NOT NULL,
        daily_rate NUMERIC(10, 2) NOT NULL,
        location VARCHAR(80) NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'available',
        image_color VARCHAR(20) NOT NULL DEFAULT 'blue'
    );

    CREATE TABLE IF NOT EXISTS bookings (
        id SERIAL PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id),
        car_id INTEGER NOT NULL REFERENCES cars(id),
        start_date DATE NOT NULL,
        end_date DATE NOT NULL,
        total_amount NUMERIC(10, 2) NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'active',
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CHECK (end_date >= start_date)
    );

    CREATE TABLE IF NOT EXISTS payments (
        id SERIAL PRIMARY KEY,
        booking_id INTEGER NOT NULL REFERENCES bookings(id),
        amount NUMERIC(10, 2) NOT NULL,
        method VARCHAR(30) NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'paid',
        paid_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id SERIAL PRIMARY KEY,
        actor_id INTEGER REFERENCES users(id),
        action VARCHAR(160) NOT NULL,
        details TEXT,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """
    with transaction() as cursor:
        cursor.execute("SELECT to_regclass('public.cars') IS NULL AS first_run")
        first_run = cursor.fetchone()["first_run"]
        cursor.execute(schema)
        seed_users(cursor)
        if first_run:
            seed_cars(cursor)


def seed_users(cursor):
    accounts = (("ADMIN", "admin"), ("CUSTOMER1", "customer"), ("CUSTOMER2", "customer"))
    emails = set()
    for prefix, role in accounts:
        full_name = os.environ[f"{prefix}_NAME"].strip()
        email = os.environ[f"{prefix}_EMAIL"].strip().lower()
        password = os.environ[f"{prefix}_PASSWORD"]
        if not full_name or "@" not in email or email in emails or not password:
            raise ValueError(f"Check {prefix} settings in .env. Each account needs a unique email.")
        emails.add(email)
        cursor.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (email) DO NOTHING
            """,
            (full_name, email, generate_password_hash(password), role),
        )


def seed_cars(cursor):
    cars = [
        ("Toyota", "Corolla", 2024, "Economy", 28, "Amman Downtown", "blue"),
        ("Hyundai", "Tucson", 2023, "SUV", 46, "Amman Airport", "orange"),
        ("Kia", "Sportage", 2024, "SUV", 51, "Irbid Branch", "green"),
        ("Tesla", "Model 3", 2024, "Electric", 75, "Amman Downtown", "purple"),
        ("Honda", "Civic", 2022, "Comfort", 34, "Aqaba Branch", "red"),
    ]
    cursor.executemany(
        """
        INSERT INTO cars (make, model, year, category, daily_rate, location, image_color)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        cars,
    )


@app.cli.command("create-admin")
@click.option("--email", prompt=True)
@click.password_option()
def create_admin(email, password):
    """Create an additional administrator."""
    email = email.strip().lower()
    if "@" not in email or len(email) > 160 or len(password) < 12:
        raise click.ClickException("Enter a valid email and a password of at least 12 characters.")
    try:
        execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'admin')",
            ("System Administrator", email, generate_password_hash(password)),
        )
    except psycopg2.errors.UniqueViolation:
        raise click.ClickException("That address already has an account. Use a different email.") from None
    click.echo("Administrator created.")


def wait_for_database():
    for attempt in range(20):
        try:
            initialize_database()
            return
        except psycopg2.OperationalError:
            if attempt == 19:
                raise
            time.sleep(2)


def current_user():
    if "user_id" not in session:
        return None
    if "user" not in g:
        g.user = execute(
            "SELECT id, full_name, email, role FROM users WHERE id = %s AND status = 'active'",
            (session["user_id"],),
            fetchone=True,
        )
        if not g.user:
            session.clear()
    return g.user


@app.context_processor
def inject_globals():
    return {"current_user": current_user(), "today": date.today()}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "info")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user or user["role"] != "admin":
            flash("Administrator access is required for that page.", "error")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)

    return wrapped


@app.route("/")
def index():
    if current_user():
        return redirect(url_for("dashboard"))
    return render_template("landing.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        user = execute(
            "SELECT id, password_hash FROM users WHERE email = %s AND status = 'active'",
            (email.lower(),),
            fetchone=True,
        )
        if user and not check_password_hash(user["password_hash"], password):
            user = None

        if user:
            session.clear()
            session["user_id"] = user["id"]
            with transaction() as cursor:
                log_action(cursor, "login")
            next_url = request.args.get("next")
            if next_url in {url_for("cars"), url_for("dashboard")}:
                return redirect(next_url)
            return redirect(url_for("dashboard"))

        flash("The email or password was not accepted.", "error")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not 2 <= len(full_name) <= 120 or len(email) > 160 or "@" not in email or len(password) < 8:
            flash("Use a name, a valid email, and a password of at least 8 characters.", "error")
            return render_template("register.html")
        try:
            execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, 'customer')
                """,
                (full_name, email, generate_password_hash(password)),
            )
            flash("Account created. You can now log in.", "success")
            return redirect(url_for("login"))
        except psycopg2.errors.UniqueViolation:
            flash("An account with that email already exists.", "error")
    return render_template("register.html")


@app.post("/logout")
def logout():
    if current_user():
        with transaction() as cursor:
            log_action(cursor, "logout")
    session.clear()
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    user_id = session["user_id"]
    bookings = execute(
        """
        SELECT b.*, c.make, c.model, c.location,
               COALESCE((SELECT SUM(amount) FROM payments
                         WHERE booking_id = b.id AND status = 'paid'), 0) AS paid_amount
        FROM bookings b JOIN cars c ON c.id = b.car_id
        WHERE b.user_id = %s ORDER BY b.created_at DESC
        """,
        (user_id,),
        fetchall=True,
    )
    active_booking = next((booking for booking in bookings if booking["status"] == "active"), None)
    paid_total = sum(booking["paid_amount"] for booking in bookings)
    outstanding = sum(
        max(booking["total_amount"] - booking["paid_amount"], 0)
        for booking in bookings if booking["status"] == "active"
    )
    available_by_city = dict.fromkeys(("Amman", "Irbid", "Aqaba"), 0)
    locations = execute(
        "SELECT location, COUNT(*) AS n FROM cars WHERE status = 'available' GROUP BY location ORDER BY location",
        fetchall=True,
    )
    for row in locations:
        location = row["location"]
        city = location.split(maxsplit=1)[0].title()
        key = city if city in ("Amman", "Irbid", "Aqaba") else location
        available_by_city[key] = available_by_city.get(key, 0) + row["n"]
    return render_template(
        "dashboard.html",
        bookings=bookings,
        active_booking=active_booking,
        paid_total=paid_total,
        outstanding=outstanding,
        available_by_city=available_by_city,
    )


@app.route("/cars")
@login_required
def cars():
    category = request.args.get("category", "all")
    if category == "all":
        available_cars = execute("SELECT * FROM cars ORDER BY status, id", fetchall=True)
    else:
        available_cars = execute(
            "SELECT * FROM cars WHERE category = %s ORDER BY status, id",
            (category,),
            fetchall=True,
        )
    categories = execute("SELECT DISTINCT category FROM cars ORDER BY category", fetchall=True)
    return render_template("cars.html", cars=available_cars, categories=categories, selected_category=category)


@app.route("/cars/<int:car_id>/book", methods=["GET", "POST"])
@login_required
def book_car(car_id):
    car = execute("SELECT * FROM cars WHERE id = %s", (car_id,), fetchone=True)
    if not car:
        flash("That vehicle could not be found.", "error")
        return redirect(url_for("cars"))
    if request.method == "POST":
        try:
            start_date = date.fromisoformat(request.form.get("start_date", ""))
            end_date = date.fromisoformat(request.form.get("end_date", ""))
        except ValueError:
            flash("Choose valid start and end dates.", "error")
            return render_template("book.html", car=car)
        if start_date < date.today() or end_date < start_date:
            flash("The rental dates are not valid.", "error")
            return render_template("book.html", car=car)
        days = (end_date - start_date).days + 1
        total = days * car["daily_rate"]
        if total > Decimal("99999999.99"):
            flash("The rental total is too high. Choose a shorter period.", "error")
            return render_template("book.html", car=car)
        with transaction() as cursor:
            # A competing reservation or maintenance change can win after the form loads.
            cursor.execute(
                "UPDATE cars SET status = 'reserved' WHERE id = %s AND status = 'available'",
                (car_id,),
            )
            if not cursor.rowcount:
                flash("That vehicle is no longer available.", "error")
                return redirect(url_for("cars"))
            cursor.execute(
                """
                INSERT INTO bookings (user_id, car_id, start_date, end_date, total_amount)
                VALUES (%s, %s, %s, %s, %s) RETURNING id
                """,
                (session["user_id"], car_id, start_date, end_date, total),
            )
            booking_id = cursor.fetchone()["id"]
            log_action(cursor, "create_booking", f"Booking #{booking_id} · Car #{car_id}")
        flash("Booking created. You can complete its payment from the dashboard.", "success")
        return redirect(url_for("dashboard"))
    return render_template("book.html", car=car)


@app.post("/bookings/<int:booking_id>/cancel")
@login_required
def cancel_booking(booking_id):
    with transaction() as cursor:
        cursor.execute(
            """
            UPDATE bookings SET status = 'cancelled'
            WHERE id = %s AND user_id = %s AND status = 'active' RETURNING car_id
            """,
            (booking_id, session["user_id"]),
        )
        booking = cursor.fetchone()
        if not booking:
            flash("That booking is not available for cancellation.", "error")
            return redirect(url_for("dashboard"))
        cursor.execute("UPDATE cars SET status = 'available' WHERE id = %s", (booking["car_id"],))
        log_action(cursor, "cancel_booking", f"Booking #{booking_id}")
    flash("Booking cancelled and the vehicle is available again.", "success")
    return redirect(url_for("dashboard"))


@app.route("/payments/<int:booking_id>", methods=["GET", "POST"])
@login_required
def payment(booking_id):
    with transaction() as cursor:
        # Serialize payments and cancellations for the same booking before checking the balance.
        cursor.execute(
            """
            SELECT b.*, c.make, c.model FROM bookings b JOIN cars c ON c.id = b.car_id
            WHERE b.id = %s AND b.user_id = %s AND b.status = 'active'
            FOR UPDATE OF b
            """,
            (booking_id, session["user_id"]),
        )
        booking = cursor.fetchone()
        if not booking:
            flash("Active booking not found.", "error")
            return redirect(url_for("dashboard"))
        cursor.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM payments WHERE booking_id = %s AND status = 'paid'",
            (booking_id,),
        )
        remaining = max(booking["total_amount"] - cursor.fetchone()["total"], 0)
        if request.method == "POST" and remaining > 0:
            method = request.form.get("method")
            if method not in {"card", "cash", "wallet"}:
                flash("Choose a payment method.", "error")
                return redirect(url_for("payment", booking_id=booking_id))
            cursor.execute(
                "INSERT INTO payments (booking_id, amount, method) VALUES (%s, %s, %s)",
                (booking_id, remaining, method),
            )
            log_action(cursor, "record_payment", f"Booking #{booking_id} · {remaining:.2f} JD")
            flash("Payment recorded in the demo ledger.", "success")
            return redirect(url_for("dashboard"))
    return render_template("payment.html", booking=booking, remaining=remaining)


@app.route("/admin")
@admin_required
def admin_dashboard():
    stats = {
        "users": execute("SELECT COUNT(*) AS count FROM users", fetchone=True)["count"],
        "cars": execute("SELECT COUNT(*) AS count FROM cars", fetchone=True)["count"],
        "active_bookings": execute("SELECT COUNT(*) AS count FROM bookings WHERE status = 'active'", fetchone=True)["count"],
        "revenue": execute("SELECT COALESCE(SUM(amount), 0) AS total FROM payments WHERE status = 'paid'", fetchone=True)["total"],
    }
    recent_bookings = execute(
        """
        SELECT b.*, u.full_name, c.make, c.model
        FROM bookings b JOIN users u ON u.id = b.user_id JOIN cars c ON c.id = b.car_id
        ORDER BY b.created_at DESC LIMIT 8
        """,
        fetchall=True,
    )
    return render_template("admin/dashboard.html", stats=stats, recent_bookings=recent_bookings)


@app.get("/admin/logs")
@admin_required
def admin_logs():
    logs = execute(
        """
        SELECT l.created_at, l.action, l.details, u.full_name, l.actor_id
        FROM audit_logs l LEFT JOIN users u ON u.id = l.actor_id
        ORDER BY l.id DESC LIMIT 100
        """,
        fetchall=True,
    )
    return render_template("admin/logs.html", logs=logs)


@app.route("/admin/users")
@admin_required
def admin_users():
    users = execute("SELECT id, full_name, email, role, status, created_at FROM users ORDER BY created_at DESC", fetchall=True)
    return render_template("admin/users.html", users=users)


@app.post("/admin/users/<int:user_id>/toggle")
@admin_required
def admin_toggle_user(user_id):
    if user_id == session["user_id"]:
        flash("You cannot deactivate your own admin account.", "error")
        return redirect(url_for("admin_users"))
    with transaction() as cursor:
        cursor.execute(
            "UPDATE users SET status = CASE WHEN status = 'active' THEN 'suspended' ELSE 'active' END WHERE id = %s RETURNING status",
            (user_id,),
        )
        updated = cursor.fetchone()
        if updated:
            log_action(cursor, "toggle_user_status", f"User #{user_id} · {updated['status']}")
    return redirect(url_for("admin_users"))


@app.post("/admin/users/<int:user_id>/role")
@admin_required
def admin_toggle_role(user_id):
    if user_id == session["user_id"]:
        flash("You cannot change your own administrator role.", "error")
        return redirect(url_for("admin_users"))
    with transaction() as cursor:
        cursor.execute(
            "UPDATE users SET role = CASE WHEN role = 'admin' THEN 'customer' ELSE 'admin' END WHERE id = %s RETURNING role",
            (user_id,),
        )
        updated = cursor.fetchone()
        if updated:
            log_action(cursor, "toggle_user_role", f"User #{user_id} · {updated['role']}")
    return redirect(url_for("admin_users"))


@app.route("/admin/cars")
@admin_required
def admin_cars():
    all_cars = execute("SELECT * FROM cars ORDER BY id", fetchall=True)
    return render_template("admin/cars.html", cars=all_cars)


@app.post("/admin/cars/<int:car_id>/toggle")
@admin_required
def admin_toggle_car(car_id):
    with transaction() as cursor:
        cursor.execute(
            """
            UPDATE cars SET status = CASE WHEN status = 'maintenance' THEN 'available' ELSE 'maintenance' END
            WHERE id = %s AND status IN ('available', 'maintenance') RETURNING status
            """,
            (car_id,),
        )
        updated = cursor.fetchone()
        if updated:
            log_action(cursor, "toggle_car_status", f"Car #{car_id} · {updated['status']}")
    if not updated:
        flash("Only available cars can enter maintenance. Check the fleet status.", "error")
    return redirect(url_for("admin_cars"))


@app.post("/admin/cars/add")
@admin_required
def admin_add_car():
    fields = {
        "make": request.form.get("make", "").strip(),
        "model": request.form.get("model", "").strip(),
        "category": request.form.get("category", "").strip(),
        "location": request.form.get("location", "").strip(),
        "image_color": request.form.get("image_color", "blue").strip(),
    }
    try:
        year = int(request.form.get("year", "0"))
        daily_rate = Decimal(request.form.get("daily_rate", "0"))
    except (ValueError, InvalidOperation):
        year, daily_rate = 0, Decimal(0)
    if (
        not all(fields.values()) or any(len(value) > 80 for value in fields.values())
        or len(fields["category"]) > 40 or fields["image_color"] not in {"blue", "orange", "green", "purple", "red"}
        or not 2000 <= year <= 9999 or not daily_rate.is_finite()
        or not 1 <= daily_rate <= Decimal("99999999.99") or daily_rate != round(daily_rate, 2)
    ):
        flash("Complete every vehicle field with a valid year and daily rate.", "error")
        return redirect(url_for("admin_cars"))
    with transaction() as cursor:
        cursor.execute(
            """
            INSERT INTO cars (make, model, year, category, daily_rate, location, image_color)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id
            """,
            (fields["make"], fields["model"], year, fields["category"], daily_rate, fields["location"], fields["image_color"]),
        )
        car_id = cursor.fetchone()["id"]
        log_action(cursor, "add_car", f"Car #{car_id} · {fields['make']} {fields['model']}")
    flash("Vehicle added to the fleet.", "success")
    return redirect(url_for("admin_cars"))


@app.post("/admin/cars/<int:car_id>/delete")
@admin_required
def admin_delete_car(car_id):
    try:
        with transaction() as cursor:
            cursor.execute("DELETE FROM cars WHERE id = %s", (car_id,))
            if not cursor.rowcount:
                flash("Vehicle not found.", "error")
                return redirect(url_for("admin_cars"))
            log_action(cursor, "delete_car", f"Car #{car_id}")
        flash("Vehicle deleted from the fleet.", "success")
    except psycopg2.errors.ForeignKeyViolation:
        flash("This vehicle has booking history and cannot be deleted. Only unreserved cars can enter maintenance.", "error")
    return redirect(url_for("admin_cars"))


if __name__ == "__main__":
    wait_for_database()
    app.run(host="0.0.0.0", port=5001)
