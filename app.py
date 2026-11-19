from flask import Flask, request, jsonify, render_template
import mysql.connector

app = Flask(__name__)

def get_db_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='',
        database='sistem_menaxhimit'
    )

@app.route('/')
def home():
    return render_template('index.html')

# API për marrjen (GET) dhe ruajtjen (POST) e të dhënave
@app.route('/api/attendance', methods=['GET', 'POST'])
def handle_attendance():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        data = request.json
        student_id = data.get('student_id')
        date = data.get('date')
        status = data.get('status')

        if not student_id or not date or not status:
            return jsonify({"error": "Të gjitha fushat janë të detyrueshme!"}), 400

        try:
            query = "INSERT INTO attendance (student_id, date, status) VALUES (%s, %s, %s)"
            cursor.execute(query, (student_id, date, status))
            conn.commit()
            return jsonify({"message": "U ruajt me sukses!"}), 201
        except Exception as e:
            return jsonify({"error": str(e)}), 500
        finally:
            cursor.close()
            conn.close()

    elif request.method == 'GET':
        try:
            cursor.execute("SELECT * FROM attendance ORDER BY id DESC")
            records = cursor.fetchall()
            return jsonify(records), 200
        except Exception as e:
            return jsonify({"error": str(e)}), 500
        finally:
            cursor.close()
            conn.close()

if __name__ == '__main__':
    app.run(debug=True)