from functools import wraps
from flask import jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash


def hash_password(plain_password: str) -> str:
    return generate_password_hash(plain_password)


def verify_password(password_hash: str, plain_password: str) -> bool:
    if not password_hash or not plain_password:
        return False
    return check_password_hash(password_hash, plain_password)


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return {
        "id": user_id,
        "full_name": session.get("full_name", ""),
        "email": session.get("email", ""),
        "role": session.get("role", ""),
        "status": session.get("status", "active"),
    }


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Duhet te kyqeni ne sistem."}), 401
        if user.get("status") != "active":
            return jsonify({"error": "Llogaria nuk eshte aktive."}), 403
        return fn(*args, **kwargs)

    return wrapper


def role_required(*allowed_roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if user.get("role") not in allowed_roles:
                return jsonify({"error": "Nuk keni te drejte per kete veprim."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def get_accessible_student_ids(cursor, user: dict) -> list[int]:
    role = user.get("role")
    user_id = user.get("id")

    if role == "admin":
        cursor.execute("SELECT id FROM students")
        return [int(row["id"]) for row in cursor.fetchall()]

    if role == "student":
        cursor.execute("SELECT id FROM students WHERE user_id = %s", (user_id,))
        return [int(row["id"]) for row in cursor.fetchall()]

    if role == "parent":
        cursor.execute(
            "SELECT student_id FROM parent_student_links WHERE parent_user_id = %s",
            (user_id,),
        )
        return [int(row["student_id"]) for row in cursor.fetchall()]

    if role == "teacher":
        cursor.execute(
            """
            SELECT DISTINCT st.id
            FROM students st
            LEFT JOIN classes c ON c.id = st.class_id
            LEFT JOIN class_schedules cs ON cs.class_id = st.class_id
            LEFT JOIN subjects sub ON sub.id = cs.subject_id
            WHERE c.homeroom_teacher_id = %s
               OR cs.teacher_user_id = %s
               OR sub.teacher_user_id = %s
            """,
            (user_id, user_id, user_id),
        )
        return [int(row["id"]) for row in cursor.fetchall()]

    return []


def teacher_can_access_subject_or_class(cursor, user: dict, subject_id=None, class_id=None) -> bool:
    role = user.get("role")
    user_id = user.get("id")
    if role == "admin":
        return True
    if role != "teacher":
        return False

    if subject_id is not None:
        cursor.execute(
            """
            SELECT 1
            FROM subjects sub
            LEFT JOIN class_schedules cs ON cs.subject_id = sub.id
            WHERE sub.id = %s AND (sub.teacher_user_id = %s OR cs.teacher_user_id = %s)
            LIMIT 1
            """,
            (subject_id, user_id, user_id),
        )
        if not cursor.fetchone():
            return False

    if class_id is not None:
        cursor.execute(
            """
            SELECT 1
            FROM classes c
            LEFT JOIN class_schedules cs ON cs.class_id = c.id
            LEFT JOIN subjects sub ON sub.id = cs.subject_id
            WHERE c.id = %s
              AND (c.homeroom_teacher_id = %s OR cs.teacher_user_id = %s OR sub.teacher_user_id = %s)
            LIMIT 1
            """,
            (class_id, user_id, user_id, user_id),
        )
        if not cursor.fetchone():
            return False

    return True