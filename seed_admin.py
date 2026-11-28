from datetime import date, timedelta
import hashlib
import os

from dotenv import load_dotenv
import mysql.connector
from werkzeug.security import generate_password_hash

load_dotenv()


def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "Bytyqi.1"),
        database=os.getenv("DB_NAME", "school_management_db"),
    )


def get_or_create_user(cursor, full_name: str, email: str, password: str, role: str, status: str = "active") -> int:
    cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
    row = cursor.fetchone()
    if row:
        cursor.execute(
            "UPDATE users SET full_name = %s, role = %s, status = %s WHERE id = %s",
            (full_name, role, status, row["id"]),
        )
        return int(row["id"])

    cursor.execute(
        """
        INSERT INTO users (full_name, email, password_hash, role, status)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (full_name, email, generate_password_hash(password), role, status),
    )
    return int(cursor.lastrowid)


def get_or_create_class(cursor, name: str, academic_year: str) -> int:
    cursor.execute(
        "SELECT id FROM classes WHERE name = %s AND academic_year = %s",
        (name, academic_year),
    )
    row = cursor.fetchone()
    if row:
        return int(row["id"])

    cursor.execute(
        "INSERT INTO classes (name, academic_year) VALUES (%s, %s)",
        (name, academic_year),
    )
    return int(cursor.lastrowid)


def get_or_create_subject(cursor, code: str, subject_name: str) -> int:
    cursor.execute("SELECT id FROM subjects WHERE code = %s", (code,))
    row = cursor.fetchone()
    if row:
        cursor.execute(
            "UPDATE subjects SET subject_name = %s WHERE id = %s",
            (subject_name, row["id"]),
        )
        return int(row["id"])

    cursor.execute(
        "INSERT INTO subjects (code, subject_name) VALUES (%s, %s)",
        (code, subject_name),
    )
    return int(cursor.lastrowid)


def get_or_create_student(cursor, student_code: str, full_name: str, class_id: int, user_id: int) -> int:
    cursor.execute("SELECT id FROM students WHERE student_code = %s", (student_code,))
    row = cursor.fetchone()
    if row:
        cursor.execute(
            "UPDATE students SET full_name = %s, class_id = %s, user_id = %s WHERE id = %s",
            (full_name, class_id, user_id, row["id"]),
        )
        return int(row["id"])

    cursor.execute(
        """
        INSERT INTO students (student_code, full_name, class_id, user_id)
        VALUES (%s, %s, %s, %s)
        """,
        (student_code, full_name, class_id, user_id),
    )
    return int(cursor.lastrowid)


def seed_all():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    today = date.today()

    try:
        admin_id = get_or_create_user(
            cursor, "Administrator Kryesor", "admin@shkolla.edu", "Admin12345!", "admin", "active"
        )

        teachers_data = [
            ("Prof. Arben Krasniqi", "arben.krasniqi@shkolla.edu", "Mesues123!"),
            ("Prof. Lindita Berisha", "lindita.berisha@shkolla.edu", "Mesues123!"),
            ("Prof. Driton Gashi", "driton.gashi@shkolla.edu", "Mesues123!"),
            ("Prof. Valbona Hoxha", "valbona.hoxha@shkolla.edu", "Mesues123!"),
        ]
        teacher_ids = [
            get_or_create_user(cursor, name, email, pw, "teacher", "active")
            for name, email, pw in teachers_data
        ]

        class_10a = get_or_create_class(cursor, "Klasa 10-A", "2026-2027")
        class_10b = get_or_create_class(cursor, "Klasa 10-B", "2026-2027")
        class_11a = get_or_create_class(cursor, "Klasa 11-A", "2026-2027")
        class_12a = get_or_create_class(cursor, "Klasa 12-A", "2026-2027")

        subjects_spec = [
            ("MAT-101", "Matematikë"),
            ("GJS-102", "Gjuhë Shqipe dhe Letërsi"),
            ("ANG-103", "Gjuhë Angleze"),
            ("INF-104", "Informatikë dhe Programim"),
            ("FIZ-105", "Fizikë"),
            ("KIM-106", "Kimi"),
            ("HIS-107", "Histori"),
            ("GJE-108", "Gjeografi"),
        ]
        subject_ids = {
            code: get_or_create_subject(cursor, code, name)
            for code, name in subjects_spec
        }

        students_spec = [
            ("NX-2026-001", "Era Kelmendi", "era.kelmendi@shkolla.edu", class_10a),
            ("NX-2026-002", "Lorik Morina", "lorik.morina@shkolla.edu", class_10a),
            ("NX-2026-003", "Rina Shala", "rina.shala@shkolla.edu", class_10a),
            ("NX-2026-004", "Diar Bytyqi", "diar.bytyqi@shkolla.edu", class_10b),
            ("NX-2026-005", "Sara Kryeziu", "sara.kryeziu@shkolla.edu", class_11a),
            ("NX-2026-006", "Blend Ahmeti", "blend.ahmeti@shkolla.edu", class_12a),
        ]
        student_ids = {}
        for code, full_name, email, cls_id in students_spec:
            u_id = get_or_create_user(cursor, full_name, email, "Nxenes123!", "student", "active")
            st_id = get_or_create_student(cursor, code, full_name, cls_id, u_id)
            student_ids[code] = (st_id, cls_id, full_name)

        parents_spec = [
            ("Besnik Kelmendi", "besnik.kelmendi@shkolla.edu", "NX-2026-001", "Baba"),
            ("Teuta Morina", "teuta.morina@shkolla.edu", "NX-2026-002", "Nënë"),
            ("Agron Bytyqi", "agron.bytyqi@shkolla.edu", "NX-2026-004", "Baba"),
        ]
        for p_name, p_email, st_code, rel in parents_spec:
            p_id = get_or_create_user(cursor, p_name, p_email, "Prind123!", "parent", "active")
            st_id = student_ids[st_code][0]
            cursor.execute(
                """
                INSERT IGNORE INTO parent_student_links (parent_user_id, student_id, relationship_type)
                VALUES (%s, %s, %s)
                """,
                (p_id, st_id, rel),
            )

        schedules = [
            (class_10a, subject_ids["MAT-101"], teacher_ids[0], "Mon", "08:00:00", "08:45:00", "Salla 101"),
            (class_10a, subject_ids["GJS-102"], teacher_ids[1], "Mon", "08:55:00", "09:40:00", "Salla 101"),
            (class_10a, subject_ids["INF-104"], teacher_ids[2], "Tue", "08:00:00", "08:45:00", "Kabineti TIK"),
            (class_10a, subject_ids["ANG-103"], teacher_ids[3], "Wed", "09:50:00", "10:35:00", "Salla 104"),
            (class_10b, subject_ids["FIZ-105"], teacher_ids[0], "Tue", "08:55:00", "09:40:00", "Lab Fizikë"),
            (class_11a, subject_ids["INF-104"], teacher_ids[2], "Thu", "10:45:00", "11:30:00", "Kabineti TIK"),
            (class_12a, subject_ids["MAT-101"], teacher_ids[0], "Fri", "08:00:00", "08:45:00", "Salla 202"),
        ]
        for cls_id, sub_id, t_id, day, st_time, end_time, room in schedules:
            cursor.execute(
                """
                SELECT id FROM class_schedules
                WHERE class_id = %s AND day_of_week = %s AND start_time = %s
                """,
                (cls_id, day, st_time),
            )
            if not cursor.fetchone():
                cursor.execute(
                    """
                    INSERT INTO class_schedules
                      (class_id, subject_id, teacher_user_id, day_of_week, start_time, end_time, room)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (cls_id, sub_id, t_id, day, st_time, end_time, room),
                )

        grades_data = [
            ("NX-2026-001", "MAT-101", teacher_ids[0], 95.0, "provim", "Rezultat i shkëlqyeshëm në algjebër"),
            ("NX-2026-001", "INF-104", teacher_ids[2], 98.0, "projekt", "Projekt praktik me Python"),
            ("NX-2026-001", "GJS-102", teacher_ids[1], 90.0, "ese", "Analizë letrare shumë e saktë"),
            ("NX-2026-002", "MAT-101", teacher_ids[0], 82.0, "test", "Punë e mirë, nevojitet më shumë praktikë"),
            ("NX-2026-002", "ANG-103", teacher_ids[3], 88.0, "kuiz", "Komunikim i rrjedhshëm"),
            ("NX-2026-003", "INF-104", teacher_ids[2], 92.0, "projekt", "Dizajn shumë i mirë i databazës"),
            ("NX-2026-004", "FIZ-105", teacher_ids[0], 85.0, "test", "Zgjidhje e saktë e detyrave"),
            ("NX-2026-005", "INF-104", teacher_ids[2], 94.0, "provim", "Njohuri të avancuara"),
            ("NX-2026-006", "MAT-101", teacher_ids[0], 91.0, "provim", "Përgatitje e lartë për maturë"),
        ]
        for st_code, sub_code, t_id, val, g_type, comment in grades_data:
            st_id = student_ids[st_code][0]
            sub_id = subject_ids[sub_code]
            cursor.execute(
                """
                SELECT id FROM grades
                WHERE student_id = %s AND subject_id = %s AND grade_type = %s
                """,
                (st_id, sub_id, g_type),
            )
            if not cursor.fetchone():
                cursor.execute(
                    """
                    INSERT INTO grades (student_id, subject_id, teacher_user_id, grade_value, grade_type, comment)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (st_id, sub_id, t_id, val, g_type, comment),
                )

        attendance_entries = [
            ("NX-2026-001", "MAT-101", today - timedelta(days=2), "present", "qr"),
            ("NX-2026-002", "MAT-101", today - timedelta(days=2), "present", "qr"),
            ("NX-2026-003", "MAT-101", today - timedelta(days=2), "late", "manual"),
            ("NX-2026-001", "INF-104", today - timedelta(days=1), "present", "qr"),
            ("NX-2026-002", "INF-104", today - timedelta(days=1), "absent", "manual"),
            ("NX-2026-004", "FIZ-105", today - timedelta(days=1), "present", "qr"),
            ("NX-2026-005", "INF-104", today, "present", "qr"),
            ("NX-2026-006", "MAT-101", today, "present", "manual"),
        ]
        for st_code, sub_code, l_date, status, method in attendance_entries:
            st_id, cls_id, _ = student_ids[st_code]
            sub_id = subject_ids[sub_code]
            cursor.execute(
                """
                SELECT id FROM attendance_records
                WHERE student_id = %s AND class_id = %s AND subject_id = %s AND lesson_date = %s
                """,
                (st_id, cls_id, sub_id, l_date),
            )
            if not cursor.fetchone():
                cursor.execute(
                    """
                    INSERT INTO attendance_records
                      (student_id, class_id, subject_id, lesson_date, status, method, marked_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (st_id, cls_id, sub_id, l_date, status, method, teacher_ids[0]),
                )

        cancellations_data = [
            (
                class_10a,
                subject_ids["FIZ-105"],
                today + timedelta(days=2),
                "cancelled",
                "Mësuesi merr pjesë në trajnim profesional të MASHTI-t.",
                None,
                None,
            ),
            (
                class_10b,
                subject_ids["MAT-101"],
                today + timedelta(days=3),
                "rescheduled",
                "Zhvendosje e orës për shkak të aktivitetit sportiv të shkollës.",
                "11:30:00",
                "12:15:00",
            ),
            (
                class_11a,
                subject_ids["INF-104"],
                today + timedelta(days=4),
                "rescheduled",
                "Ora mbahet në laboratorin e ri të kompjuterëve.",
                "10:00:00",
                "10:45:00",
            ),
        ]
        for cls_id, sub_id, ev_date, status, reason, n_start, n_end in cancellations_data:
            cursor.execute(
                """
                SELECT id FROM schedule_cancellations
                WHERE class_id = %s AND event_date = %s AND reason = %s
                """,
                (cls_id, ev_date, reason),
            )
            if not cursor.fetchone():
                cursor.execute(
                    """
                    INSERT INTO schedule_cancellations
                      (class_id, subject_id, event_date, status, reason, new_start_time, new_end_time, created_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (cls_id, sub_id, ev_date, status, reason, n_start, n_end, admin_id),
                )

        syllabi_data = [
            (
                subject_ids["MAT-101"],
                class_10a,
                "2026-2027",
                "Planprogrami Vjetor — Matematikë 10",
                "Funksionet lineare dhe kuadratike, gjeometria analitike, trigonometria bazë dhe statistika.",
            ),
            (
                subject_ids["INF-104"],
                class_10a,
                "2026-2027",
                "Bazat e Programimit dhe Databazave",
                "Algoritmet, programimi në Python, bazat e të dhënave relacionale SQL dhe siguria digjitale.",
            ),
            (
                subject_ids["GJS-102"],
                class_10a,
                "2026-2027",
                "Gjuhë Shqipe dhe Letërsi — Moduli I & II",
                "Sintaksa e fjalisë së përbërë, letërsia klasike dhe bashkëkohore shqipe, shkrimi akademik.",
            ),
            (
                subject_ids["ANG-103"],
                class_11a,
                "2026-2027",
                "English B2 — Academic Communication",
                "Gramatika e avancuar, të kuptuarit me lexim, ese argumentuese dhe prezantime gojore.",
            ),
        ]
        for sub_id, cls_id, ac_year, title, desc in syllabi_data:
            cursor.execute(
                "SELECT id FROM syllabi WHERE subject_id = %s AND title = %s",
                (sub_id, title),
            )
            if not cursor.fetchone():
                cursor.execute(
                    """
                    INSERT INTO syllabi (subject_id, class_id, academic_year, title, description, updated_by)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (sub_id, cls_id, ac_year, title, desc, teacher_ids[0]),
                )

        calendar_events = [
            (
                "Dita e Flamurit dhe e Pavarësisë së Shqipërisë (Pushim)",
                "holiday",
                "2026-11-28",
                "2026-11-28",
                "Festë zyrtare — nuk mbahet mësim.",
            ),
            (
                "Vlerësimi i Gjysmëvjetorit të Parë",
                "exam",
                "2026-12-14",
                "2026-12-22",
                "Periudha e testeve përmbledhëse të gjysmëvjetorit të parë.",
            ),
            (
                "Viti i Ri dhe Pushimi Dimëror",
                "break",
                "2026-12-30",
                "2027-01-12",
                "Pushim dimëror për nxënësit dhe stafin arsimor.",
            ),
            (
                "Dita e Pavarësisë së Kosovës (17 Shkurti — Pushim)",
                "holiday",
                "2027-02-17",
                "2027-02-17",
                "Festë shtetërore — pushim zyrtar shkollor.",
            ),
            (
                "Dita e Mësuesit (7 Marsi) — Njoftim Shkollor",
                "announcement",
                "2027-03-07",
                "2027-03-07",
                "Program kulturor dhe manifestim shkollor në sallën e shkollës.",
            ),
            (
                "Pushimi Pranveror",
                "break",
                "2027-04-05",
                "2027-04-09",
                "Pushim pranveror sipas kalendarit shkollor.",
            ),
            (
                "Dita e Punëtorëve (1 Maji — Pushim)",
                "holiday",
                "2027-05-01",
                "2027-05-01",
                "Festë zyrtare — nuk zhvillohet mësim.",
            ),
            (
                "Dita e Evropës (9 Maji — Pushim)",
                "holiday",
                "2027-05-09",
                "2027-05-09",
                "Festë zyrtare sipas kalendarit të Republikës së Kosovës.",
            ),
        ]
        for title, ev_type, s_date, e_date, desc in calendar_events:
            cursor.execute(
                "SELECT id FROM school_calendar_events WHERE title = %s AND start_date = %s",
                (title, s_date),
            )
            if not cursor.fetchone():
                cursor.execute(
                    """
                    INSERT INTO school_calendar_events
                      (title, event_type, start_date, end_date, description, created_by)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (title, ev_type, s_date, e_date, desc, admin_id),
                )

        cursor.execute("SELECT id FROM users WHERE email = %s", ("besnik.kelmendi@shkolla.edu",))
        parent_row = cursor.fetchone()
        if parent_row:
            st_id = student_ids["NX-2026-001"][0]
            summary = "Miratim për ekskursionin mësimor dhe raportin e notave"
            cursor.execute(
                "SELECT id FROM document_signatures WHERE student_id = %s AND summary_text = %s",
                (st_id, summary),
            )
            if not cursor.fetchone():
                sig_data = "Besnik Kelmendi (Nënshkrim Elektronik)"
                sig_hash = hashlib.sha256(f"{parent_row['id']}|{st_id}|{summary}".encode("utf-8")).hexdigest()
                cursor.execute(
                    """
                    INSERT INTO document_signatures
                      (signer_user_id, signer_role, student_id, document_type, summary_text, signature_data, signature_hash)
                    VALUES (%s, 'parent', %s, 'consent', %s, %s, %s)
                    """,
                    (parent_row["id"], st_id, summary, sig_data, sig_hash),
                )

        conn.commit()
        print("Te dhenat e plota shkollore u regjistruan me sukses ne databaze!")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    seed_all()