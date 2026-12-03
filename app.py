from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import csv
import hashlib
import io
import json
import os
import secrets

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session, Response
from flask.json.provider import DefaultJSONProvider
import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash

from notifier import get_notifications_for_role, record_notification

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-change-this-secret")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


class CustomJSONProvider(DefaultJSONProvider):
    def default(self, obj):
        if isinstance(obj, timedelta):
            total_seconds = int(obj.total_seconds())
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            seconds = total_seconds % 60
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, (datetime, date, time)):
            return obj.isoformat()
        return super().default(obj)


app.json_provider_class = CustomJSONProvider
app.json = CustomJSONProvider(app)


def ensure_database_schema():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SHOW COLUMNS FROM classes")
        class_columns = {row[0] for row in cursor.fetchall()}
        if "homeroom_teacher_id" not in class_columns:
            cursor.execute(
                """
                ALTER TABLE classes
                ADD COLUMN homeroom_teacher_id INT NULL,
                ADD CONSTRAINT fk_class_homeroom_teacher
                FOREIGN KEY (homeroom_teacher_id) REFERENCES users(id) ON DELETE SET NULL
                """
            )

        cursor.execute("SHOW COLUMNS FROM subjects")
        subject_columns = {row[0] for row in cursor.fetchall()}
        if "teacher_user_id" not in subject_columns:
            cursor.execute(
                """
                ALTER TABLE subjects
                ADD COLUMN teacher_user_id INT NULL,
                ADD CONSTRAINT fk_subject_teacher
                FOREIGN KEY (teacher_user_id) REFERENCES users(id) ON DELETE SET NULL
                """
            )

        conn.commit()
    finally:
        cursor.close()
        conn.close()


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 401):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@app.errorhandler(AuthError)
def handle_auth_error(err: AuthError):
    return jsonify({"error": err.message}), err.status_code


def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "Bytyqi.1"),
        database=os.getenv("DB_NAME", "school_management_db"),
    )


ensure_database_schema()


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def log_audit(
    cursor,
    actor: dict | None,
    action: str,
    entity_type: str,
    entity_id: int | str | None = None,
    details: dict | None = None,
):
    actor_id = actor["id"] if actor else None
    actor_role = actor["role"] if actor else "system"
    details_str = json.dumps(details, ensure_ascii=False, default=str) if details is not None else None
    cursor.execute(
        """
        INSERT INTO audit_logs (actor_user_id, actor_role, action, entity_type, entity_id, details_json)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (actor_id, actor_role, action, entity_type, str(entity_id) if entity_id is not None else None, details_str),
    )


def notify_parents_for_student(
    cursor,
    student_id: int,
    event_type: str,
    title: str,
    message: str,
    include_admin_email: bool = False,
):
    cursor.execute(
        """
        SELECT DISTINCT u.email, u.full_name, psl.relationship_type
        FROM parent_student_links psl
        JOIN users u ON u.id = psl.parent_user_id
        WHERE psl.student_id = %s
          AND u.status = 'active'
          AND u.email IS NOT NULL
          AND u.email <> ''
        """,
        (student_id,),
    )
    parents = cursor.fetchall()
    recipients = [(p["email"].strip().lower(), p["full_name"]) for p in parents if p.get("email")]

    if include_admin_email:
        admin_mail = os.getenv("ADMIN_NOTIFICATION_EMAIL", "suelabytyqi6@gmail.com").strip().lower()
        if admin_mail and all(mail != admin_mail for mail, _ in recipients):
            recipients.append((admin_mail, "Administrator"))

    if recipients:
        for idx, (mail, pname) in enumerate(recipients):
            personalized_msg = f"Përshëndetje {pname},\n\n{message}"
            record_notification(
                event_type=event_type,
                title=title,
                message=personalized_msg,
                target_roles=["parent"] if idx == 0 else [],
                recipient_email=mail,
            )
    else:
        record_notification(
            event_type=event_type,
            title=title,
            message=message,
            target_roles=["parent"],
        )


def get_current_user() -> dict | None:
    user_id = session.get("user_id")
    if not user_id:
        return None
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id, full_name, email, role, status FROM users WHERE id = %s",
            (user_id,),
        )
        user = cursor.fetchone()
        if not user or user["status"] != "active":
            session.clear()
            return None
        return user
    finally:
        cursor.close()
        conn.close()


def require_auth() -> dict:
    user = get_current_user()
    if not user:
        raise AuthError("Kërkohet autentikim aktiv.", 401)
    return user


def require_role(*allowed_roles: str) -> dict:
    user = require_auth()
    if user["role"] not in allowed_roles:
        raise AuthError("Nuk keni të drejta të mjaftueshme për këtë veprim.", 403)
    return user


def get_allowed_student_ids(cursor, user: dict) -> list[int] | None:
    role = user["role"]
    if role == "admin":
        cursor.execute("SELECT id FROM students")
        return [int(r["id"]) for r in cursor.fetchall()]
    if role == "teacher":
        cursor.execute(
            """
            SELECT DISTINCT st.id
            FROM students st
            LEFT JOIN class_schedules cs ON cs.class_id = st.class_id
            LEFT JOIN classes c ON c.id = st.class_id
            LEFT JOIN subjects sub ON sub.id = cs.subject_id
            WHERE c.homeroom_teacher_id = %s
               OR cs.teacher_user_id = %s
               OR sub.teacher_user_id = %s
            """,
            (user["id"], user["id"], user["id"]),
        )
        return [int(r["id"]) for r in cursor.fetchall()]
    if role == "student":
        cursor.execute("SELECT id FROM students WHERE user_id = %s", (user["id"],))
        return [int(r["id"]) for r in cursor.fetchall()]
    if role == "parent":
        cursor.execute(
            "SELECT student_id FROM parent_student_links WHERE parent_user_id = %s",
            (user["id"],),
        )
        return [int(r["student_id"]) for r in cursor.fetchall()]
    return []


def teacher_can_access_subject_or_class(
    cursor,
    user: dict,
    subject_id=None,
    class_id=None,
) -> bool:
    if user["role"] == "admin":
        return True
    if user["role"] != "teacher":
        return False

    if subject_id is not None:
        cursor.execute(
            """
            SELECT 1
            FROM subjects sub
            LEFT JOIN class_schedules cs ON cs.subject_id = sub.id
            WHERE sub.id = %s
              AND (sub.teacher_user_id = %s OR cs.teacher_user_id = %s)
            LIMIT 1
            """,
            (subject_id, user["id"], user["id"]),
        )
        if not cursor.fetchone():
            cursor.execute(
                """
                SELECT 1
                FROM classes c
                JOIN subjects sub ON sub.id = %s
                WHERE c.homeroom_teacher_id = %s
                LIMIT 1
                """,
                (subject_id, user["id"]),
            )
            if not cursor.fetchone():
                return False

    if class_id is not None:
        cursor.execute(
            """
            SELECT 1
            FROM class_schedules cs
            WHERE cs.class_id = %s
              AND cs.teacher_user_id = %s
            LIMIT 1
            """,
            (class_id, user["id"]),
        )
        if not cursor.fetchone():
            return False

    return True


def serialize_row(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if isinstance(v, timedelta):
            total_seconds = int(v.total_seconds())
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            seconds = total_seconds % 60
            out[k] = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        elif isinstance(v, Decimal):
            out[k] = float(v)
        elif hasattr(v, "isoformat"):
            out[k] = v.isoformat(sep=" ", timespec="seconds") if isinstance(v, datetime) else v.isoformat()
        elif isinstance(v, bytes):
            out[k] = v.decode("utf-8", errors="ignore")
        else:
            out[k] = v
    return out


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health/db")
def health_db():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT DATABASE() AS db_name, VERSION() AS version")
        info = cursor.fetchone() or {}
        return jsonify({"status": "ok", "database": info})
    finally:
        cursor.close()
        conn.close()


# -------------------- AUTH --------------------

@app.post("/api/auth/signup")
def signup():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or "student").strip().lower()

    if role not in ("student", "parent", "teacher"):
        return jsonify({"error": "Roli i zgjedhur nuk lejohet gjatë regjistrimit."}), 400
    if not full_name or not email or len(password) < 6:
        return jsonify({"error": "Plotësoni emrin, email-in dhe fjalëkalimin (min. 6 karaktere)."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            return jsonify({"error": "Ky email është tashmë i regjistruar."}), 409

        pw_hash = generate_password_hash(password)
        cursor.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role, status)
            VALUES (%s, %s, %s, %s, 'pending')
            """,
            (full_name, email, pw_hash, role),
        )
        new_id = cursor.lastrowid
        log_audit(cursor, None, "auth.signup", "user", new_id, {"email": email, "role": role, "status": "pending"})
        conn.commit()

        cursor.execute("SELECT email FROM users WHERE role = 'admin' AND status = 'active'")
        admin_emails = {
            (row["email"] or "").strip().lower()
            for row in cursor.fetchall()
            if row.get("email")
        }

        primary_admin_email = os.getenv("ADMIN_NOTIFICATION_EMAIL", "suelabytyqi6@gmail.com").strip().lower()
        if primary_admin_email:
            admin_emails.add(primary_admin_email)

        role_labels = {
            "student": "Nxënës (student)",
            "parent": "Prind (parent)",
            "teacher": "Mësues (teacher)",
        }
        role_display = role_labels.get(role, role)
        registered_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        email_body = (
            f"Përshëndetje Administrator,\n\n"
            f"Një regjistrim i ri është kryer në Sistemin e Menaxhimit të Shkollave:\n\n"
            f"- Emri i plotë: {full_name}\n"
            f"- Email: {email}\n"
            f"- Kategoria / Roli: {role_display}\n"
            f"- Statusi aktual: Në pritje (pending)\n"
            f"- ID e përdoruesit: #{new_id}\n"
            f"- Koha e regjistrimit: {registered_at}\n\n"
            f"Hyni në panelin e administratorit për ta pranuar ose refuzuar këtë kërkesë."
        )

        if admin_emails:
            for idx, target_email in enumerate(sorted(admin_emails)):
                record_notification(
                    event_type="signup",
                    title=f"Regjistrim i ri ({role_display}): {full_name}",
                    message=email_body,
                    target_roles=["admin"] if idx == 0 else [],
                    recipient_email=target_email,
                )
        else:
            record_notification(
                event_type="signup",
                title=f"Regjistrim i ri ({role_display}): {full_name}",
                message=email_body,
                target_roles=["admin"],
            )

        return jsonify({
            "message": "Llogaria u regjistrua me status 'pending'. Prisni miratimin nga administratori.",
            "user_id": new_id,
        }), 201
    finally:
        cursor.close()
        conn.close()


