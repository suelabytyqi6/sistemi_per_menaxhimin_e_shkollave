from flask import Flask, request, jsonify
import mysql.connector
import bcrypt

app = Flask(__name__)

db_config = {
    'host': 'localhost',
    'database': 'school_management_db',
    'user': 'root',
    'password': 'Bytyqi1.'  
}

def get_db_connection():
    return mysql.connector.connect(**db_config)


@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json
    email = data.get('email')
    password = data.get('password')
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()
    
    if user and bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
        return jsonify({
            "success": True,
            "message": "Kyçja u krye me sukses!",
            "role": user['role']
        }), 200
    else:
        return jsonify({
            "success": False,
            "error": "INVALID_CREDENTIALS",
            "message": "Email ose fjalëkalimi i gabuar."
        }), 401

@app.route('/api/grades', methods=['POST'])
def add_grade():
    data = request.json
    student_id = data.get('student_id')
    subject_id = data.get('subject_id')
    grade_value = data.get('grade_value')
    date_assigned = data.get('date_assigned')
    
    if not student_id or not subject_id or not grade_value:
        return jsonify({
            "success": False,
            "error": "MISSING_FIELDS",
            "message": "Të gjitha fushat e detyrueshme duhet të plotësohen."
        }), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        query = "INSERT INTO grades (student_id, subject_id, grade_value, date_assigned) VALUES (%s, %s, %s, %s)"
        cursor.execute(query, (student_id, subject_id, grade_value, date_assigned))
        conn.commit()
        return jsonify({
            "success": True,
            "message": "Nota u regjistrua me sukses."
        }), 201
    except Exception as e:
        return jsonify({
            "success": False,
            "error": "DATABASE_ERROR",
            "message": str(e)
        }), 500
    finally:
        cursor.close()
        conn.close()

if __name__ == '__main__':
    app.run(debug=True)