import os
import time
from datetime import date
from functools import wraps

import psycopg2
import psycopg2.extras
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "local-development-secret")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://car_rental:car_rental_dev_password@localhost:5432/car_rental",
)
VULNERABLE_LOGIN = os.getenv("VULNERABLE_LOGIN", "true").lower() == "true"


def connect_db():
    """Open one short-lived connection for a request or database operation."""
    return psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)


def execute(query, params=None, *, fetchone=False, fetchall=False, commit=False):
    """Small database helper so the SQL stays visible to students."""
    connection = connect_db()
    try:
        with connection.cursor() as cursor:
            cursor.execute(query, params)
            result = cursor.fetchone() if fetchone else cursor.fetchall() if fetchall else None
        if commit:
            connection.commit()
        return result
    finally:
        connection.close()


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
    connection = connect_db()
    try:
        with connection.cursor() as cursor:
            cursor.execute(schema)
        connection.commit()
    finally:
        connection.close()

    seed_data()


def seed_data():
    users = [
        ("System Administrator", "admin@roadready.local", "Admin123!", "admin"),
        ("Lina Haddad", "lina@example.com", "Customer123!", "customer"),
        ("Omar Saleh", "omar@example.com", "Customer123!", "customer"),
    ]
    for full_name, email, password, role in users:
        execute(
            """
            INSERT INTO users (full_name, email, password_hash, role)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (email) DO NOTHING
            """,
            (full_name, email, generate_password_hash(password), role),
            commit=True,
        )

    cars = [
        ("Toyota", "Corolla", 2024, "Economy", 28, "Amman Downtown", "blue"),
        ("Hyundai", "Tucson", 2023, "SUV", 46, "Amman Airport", "orange"),
        ("Kia", "Sportage", 2024, "SUV", 51, "Irbid Branch", "green"),
        ("Tesla", "Model 3", 2024, "Electric", 75, "Amman Downtown", "purple"),
        ("Honda", "Civic", 2022, "Comfort", 34, "Aqaba Branch", "red"),
    ]
    for car in cars:
        exists = execute(
            "SELECT id FROM cars WHERE make = %s AND model = %s AND year = %s",
            car[:3],
            fetchone=True,
        )
        if not exists:
            execute(
                """
                INSERT INTO cars (make, model, year, category, daily_rate, location, image_color)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                car,
                commit=True,
            )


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
    return execute("SELECT * FROM users WHERE id = %s", (session["user_id"],), fetchone=True)


@app.context_processor
def inject_globals():
    return {
        "current_user": current_user(),
        "vulnerable_login": VULNERABLE_LOGIN,
        "today": date.today(),
    }


def log_action(action, details=""):
    actor_id = session.get("user_id")
    execute(
        "INSERT INTO audit_logs (actor_id, action, details) VALUES (%s, %s, %s)",
        (actor_id, action, details),
        commit=True,
    )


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

        if VULNERABLE_LOGIN:
            # SECURITY LAB: deliberately unsafe string interpolation. With
            # email `admin' --`, PostgreSQL comments out the password clause.
            query = (
                "SELECT * FROM users "
                f"WHERE email = '{email}' AND password_hash = '{password}' "
                "AND status = 'active' LIMIT 1"
            )
            try:
                user = execute(query, fetchone=True)
            except psycopg2.Error:
                user = None
        else:
            user = execute(
                """
                SELECT * FROM users
                WHERE email = %s AND status = 'active'
                LIMIT 1
                """,
                (email,),
                fetchone=True,
            )
            if user and not check_password_hash(user["password_hash"], password):
                user = None

        if user:
            session.clear()
            session["user_id"] = user["id"]
            log_action("login", f"Successful login for {user['email']}")
            next_url = request.args.get("next")
            return redirect(next_url if next_url and next_url.startswith("/") else url_for("dashboard"))

        flash("The email or password was not accepted.", "error")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(full_name) < 2 or "@" not in email or len(password) < 8:
            flash("Use a name, a valid email, and a password of at least 8 characters.", "error")
            return render_template("register.html")
        try:
            execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, 'customer')
                """,
                (full_name, email, generate_password_hash(password)),
                commit=True,
            )
            flash("Account created. You can now log in.", "success")
            return redirect(url_for("login"))
        except psycopg2.errors.UniqueViolation:
            flash("An account with that email already exists.", "error")
    return render_template("register.html")