@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Jepni email-in dhe fjalëkalimin."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id, full_name, email, password_hash, role, status FROM users WHERE email = %s",
            (email,),
        )
        user = cursor.fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Kredencialet janë të pasakta."}), 401
        if user["status"] != "active":
            return jsonify({"error": f"Llogaria juaj ka statusin '{user['status']}'."}), 403

        session.clear()
        session["user_id"] = user["id"]
        clean_user = {k: v for k, v in user.items() if k != "password_hash"}
        log_audit(cursor, clean_user, "auth.login", "user", user["id"], {"method": "password"})
        conn.commit()
        return jsonify({"user": clean_user})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/auth/logout")
def logout():
    user = get_current_user()
    if user:
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            log_audit(cursor, user, "auth.logout", "user", user["id"])
            conn.commit()
        finally:
            cursor.close()
            conn.close()
    session.clear()
    return jsonify({"message": "U shkyçët me sukses."})


@app.get("/api/auth/me")
def auth_me():
    return jsonify({"user": get_current_user()})


@app.post("/api/auth/qr/create")
def create_qr_login():
    token = secrets.token_urlsafe(24)
    expires_at = utc_now_naive() + timedelta(minutes=5)

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO qr_login_tokens (qr_token, status, expires_at)
            VALUES (%s, 'pending', %s)
            """,
            (token, expires_at),
        )
        log_audit(cursor, get_current_user(), "auth.qr.create", "qr_login_token", token)
        conn.commit()
        return jsonify({
            "qr_token": token,
            "expires_at": expires_at.isoformat(sep=" ", timespec="seconds"),
        }), 201
    finally:
        cursor.close()
        conn.close()


@app.post("/api/auth/qr/approve")
def approve_qr_login():
    user = require_auth()
    data = request.get_json(silent=True) or {}
    token = (data.get("qr_token") or "").strip()
    if not token:
        return jsonify({"error": "Kërkohet qr_token."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM qr_login_tokens WHERE qr_token = %s", (token,))
        qr = cursor.fetchone()
        if not qr:
            return jsonify({"error": "Tokeni QR nuk u gjet."}), 404
        if utc_now_naive() > qr["expires_at"]:
            cursor.execute("UPDATE qr_login_tokens SET status = 'expired' WHERE id = %s", (qr["id"],))
            conn.commit()
            return jsonify({"error": "Tokeni QR ka skaduar."}), 400
        if qr["status"] != "pending":
            return jsonify({"error": f"Tokeni QR është tashmë '{qr['status']}'."}), 400

        cursor.execute(
            """
            UPDATE qr_login_tokens
            SET status = 'approved', approved_by_user_id = %s, approved_at = %s
            WHERE id = %s
            """,
            (user["id"], utc_now_naive(), qr["id"]),
        )
        log_audit(cursor, user, "auth.qr.approve", "qr_login_token", qr["id"], {"approved_for_user_id": user["id"]})
        conn.commit()
        return jsonify({"message": "Kyçja me QR u miratua."})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/auth/qr/exchange")
def exchange_qr_login():
    data = request.get_json(silent=True) or {}
    token = (data.get("qr_token") or "").strip()
    if not token:
        return jsonify({"error": "Kërkohet qr_token."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM qr_login_tokens WHERE qr_token = %s", (token,))
        qr = cursor.fetchone()
        if not qr:
            return jsonify({"error": "Tokeni QR nuk u gjet."}), 404
        if utc_now_naive() > qr["expires_at"]:
            cursor.execute("UPDATE qr_login_tokens SET status = 'expired' WHERE id = %s", (qr["id"],))
            conn.commit()
            return jsonify({"error": "Tokeni QR ka skaduar."}), 400
        if qr["status"] == "pending":
            return jsonify({"message": "Në pritje të miratimit..."}), 202
        if qr["status"] != "approved" or not qr["approved_by_user_id"]:
            return jsonify({"error": "Tokeni QR nuk është i vlefshëm për kyçje."}), 400

        cursor.execute(
            "SELECT id, full_name, email, role, status FROM users WHERE id = %s",
            (qr["approved_by_user_id"],),
        )
        target_user = cursor.fetchone()
        if not target_user or target_user["status"] != "active":
            return jsonify({"error": "Përdoruesi i lidhur me QR nuk është aktiv."}), 403

        cursor.execute(
            """
            UPDATE qr_login_tokens
            SET status = 'consumed', consumed_at = %s
            WHERE id = %s
            """,
            (utc_now_naive(), qr["id"]),
        )
        session.clear()
        session["user_id"] = target_user["id"]
        log_audit(cursor, target_user, "auth.qr.login", "user", target_user["id"], {"qr_id": qr["id"]})
        conn.commit()
        return jsonify({"user": target_user})
    finally:
        cursor.close()
        conn.close()


# -------------------- ATTENDANCE --------------------

@app.post("/api/attendance/qr/session")
def create_attendance_session():
    user = require_role("admin", "teacher")
    data = request.get_json(silent=True) or {}
    class_id = data.get("class_id")
    subject_id = data.get("subject_id") or None
    lesson_date = data.get("lesson_date")
    ttl_minutes = int(data.get("ttl_minutes") or 15)

    if not class_id or not lesson_date:
        return jsonify({"error": "Kërkohen class_id dhe lesson_date."}), 400
    ttl_minutes = max(1, min(120, ttl_minutes))

    conn_check = get_db_connection()
    cursor_check = conn_check.cursor(dictionary=True)
    try:
        if not teacher_can_access_subject_or_class(
            cursor_check,
            user,
            subject_id=subject_id,
            class_id=class_id,
        ):
            return jsonify({"error": "Nuk keni të drejtë për këtë klasë ose lëndë."}), 403
    finally:
        cursor_check.close()
        conn_check.close()

    token = secrets.token_urlsafe(24)
    expires_at = utc_now_naive() + timedelta(minutes=ttl_minutes)

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO attendance_qr_sessions
              (qr_token, class_id, subject_id, lesson_date, created_by, expires_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (token, class_id, subject_id, lesson_date, user["id"], expires_at),
        )
        session_id = cursor.lastrowid
        log_audit(cursor, user, "attendance.qr.session", "attendance_qr_session", session_id, {
            "class_id": class_id,
            "subject_id": subject_id,
            "lesson_date": lesson_date,
        })
        conn.commit()
        return jsonify({
            "attendance_qr_token": token,
            "expires_at": expires_at.isoformat(sep=" ", timespec="seconds"),
        }), 201
    finally:
        cursor.close()
        conn.close()


@app.post("/api/attendance/qr/check-in")
def qr_check_in():
    user = require_role("student")
    data = request.get_json(silent=True) or {}
    token = (data.get("qr_token") or "").strip()
    if not token:
        return jsonify({"error": "Kërkohet qr_token."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM attendance_qr_sessions WHERE qr_token = %s", (token,))
        qr_sess = cursor.fetchone()
        if not qr_sess:
            return jsonify({"error": "Sesioni QR i prezencës nuk u gjet."}), 404
        if utc_now_naive() > qr_sess["expires_at"]:
            return jsonify({"error": "Sesioni QR i prezencës ka skaduar."}), 400

        cursor.execute("SELECT id, class_id, full_name FROM students WHERE user_id = %s", (user["id"],))
        student = cursor.fetchone()
        if not student:
            return jsonify({"error": "Profili i nxënësit nuk është i lidhur me këtë llogari."}), 404

        cursor.execute(
            """
            SELECT id FROM attendance_records
            WHERE student_id = %s AND class_id = %s AND lesson_date = %s
              AND ((%s IS NULL AND subject_id IS NULL) OR subject_id = %s)
            """,
            (student["id"], qr_sess["class_id"], qr_sess["lesson_date"], qr_sess["subject_id"], qr_sess["subject_id"]),
        )
        existing = cursor.fetchone()
        if existing:
            cursor.execute(
                """
                UPDATE attendance_records
                SET status = 'present', method = 'qr', marked_by = %s
                WHERE id = %s
                """,
                (user["id"], existing["id"]),
            )
            rec_id = existing["id"]
        else:
            cursor.execute(
                """
                INSERT INTO attendance_records
                  (student_id, class_id, subject_id, lesson_date, status, method, marked_by)
                VALUES (%s, %s, %s, %s, 'present', 'qr', %s)
                """,
                (student["id"], qr_sess["class_id"], qr_sess["subject_id"], qr_sess["lesson_date"], user["id"]),
            )
            rec_id = cursor.lastrowid

        log_audit(cursor, user, "attendance.qr.checkin", "attendance_record", rec_id, {
            "student_id": student["id"],
            "lesson_date": str(qr_sess["lesson_date"]),
        })
        conn.commit()
        return jsonify({"message": f"Prezenca u regjistrua me QR për {student['full_name']}."})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/attendance/manual")
def mark_manual_attendance():
    user = require_role("admin", "teacher")
    data = request.get_json(silent=True) or {}
    student_id = data.get("student_id")
    class_id = data.get("class_id")
    subject_id = data.get("subject_id") or None
    lesson_date = data.get("lesson_date")
    status = (data.get("status") or "present").strip().lower()

    if status not in ("present", "late", "absent"):
        return jsonify({"error": "Status i pavlefshëm i prezencës."}), 400
    if not student_id or not class_id or not lesson_date:
        return jsonify({"error": "Kërkohen student_id, class_id dhe lesson_date."}), 400

    conn_check = get_db_connection()
    cursor_check = conn_check.cursor(dictionary=True)
    try:
        if not teacher_can_access_subject_or_class(
            cursor_check,
            user,
            subject_id=subject_id,
            class_id=class_id,
        ):
            return jsonify({"error": "Nuk keni të drejtë për këtë klasë ose lëndë."}), 403
        cursor_check.execute("SELECT id FROM students WHERE id = %s", (student_id,))
        student_row = cursor_check.fetchone()
        if not student_row:
            return jsonify({"error": "Nxënësi nuk u gjet."}), 404
        allowed_ids = get_allowed_student_ids(cursor_check, user)
        if allowed_ids is not None and int(student_id) not in allowed_ids:
            return jsonify({"error": "Nuk keni të drejtë për këtë nxënës."}), 403
    finally:
        cursor_check.close()
        conn_check.close()

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id FROM attendance_records
            WHERE student_id = %s AND class_id = %s AND lesson_date = %s
              AND ((%s IS NULL AND subject_id IS NULL) OR subject_id = %s)
            """,
            (student_id, class_id, lesson_date, subject_id, subject_id),
        )
        existing = cursor.fetchone()
        if existing:
            cursor.execute(
                """
                UPDATE attendance_records
                SET status = %s, method = 'manual', marked_by = %s
                WHERE id = %s
                """,
                (status, user["id"], existing["id"]),
            )
            rec_id = existing["id"]
        else:
            cursor.execute(
                """
                INSERT INTO attendance_records
                  (student_id, class_id, subject_id, lesson_date, status, method, marked_by)
                VALUES (%s, %s, %s, %s, %s, 'manual', %s)
                """,
                (student_id, class_id, subject_id, lesson_date, status, user["id"]),
            )
            rec_id = cursor.lastrowid

        log_audit(cursor, user, "attendance.manual", "attendance_record", rec_id, {
            "student_id": student_id,
            "class_id": class_id,
            "lesson_date": lesson_date,
            "status": status,
        })

        if status == "absent":
            cursor.execute("SELECT full_name FROM students WHERE id = %s", (student_id,))
            st_row = cursor.fetchone()
            st_name = st_row["full_name"] if st_row else f"Nxënësi #{student_id}"
            notify_parents_for_student(
                cursor,
                student_id=int(student_id),
                event_type="attendance_absent",
                title=f"Mungesë e regjistruar: {st_name}",
                message=f"Nxënësi/ja {st_name} është shënuar me mungesë (absent) më datë {lesson_date}.",
                include_admin_email=True,
            )

        conn.commit()
        return jsonify({"message": "Prezenca u regjistrua me sukses."}), 201
    finally:
        cursor.close()
        conn.close()


