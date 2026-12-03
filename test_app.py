import os
import unittest
import uuid

from dotenv import load_dotenv

load_dotenv()

from app import app, get_db_connection


class SchoolAppTestCase(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_home_and_database_health(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)

        health = self.client.get("/api/health/db")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["status"], "ok")

    def test_admin_reports_csv_and_pdf(self):
        login = self.client.post("/api/auth/login", json={
            "email": os.getenv("ADMIN_EMAIL", "admin@shkolla.edu"),
            "password": os.getenv("ADMIN_PASSWORD", "Admin12345!"),
        })
        self.assertEqual(login.status_code, 200)

        summary = self.client.get("/api/admin/reports/summary")
        self.assertEqual(summary.status_code, 200)
        self.assertIn("students", summary.get_json())

        grades = self.client.get("/api/admin/reports/grades.csv")
        self.assertEqual(grades.status_code, 200)
        self.assertIn("text/csv", grades.content_type)

        attendance = self.client.get("/api/admin/reports/attendance.csv")
        self.assertEqual(attendance.status_code, 200)
        self.assertIn("text/csv", attendance.content_type)

        pdf = self.client.get("/api/admin/reports/summary.pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.content_type, "application/pdf")
        self.assertTrue(pdf.data.startswith(b"%PDF"))

    def test_admin_login_overview_and_class_creation(self):
        login = self.client.post("/api/auth/login", json={
            "email": os.getenv("ADMIN_EMAIL", "admin@shkolla.edu"),
            "password": os.getenv("ADMIN_PASSWORD", "Admin12345!"),
        })
        self.assertEqual(login.status_code, 200)

        overview = self.client.get("/api/portal/overview")
        self.assertEqual(overview.status_code, 200)
        self.assertIn("students", overview.get_json())

        suffix = uuid.uuid4().hex[:8]
        created = self.client.post("/api/admin/classes", json={
            "name": f"TEST-{suffix}",
            "academic_year": "2026-2027",
        })
        self.assertEqual(created.status_code, 201)

        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "DELETE FROM classes WHERE name = %s AND academic_year = %s",
                (f"TEST-{suffix}", "2026-2027"),
            )
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def test_admin_crud_class_subject_and_student(self):
        login = self.client.post("/api/auth/login", json={
            "email": os.getenv("ADMIN_EMAIL", "admin@shkolla.edu"),
            "password": os.getenv("ADMIN_PASSWORD", "Admin12345!"),
        })
        self.assertEqual(login.status_code, 200)

        suffix = uuid.uuid4().hex[:8]
        class_name = f"CRUD-{suffix}"

        created_class = self.client.post("/api/admin/classes", json={
            "name": class_name,
            "academic_year": "2026-2027",
        })
        self.assertEqual(created_class.status_code, 201)
        class_id = created_class.get_json()["id"]

        updated_class = self.client.patch(f"/api/admin/classes/{class_id}", json={
            "name": f"{class_name}-EDIT",
            "academic_year": "2027-2028",
        })
        self.assertEqual(updated_class.status_code, 200)

        created_subject = self.client.post("/api/admin/subjects", json={
            "code": f"T{suffix}",
            "subject_name": f"Test Lënda {suffix}",
        })
        self.assertEqual(created_subject.status_code, 201)
        subject_id = created_subject.get_json()["id"]

        updated_subject = self.client.patch(f"/api/admin/subjects/{subject_id}", json={
            "code": f"E{suffix}",
            "subject_name": f"Lëndë e përditësuar {suffix}",
        })
        self.assertEqual(updated_subject.status_code, 200)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role, status)
            VALUES (%s, %s, %s, 'student', 'active')
            """,
            ("Student CRUD", f"student-crud-{suffix}@test.local", "not-used"),
        )
        student_user_id = cursor.lastrowid
        conn.commit()

        created_student = self.client.post("/api/admin/students", json={
            "student_code": f"CRUD-{suffix}",
            "full_name": "Nxënës CRUD Test",
            "class_id": class_id,
            "user_id": student_user_id,
        })
        self.assertEqual(created_student.status_code, 201)
        student_id = created_student.get_json()["id"]

        updated_student = self.client.patch(f"/api/admin/students/{student_id}", json={
            "student_code": f"EDIT-{suffix}",
            "full_name": "Nxënës i Përditësuar",
            "class_id": class_id,
        })
        self.assertEqual(updated_student.status_code, 200)

        self.assertEqual(
            self.client.delete(f"/api/admin/students/{student_id}").status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(f"/api/admin/subjects/{subject_id}").status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(f"/api/admin/classes/{class_id}").status_code,
            200,
        )
        cursor.execute("DELETE FROM users WHERE id = %s", (student_user_id,))
        conn.commit()
        cursor.close()
        conn.close()

    def test_teacher_and_parent_access_is_restricted(self):
        suffix = uuid.uuid4().hex[:8]
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role, status)
                VALUES
                  (%s, %s, %s, 'teacher', 'active'),
                  (%s, %s, %s, 'student', 'active'),
                  (%s, %s, %s, 'parent', 'active')
                """,
                (
                    "Teacher Role Test", f"teacher-{suffix}@test.local", "not-used",
                    "Student Role Test", f"student-role-{suffix}@test.local", "not-used",
                    "Parent Role Test", f"parent-{suffix}@test.local", "not-used",
                ),
            )
            conn.commit()
            cursor.execute(
                "SELECT id, role FROM users WHERE email LIKE %s",
                (f"%{suffix}@test.local%",),
            )
            users = cursor.fetchall()
            ids = {row["role"]: row["id"] for row in users}
            teacher_id = ids["teacher"]
            student_user_id = ids["student"]
            parent_id = ids["parent"]

            cursor.execute(
                "INSERT INTO classes (name, academic_year, homeroom_teacher_id) VALUES (%s, '2026-2027', %s)",
                (f"ROLE-{suffix}", teacher_id),
            )
            class_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO subjects (code, subject_name, teacher_user_id) VALUES (%s, %s, %s)",
                (f"R-{suffix}", f"Role Lëndë {suffix}", teacher_id),
            )
            subject_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO students (student_code, full_name, class_id, user_id) VALUES (%s, %s, %s, %s)",
                (f"ROLE-{suffix}", "Student Role Test", class_id, student_user_id),
            )
            student_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO parent_student_links (parent_user_id, student_id) VALUES (%s, %s)",
                (parent_id, student_id),
            )
            conn.commit()

            with self.client.session_transaction() as session:
                session["user_id"] = teacher_id
            teacher_overview = self.client.get("/api/portal/overview")
            self.assertEqual(teacher_overview.status_code, 200)
            self.assertTrue(any(s["id"] == student_id for s in teacher_overview.get_json()["students"]))

            grade = self.client.post("/api/grades", json={
                "student_id": student_id,
                "subject_id": subject_id,
                "grade_value": 85,
                "grade_type": "exam",
            })
            self.assertEqual(grade.status_code, 201)

            with self.client.session_transaction() as session:
                session["user_id"] = parent_id
            parent_overview = self.client.get("/api/portal/overview")
            self.assertEqual(parent_overview.status_code, 200)
            self.assertTrue(any(s["id"] == student_id for s in parent_overview.get_json()["students"]))
        finally:
            cursor.execute("DELETE FROM parent_student_links WHERE parent_user_id IN (SELECT id FROM users WHERE email LIKE %s)", (f"%{suffix}@test.local%",))
            cursor.execute("DELETE FROM grades WHERE teacher_user_id IN (SELECT id FROM users WHERE email LIKE %s)", (f"%{suffix}@test.local%",))
            cursor.execute("DELETE FROM students WHERE student_code = %s", (f"ROLE-{suffix}",))
            cursor.execute("DELETE FROM subjects WHERE code = %s", (f"R-{suffix}",))
            cursor.execute("DELETE FROM classes WHERE name = %s", (f"ROLE-{suffix}",))
            cursor.execute("DELETE FROM users WHERE email LIKE %s", (f"%{suffix}@test.local%",))
            conn.commit()
            cursor.close()
            conn.close()

    def test_notifications_signatures_and_invalid_schedule(self):
        login = self.client.post("/api/auth/login", json={
            "email": os.getenv("ADMIN_EMAIL", "admin@shkolla.edu"),
            "password": os.getenv("ADMIN_PASSWORD", "Admin12345!"),
        })
        self.assertEqual(login.status_code, 200)

        notifications = self.client.get("/api/notifications")
        self.assertEqual(notifications.status_code, 200)
        self.assertIn("notifications", notifications.get_json())

        signatures = self.client.get("/api/signatures")
        self.assertEqual(signatures.status_code, 200)
        self.assertIn("signatures", signatures.get_json())

        invalid_time = self.client.post("/api/admin/schedules", json={
            "class_id": 1,
            "subject_id": 1,
            "teacher_user_id": 1,
            "day_of_week": "Mon",
            "start_time": "09:00",
            "end_time": "08:00",
        })
        self.assertEqual(invalid_time.status_code, 400)

    def test_admin_schedule_create_conflict_and_delete(self):
        login = self.client.post("/api/auth/login", json={
            "email": os.getenv("ADMIN_EMAIL", "admin@shkolla.edu"),
            "password": os.getenv("ADMIN_PASSWORD", "Admin12345!"),
        })
        self.assertEqual(login.status_code, 200)

        suffix = uuid.uuid4().hex[:8]
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role, status)
                VALUES (%s, %s, %s, 'teacher', 'active')
                """,
                (f"Schedule Teacher {suffix}", f"schedule-{suffix}@test.local", "not-used"),
            )
            teacher_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO classes (name, academic_year) VALUES (%s, '2026-2027')",
                (f"ORAR-{suffix}",),
            )
            class_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO subjects (code, subject_name) VALUES (%s, %s)",
                (f"O-{suffix}", f"Orar Test {suffix}"),
            )
            subject_id = cursor.lastrowid
            conn.commit()

            payload = {
                "class_id": class_id,
                "subject_id": subject_id,
                "teacher_user_id": teacher_id,
                "day_of_week": "Mon",
                "start_time": "08:00",
                "end_time": "08:45",
                "room": "Salla Test",
            }
            created = self.client.post("/api/admin/schedules", json=payload)
            self.assertEqual(created.status_code, 201)
            schedule_id = created.get_json()["id"]

            conflict = self.client.post("/api/admin/schedules", json={
                **payload,
                "start_time": "08:30",
                "end_time": "09:15",
            })
            self.assertEqual(conflict.status_code, 409)

            deleted = self.client.delete(f"/api/admin/schedules/{schedule_id}")
            self.assertEqual(deleted.status_code, 200)
        finally:
            cursor.execute("DELETE FROM class_schedules WHERE class_id = %s", (class_id,))
            cursor.execute("DELETE FROM subjects WHERE id = %s", (subject_id,))
            cursor.execute("DELETE FROM classes WHERE id = %s", (class_id,))
            cursor.execute("DELETE FROM users WHERE id = %s", (teacher_id,))
            conn.commit()
            cursor.close()
            conn.close()

    def test_pending_user_approve_and_reject(self):
        login = self.client.post("/api/auth/login", json={
            "email": os.getenv("ADMIN_EMAIL", "admin@shkolla.edu"),
            "password": os.getenv("ADMIN_PASSWORD", "Admin12345!"),
        })
        self.assertEqual(login.status_code, 200)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        suffix = uuid.uuid4().hex[:8]
        email = f"pending-{suffix}@test.local"
        try:
            cursor.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role, status)
                VALUES (%s, %s, %s, 'student', 'pending')
                """,
                ("Test Pending", email, "not-used-in-test"),
            )
            user_id = cursor.lastrowid
            conn.commit()

            approved = self.client.post(f"/api/admin/users/{user_id}/approve")
            self.assertEqual(approved.status_code, 200)

            cursor.execute("SELECT status FROM users WHERE id = %s", (user_id,))
            self.assertEqual(cursor.fetchone()["status"], "active")

            cursor.execute(
                """
                UPDATE users SET status = 'pending'
                WHERE id = %s
                """,
                (user_id,),
            )
            conn.commit()

            rejected = self.client.delete(f"/api/admin/users/{user_id}/reject")
            self.assertEqual(rejected.status_code, 200)

            cursor.execute("SELECT id FROM users WHERE id = %s", (user_id,))
            self.assertIsNone(cursor.fetchone())
        finally:
            cursor.execute("DELETE FROM users WHERE email = %s", (email,))
            conn.commit()
            cursor.close()
            conn.close()

    def test_homework_is_limited_to_student_class_and_can_be_submitted(self):
        suffix = uuid.uuid4().hex[:8]
        emails = [
            f"homework-student-{suffix}@test.local",
            f"homework-other-{suffix}@test.local",
            f"homework-teacher-{suffix}@test.local",
        ]
        class_names = [f"HW-{suffix}-A", f"HW-{suffix}-B"]
        assignment_ids = []
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role, status)
                VALUES
                  (%s, %s, 'not-used', 'student', 'active'),
                  (%s, %s, 'not-used', 'student', 'active'),
                  (%s, %s, 'not-used', 'teacher', 'active')
                """,
                ("Homework Student", emails[0], "Other Student", emails[1], "Homework Teacher", emails[2]),
            )
            conn.commit()
            cursor.execute(
                "SELECT id, email FROM users WHERE email IN (%s, %s, %s)",
                tuple(emails),
            )
            user_ids = {row["email"]: row["id"] for row in cursor.fetchall()}

            for class_name in class_names:
                cursor.execute(
                    "INSERT INTO classes (name, academic_year) VALUES (%s, '2026-2027')",
                    (class_name,),
                )
            cursor.execute(
                "SELECT id FROM classes WHERE name IN (%s, %s) ORDER BY id",
                tuple(class_names),
            )
            class_ids = [row["id"] for row in cursor.fetchall()]
            cursor.execute(
                "INSERT INTO subjects (code, subject_name) VALUES (%s, %s)",
                (f"HW-{suffix}", f"Homework Subject {suffix}"),
            )
            subject_id = cursor.lastrowid

            for index, email in enumerate(emails[:2]):
                cursor.execute(
                    """
                    INSERT INTO students (student_code, full_name, class_id, user_id)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (f"HW-{suffix}-{index}", f"Homework Student {index}", class_ids[index], user_ids[email]),
                )

            for index, class_id in enumerate(class_ids):
                cursor.execute(
                    """
                    INSERT INTO homework_assignments
                      (class_id, subject_id, teacher_user_id, title, due_date)
                    VALUES (%s, %s, %s, %s, '2099-12-31')
                    """,
                    (class_id, subject_id, user_ids[emails[2]], f"Homework {suffix}-{index}"),
                )
                assignment_ids.append(cursor.lastrowid)
            conn.commit()

            with self.client.session_transaction() as session:
                session["user_id"] = user_ids[emails[0]]

            homework = self.client.get("/api/homework")
            self.assertEqual(homework.status_code, 200)
            assignments = homework.get_json()["assignments"]
            self.assertEqual([item["title"] for item in assignments], [f"Homework {suffix}-0"])

            submitted = self.client.post(
                f"/api/homework/{assignment_ids[0]}/submit",
                json={"submission_text": "My homework answer"},
            )
            self.assertEqual(submitted.status_code, 201)
            self.assertEqual(submitted.get_json()["status"], "submitted")
        finally:
            for assignment_id in assignment_ids:
                cursor.execute("DELETE FROM homework_assignments WHERE id = %s", (assignment_id,))
            cursor.execute("DELETE FROM students WHERE student_code LIKE %s", (f"HW-{suffix}-%",))
            cursor.execute("DELETE FROM subjects WHERE code = %s", (f"HW-{suffix}",))
            cursor.execute("DELETE FROM classes WHERE name IN (%s, %s)", tuple(class_names))
            cursor.execute("DELETE FROM users WHERE email IN (%s, %s, %s)", tuple(emails))
            conn.commit()
            cursor.close()
            conn.close()


if __name__ == "__main__":
    unittest.main()