@app.post("/logout")
def logout():
    if session.get("user_id"):
        log_action("logout")
    session.clear()
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    user_id = session["user_id"]
    bookings = execute(
        """
        SELECT b.*, c.make, c.model, c.location
        FROM bookings b JOIN cars c ON c.id = b.car_id
        WHERE b.user_id = %s ORDER BY b.created_at DESC
        """,
        (user_id,),
        fetchall=True,
    )
    active_booking = next((booking for booking in bookings if booking["status"] == "active"), None)
    paid_total = execute(
        "SELECT COALESCE(SUM(p.amount), 0) AS total FROM payments p JOIN bookings b ON b.id = p.booking_id WHERE b.user_id = %s",
        (user_id,),
        fetchone=True,
    )["total"]
    outstanding = sum(
        booking["total_amount"] for booking in bookings if booking["status"] == "active"
    ) - paid_total
    return render_template(
        "dashboard.html",
        bookings=bookings,
        active_booking=active_booking,
        paid_total=paid_total,
        outstanding=max(outstanding, 0),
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
        if car["status"] != "available":
            flash("That vehicle is no longer available.", "error")
            return redirect(url_for("cars"))
        days = (end_date - start_date).days + 1
        total = days * car["daily_rate"]
        execute(
            """
            INSERT INTO bookings (user_id, car_id, start_date, end_date, total_amount)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (session["user_id"], car_id, start_date, end_date, total),
            commit=True,
        )
        execute("UPDATE cars SET status = 'reserved' WHERE id = %s", (car_id,), commit=True)
        log_action("create_booking", f"Booked {car['make']} {car['model']}")
        flash("Booking created. You can complete its payment from the dashboard.", "success")
        return redirect(url_for("dashboard"))
    return render_template("book.html", car=car)


@app.post("/bookings/<int:booking_id>/cancel")
@login_required
def cancel_booking(booking_id):
    booking = execute(
        "SELECT * FROM bookings WHERE id = %s AND user_id = %s",
        (booking_id, session["user_id"]),
        fetchone=True,
    )
    if not booking or booking["status"] != "active":
        flash("That booking is not available for cancellation.", "error")
        return redirect(url_for("dashboard"))
    execute("UPDATE bookings SET status = 'cancelled' WHERE id = %s", (booking_id,), commit=True)
    execute("UPDATE cars SET status = 'available' WHERE id = %s", (booking["car_id"],), commit=True)
    log_action("cancel_booking", f"Cancelled booking #{booking_id}")
    flash("Booking cancelled and the vehicle is available again.", "success")
    return redirect(url_for("dashboard"))


@app.route("/payments/<int:booking_id>", methods=["GET", "POST"])
@login_required
def payment(booking_id):
    booking = execute(
        """
        SELECT b.*, c.make, c.model FROM bookings b JOIN cars c ON c.id = b.car_id
        WHERE b.id = %s AND b.user_id = %s
        """,
        (booking_id, session["user_id"]),
        fetchone=True,
    )
    if not booking:
        flash("Booking not found.", "error")
        return redirect(url_for("dashboard"))
    paid = execute("SELECT COALESCE(SUM(amount), 0) AS total FROM payments WHERE booking_id = %s", (booking_id,), fetchone=True)["total"]
    remaining = max(booking["total_amount"] - paid, 0)
    if request.method == "POST" and remaining > 0:
        method = request.form.get("method", "card")
        execute(
            "INSERT INTO payments (booking_id, amount, method) VALUES (%s, %s, %s)",
            (booking_id, remaining, method),
            commit=True,
        )
        log_action("record_payment", f"Payment for booking #{booking_id}")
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
        "revenue": execute("SELECT COALESCE(SUM(amount), 0) AS total FROM payments", fetchone=True)["total"],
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


@app.route("/admin/users")
@admin_required
def admin_users():
    users = execute("SELECT * FROM users ORDER BY created_at DESC", fetchall=True)
    return render_template("admin/users.html", users=users)


@app.post("/admin/users/<int:user_id>/toggle")
@admin_required
def admin_toggle_user(user_id):
    if user_id == session["user_id"]:
        flash("You cannot deactivate your own admin account.", "error")
        return redirect(url_for("admin_users"))
    execute(
        "UPDATE users SET status = CASE WHEN status = 'active' THEN 'suspended' ELSE 'active' END WHERE id = %s",
        (user_id,),
        commit=True,
    )
    log_action("toggle_user_status", f"Changed user #{user_id}")
    return redirect(url_for("admin_users"))


@app.post("/admin/users/<int:user_id>/role")
@admin_required
def admin_toggle_role(user_id):
    if user_id == session["user_id"]:
        flash("You cannot change your own administrator role.", "error")
        return redirect(url_for("admin_users"))
    execute(
        "UPDATE users SET role = CASE WHEN role = 'admin' THEN 'customer' ELSE 'admin' END WHERE id = %s",
        (user_id,),
        commit=True,
    )
    log_action("toggle_user_role", f"Changed role for user #{user_id}")
    return redirect(url_for("admin_users"))


@app.route("/admin/cars")
@admin_required
def admin_cars():
    all_cars = execute("SELECT * FROM cars ORDER BY id", fetchall=True)
    return render_template("admin/cars.html", cars=all_cars)


@app.post("/admin/cars/<int:car_id>/toggle")
@admin_required
def admin_toggle_car(car_id):
    execute(
        "UPDATE cars SET status = CASE WHEN status = 'maintenance' THEN 'available' ELSE 'maintenance' END WHERE id = %s",
        (car_id,),
        commit=True,
    )
    log_action("toggle_car_status", f"Changed car #{car_id}")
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
        daily_rate = float(request.form.get("daily_rate", "0"))
    except ValueError:
        year, daily_rate = 0, 0
    if not all(fields.values()) or year < 2000 or daily_rate <= 0:
        flash("Complete every vehicle field with a valid year and daily rate.", "error")
        return redirect(url_for("admin_cars"))
    execute(
        """
        INSERT INTO cars (make, model, year, category, daily_rate, location, image_color)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (fields["make"], fields["model"], year, fields["category"], daily_rate, fields["location"], fields["image_color"]),
        commit=True,
    )
    log_action("add_car", f"Added {fields['make']} {fields['model']}")
    flash("Vehicle added to the fleet.", "success")
    return redirect(url_for("admin_cars"))


@app.post("/admin/cars/<int:car_id>/delete")
@admin_required
def admin_delete_car(car_id):
    try:
        execute("DELETE FROM cars WHERE id = %s", (car_id,), commit=True)
        log_action("delete_car", f"Deleted car #{car_id}")
        flash("Vehicle deleted from the fleet.", "success")
    except psycopg2.errors.ForeignKeyViolation:
        flash("This vehicle has booking history and cannot be deleted. Put it into maintenance instead.", "error")
    return redirect(url_for("admin_cars"))


@app.route("/admin/logs")
@admin_required
def admin_logs():
    logs = execute(
        """
        SELECT l.*, COALESCE(u.full_name, 'System') AS actor_name
        FROM audit_logs l LEFT JOIN users u ON u.id = l.actor_id
        ORDER BY l.created_at DESC LIMIT 100
        """,
        fetchall=True,
    )
    return render_template("admin/logs.html", logs=logs)


@app.route("/security-lab")
@login_required
def security_lab():
    return render_template("security_lab.html")


if __name__ == "__main__":
    wait_for_database()
    app.run(host="0.0.0.0", port=5001)