# -------------------- GRADES --------------------

@app.post("/api/grades")
def create_grade():
    user = require_role("admin", "teacher")
    data = request.get_json(silent=True) or {}
    student_id = data.get("student_id")
    subject_id = data.get("subject_id")
    grade_value = data.get("grade_value")
    grade_type = (data.get("grade_type") or "exam").strip()
    comment = (data.get("comment") or "").strip() or None

    if not student_id or not subject_id or grade_value is None or grade_value == "":
        return jsonify({"error": "Kërkohen student_id, subject_id dhe grade_value."}), 400

    try:
        val = float(grade_value)
    except ValueError:
        return jsonify({"error": "Nota duhet të jetë numër."}), 400
    if val < 0 or val > 100:
        return jsonify({"error": "Nota duhet të jetë ndërmjet 0 dhe 100."}), 400

    conn_check = get_db_connection()
    cursor_check = conn_check.cursor(dictionary=True)
    try:
        if not teacher_can_access_subject_or_class(
            cursor_check,
            user,
            subject_id=subject_id,
        ):
            return jsonify({"error": "Nuk keni të drejtë për këtë lëndë."}), 403
        allowed_ids = get_allowed_student_ids(cursor_check, user)
        if allowed_ids is not None and int(student_id) not in allowed_ids:
            return jsonify({"error": "Nuk keni të drejtë për këtë nxënës."}), 403
    finally:
        cursor_check.close()
        conn_check.close()

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT full_name FROM students WHERE id = %s", (student_id,))
        st = cursor.fetchone()
        cursor.execute("SELECT subject_name FROM subjects WHERE id = %s", (subject_id,))
        sub = cursor.fetchone()

        cursor.execute(
            """
            INSERT INTO grades (student_id, subject_id, teacher_user_id, grade_value, grade_type, comment)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (student_id, subject_id, user["id"], val, grade_type, comment),
        )
        grade_id = cursor.lastrowid
        log_audit(cursor, user, "grade.create", "grade", grade_id, {
            "student_id": student_id,
            "subject_id": subject_id,
            "grade_value": val,
        })

        st_label = st["full_name"] if st else f"Nxënësi #{student_id}"
        sub_label = sub["subject_name"] if sub else f"Lënda #{subject_id}"
        low_grade_threshold = float(os.getenv("LOW_GRADE_THRESHOLD", "50"))
        if val < low_grade_threshold:
            notify_parents_for_student(
                cursor,
                student_id=int(student_id),
                event_type="low_grade",
                title=f"Notë nën prag ({val}) për {st_label}",
                message=f"Për nxënësin/en {st_label} u regjistrua nota {val} ({grade_type}) në lëndën {sub_label} (nën pragun {low_grade_threshold}).",
                include_admin_email=True,
            )

        conn.commit()

        record_notification(
            event_type="grade",
            title="Notë e re e regjistruar",
            message=f"{st_label} — {sub_label}: {val} ({grade_type})",
            target_roles=["student", "parent", "teacher", "admin"],
        )
        return jsonify({"message": "Nota u regjistrua me sukses.", "grade_id": grade_id}), 201
    finally:
        cursor.close()
        conn.close()


# -------------------- CANCELLATIONS & SYLLABI --------------------

@app.post("/api/cancellations")
def create_cancellation():
    user = require_role("admin", "teacher")
    data = request.get_json(silent=True) or {}
    class_id = data.get("class_id")
    subject_id = data.get("subject_id") or None
    event_date = data.get("event_date")
    status = (data.get("status") or "cancelled").strip().lower()
    reason = (data.get("reason") or "").strip()
    new_start_time = data.get("new_start_time") or None
    new_end_time = data.get("new_end_time") or None

    if status not in ("cancelled", "rescheduled"):
        return jsonify({"error": "Status i pavlefshëm."}), 400
    if not class_id or not event_date or not reason:
        return jsonify({"error": "Kërkohen class_id, event_date dhe reason."}), 400

    conn_check = get_db_connection()
    cursor_check = conn_check.cursor(dictionary=True)
    try:
        if not teacher_can_access_subject_or_class(
            cursor_check,
            user,
            subject_id=subject_id,
            class_id=class_id,
        ):
            return jsonify({"error": "Nuk keni të drejtë për këtë klasë ose lëndë."}), 403
    finally:
        cursor_check.close()
        conn_check.close()

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO schedule_cancellations
              (class_id, subject_id, event_date, status, reason, new_start_time, new_end_time, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (class_id, subject_id, event_date, status, reason, new_start_time, new_end_time, user["id"]),
        )
        cancel_id = cursor.lastrowid
        log_audit(cursor, user, "schedule.cancellation.create", "schedule_cancellation", cancel_id, {
            "class_id": class_id,
            "event_date": event_date,
            "status": status,
        })
        conn.commit()

        record_notification(
            event_type="cancellation",
            title=f"Ndryshim orari ({status})",
            message=f"Data {event_date}: {reason}",
            target_roles=["student", "parent", "teacher", "admin"],
        )
        return jsonify({"message": "Ndryshimi i orarit u ruajt.", "id": cancel_id}), 201
    finally:
        cursor.close()
        conn.close()


@app.post("/api/syllabi")
def create_syllabus():
    user = require_role("admin", "teacher")
    data = request.get_json(silent=True) or {}
    subject_id = data.get("subject_id")
    class_id = data.get("class_id") or None
    academic_year = (data.get("academic_year") or "2026-2027").strip()
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip() or None

    if not subject_id or not title:
        return jsonify({"error": "Kërkohen subject_id dhe title."}), 400

    conn_check = get_db_connection()
    cursor_check = conn_check.cursor(dictionary=True)
    try:
        if not teacher_can_access_subject_or_class(
            cursor_check,
            user,
            subject_id=subject_id,
            class_id=class_id,
        ):
            return jsonify({"error": "Nuk keni të drejtë për këtë klasë ose lëndë."}), 403
    finally:
        cursor_check.close()
        conn_check.close()

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO syllabi (subject_id, class_id, academic_year, title, description, updated_by)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (subject_id, class_id, academic_year, title, description, user["id"]),
        )
        syl_id = cursor.lastrowid
        log_audit(cursor, user, "syllabus.create", "syllabus", syl_id, {
            "subject_id": subject_id,
            "class_id": class_id,
            "title": title,
        })
        conn.commit()
        return jsonify({"message": "Planprogrami u ruajt me sukses.", "id": syl_id}), 201
    finally:
        cursor.close()
        conn.close()


# -------------------- HOMEWORK --------------------

@app.get("/api/homework")
def list_homework():
    user = require_auth()
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        allowed_ids = get_allowed_student_ids(cursor, user)
        if user["role"] == "admin":
            cursor.execute(
                """
            SELECT hw.*, c.name AS class_name, sub.subject_name, sub.code AS subject_code,
                   u.full_name AS teacher_name
            FROM homework_assignments hw
            JOIN classes c ON c.id = hw.class_id
            JOIN subjects sub ON sub.id = hw.subject_id
            LEFT JOIN users u ON u.id = hw.teacher_user_id
            ORDER BY hw.due_date ASC, hw.id DESC
                """
            )
            assignments = [serialize_row(r) for r in cursor.fetchall()]
        elif allowed_ids:
            student_placeholders = ",".join(["%s"] * len(allowed_ids))
            cursor.execute(
                f"SELECT DISTINCT class_id FROM students WHERE id IN ({student_placeholders}) AND class_id IS NOT NULL",
                tuple(allowed_ids),
            )
            class_ids = [row["class_id"] for row in cursor.fetchall()]
            if class_ids:
                class_placeholders = ",".join(["%s"] * len(class_ids))
                cursor.execute(
                    f"""
                    SELECT hw.*, c.name AS class_name, sub.subject_name, sub.code AS subject_code,
                           u.full_name AS teacher_name
                    FROM homework_assignments hw
                    JOIN classes c ON c.id = hw.class_id
                    JOIN subjects sub ON sub.id = hw.subject_id
                    LEFT JOIN users u ON u.id = hw.teacher_user_id
                    WHERE hw.class_id IN ({class_placeholders})
                    ORDER BY hw.due_date ASC, hw.id DESC
                    """,
                    tuple(class_ids),
                )
                assignments = [serialize_row(r) for r in cursor.fetchall()]
            else:
                assignments = []
        else:
            assignments = []

        submissions = []
        if allowed_ids:
            placeholders = ",".join(["%s"] * len(allowed_ids))
            cursor.execute(
                f"""
                SELECT hws.*, st.full_name AS student_name, st.student_code,
                       hw.title AS assignment_title
                FROM homework_submissions hws
                JOIN students st ON st.id = hws.student_id
                JOIN homework_assignments hw ON hw.id = hws.assignment_id
                WHERE hws.student_id IN ({placeholders})
                ORDER BY hws.submitted_at DESC, hws.id DESC
                """,
                tuple(allowed_ids),
            )
            submissions = [serialize_row(r) for r in cursor.fetchall()]

        return jsonify({"assignments": assignments, "submissions": submissions})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/homework")
def create_homework():
    user = require_role("admin", "teacher")
    data = request.get_json(silent=True) or {}
    class_id = data.get("class_id")
    subject_id = data.get("subject_id")
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip() or None
    due_date = (data.get("due_date") or "").strip()

    if not all([class_id, subject_id, title, due_date]):
        return jsonify({"error": "Kërkohen class_id, subject_id, title dhe due_date."}), 400

    conn_check = get_db_connection()
    cursor_check = conn_check.cursor(dictionary=True)
    try:
        if not teacher_can_access_subject_or_class(cursor_check, user, subject_id=subject_id, class_id=class_id):
            return jsonify({"error": "Nuk keni të drejtë për këtë klasë ose lëndë."}), 403
    finally:
        cursor_check.close()
        conn_check.close()

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO homework_assignments
              (class_id, subject_id, teacher_user_id, title, description, due_date)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (class_id, subject_id, user["id"], title, description, due_date),
        )
        hw_id = cursor.lastrowid
        log_audit(cursor, user, "homework.create", "homework_assignment", hw_id, {
            "class_id": class_id,
            "subject_id": subject_id,
            "title": title,
            "due_date": due_date,
        })
        conn.commit()
        record_notification(
            event_type="homework",
            title=f"Detyrë e re shtëpie: {title}",
            message=f"Afati i dorëzimit: {due_date}",
            target_roles=["student", "parent", "teacher", "admin"],
        )
        return jsonify({"message": "Detyra e shtëpisë u publikua.", "id": hw_id}), 201
    finally:
        cursor.close()
        conn.close()


@app.post("/api/homework/<int:assignment_id>/submit")
def submit_homework(assignment_id: int):
    user = require_role("student")
    data = request.get_json(silent=True) or {}
    submission_text = (data.get("submission_text") or "").strip() or None
    submission_url = (data.get("submission_url") or "").strip() or None

    if not submission_text and not submission_url:
        return jsonify({"error": "Shkruani përgjigjen ose jepni një link dorëzimi."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id, due_date FROM homework_assignments WHERE id = %s", (assignment_id,))
        hw = cursor.fetchone()
        if not hw:
            return jsonify({"error": "Detyra nuk u gjet."}), 404

        cursor.execute("SELECT id FROM students WHERE user_id = %s", (user["id"],))
        student = cursor.fetchone()
        if not student:
            return jsonify({"error": "Profili i nxënësit nuk u gjet."}), 404

        due_dt = hw["due_date"].date() if isinstance(hw["due_date"], datetime) else hw["due_date"]
        status = "late" if date.today() > due_dt else "submitted"
        cursor.execute(
            """
            INSERT INTO homework_submissions
              (assignment_id, student_id, submission_text, submission_url, status)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
              submission_text = VALUES(submission_text),
              submission_url = VALUES(submission_url),
              status = VALUES(status),
              submitted_at = CURRENT_TIMESTAMP
            """,
            (assignment_id, student["id"], submission_text, submission_url, status),
        )
        log_audit(cursor, user, "homework.submit", "homework_submission", assignment_id, {
            "student_id": student["id"],
            "status": status,
        })
        conn.commit()
        return jsonify({"message": "Detyra u dorëzua me sukses.", "status": status}), 201
    finally:
        cursor.close()
        conn.close()


@app.patch("/api/homework/submissions/<int:submission_id>/grade")
def grade_homework_submission(submission_id: int):
    user = require_role("admin", "teacher")
    data = request.get_json(silent=True) or {}
    score = data.get("score")
    feedback = (data.get("teacher_feedback") or "").strip() or None

    if score is None or score == "":
        return jsonify({"error": "Kërkohet pikëzimi (score)."}), 400
    try:
        score_val = float(score)
    except ValueError:
        return jsonify({"error": "Pikët duhet të jenë numër."}), 400
    if score_val < 0 or score_val > 100:
        return jsonify({"error": "Pikët duhet të jenë ndërmjet 0 dhe 100."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE homework_submissions
            SET score = %s, teacher_feedback = %s, status = 'graded', graded_at = %s
            WHERE id = %s
            """,
            (score_val, feedback, utc_now_naive(), submission_id),
        )
        if cursor.rowcount == 0:
            return jsonify({"error": "Dorëzimi nuk u gjet."}), 404
        log_audit(cursor, user, "homework.grade", "homework_submission", submission_id, {
            "score": score_val,
        })
        conn.commit()
        return jsonify({"message": "Dorëzimi u vlerësua."})
    finally:
        cursor.close()
        conn.close()


