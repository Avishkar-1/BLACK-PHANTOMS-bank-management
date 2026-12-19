from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
import os, secrets, csv, io
from flask import Flask, render_template, request, redirect, url_for, flash, session, make_response
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import or_

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-development-secret-key")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(app.instance_path, "bank.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
os.makedirs(app.instance_path, exist_ok=True)
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), default="customer", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    account = db.relationship("Account", backref="owner", uselist=False, cascade="all, delete-orphan")
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)

class Account(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    account_number = db.Column(db.String(20), unique=True, nullable=False)
    account_type = db.Column(db.String(20), default="Savings")
    balance = db.Column(db.Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    status = db.Column(db.String(20), default="Active")
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(24), unique=True, nullable=False)
    kind = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    description = db.Column(db.String(180), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    account_id = db.Column(db.Integer, db.ForeignKey("account.id"), nullable=False)
    account = db.relationship("Account", backref="transactions")

class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    username = db.Column(db.String(80))
    action = db.Column(db.String(120), nullable=False)
    details = db.Column(db.String(255), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id): return db.session.get(User, int(user_id))

def log(action, details=""):
    db.session.add(ActivityLog(user_id=current_user.id if current_user.is_authenticated else None,
                               username=current_user.username if current_user.is_authenticated else "system",
                               action=action, details=details[:255]))

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != "admin":
            flash("Administrator access required.", "danger")
            return redirect(url_for("dashboard"))
        return fn(*args, **kwargs)
    return wrapper

def money(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0: raise InvalidOperation
        return amount.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a valid amount greater than zero.")

def new_reference(): return "TXN" + secrets.token_hex(7).upper()

@app.context_processor
def inject_helpers(): return {"now": datetime.utcnow}

@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("admin_dashboard" if current_user.role == "admin" else "dashboard"))
    return render_template("home.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        account_type = request.form.get("account_type", "Savings")
        if len(username) < 3 or "@" not in email or len(password) < 8:
            flash("Use a username (3+ characters), valid email and password (8+ characters).", "danger")
        elif User.query.filter(or_(User.username == username, User.email == email)).first():
            flash("Username or email already exists.", "danger")
        else:
            user = User(username=username, email=email, role="customer")
            user.set_password(password)
            db.session.add(user); db.session.flush()
            account = Account(account_number="10" + secrets.token_hex(5).upper(), account_type=account_type,
                              balance=Decimal("0.00"), user_id=user.id)
            db.session.add(account); log("Account registered", "New customer account created")
            db.session.commit()
            flash("Registration successful. Please log in.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
        if user and user.check_password(request.form.get("password", "")):
            if user.role == "customer" and user.account and user.account.status != "Active":
                flash("This account is not active. Contact the administrator.", "danger")
                return render_template("login.html")
            login_user(user)
            session.permanent = True
            log("Login", "Successful login")
            db.session.commit()
            flash("Welcome back!", "success")
            return redirect(url_for("admin_dashboard" if user.role == "admin" else "dashboard"))
        flash("Invalid username or password.", "danger")
        db.session.add(ActivityLog(username=request.form.get("username","")[:80], action="Failed login", details="Invalid credentials"))
        db.session.commit()
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    log("Logout", "User logged out"); db.session.commit()
    logout_user(); session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    if current_user.role == "admin": return redirect(url_for("admin_dashboard"))
    account = current_user.account
    transactions = Transaction.query.filter_by(account_id=account.id).order_by(Transaction.created_at.desc()).limit(8).all()
    return render_template("dashboard.html", account=account, transactions=transactions)

@app.route("/deposit", methods=["GET", "POST"])
@login_required
def deposit():
    if current_user.role != "customer": return redirect(url_for("admin_dashboard"))
    if request.method == "POST":
        try:
            amount = money(request.form.get("amount"))
            account = current_user.account
            if account.status != "Active": raise ValueError("Account is not active.")
            account.balance = Decimal(account.balance) + amount
            db.session.add(Transaction(reference=new_reference(), kind="Deposit", amount=amount,
                                       description="Cash deposit (simulation)", account_id=account.id))
            log("Deposit", f"Demo deposit: {amount}")
            db.session.commit(); flash("Demo deposit completed.", "success")
            return redirect(url_for("dashboard"))
        except ValueError as e: flash(str(e), "danger")
    return render_template("operation.html", title="Deposit money", button="Deposit", operation="deposit")

@app.route("/withdraw", methods=["GET", "POST"])
@login_required
def withdraw():
    if current_user.role != "customer": return redirect(url_for("admin_dashboard"))
    if request.method == "POST":
        try:
            amount = money(request.form.get("amount")); account = current_user.account
            if account.status != "Active": raise ValueError("Account is not active.")
            if Decimal(account.balance) < amount: raise ValueError("Insufficient balance.")
            account.balance = Decimal(account.balance) - amount
            db.session.add(Transaction(reference=new_reference(), kind="Withdrawal", amount=amount,
                                       description="Cash withdrawal (simulation)", account_id=account.id))
            log("Withdrawal", f"Demo withdrawal: {amount}")
            db.session.commit(); flash("Demo withdrawal completed.", "success")
            return redirect(url_for("dashboard"))
        except ValueError as e: flash(str(e), "danger")
    return render_template("operation.html", title="Withdraw money", button="Withdraw", operation="withdraw")

@app.route("/transfer", methods=["GET", "POST"])
@login_required
def transfer():
    if current_user.role != "customer": return redirect(url_for("admin_dashboard"))
    if request.method == "POST":
        try:
            amount = money(request.form.get("amount")); target_no = request.form.get("account_number","").strip()
            source = current_user.account
            target = Account.query.filter_by(account_number=target_no).first()
            if source.status != "Active" or not target or target.status != "Active": raise ValueError("Recipient account not found or inactive.")
            if target.id == source.id: raise ValueError("You cannot transfer to your own account.")
            if Decimal(source.balance) < amount: raise ValueError("Insufficient balance.")
            source.balance = Decimal(source.balance) - amount
            target.balance = Decimal(target.balance) + amount
            db.session.add_all([
                Transaction(reference=new_reference(), kind="Transfer out", amount=amount, description=f"To {target_no}", account_id=source.id),
                Transaction(reference=new_reference(), kind="Transfer in", amount=amount, description=f"From {source.account_number}", account_id=target.id)])
            log("Money transfer", f"Transfer to {target_no}: {amount}")
            db.session.commit(); flash("Demo transfer completed.", "success")
            return redirect(url_for("dashboard"))
        except ValueError as e: db.session.rollback(); flash(str(e), "danger")
    return render_template("transfer.html")

@app.route("/transactions")
@login_required
def transactions():
    if current_user.role == "admin": return redirect(url_for("admin_transactions"))
    items = Transaction.query.filter_by(account_id=current_user.account.id).order_by(Transaction.created_at.desc()).all()
    return render_template("transactions.html", transactions=items)

@app.route("/statement.csv")
@login_required
def statement():
    if current_user.role != "customer": return redirect(url_for("admin_dashboard"))
    output = io.StringIO(); writer = csv.writer(output)
    writer.writerow(["Reference", "Date UTC", "Type", "Amount", "Description"])
    for t in Transaction.query.filter_by(account_id=current_user.account.id).order_by(Transaction.created_at.desc()):
        writer.writerow([t.reference, t.created_at.isoformat(), t.kind, str(t.amount), t.description])
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=account_statement.csv"
    response.headers["Content-Type"] = "text/csv"
    return response

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        if "@" not in email: flash("Enter a valid email.", "danger")
        elif User.query.filter(User.email == email, User.id != current_user.id).first(): flash("Email already used.", "danger")
        else:
            current_user.email = email; log("Profile updated", "Email address updated"); db.session.commit()
            flash("Profile updated.", "success"); return redirect(url_for("profile"))
    return render_template("profile.html")

@app.route("/admin")
@admin_required
def admin_dashboard():
    users = User.query.filter_by(role="customer").count()
    accounts = Account.query.count()
    total = db.session.query(db.func.coalesce(db.func.sum(Account.balance), 0)).scalar()
    deposits = db.session.query(db.func.coalesce(db.func.sum(Transaction.amount), 0)).filter_by(kind="Deposit").scalar()
    withdrawals = db.session.query(db.func.coalesce(db.func.sum(Transaction.amount), 0)).filter_by(kind="Withdrawal").scalar()
    recent = Transaction.query.order_by(Transaction.created_at.desc()).limit(10).all()
    logs = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(10).all()
    return render_template("admin_dashboard.html", users=users, accounts=accounts, total=total,
                           deposits=deposits, withdrawals=withdrawals, recent=recent, logs=logs)

@app.route("/admin/customers")
@admin_required
def admin_customers():
    customers = User.query.filter_by(role="customer").order_by(User.created_at.desc()).all()
    q = request.args.get("q","").strip()
    if q:
        customers = User.query.filter(User.role=="customer").join(Account).filter(
            or_(User.username.ilike(f"%{q}%"), User.email.ilike(f"%{q}%"), Account.account_number.ilike(f"%{q}%"))).all()
    return render_template("admin_customers.html", customers=customers)

@app.route("/admin/account/<int:account_id>/status", methods=["POST"])
@admin_required
def account_status(account_id):
    account = db.get_or_404(Account, account_id)
    account.status = "Inactive" if account.status == "Active" else "Active"
    log("Account status changed", f"{account.account_number}: {account.status}")
    db.session.commit(); flash(f"Account is now {account.status}.", "success")
    return redirect(url_for("admin_customers"))

@app.route("/admin/transactions")
@admin_required
def admin_transactions():
    items = Transaction.query.order_by(Transaction.created_at.desc()).limit(300).all()
    return render_template("admin_transactions.html", transactions=items)

@app.route("/admin/logs")
@admin_required
def admin_logs():
    logs = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(300).all()
    return render_template("admin_logs.html", logs=logs)

@app.cli.command("create-admin")
def create_admin():
    """Create or reset the project administrator account."""
    # Reuse an existing demo admin account if present, so this also updates
    # installations that were created with the original username "admin".
    user = User.query.filter_by(username="Avishkar").first() or User.query.filter_by(username="admin").first()
    if not user:
        user = User(email="admin@example.com", role="admin")
        db.session.add(user)
    user.username = "Avishkar"
    user.role = "admin"
    user.set_password(os.environ.get("ADMIN_PASSWORD", "Avishkar@1"))
    db.session.commit()
    print("Admin ready. Username: Avishkar. Set ADMIN_PASSWORD before running for a custom password.")

with app.app_context():
    db.create_all()
    # Seed one demo customer only on a fresh database.
    if not User.query.filter_by(username="demo").first():
        u = User(username="demo", email="demo@example.com", role="customer")
        u.set_password("Demo@12345"); db.session.add(u); db.session.flush()
        db.session.add(Account(account_number="100000000001", account_type="Savings",
                               balance=Decimal("5000.00"), user_id=u.id))
        db.session.commit()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
