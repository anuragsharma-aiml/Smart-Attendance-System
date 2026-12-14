from flask import Flask, request, render_template, redirect, session, url_for
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from supabase import create_client
from dotenv import load_dotenv
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
import os
import secrets
import hashlib

load_dotenv()

# =========================================================
# FLASK CONFIGURATION
# =========================================================

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("SECRET_KEY is missing from .env file")

# =========================================================
# EMAIL CONFIGURATION
# =========================================================

app.config["MAIL_SERVER"] = "smtp.gmail.com"
app.config["MAIL_PORT"] = 587
app.config["MAIL_USE_TLS"] = True
app.config["MAIL_USERNAME"] = os.environ.get("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = os.environ.get("MAIL_PASSWORD")
app.config["MAIL_DEFAULT_SENDER"] = os.environ.get("MAIL_DEFAULT_SENDER")

if not all([
    app.config["MAIL_USERNAME"],
    app.config["MAIL_PASSWORD"],
    app.config["MAIL_DEFAULT_SENDER"]
]):
    raise RuntimeError("Gmail settings are missing from .env file")

mail = Mail(app)

# =========================================================
# SUPABASE CONNECTION
# =========================================================

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.environ.get(
    "SUPABASE_SERVICE_ROLE_KEY", ""
).strip()

if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    raise RuntimeError("Supabase settings are missing from .env")

supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

# =========================================================
# COMMON HELPERS
# =========================================================

def generate_student_id():
    while True:
        student_id = f"STU{secrets.randbelow(900000) + 100000}"

        result = (
            supabase.table("students")
            .select("student_id")
            .eq("student_id", student_id)
            .limit(1)
            .execute()
        )

        if not result.data:
            return student_id


def hash_reset_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_class_name(class_name):
    value = "".join(
        char.lower()
        for char in str(class_name or "")
        if char.isalnum()
    )

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


def get_utc_now():
    return datetime.now(ZoneInfo("UTC"))


def get_teacher_email():
    result = (
        supabase.table("teacher_credentials")
        .select("email")
        .eq("id", 1)
        .limit(1)
        .execute()
    )
    return result.data[0].get("email", "") if result.data else ""


def json_error(message, status=400):
    return {"success": False, "message": message}, status

@app.route("/")
def home():
    return render_template("student-login.html")


# =========================================================
# HOME / STUDENT LOGIN
# =========================================================
@app.route("/student-login", methods=["GET", "POST"])
def student_login():

    if request.method == "GET":
        return render_template("student-login.html")

    try:
        data = request.get_json(silent=True) or request.form

        student_id = (data.get("student_id") or "").strip()
        password = data.get("password") or ""

        if not student_id or not password:
            return json_error("Student ID and Password are required.")

        result = (
            supabase.table("students")
            .select("student_id, name, class_name, password")
            .eq("student_id", student_id)
            .limit(1)
            .execute()
        )

        student = result.data[0] if result.data else None

        if not student:
            return json_error("Invalid Student ID or Password.", 401)

        stored_password = str(student.get("password") or "")

        if stored_password.startswith(("scrypt:", "pbkdf2:")):
            valid = check_password_hash(stored_password, password)
        else:
            valid = stored_password == password

            if valid:
                supabase.table("students").update({
                    "password": generate_password_hash(password)
                }).eq("student_id", student_id).execute()

        if not valid:
            return json_error("Invalid Student ID or Password.", 401)

        session.clear()

        # Student session
        session["student_logged_in"] = True
        session["student_id"] = student["student_id"]
        session["student_name"] = student.get("name", "")
        session["student_class"] = student.get("class_name", "")

        return {
            "success": True,
            "student_id": student["student_id"],
            "name": student.get("name", ""),
            "class_name": student.get("class_name", "")
        }

    except Exception:
        app.logger.exception("STUDENT LOGIN ERROR")
        return json_error("Student login failed.", 500)



 
# =========================================================
# ADD NEW STUDENT
# =========================================================

@app.route("/add-student", methods=["GET", "POST"])
def add_student():

    if not session.get("teacher_logged_in"):
        return redirect("/teacher-login")

    if request.method == "POST":

        name = (request.form.get("name") or "").strip()
        class_name = (request.form.get("class_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not all([name, class_name, email, password]):
            return render_template(
                "add-student.html",
                message="Please fill in every field.",
                student_id=generate_student_id()
            )

        if "@" not in email or "." not in email.split("@")[-1]:
            return render_template(
                "add-student.html",
                message="Please enter a valid email address.",
                student_id=generate_student_id()
            )

        if len(password) < 8:
            return render_template(
                "add-student.html",
                message="Password must be at least 8 characters.",
                student_id=generate_student_id()
            )

        try:
            existing = (
                supabase.table("students")
                .select("student_id")
                .eq("email", email)
                .limit(1)
                .execute()
            )

            if existing.data:
                return render_template(
                    "add-student.html",
                    message="This email is already registered.",
                    student_id=generate_student_id()
                )

            student_id = generate_student_id()

            supabase.table("students").insert({
                "student_id": student_id,
                "name": name,
                "class_name": class_name,
                "email": email,
                "password": generate_password_hash(password)
            }).execute()

            return render_template(
                "add-student.html",
                message="Student account created successfully!",
                created_student_id=student_id,
                student_id=generate_student_id()
            )

        except Exception:
            app.logger.exception("ADD STUDENT ERROR")
            return render_template(
                "add-student.html",
                message="Could not create account.",
                student_id=generate_student_id()
            ), 500

    return render_template(
        "add-student.html",
        student_id=generate_student_id()
    )


# =========================================================
# STUDENT FORGOT PASSWORD
# =========================================================

@app.route("/forgot-password", methods=["GET"])
def forgot_password_page():
    return render_template("forgot-password.html")


@app.route("/forgot-password", methods=["POST"])
def forgot_password():

    try:
        data = request.get_json(silent=True) or request.form
        email = (data.get("email") or "").strip().lower()

        if not email:
            return json_error("Please enter your registered email address.")

        generic = (
            "If this email is registered, a password reset link will be sent."
        )

        result = (
            supabase.table("students")
            .select("student_id, email")
            .eq("email", email)
            .limit(1)
            .execute()
        )

        student = result.data[0] if result.data else None

        if not student:
            return {"success": True, "message": generic}

        supabase.table("password_reset_tokens").update({
            "used_at": get_utc_now().isoformat()
        }).eq("student_id", student["student_id"]).is_(
            "used_at", "null"
        ).execute()

        token = secrets.token_urlsafe(32)
        expires_at = get_utc_now() + timedelta(minutes=15)

        supabase.table("password_reset_tokens").insert({
            "student_id": student["student_id"],
            "token_hash": hash_reset_token(token),
            "expires_at": expires_at.isoformat()
        }).execute()

        reset_link = url_for(
            "reset_password_page",
            token=token,
            _external=True
        )

        message = Message(
            subject="Smart Attendance - Password Reset",
            recipients=[email]
        )

        message.body = (
            "Hello,\n\n"
            "Use this link to reset your password:\n"
            f"{reset_link}\n\n"
            "This link expires in 15 minutes and can only be used once."
        )

        mail.send(message)

        return {"success": True, "message": generic}

    except Exception:
        app.logger.exception("FORGOT PASSWORD ERROR")
        return json_error("Unable to process your request.", 500)


@app.route("/reset-password/<token>", methods=["GET"])
def reset_password_page(token):

    try:
        result = (
            supabase.table("password_reset_tokens")
            .select("id, expires_at")
            .eq("token_hash", hash_reset_token(token))
            .is_("used_at", "null")
            .limit(1)
            .execute()
        )

        record = result.data[0] if result.data else None

        if not record:
            return render_template(
                "reset-password.html",
                valid_token=False,
                message="Invalid or already used reset link."
            )

        expires_at = datetime.fromisoformat(
            record["expires_at"].replace("Z", "+00:00"))

        if get_utc_now() >= expires_at:
            return render_template(
                "reset-password.html",
                valid_token=False,
                message="Reset link expired."
            )

        return render_template(
            "reset-password.html",
            valid_token=True,
            token=token
        )

    except Exception:
        app.logger.exception("RESET PASSWORD PAGE ERROR")
        return render_template(
            "reset-password.html",
            valid_token=False,
            message="Unable to verify reset link."
        ), 500


@app.route("/reset-password/<token>", methods=["POST"])
def reset_password(token):

    try:
        data = request.get_json(silent=True) or request.form
    
        password = data.get("password") or ""
        confirm_password = data.get("confirm_password") or ""

        if len(password) < 8:
            return json_error("Password must be at least 8 characters.")

        if password != confirm_password:
            return json_error("Passwords do not match.")

        result = (
            supabase.table("password_reset_tokens")
            .select("id, student_id, expires_at")
            .eq("token_hash", hash_reset_token(token))
            .is_("used_at", "null")
            .limit(1)
            .execute()
        )

        record = result.data[0] if result.data else None

        if not record:
            return json_error("Invalid or already used reset link.")

        expires_at = datetime.fromisoformat(
            record["expires_at"].replace("Z", "+00:00")
        )

        if get_utc_now() >= expires_at:
            return json_error("Reset link expired.")

        supabase.table("students").update({
            "password": generate_password_hash(password)
        }).eq("student_id", record["student_id"]).execute()

        supabase.table("password_reset_tokens").update({
            "used_at": get_utc_now().isoformat()
        }).eq("id", record["id"]).is_(
            "used_at", "null"
        ).execute()

        return {
            "success": True,
            "message": "Password reset successful. You can now log in."
        }

    except Exception:
        app.logger.exception("RESET PASSWORD ERROR")
        return json_error("Unable to reset password.", 500)


# =========================================================
# STUDENT DASHBOARD
# =========================================================
@app.route("/student-dashboard")
def student_dashboard():

    if not session.get("student_logged_in") or not session.get("student_id"):
        return redirect(url_for("student_login"))

    try:
        result = (
            supabase.table("attendance")
            .select("*")
            .eq("student_id", session["student_id"])
            .order("date", desc=True)
            .order("time", desc=True)
            .execute()
        )
        return render_template(
    "student-dashboard.html",
    attendance_records=result.data or [],
    student_name=session.get("student_name", "")
)

         
    except Exception:
        app.logger.exception("STUDENT DASHBOARD ERROR")

        return render_template(
            "student-dashboard.html",
            attendance_records=[],
            error="Unable to load attendance."
        )

# =========================================================
# QR PAGE
# =========================================================

@app.route("/generate-qr", methods=["GET"])
def generate_qr_page():

    if not session.get("teacher_logged_in"):
        return redirect(url_for("teacher_login"))

    return render_template("generate-qr.html")


# =========================================================
# GET CLASSES
# =========================================================

@app.route("/api/classes", methods=["GET"])
def get_classes():

    if not session.get("teacher_logged_in"):
        return json_error("Unauthorized.", 401)

    try:
        result = (
            supabase.table("classes")
            .select("id, class_name")
            .order("class_name")
            .execute()
        )

        return {"success": True, "classes": result.data or []}

    except Exception:
        app.logger.exception("LOAD CLASSES ERROR")
        return json_error("Unable to load classes.", 500)


# =========================================================
# GET CLASS SUBJECTS
# =========================================================

@app.route("/api/classes/<int:class_id>/subjects", methods=["GET"])
def get_class_subjects(class_id):

    if not session.get("teacher_logged_in"):
        return json_error("Unauthorized.", 401)

    try:
        class_result = (
            supabase.table("classes")
            .select("id")
            .eq("id", class_id)
            .limit(1)
            .execute()
        )

        if not class_result.data:
            return json_error("Class not found.", 404)

        result = (
            supabase.table("subjects")
            .select("id, subject_name")
            .eq("class_id", class_id)
            .order("subject_name")
            .execute()
        )

        return {"success": True, "subjects": result.data or []}

    except Exception:
        app.logger.exception("LOAD SUBJECTS ERROR")
        return json_error("Unable to load subjects.", 500)


# =========================================================
# CLASS MANAGEMENT PAGE
# =========================================================

@app.route("/class-management")
def class_management():

    if not session.get("teacher_logged_in"):
        return redirect("/teacher-login")

    return render_template("class-management.html")


# =========================================================
# CREATE CLASS
# =========================================================

@app.route("/api/classes", methods=["POST"])
def create_class():

    if not session.get("teacher_logged_in"):
        return json_error("Teacher login required.", 401)

    try:
        data = request.get_json(silent=True) or {}
        class_name = (data.get("class_name") or "").strip()

        if not class_name:
            return json_error("Please enter a class name.")

        if len(class_name) > 100:
            return json_error("Class name is too long.")

        existing = (
            supabase.table("classes")
            .select("id")
            .ilike("class_name", class_name)
            .limit(1)
            .execute()
        )

        if existing.data:
            return json_error("This class already exists.", 409)

        result = (
            supabase.table("classes")
            .insert({"class_name": class_name})
            .execute()
        )

        return {
            "success": True,
            "message": "Class created successfully!",
            "class": result.data[0]
        }, 201

    except Exception:
        app.logger.exception("CREATE CLASS ERROR")
        return json_error("Unable to create class.", 500)


# =========================================================
# CREATE SUBJECT
# =========================================================

@app.route("/api/classes/<int:class_id>/subjects", methods=["POST"])
def create_subject(class_id):
    if not session.get("teacher_logged_in"):
        return json_error("Teacher login required.", 401)

    try:
        data = request.get_json(silent=True) or {}
        subject_name = (data.get("subject_name") or "").strip()

        if not subject_name:
            return json_error("Please enter a subject name.")

        if len(subject_name) > 100:
            return json_error("Subject name is too long.")

        class_result = (
            supabase.table("classes")
            .select("id")
            .eq("id", class_id)
            .limit(1)
            .execute()
        )

        if not class_result.data:
            return json_error("Class not found.", 404)

        existing = (
            supabase.table("subjects")
            .select("id")
            .eq("class_id", class_id)
            .ilike("subject_name", subject_name)
            .limit(1)
            .execute()
        )

        if existing.data:
            return json_error("This subject already exists.", 409)

        result = (
            supabase.table("subjects")
            .insert({
                "class_id": class_id,
                "subject_name": subject_name
            })
            .execute()
        )

        return {
            "success": True,
            "message": "Subject added successfully!",
            "subject": result.data[0]
        }, 201

    except Exception:
        app.logger.exception("CREATE SUBJECT ERROR")
        return json_error("Unable to add subject.", 500)
        # =========================================================
# PART 2: CLASS SESSION, QR GENERATION, ATTENDANCE & TEACHER
# =========================================================


# ---------------------------------------------------------
# START CLASS SESSION
# ---------------------------------------------------------
@app.route("/start-session", methods=["POST"])
def start_session():
    if not session.get("teacher_logged_in"):
        return json_error("Please login as teacher first.", 401)

    data = request.get_json(silent=True) or {}

    class_id = data.get("class_id")
    subject_id = data.get("subject_id")

    if not class_id or not subject_id:
        return json_error("Class and subject are required.")

    try:
        class_result = (
            supabase.table("classes")
            .select("id, class_name")
            .eq("id", class_id)
            .execute()
        )

        if not class_result.data:
            return json_error("Class not found.", 404)

        subject_result = (
            supabase.table("subjects")
            .select("id, subject_name, class_id")
            .eq("id", subject_id)
            .eq("class_id", class_id)
            .execute()
        )

        if not subject_result.data:
            return json_error("Subject does not belong to this class.", 404)

        # Check if an active session already exists
        active_result = (
            supabase.table("class_sessions")
            .select("id")
            .eq("class_id", class_id)
            .eq("subject_id", subject_id)
            .eq("status", "active")
            .limit(1)
            .execute()
        )

        if active_result.data:
            return {
                "success": False,
                "message": "An active session already exists for this subject.",
                "session_id": active_result.data[0]["id"]
            }, 409

        now = get_utc_now().isoformat()

        session_data = {
            "class_id": class_id,
            "subject_id": subject_id,
            "session_date": datetime.now(
                ZoneInfo("Asia/Kolkata")
            ).date().isoformat(),
            "started_at": now,
            "status": "active",
            "created_by": get_teacher_email()
        }

        result = (
            supabase.table("class_sessions")
            .insert(session_data)
            .execute()
        )

        if not result.data:
            return json_error("Could not start class session.", 500)

        new_session = result.data[0]

        return {
            "success": True,
            "message": "Class session started successfully.",
            "session_id": new_session["id"],
            "class_name": class_result.data[0]["class_name"],
            "subject_name": subject_result.data[0]["subject_name"]
        }, 200

    except Exception as e:
        print("START SESSION ERROR:", e)
        return json_error("Unable to start session.", 500)


# ---------------------------------------------------------
# GENERATE QR CODE
# ---------------------------------------------------------
@app.route("/generate-qr", methods=["POST"])
def generate_qr():
    if not session.get("teacher_logged_in"):
        return json_error("Please login as teacher first.", 401)

    data = request.get_json(silent=True) or {}

    class_id = data.get("class_id")
    subject_id = data.get("subject_id")
    session_id = data.get("session_id")

    if not class_id or not subject_id or not session_id:
        return json_error(
            "Class, subject and session are required."
        )

    try:
        # Verify class
        class_result = (
            supabase.table("classes")
            .select("id, class_name")
            .eq("id", class_id)
            .execute()
        )

        if not class_result.data:
            return json_error("Class not found.", 404)

        # Verify subject
        subject_result = (
            supabase.table("subjects")
            .select("id, subject_name")
            .eq("id", subject_id)
            .eq("class_id", class_id)
            .execute()
        )

        if not subject_result.data:
            return json_error("Invalid subject.", 404)

        # Verify active class session
        session_result = (
            supabase.table("class_sessions")
            .select("id, class_id, subject_id, status")
            .eq("id", session_id)
            .eq("class_id", class_id)
            .eq("subject_id", subject_id)
            .eq("status", "active")
            .execute()
        )

        if not session_result.data:
            return json_error(
                "No active session found. Start the session first.",
                404
            )

        # Generate secure random QR token
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

        now = get_utc_now()
        expiry = now + timedelta(minutes=10)

        # Deactivate previous QR for this session only
        (
            supabase.table("qr_sessions")
            .update({"is_active": False})
            .eq("session_id", session_id)
            .eq("is_active", True)
            .execute()
        )

        qr_data = {
            "class_id": class_id,
            "subject_id": subject_id,
            "session_id": session_id,
            "token_hash": token_hash,
            "created_at": now.isoformat(),
            "expires_at": expiry.isoformat(),
            "is_active": True,
            "created_by": get_teacher_email()
        }

        result = (
            supabase.table("qr_sessions")
            .insert(qr_data)
            .execute()
        )

        if not result.data:
            return json_error("QR code could not be generated.", 500)

        return {
            "success": True,
            "message": "QR code generated successfully.",
            "token": token,
            "session_id": session_id,
            "class_name": class_result.data[0]["class_name"],
            "subject_name": subject_result.data[0]["subject_name"],
            "expires_at": expiry.isoformat(),
            "validity_minutes": 10
        }, 200

    except Exception as e:
        print("GENERATE QR ERROR:", e)
        return json_error("Unable to generate QR code.", 500)


# ---------------------------------------------------------
# END CLASS SESSION
# ---------------------------------------------------------
@app.route("/end-session", methods=["POST"])
def end_session():
    if not session.get("teacher_logged_in"):
        return json_error("Please login as teacher first.", 401)

    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")

    if not session_id:
        return json_error("Session ID is required.")

    try:
        active_result = (
            supabase.table("class_sessions")
            .select("id")
            .eq("id", session_id)
            .eq("status", "active")
            .execute()
        )

        if not active_result.data:
            return json_error("Active session not found.", 404)

        now = get_utc_now().isoformat()

        (
            supabase.table("class_sessions")
            .update({
                "status": "completed",
                "ended_at": now
            })
            .eq("id", session_id)
            .eq("status", "active")
            .execute()
        )

        # Deactivate all QR codes belonging to this session
        (
            supabase.table("qr_sessions")
            .update({"is_active": False})
            .eq("session_id", session_id)
            .eq("is_active", True)
            .execute()
        )

        return {
            "success": True,
            "message": "Class session ended successfully."
        }, 200

    except Exception as e:
        print("END SESSION ERROR:", e)
        return json_error("Unable to end session.", 500)


# ---------------------------------------------------------
# SCAN QR PAGE
# ---------------------------------------------------------
@app.route("/scan-qr")
def scan_qr():
    if not session.get("student_logged_in"):
        return redirect(url_for("student_login"))

    return render_template("scan-qr.html")


# ---------------------------------------------------------
# MARK ATTENDANCE
# ---------------------------------------------------------
@app.route("/mark-attendance", methods=["POST"])
def mark_attendance():
    if not session.get("student_logged_in"):
        return json_error("Please login as student first.", 401)

    data = request.get_json(silent=True) or {}
    token = data.get("token")

    if not token:
        return json_error("QR token is missing.")

    try:
        # Hash scanned token before database lookup
        token_hash = hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

        qr_result = (
            supabase.table("qr_sessions")
            .select(
                "id, class_id, subject_id, session_id, "
                "expires_at, is_active"
            )
            .eq("token_hash", token_hash)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )

        if not qr_result.data:
            return json_error(
                "Invalid or inactive QR code.",
                400
            )

        qr = qr_result.data[0]

        # Check QR expiry
        expiry = datetime.fromisoformat(
            qr["expires_at"].replace("Z", "+00:00")
        )

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=ZoneInfo("UTC"))

        if get_utc_now() >= expiry:
            (
                supabase.table("qr_sessions")
                .update({"is_active": False})
                .eq("id", qr["id"])
                .execute()
            )

            return json_error("QR code has expired.", 400)

        session_id = qr.get("session_id")

        if not session_id:
            return json_error(
                "This QR code is not linked to an active class session.",
                400
            )

        # Verify class session
        class_session_result = (
            supabase.table("class_sessions")
            .select("id, class_id, subject_id, status")
            .eq("id", session_id)
            .execute()
        )

        if not class_session_result.data:
            return json_error("Class session not found.", 404)

        class_session = class_session_result.data[0]

        if class_session["status"] != "active":
            return json_error("This class session has ended.", 400)

        if (
            str(class_session["class_id"]) != str(qr["class_id"])
            or str(class_session["subject_id"]) != str(qr["subject_id"])
        ):
            return json_error("QR session details do not match.", 400)

        # Get logged-in student
        student_id = session.get("student_id")

        student_result = (
            supabase.table("students")
            .select("student_id, name, class_name")
            .eq("student_id", student_id)
            .execute()
        )

        if not student_result.data:
            return json_error("Student not found.", 404)

        student = student_result.data[0]

        # Verify student's class
        class_result = (
            supabase.table("classes")
            .select("id, class_name")
            .eq("id", qr["class_id"])
            .execute()
        )

        if not class_result.data:
            return json_error("Class not found.", 404)

        qr_class_name = class_result.data[0]["class_name"]

        if (
            normalize_class_name(student["class_name"])
            != normalize_class_name(qr_class_name)
        ):
            return json_error(
                "This QR code is not for your class.",
                403
            )

        # Get subject
        subject_result = (
            supabase.table("subjects")
            .select("id, subject_name")
            .eq("id", qr["subject_id"])
            .eq("class_id", qr["class_id"])
            .execute()
        )

        if not subject_result.data:
            return json_error("Subject not found.", 404)

        subject_name = subject_result.data[0]["subject_name"]

        # One attendance entry per student per session
        existing = (
            supabase.table("attendance")
            .select("id")
            .eq("student_id", student_id)
            .eq("session_id", session_id)
            .limit(1)
            .execute()
        )

        if existing.data:
            return json_error(
                "Your attendance is already marked for this session.",
                409
            )

        india_now = datetime.now(ZoneInfo("Asia/Kolkata"))

        attendance_data = {
            "student_id": student_id,
            "session_id": session_id,
            "subject": subject_name,
            "date": india_now.date().isoformat(),
            "time": india_now.strftime("%H:%M:%S"),
            "status": "Present"
        }

        try:
            insert_result = (
                supabase.table("attendance")
                .insert(attendance_data)
                .execute()
            )

        except Exception as insert_error:
            error_text = str(insert_error)

            if (
                "23505" in error_text
                or "attendance_one_per_student_session" in error_text
            ):
                return json_error(
                    "Your attendance is already marked for this session.",
                    409
                )

            raise insert_error

        if not insert_result.data:
            return json_error("Attendance could not be saved.", 500)

        return {
            "success": True,
            "message": "Attendance marked successfully.",
            "student_name": student["name"],
            "subject": subject_name,
            "date": india_now.date().isoformat(),
            "time": india_now.strftime("%H:%M:%S"),
            "status": "Present"
        }, 200

    except Exception as e:
        print("MARK ATTENDANCE ERROR:", e)
        return json_error("Unable to mark attendance.", 500)



# MY ATTENDANCE PAGE
@app.route("/my-attendance")
def my_attendance():

    if not session.get("student_logged_in") or not session.get("student_id"):
        return redirect(url_for("student_login"))

    student_id = session.get("student_id")

    try:
        result = (
            supabase.table("attendance")
            .select("*")
            .eq("student_id", student_id)
            .order("date", desc=True)
            .order("time", desc=True)
            .execute()
        )

        records = result.data or []

        return render_template(
            "my-attendance.html",
            attendance_records=records,
            student_id=student_id,
            error=None
        )

    except Exception:
        app.logger.exception("MY ATTENDANCE ERROR")

        return render_template(
            "my-attendance.html",
            attendance_records=[],
            student_id=student_id,
            error="Unable to load attendance."
        ), 500
# ---------------------------------------------------------
# STUDENT ATTENDANCE API
# ---------------------------------------------------------
@app.route("/api/attendance/<student_id>")
def student_attendance_api(student_id):
    if not session.get("student_logged_in"):
        return json_error("Please login first.", 401)

    logged_in_student = session.get("student_id")

    if str(student_id) != str(logged_in_student):
        return json_error("You cannot access another student's data.", 403)

    try:
        result = (
            supabase.table("attendance")
            .select("*")
            .eq("student_id", student_id)
            .order("date", desc=True)
            .order("time", desc=True)
            .execute()
        )

        return {
            "success": True,
            "records": result.data or []
        }, 200

    except Exception as e:
        print("STUDENT ATTENDANCE API ERROR:", e)
        return json_error("Unable to fetch attendance.", 500)


# ---------------------------------------------------------
# TEACHER LOGIN
# ---------------------------------------------------------
@app.route("/teacher-login", methods=["GET", "POST"])
def teacher_login():
    if request.method == "GET":
        return render_template("teacher-login.html")

    data = request.get_json(silent=True) or request.form

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return {
            "success": False,
            "message": "Email and password are required."
        }, 400

    try:
        result = (
            supabase.table("teacher_credentials")
            .select("*")
            .eq("id", 1)
            .limit(1)
            .execute()
        )

        if not result.data:
            return {
                "success": False,
                "message": "Teacher account is not configured."
            }, 404

        teacher = result.data[0]

        stored_email = teacher.get("email", "").strip().lower()
        stored_hash = teacher.get("password_hash", "")

        if email != stored_email or not check_password_hash(
            stored_hash, password
        ):
            return {
                "success": False,
                "message": "Invalid email or password."
            }, 401

        session.clear()
        session["teacher_logged_in"] = True
        session["teacher_email"] = stored_email

        return {
            "success": True,
            "message": "Login successful."
        }, 200

    except Exception as e:
        print("TEACHER LOGIN ERROR:", e)

        return {
            "success": False,
            "message": "Login failed. Please try again."
        }, 500

# TEACHER DASHBOARD
@app.route("/teacher-dashboard")
def teacher_dashboard():
    if not session.get("teacher_logged_in"):
        return redirect("/teacher-login")
    return render_template("Teacher-Dashboard.html")


# TEACHER ATTENDANCE TABLE

# TEACHER ATTENDANCE TABLE
@app.route("/teacher-attendance")
def teacher_attendance():
    if not session.get("teacher_logged_in"):
        return redirect("/teacher-login")

    try:
        result = (
            supabase.table("teacher_credentials")
            .select("*")
            .eq("id", 1)
            .limit(1)
            .execute()
        )

        if not result.data:
            return {
                "success": False,
                "message": "Teacher account is not configured."
            }, 404

        teacher = result.data[0]

        stored_email = teacher.get("email", "").strip().lower()
        stored_hash = teacher.get("password_hash", "")

        if email != stored_email or not check_password_hash(
            stored_hash, password
        ):
            return {
                "success": False,
                "message": "Invalid email or password."
            }, 401

        session.clear()
        session["teacher_logged_in"] = True
        session["teacher_email"] = stored_email

        return {
            "success": True,
            "message": "Login successful."
        }, 200

    except Exception as e:
        print("TEACHER LOGIN ERROR:", e)

        return {
            "success": False,
            "message": "Login failed. Please try again."
        }, 500
# ---------------------------------------------------------
# TEACHER FORGOT PASSWORD
# ---------------------------------------------------------
@app.route("/teacher-forgot-password", methods=["GET", "POST"])
def teacher_forgot_password_page():
    if request.method == "GET":
        return render_template("teacher-forgot-password.html")

    email = request.form.get("email", "").strip().lower()

    if not email:
        return render_template(
            "teacher-forgot-password.html",
            error="Please enter your email."
        )

    try:
        teacher_result = (
            supabase.table("teacher_credentials")
            .select("id, email")
            .eq("id", 1)
            .eq("email", email)
            .execute()
        )

        # Keep the response generic
        if teacher_result.data:
            token = secrets.token_urlsafe(32)
            token_hash = hash_reset_token(token)

            expiry = get_utc_now() + timedelta(minutes=30)

            reset_data = {
                "token_hash": token_hash,
                "expires_at": expiry.isoformat(),
                "used": False
            }

            supabase.table("teacher_reset_tokens").insert(
                reset_data
            ).execute()

            reset_link = url_for(
                "teacher_reset_password_page",
                token=token,
                _external=True
            )

            msg = Message(
                subject="Teacher Password Reset",
                recipients=[email],
                body=(
                    "You requested a teacher password reset.\n\n"
                    f"Use this link within 30 minutes:\n{reset_link}\n\n"
                    "If you did not request this, ignore this email."
                )
            )

            mail.send(msg)

        return render_template(
            "teacher-forgot-password.html",
            message="If the account exists, a reset link has been sent."
        )

    except Exception as e:
        print("TEACHER FORGOT PASSWORD ERROR:", e)
        return render_template(
            "teacher-forgot-password.html",
            error="Unable to process the request. Please try again."
        )


# ---------------------------------------------------------
# TEACHER RESET PASSWORD
# ---------------------------------------------------------
@app.route("/teacher-reset-password/<token>", methods=["GET", "POST"])
def teacher_reset_password_page(token):
    token_hash = hash_reset_token(token)

    try:
        result = (
            supabase.table("teacher_reset_tokens")
            .select("*")
            .eq("token_hash", token_hash)
            .eq("used", False)
            .limit(1)
            .execute()
        )

        if not result.data:
            return "Invalid or expired reset link.", 400

        reset_record = result.data[0]

        expiry = datetime.fromisoformat(
            reset_record["expires_at"].replace("Z", "+00:00")
        )

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=ZoneInfo("UTC"))

        if get_utc_now() >= expiry:
            return "This reset link has expired.", 400

        if request.method == "GET":
            return render_template(
                "teacher-reset-password.html",
                token=token
            )

        password = request.form.get("password", "")
        confirm_password = request.form.get(
            "confirm_password", ""
        )

        if len(password) < 8:
            return render_template(
                "teacher-reset-password.html",
                token=token,
                error="Password must contain at least 8 characters."
            )

        if password != confirm_password:
            return render_template(
                "teacher-reset-password.html",
                token=token,
                error="Passwords do not match."
            )

        new_hash = generate_password_hash(password)

        supabase.table("teacher_credentials").update({
            "password_hash": new_hash,
            "updated_at": get_utc_now().isoformat()
        }).eq("id", 1).execute()

        supabase.table("teacher_reset_tokens").update({
            "used": True
        }).eq("token_hash", token_hash).execute()

        return redirect(url_for("teacher_login"))

    except Exception as e:
        print("TEACHER RESET PASSWORD ERROR:", e)
        return "Unable to reset password.", 500


# ---------------------------------------------------------
# TEACHER DASHBOARD
# ---------------------------------------------------------
@app.route("/teacher-dashboard")
def teacher_dashboard():
    if not session.get("teacher_logged_in"):
        return redirect(url_for("teacher_login"))

    try:
        classes_result = (
            supabase.table("classes")
            .select("*")
            .order("class_name")
            .execute()
        )

        subjects_result = (
            supabase.table("subjects")
            .select("*")
            .order("subject_name")
            .execute()
        )

        return render_template(
            "Teacher-Dashboard.html",
            classes=classes_result.data or [],
            subjects=subjects_result.data or []
        )

    except Exception as e:
        print("TEACHER DASHBOARD ERROR:", e)
        return "Unable to load teacher dashboard.", 500


# ---------------------------------------------------------
# TEACHER ATTENDANCE CLASS LIST
# ---------------------------------------------------------
@app.route("/teacher-attendance")
def teacher_attendance():
    if not session.get("teacher_logged_in"):
        return redirect(url_for("teacher_login"))

    try:
        result = (
            supabase.table("classes")
            .select("id, class_name")
            .order("class_name")
            .execute()
        )

        return render_template(
            "teacher-attendance.html",
            classes=result.data or [],
            records=[],
            selected_class=None
        )

    except Exception as e:
        print("TEACHER ATTENDANCE ERROR:", e)
        return "Unable to load attendance.", 500


@app.route("/teacher-attendance/<class_id>")
def teacher_attendance_by_class(class_id):
    if not session.get("teacher_logged_in"):
        return redirect(url_for("teacher_login"))

    try:
        class_result = (
            supabase.table("classes")
            .select("id, class_name")
            .eq("id", class_id)
            .execute()
        )

        if not class_result.data:
            return "Class not found.", 404

        selected_class = class_result.data[0]

        students_result = (
            supabase.table("students")
            .select("student_id, name, class_name")
            .execute()
        )

        class_students = [
            student for student in (students_result.data or [])
            if normalize_class_name(student.get("class_name"))
            == normalize_class_name(selected_class["class_name"])
        ]

        student_map = {
            str(student["student_id"]): student["name"]
            for student in class_students
        }

        student_ids = list(student_map.keys())
        records = []

        if student_ids:
            attendance_result = (
                supabase.table("attendance")
                .select("*")
                .in_("student_id", student_ids)
                .order("date", desc=True)
                .order("time", desc=True)
                .execute()
            )

            for record in (attendance_result.data or []):
                record["student_name"] = student_map.get(
                    str(record.get("student_id")), "Unknown"
                )
                records.append(record)

        return render_template(
            "teacher-attendance.html",
            classes=[selected_class],
            records=records,
            selected_class=selected_class
        )

    except Exception as e:
        print("CLASS ATTENDANCE ERROR:", e)
        return "Unable to load class attendance.", 500


# ---------------------------------------------------------
# ATTENDANCE REPORT
# ---------------------------------------------------------
@app.route("/attendance-report")
def attendance_report():

    if not session.get("teacher_logged_in"):
        return redirect(url_for("teacher_login"))

    try:
        selected_class = request.args.get("class_id", "")
        selected_subject = request.args.get("subject_id", "")
        start_date = request.args.get("start_date", "")
        end_date = request.args.get("end_date", "")

        classes_result = (
            supabase.table("classes")
            .select("id, class_name")
            .order("class_name")
            .execute()
        )

        subjects_result = (
            supabase.table("subjects")
            .select("id, class_id, subject_name")
            .order("subject_name")
            .execute()
        )

        students_result = (
            supabase.table("students")
            .select("student_id, name, class_name")
            .execute()
        )

        sessions_result = (
            supabase.table("class_sessions")
            .select("id, class_id, subject_id, session_date, status")
            .in_("status", ["active", "completed"])
            .execute()
        )

        attendance_result = (
            supabase.table("attendance")
            .select("student_id, session_id, status")
            .execute()
        )

        classes = classes_result.data or []
        subjects = subjects_result.data or []
        students = students_result.data or []
        all_sessions = sessions_result.data or []
        attendance_records = attendance_result.data or []

        class_name_to_id = {
            normalize_class_name(c["class_name"]): str(c["id"])
            for c in classes
        }

        filtered_sessions = []

        for item in all_sessions:
            if selected_class and str(item["class_id"]) != selected_class:
                continue

            if selected_subject and str(item["subject_id"]) != selected_subject:
                continue

            session_date = item.get("session_date", "")

            if start_date and session_date < start_date:
                continue

            if end_date and session_date > end_date:
                continue

            filtered_sessions.append(item)

        session_to_class = {
            str(item["id"]): str(item["class_id"])
            for item in filtered_sessions
        }

        sessions_by_class = {}

        for item in filtered_sessions:
            class_id = str(item["class_id"])
            sessions_by_class[class_id] = (
                sessions_by_class.get(class_id, 0) + 1
            )

        present_by_student = {}

        for record in attendance_records:
            session_id = str(record.get("session_id", ""))

            if (
                session_id in session_to_class
                and str(record.get("status", "")).lower() == "present"
            ):
                student_id = str(record["student_id"])

                present_by_student.setdefault(student_id, set()).add(
                    session_id
                )

        reports = []

        for student in students:
            student_id = str(student["student_id"])

            class_id = class_name_to_id.get(
                normalize_class_name(student.get("class_name", ""))
            )

            if selected_class and class_id != selected_class:
                continue

            total = sessions_by_class.get(class_id, 0)

            student_sessions = present_by_student.get(student_id, set())

            present = sum(
                1 for sid in student_sessions
                if session_to_class.get(sid) == class_id
            )

            percentage = (
                round((present / total) * 100, 2)
                if total else 0
            )

            reports.append({
                "student_id": student_id,
                "name": student.get("name", ""),
                "present": present,
                "total": total,
                "percentage": percentage
            })

        return render_template(
            "attendance-report.html",
            reports=reports,
            classes=classes,
            subjects=subjects,
            selected_class=selected_class,
            selected_subject=selected_subject,
            start_date=start_date,
            end_date=end_date
        )

    except Exception:
        app.logger.exception("ATTENDANCE REPORT ERROR")
        return "Unable to generate attendance report.", 500
# ---------------------------------------------------------
# STUDENT LOGOUT
# ---------------------------------------------------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("student_login"))


# ---------------------------------------------------------
# TEACHER LOGOUT
# ---------------------------------------------------------
@app.route("/teacher-logout")
def teacher_logout():
    session.clear()
    return redirect(url_for("teacher_login"))


# ---------------------------------------------------------
# HEALTH CHECK
# ---------------------------------------------------------
@app.route("/health")
def health():
    return {
        "success": True,
        "message": "Smart Attendance System is running."
    }, 200


# ---------------------------------------------------------
# RUN APPLICATION
# ---------------------------------------------------------
if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=True
    )