# -------------------- DIGITAL SIGNATURES --------------------

@app.get("/api/signatures")
def list_signatures():
    user = require_auth()
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        allowed_ids = get_allowed_student_ids(cursor, user)
        if not allowed_ids:
            return jsonify({"signatures": []})

        placeholders = ",".join(["%s"] * len(allowed_ids))
        cursor.execute(
            f"""
            SELECT ds.*, st.full_name AS student_name, st.student_code,
                   u.full_name AS signer_name
            FROM document_signatures ds
            JOIN students st ON st.id = ds.student_id
            LEFT JOIN users u ON u.id = ds.signer_user_id
            WHERE ds.student_id IN ({placeholders})
            ORDER BY ds.signed_at DESC, ds.id DESC
            """,
            tuple(allowed_ids),
        )
        return jsonify({"signatures": [serialize_row(r) for r in cursor.fetchall()]})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/signatures")
def create_signature():
    user = require_auth()
    data = request.get_json(silent=True) or {}
    student_id = data.get("student_id")
    document_type = (data.get("document_type") or "other").strip()
    summary_text = (data.get("summary_text") or "").strip()
    signature_data = (data.get("signature_data") or "").strip()

    if not student_id or not summary_text or not signature_data:
        return jsonify({"error": "Kërkohen student_id, summary_text dhe signature_data."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        allowed_ids = get_allowed_student_ids(cursor, user)
        cursor.execute("SELECT id FROM students WHERE id = %s", (student_id,))
        if not cursor.fetchone():
            return jsonify({"error": "Nxënësi nuk u gjet."}), 404
        if allowed_ids is not None and int(student_id) not in allowed_ids:
            return jsonify({"error": "Nuk keni të drejtë të nënshkruani për këtë nxënës."}), 403

        raw_payload = f"{user['id']}|{student_id}|{document_type}|{summary_text}|{signature_data}|{utc_now_naive().isoformat()}"
        sig_hash = hashlib.sha256(raw_payload.encode("utf-8")).hexdigest()

        cursor.execute(
            """
            INSERT INTO document_signatures
              (signer_user_id, signer_role, student_id, document_type, summary_text, signature_data, signature_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (user["id"], user["role"], student_id, document_type, summary_text, signature_data, sig_hash),
        )
        sig_id = cursor.lastrowid
        log_audit(cursor, user, "document.sign", "document_signature", sig_id, {
            "student_id": student_id,
            "document_type": document_type,
        })
        conn.commit()
        return jsonify({"message": "Dokumenti u nënshkrua elektronikisht.", "id": sig_id, "signature_hash": sig_hash}), 201
    finally:
        cursor.close()
        conn.close()


# -------------------- ADMIN CRUD --------------------

@app.get("/api/admin/users")
def admin_list_users():
    require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id, full_name, email, role, status, created_at FROM users ORDER BY id DESC")
        return jsonify({"users": [serialize_row(r) for r in cursor.fetchall()]})
    finally:
        cursor.close()
        conn.close()


@app.patch("/api/admin/users/<int:target_user_id>")
def admin_update_user(target_user_id: int):
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    role = data.get("role")

    updates = []
    params = []
    if status in ("pending", "active", "rejected", "suspended"):
        updates.append("status = %s")
        params.append(status)
    if role in ("admin", "teacher", "student", "parent"):
        updates.append("role = %s")
        params.append(role)

    if not updates:
        return jsonify({"error": "Nuk u dërgua asnjë fushë e vlefshme për përditësim."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        params.append(target_user_id)
        cursor.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = %s", tuple(params))
        log_audit(cursor, admin, "admin.user.update", "user", target_user_id, data)
        conn.commit()
        return jsonify({"message": "Përdoruesi u përditësua."})
    finally:
        cursor.close()
        conn.close()


@app.patch("/api/admin/users/<int:target_user_id>/status")
def admin_update_user_status(target_user_id: int):
    return admin_update_user(target_user_id)


@app.post("/api/admin/users/<int:target_user_id>/approve")
def admin_approve_user(target_user_id: int):
    admin = require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id, status FROM users WHERE id = %s", (target_user_id,))
        user = cursor.fetchone()
        if not user:
            return jsonify({"error": "Përdoruesi nuk u gjet."}), 404
        cursor.execute("UPDATE users SET status = 'active' WHERE id = %s", (target_user_id,))
        log_audit(cursor, admin, "admin.user.approve", "user", target_user_id)
        conn.commit()
        return jsonify({"message": "Përdoruesi u aprovua."})
    finally:
        cursor.close()
        conn.close()


@app.delete("/api/admin/users/<int:target_user_id>/reject")
def admin_reject_user(target_user_id: int):
    admin = require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM users WHERE id = %s", (target_user_id,))
        if not cursor.fetchone():
            return jsonify({"error": "Përdoruesi nuk u gjet."}), 404
        cursor.execute("DELETE FROM users WHERE id = %s", (target_user_id,))
        log_audit(cursor, admin, "admin.user.reject", "user", target_user_id)
        conn.commit()
        return jsonify({"message": "Kërkesa e përdoruesit u refuzua."})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/admin/classes")
def admin_create_class():
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    academic_year = (data.get("academic_year") or "2026-2027").strip()

    if not name:
        return jsonify({"error": "Kërkohet emri i klasës."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO classes (name, academic_year) VALUES (%s, %s)",
            (name, academic_year),
        )
        cls_id = cursor.lastrowid
        log_audit(cursor, admin, "admin.class.create", "class", cls_id, {"name": name, "academic_year": academic_year})
        conn.commit()
        return jsonify({"message": "Klasa u shtua.", "id": cls_id}), 201
    finally:
        cursor.close()
        conn.close()


@app.patch("/api/admin/classes/<int:class_id>")
def admin_update_class(class_id: int):
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    updates = []
    params = []

    if "name" in data and (data.get("name") or "").strip():
        updates.append("name = %s")
        params.append(data["name"].strip())
    if "academic_year" in data and (data.get("academic_year") or "").strip():
        updates.append("academic_year = %s")
        params.append(data["academic_year"].strip())
    if "homeroom_teacher_id" in data:
        updates.append("homeroom_teacher_id = %s")
        params.append(data.get("homeroom_teacher_id") or None)

    if not updates:
        return jsonify({"error": "Nuk u dërgua asnjë fushë për përditësim."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        params.append(class_id)
        cursor.execute(f"UPDATE classes SET {', '.join(updates)} WHERE id = %s", tuple(params))
        if cursor.rowcount == 0:
            return jsonify({"error": "Klasa nuk u gjet."}), 404
        log_audit(cursor, admin, "admin.class.update", "class", class_id, data)
        conn.commit()
        return jsonify({"message": "Klasa u përditësua."})
    finally:
        cursor.close()
        conn.close()


@app.delete("/api/admin/classes/<int:class_id>")
def admin_delete_class(class_id: int):
    admin = require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM classes WHERE id = %s", (class_id,))
        if cursor.rowcount == 0:
            return jsonify({"error": "Klasa nuk u gjet."}), 404
        log_audit(cursor, admin, "admin.class.delete", "class", class_id)
        conn.commit()
        return jsonify({"message": "Klasa u fshi."})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/admin/subjects")
def admin_create_subject():
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip().upper()
    subject_name = (data.get("subject_name") or "").strip()

    if not code or not subject_name:
        return jsonify({"error": "Kërkohen kodi dhe emri i lëndës."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT id FROM subjects WHERE code = %s OR subject_name = %s",
            (code, subject_name),
        )
        if cursor.fetchone():
            return jsonify({"error": "Një lëndë me këtë kod ose emër ekziston tashmë."}), 409

        cursor.execute(
            "INSERT INTO subjects (subject_name, code) VALUES (%s, %s)",
            (subject_name, code),
        )
        sub_id = cursor.lastrowid
        log_audit(cursor, admin, "admin.subject.create", "subject", sub_id, {"code": code, "subject_name": subject_name})
        conn.commit()
        return jsonify({"message": "Lënda u shtua me sukses.", "id": sub_id}), 201
    finally:
        cursor.close()
        conn.close()


@app.patch("/api/admin/subjects/<int:subject_id>")
def admin_update_subject(subject_id: int):
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    updates = []
    params = []

    if "subject_name" in data and (data.get("subject_name") or "").strip():
        updates.append("subject_name = %s")
        params.append(data["subject_name"].strip())
    if "code" in data and (data.get("code") or "").strip():
        updates.append("code = %s")
        params.append(data["code"].strip().upper())
    if "teacher_user_id" in data:
        updates.append("teacher_user_id = %s")
        params.append(data.get("teacher_user_id") or None)

    if not updates:
        return jsonify({"error": "Nuk u dërgua asnjë fushë për përditësim."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        params.append(subject_id)
        cursor.execute(f"UPDATE subjects SET {', '.join(updates)} WHERE id = %s", tuple(params))
        log_audit(cursor, admin, "admin.subject.update", "subject", subject_id, data)
        conn.commit()
        return jsonify({"message": "Lënda u përditësua."})
    finally:
        cursor.close()
        conn.close()


@app.delete("/api/admin/subjects/<int:subject_id>")
def admin_delete_subject(subject_id: int):
    admin = require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM subjects WHERE id = %s", (subject_id,))
        if cursor.rowcount == 0:
            return jsonify({"error": "Lënda nuk u gjet."}), 404
        log_audit(cursor, admin, "admin.subject.delete", "subject", subject_id)
        conn.commit()
        return jsonify({"message": "Lënda u fshi."})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/admin/schedules")
def admin_create_schedule():
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    class_id = data.get("class_id")
    subject_id = data.get("subject_id")
    teacher_user_id = data.get("teacher_user_id")
    day_of_week = (data.get("day_of_week") or "").strip()
    start_time = (data.get("start_time") or "").strip()
    end_time = (data.get("end_time") or "").strip()
    room = (data.get("room") or "").strip() or None

    if not all([class_id, subject_id, teacher_user_id, day_of_week, start_time, end_time]):
        return jsonify({"error": "Plotësoni të gjitha fushat e orarit."}), 400
    if day_of_week not in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat"):
        return jsonify({"error": "Dita e javës nuk është e vlefshme."}), 400

    try:
        start_clock = time.fromisoformat(start_time)
        end_clock = time.fromisoformat(end_time)
    except ValueError:
        return jsonify({"error": "Format i pavlefshëm i orës. Përdorni HH:MM."}), 400
    if end_clock <= start_clock:
        return jsonify({"error": "Ora e mbarimit duhet të jetë pas orës së fillimit."}), 400

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT id FROM classes WHERE id = %s", (class_id,))
        if not cursor.fetchone():
            return jsonify({"error": "Klasa nuk u gjet."}), 404
        cursor.execute("SELECT id FROM subjects WHERE id = %s", (subject_id,))
        if not cursor.fetchone():
            return jsonify({"error": "Lënda nuk u gjet."}), 404
        cursor.execute("SELECT id FROM users WHERE id = %s AND role = 'teacher' AND status = 'active'", (teacher_user_id,))
        if not cursor.fetchone():
            return jsonify({"error": "Mësuesi aktiv nuk u gjet."}), 404

        cursor.execute(
            """
            SELECT id FROM class_schedules
            WHERE day_of_week = %s
              AND ((start_time < %s AND end_time > %s)
                OR (start_time < %s AND end_time > %s)
                OR (start_time >= %s AND end_time <= %s))
              AND (class_id = %s OR teacher_user_id = %s)
            LIMIT 1
            """,
            (
                day_of_week, end_time, start_time,
                end_time, start_time, start_time, end_time,
                class_id, teacher_user_id,
            ),
        )
        if cursor.fetchone():
            return jsonify({"error": "Ka konflikt me një orë tjetër në të njëjtën klasë ose për të njëjtin mësues."}), 409

        cursor.execute(
            """
            INSERT INTO class_schedules
              (class_id, subject_id, teacher_user_id, day_of_week, start_time, end_time, room)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (class_id, subject_id, teacher_user_id, day_of_week, start_time, end_time, room),
        )
        sch_id = cursor.lastrowid
        log_audit(cursor, admin, "admin.schedule.create", "class_schedule", sch_id, data)
        conn.commit()
        return jsonify({"message": "Ora u shtua në orar.", "id": sch_id}), 201
    finally:
        cursor.close()
        conn.close()


@app.get("/api/admin/schedules")
def admin_list_schedules():
    require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT cs.*, c.name AS class_name, sub.subject_name, u.full_name AS teacher_name
            FROM class_schedules cs
            JOIN classes c ON c.id = cs.class_id
            JOIN subjects sub ON sub.id = cs.subject_id
            LEFT JOIN users u ON u.id = cs.teacher_user_id
            ORDER BY FIELD(cs.day_of_week, 'Mon','Tue','Wed','Thu','Fri','Sat'), cs.start_time
            """
        )
        return jsonify({"schedules": [serialize_row(r) for r in cursor.fetchall()]})
    finally:
        cursor.close()
        conn.close()


@app.delete("/api/admin/schedules/<int:schedule_id>")
def admin_delete_schedule(schedule_id: int):
    admin = require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM class_schedules WHERE id = %s", (schedule_id,))
        if cursor.rowcount == 0:
            return jsonify({"error": "Ora nuk u gjet."}), 404
        log_audit(cursor, admin, "admin.schedule.delete", "class_schedule", schedule_id)
        conn.commit()
        return jsonify({"message": "Ora u hoq nga orari."})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/admin/students")
def admin_create_student():
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    student_code = (data.get("student_code") or "").strip()
    full_name = (data.get("full_name") or "").strip()
    class_id = data.get("class_id") or None
    user_id = data.get("user_id") or None

    if not student_code or not full_name:
        return jsonify({"error": "Kërkohen kodi dhe emri i nxënësit."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO students (student_code, full_name, class_id, user_id) VALUES (%s, %s, %s, %s)",
            (student_code, full_name, class_id, user_id),
        )
        st_id = cursor.lastrowid
        log_audit(cursor, admin, "admin.student.create", "student", st_id, {"student_code": student_code, "full_name": full_name})
        conn.commit()
        return jsonify({"message": "Nxënësi u regjistrua.", "id": st_id}), 201
    finally:
        cursor.close()
        conn.close()


@app.patch("/api/admin/students/<int:student_id>")
def admin_update_student(student_id: int):
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    updates = []
    params = []
    for key, column in (
        ("student_code", "student_code"),
        ("full_name", "full_name"),
        ("class_id", "class_id"),
        ("user_id", "user_id"),
    ):
        if key in data:
            value = data.get(key)
            if key in ("student_code", "full_name") and not (value or "").strip():
                continue
            updates.append(f"{column} = %s")
            params.append(value.strip().upper() if key == "student_code" else value.strip() if key == "full_name" else value or None)

    if not updates:
        return jsonify({"error": "Nuk u dërgua asnjë fushë për përditësim."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        params.append(student_id)
        cursor.execute(f"UPDATE students SET {', '.join(updates)} WHERE id = %s", tuple(params))
        if cursor.rowcount == 0:
            return jsonify({"error": "Nxënësi nuk u gjet."}), 404
        log_audit(cursor, admin, "admin.student.update", "student", student_id, data)
        conn.commit()
        return jsonify({"message": "Nxënësi u përditësua."})
    finally:
        cursor.close()
        conn.close()


@app.delete("/api/admin/students/<int:student_id>")
def admin_delete_student(student_id: int):
    admin = require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM students WHERE id = %s", (student_id,))
        if cursor.rowcount == 0:
            return jsonify({"error": "Nxënësi nuk u gjet."}), 404
        log_audit(cursor, admin, "admin.student.delete", "student", student_id)
        conn.commit()
        return jsonify({"message": "Nxënësi u fshi."})
    finally:
        cursor.close()
        conn.close()


@app.post("/api/admin/parent-links")
def admin_link_parent():
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    parent_user_id = data.get("parent_user_id")
    student_id = data.get("student_id")
    relationship_type = (data.get("relationship_type") or "parent").strip()

    if not parent_user_id or not student_id:
        return jsonify({"error": "Kërkohen parent_user_id dhe student_id."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT IGNORE INTO parent_student_links (parent_user_id, student_id, relationship_type)
            VALUES (%s, %s, %s)
            """,
            (parent_user_id, student_id, relationship_type),
        )
        log_audit(cursor, admin, "admin.parent.link", "parent_student_link", f"{parent_user_id}:{student_id}", data)
        conn.commit()
        return jsonify({"message": "Lidhja prind-nxënës u ruajt."}), 201
    finally:
        cursor.close()
        conn.close()


@app.post("/api/admin/calendar-events")
@app.post("/api/admin/calendar")
def admin_create_calendar_event():
    admin = require_role("admin")
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    event_type = (data.get("event_type") or "announcement").strip().lower()
    start_date = data.get("start_date")
    end_date = data.get("end_date") or start_date
    description = (data.get("description") or "").strip() or None

    if event_type not in ("holiday", "break", "exam", "announcement"):
        event_type = "announcement"
    if not title or not start_date:
        return jsonify({"error": "Kërkohen titulli dhe data e fillimit."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO school_calendar_events
              (title, event_type, start_date, end_date, description, created_by)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (title, event_type, start_date, end_date, description, admin["id"]),
        )
        ev_id = cursor.lastrowid
        log_audit(cursor, admin, "admin.calendar.create", "school_calendar_event", ev_id, {"title": title, "event_type": event_type})
        conn.commit()
        return jsonify({"message": "Ngjarja u shtua në kalendar.", "id": ev_id}), 201
    finally:
        cursor.close()
        conn.close()


# -------------------- PORTAL OVERVIEW & REPORTS --------------------

@app.get("/api/notifications")
def list_notifications():
    user = require_auth()
    return jsonify({"notifications": get_notifications_for_role(user["role"])})


@app.get("/api/portal/overview")
def portal_overview():
    user = require_auth()
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        allowed_ids = get_allowed_student_ids(cursor, user)

        cursor.execute("SELECT id, full_name, email, role, status FROM users WHERE status = 'active' ORDER BY full_name")
        active_users = [serialize_row(r) for r in cursor.fetchall()]
        teachers = [u for u in active_users if u["role"] == "teacher"]
        parents = [u for u in active_users if u["role"] == "parent"]

        pending_users = []
        all_users = []
        audit_logs = []
        if user["role"] == "admin":
            cursor.execute("SELECT id, full_name, email, role, status, created_at FROM users ORDER BY id DESC")
            all_users = [serialize_row(r) for r in cursor.fetchall()]
            pending_users = [u for u in all_users if u["status"] == "pending"]
            cursor.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 50")
            audit_logs = [serialize_row(r) for r in cursor.fetchall()]

        cursor.execute("SELECT * FROM classes ORDER BY name")
        classes = [serialize_row(r) for r in cursor.fetchall()]

        cursor.execute("SELECT * FROM subjects ORDER BY subject_name")
        subjects = [serialize_row(r) for r in cursor.fetchall()]

        if allowed_ids:
            placeholders = ",".join(["%s"] * len(allowed_ids))
            cursor.execute(
                f"""
                SELECT st.*, c.name AS class_name
                FROM students st
                LEFT JOIN classes c ON c.id = st.class_id
                WHERE st.id IN ({placeholders})
                ORDER BY st.full_name
                """,
                tuple(allowed_ids),
            )
            students = [serialize_row(r) for r in cursor.fetchall()]

            cursor.execute(
                f"""
                SELECT g.*, st.full_name AS student_name, st.student_code,
                       sub.subject_name, sub.code AS subject_code,
                       u.full_name AS teacher_name
                FROM grades g
                JOIN students st ON st.id = g.student_id
                JOIN subjects sub ON sub.id = g.subject_id
                LEFT JOIN users u ON u.id = g.teacher_user_id
                WHERE g.student_id IN ({placeholders})
                ORDER BY g.graded_at DESC, g.id DESC
                """,
                tuple(allowed_ids),
            )
            grades = [serialize_row(r) for r in cursor.fetchall()]

            cursor.execute(
                f"""
                SELECT ar.*, st.full_name AS student_name, st.student_code,
                       c.name AS class_name, sub.subject_name
                FROM attendance_records ar
                JOIN students st ON st.id = ar.student_id
                LEFT JOIN classes c ON c.id = ar.class_id
                LEFT JOIN subjects sub ON sub.id = ar.subject_id
                WHERE ar.student_id IN ({placeholders})
                ORDER BY ar.lesson_date DESC, ar.id DESC
                LIMIT 100
                """,
                tuple(allowed_ids),
            )
            attendance = [serialize_row(r) for r in cursor.fetchall()]

            cursor.execute(
                f"""
                SELECT ds.*, st.full_name AS student_name, u.full_name AS signer_name
                FROM document_signatures ds
                JOIN students st ON st.id = ds.student_id
                LEFT JOIN users u ON u.id = ds.signer_user_id
                WHERE ds.student_id IN ({placeholders})
                ORDER BY ds.id DESC
                """,
                tuple(allowed_ids),
            )
            signatures = [serialize_row(r) for r in cursor.fetchall()]
        else:
            students = []
            grades = []
            attendance = []
            signatures = []

        cursor.execute(
            """
            SELECT cs.*, c.name AS class_name, sub.subject_name, sub.code AS subject_code,
                   u.full_name AS teacher_name
            FROM class_schedules cs
            JOIN classes c ON c.id = cs.class_id
            JOIN subjects sub ON sub.id = cs.subject_id
            LEFT JOIN users u ON u.id = cs.teacher_user_id
            ORDER BY FIELD(cs.day_of_week, 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'), cs.start_time
            """
        )
        schedules = [serialize_row(r) for r in cursor.fetchall()]

        cursor.execute(
            """
            SELECT sc.*, c.name AS class_name, sub.subject_name
            FROM schedule_cancellations sc
            JOIN classes c ON c.id = sc.class_id
            LEFT JOIN subjects sub ON sub.id = sc.subject_id
            ORDER BY sc.event_date DESC, sc.id DESC
            """
        )
        cancellations = [serialize_row(r) for r in cursor.fetchall()]

        cursor.execute(
            """
            SELECT syl.*, sub.subject_name, c.name AS class_name, u.full_name AS updated_by_name
            FROM syllabi syl
            JOIN subjects sub ON sub.id = syl.subject_id
            LEFT JOIN classes c ON c.id = syl.class_id
            LEFT JOIN users u ON u.id = syl.updated_by
            ORDER BY syl.id DESC
            """
        )
        syllabi = [serialize_row(r) for r in cursor.fetchall()]

        cursor.execute("SELECT * FROM school_calendar_events ORDER BY start_date ASC")
        calendar_events = [serialize_row(r) for r in cursor.fetchall()]

        notifications = get_notifications_for_role(user["role"])

        return jsonify({
            "user": user,
            "stats": {
                "students_count": len(students),
                "classes_count": len(classes),
                "subjects_count": len(subjects),
                "grades_count": len(grades),
                "attendance_count": len(attendance),
                "pending_users_count": len(pending_users),
            },
            "teachers": teachers,
            "parents": parents,
            "all_users": all_users,
            "pending_users": pending_users,
            "classes": classes,
            "subjects": subjects,
            "students": students,
            "schedules": schedules,
            "grades": grades,
            "attendance": attendance,
            "cancellations": cancellations,
            "syllabi": syllabi,
            "calendar_events": calendar_events,
            "signatures": signatures,
            "notifications": notifications,
            "audit_logs": audit_logs,
        })
    finally:
        cursor.close()
        conn.close()


@app.get("/api/admin/reports/summary")
def export_admin_summary():
    require_role("admin")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT COUNT(*) AS value FROM students")
        students = int(cursor.fetchone()["value"])
        cursor.execute("SELECT COUNT(*) AS value FROM classes")
        classes = int(cursor.fetchone()["value"])
        cursor.execute("SELECT COUNT(*) AS value FROM subjects")
        subjects = int(cursor.fetchone()["value"])
        cursor.execute("SELECT COUNT(*) AS value, AVG(grade_value) AS average FROM grades")
        grades_row = cursor.fetchone()
        average = round(float(grades_row["average"]), 2) if grades_row["average"] is not None else 0.0
        cursor.execute("SELECT COUNT(*) AS value FROM attendance_records")
        attendance = int(cursor.fetchone()["value"])
        cursor.execute("SELECT COUNT(*) AS value FROM users WHERE status = 'pending'")
        pending_users = int(cursor.fetchone()["value"])
        return jsonify({
            "students": students,
            "classes": classes,
            "subjects": subjects,
            "grades": int(grades_row["value"]),
            "attendance": attendance,
            "pending_users": pending_users,
            "average_grade": average,
        })
    finally:
        cursor.close()
        conn.close()


@app.get("/api/admin/reports/grades.csv")
def export_grades_csv():
    require_role("admin", "teacher")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT st.student_code, st.full_name AS student_name, c.name AS class_name,
                   sub.code AS subject_code, sub.subject_name, g.grade_value, g.grade_type, g.comment, g.graded_at
            FROM grades g
            JOIN students st ON st.id = g.student_id
            LEFT JOIN classes c ON c.id = st.class_id
            JOIN subjects sub ON sub.id = g.subject_id
            ORDER BY st.full_name, sub.subject_name
            """
        )
        rows = cursor.fetchall()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Kodi Nxenesit", "Nxenesi", "Klasa", "Kodi Lendes", "Lenda", "Nota", "Lloji", "Koment", "Data"])
        for r in rows:
            writer.writerow([
                r["student_code"],
                r["student_name"],
                r["class_name"] or "",
                r["subject_code"],
                r["subject_name"],
                r["grade_value"],
                r["grade_type"],
                r["comment"] or "",
                r["graded_at"],
            ])
        return Response(
            output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=notat_shkolla.csv"},
        )
    finally:
        cursor.close()
        conn.close()


@app.get("/api/admin/reports/attendance.csv")
def export_attendance_csv():
    require_role("admin", "teacher")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT st.student_code, st.full_name AS student_name, c.name AS class_name,
                   sub.subject_name, ar.lesson_date, ar.status, ar.method
            FROM attendance_records ar
            JOIN students st ON st.id = ar.student_id
            LEFT JOIN classes c ON c.id = ar.class_id
            LEFT JOIN subjects sub ON sub.id = ar.subject_id
            ORDER BY ar.lesson_date DESC, st.full_name
            """
        )
        rows = cursor.fetchall()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Kodi Nxenesit", "Nxenesi", "Klasa", "Lenda", "Data", "Statusi", "Metoda"])
        for r in rows:
            writer.writerow([
                r["student_code"],
                r["student_name"],
                r["class_name"] or "",
                r["subject_name"] or "",
                r["lesson_date"],
                r["status"],
                r["method"],
            ])
        return Response(
            output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=prezenca_shkolla.csv"},
        )
    finally:
        cursor.close()
        conn.close()


@app.get("/api/admin/reports/summary.pdf")
def export_summary_pdf():
    require_role("admin", "teacher")
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT COUNT(*) AS cnt FROM students")
        students_cnt = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) AS cnt FROM classes")
        classes_cnt = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) AS cnt FROM subjects")
        subjects_cnt = cursor.fetchone()["cnt"]
        cursor.execute("SELECT COUNT(*) AS cnt, AVG(grade_value) AS avg_grade FROM grades")
        g_row = cursor.fetchone()

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(50, 780, "Raport Permbledhes - Sistemi i Menaxhimit te Shkolles")
        c.setFont("Helvetica", 11)
        c.drawString(50, 755, f"Gjeneruar me: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        c.drawString(50, 720, f"Numri total i nxenesve: {students_cnt}")
        c.drawString(50, 700, f"Numri total i klasave: {classes_cnt}")
        c.drawString(50, 680, f"Numri total i lendeve: {subjects_cnt}")
        c.drawString(50, 660, f"Numri total i notave: {g_row['cnt']}")
        avg_val = round(float(g_row["avg_grade"]), 2) if g_row["avg_grade"] is not None else 0.0
        c.drawString(50, 640, f"Mesatarja e pergjithshme e notave: {avg_val}")
        c.showPage()
        c.save()
        buf.seek(0)

        return Response(
            buf.getvalue(),
            mimetype="application/pdf",
            headers={"Content-Disposition": "attachment; filename=raport_permbledhes.pdf"},
        )
    finally:
        cursor.close()
        conn.close()


@app.get("/api/reports/student/<int:student_id>.pdf")
def export_student_report_pdf(student_id: int):
    user = require_auth()
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        allowed_ids = get_allowed_student_ids(cursor, user)
        if allowed_ids is not None and student_id not in allowed_ids:
            raise AuthError("Nuk keni të drejtë për raportin e këtij nxënësi.", 403)

        cursor.execute(
            """
            SELECT st.*, c.name AS class_name, c.academic_year
            FROM students st
            LEFT JOIN classes c ON c.id = st.class_id
            WHERE st.id = %s
            """,
            (student_id,),
        )
        student = cursor.fetchone()
        if not student:
            return jsonify({"error": "Nxënësi nuk u gjet."}), 404

        cursor.execute(
            """
            SELECT sub.subject_name, sub.code, g.grade_value, g.grade_type, g.graded_at
            FROM grades g
            JOIN subjects sub ON sub.id = g.subject_id
            WHERE g.student_id = %s
            ORDER BY sub.subject_name, g.graded_at DESC
            """,
            (student_id,),
        )
        student_grades = cursor.fetchall()

        cursor.execute(
            """
            SELECT status, COUNT(*) AS cnt
            FROM attendance_records
            WHERE student_id = %s
            GROUP BY status
            """,
            (student_id,),
        )
        att_counts = {r["status"]: int(r["cnt"]) for r in cursor.fetchall()}

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        width, height = A4
        y = height - 50

        c.setFont("Helvetica-Bold", 15)
        c.drawString(50, y, "Deftese / Raport Individual Nxenesit")
        y -= 24

        c.setFont("Helvetica", 11)
        c.drawString(50, y, f"Nxenesi: {student['full_name']} (Kodi: {student['student_code']})")
        y -= 18
        c.drawString(50, y, f"Klasa: {student['class_name'] or '-'} | Viti akademik: {student['academic_year'] or '-'}")
        y -= 18
        c.drawString(
            50,
            y,
            f"Prezenca: Te pranishem={att_counts.get('present', 0)}, Vonesa={att_counts.get('late', 0)}, Mungesa={att_counts.get('absent', 0)}",
        )
        y -= 26

        avg_val = (
            round(sum(float(g["grade_value"]) for g in student_grades) / len(student_grades), 2)
            if student_grades
            else 0.0
        )
        c.setFont("Helvetica-Bold", 12)
        c.drawString(50, y, f"Notat e regjistruara (Mesatarja: {avg_val})")
        y -= 20

        c.setFont("Helvetica", 10)
        if not student_grades:
            c.drawString(50, y, "Nuk ka nota te regjistruara per kete nxenes.")
            y -= 18
        else:
            for g in student_grades:
                if y < 70:
                    c.showPage()
                    c.setFont("Helvetica", 10)
                    y = height - 50
                c.drawString(
                    50,
                    y,
                    f"- {g['subject_name']} ({g['code']}): {g['grade_value']} [{g['grade_type']}]",
                )
                y -= 16

        y -= 10
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(50, max(40, y), f"Gjeneruar me: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

        c.showPage()
        c.save()
        buf.seek(0)

        filename = f"deftese_{student['student_code']}.pdf"
        return Response(
            buf.getvalue(),
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)