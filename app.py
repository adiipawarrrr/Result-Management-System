from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
import os

app = Flask(__name__)
app.secret_key = 'rms_secret_key_2024'

DB_PATH = 'results.db'

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_no TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            class TEXT NOT NULL,
            section TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            class TEXT NOT NULL,
            max_marks INTEGER NOT NULL DEFAULT 100
        );

        CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            marks_obtained INTEGER NOT NULL,
            exam_type TEXT NOT NULL,
            academic_year TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id),
            FOREIGN KEY (subject_id) REFERENCES subjects(id)
        );
    ''')
    conn.commit()

    # Seed default subjects if empty
    cur = conn.execute("SELECT COUNT(*) FROM subjects")
    if cur.fetchone()[0] == 0:
        subjects = [
            ('Mathematics', 'Class 10', 100),
            ('Science', 'Class 10', 100),
            ('English', 'Class 10', 100),
            ('Social Studies', 'Class 10', 100),
            ('Hindi', 'Class 10', 100),
            ('Mathematics', 'Class 9', 100),
            ('Science', 'Class 9', 100),
            ('English', 'Class 9', 100),
        ]
        conn.executemany("INSERT INTO subjects (name, class, max_marks) VALUES (?, ?, ?)", subjects)
        conn.commit()
    conn.close()

# ─── HOME ───────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    conn = get_db()
    stats = {
        'students': conn.execute("SELECT COUNT(*) FROM students").fetchone()[0],
        'results':  conn.execute("SELECT COUNT(*) FROM results").fetchone()[0],
        'subjects': conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0],
    }
    recent = conn.execute('''
        SELECT s.name, s.roll_no, s.class, r.exam_type,
               SUM(r.marks_obtained) as total,
               SUM(sub.max_marks) as max_total
        FROM results r
        JOIN students s ON r.student_id = s.id
        JOIN subjects sub ON r.subject_id = sub.id
        GROUP BY s.id, r.exam_type, r.academic_year
        ORDER BY r.id DESC LIMIT 5
    ''').fetchall()
    conn.close()
    return render_template('index.html', stats=stats, recent=recent)

# ─── STUDENTS ────────────────────────────────────────────────────────────────
@app.route('/students')
def students():
    conn = get_db()
    all_students = conn.execute("SELECT * FROM students ORDER BY class, roll_no").fetchall()
    conn.close()
    return render_template('students.html', students=all_students)

@app.route('/students/add', methods=['GET', 'POST'])
def add_student():
    if request.method == 'POST':
        roll_no = request.form['roll_no'].strip()
        name    = request.form['name'].strip()
        cls     = request.form['class'].strip()
        section = request.form['section'].strip()
        if not all([roll_no, name, cls, section]):
            flash('All fields are required.', 'error')
            return redirect(url_for('add_student'))
        conn = get_db()
        try:
            conn.execute("INSERT INTO students (roll_no, name, class, section) VALUES (?, ?, ?, ?)",
                         (roll_no, name, cls, section))
            conn.commit()
            flash(f'Student "{name}" added successfully!', 'success')
        except sqlite3.IntegrityError:
            flash(f'Roll No "{roll_no}" already exists.', 'error')
        finally:
            conn.close()
        return redirect(url_for('students'))
    return render_template('add_student.html')

@app.route('/students/delete/<int:sid>', methods=['POST'])
def delete_student(sid):
    conn = get_db()
    conn.execute("DELETE FROM results WHERE student_id = ?", (sid,))
    conn.execute("DELETE FROM students WHERE id = ?", (sid,))
    conn.commit()
    conn.close()
    flash('Student deleted.', 'success')
    return redirect(url_for('students'))

# ─── RESULTS ─────────────────────────────────────────────────────────────────
@app.route('/results/add', methods=['GET', 'POST'])
def add_result():
    conn = get_db()
    students_list = conn.execute("SELECT * FROM students ORDER BY name").fetchall()
    subjects_list = conn.execute("SELECT * FROM subjects ORDER BY class, name").fetchall()
    if request.method == 'POST':
        student_id   = request.form['student_id']
        subject_id   = request.form['subject_id']
        marks        = request.form['marks_obtained']
        exam_type    = request.form['exam_type']
        academic_year = request.form['academic_year']
        if not all([student_id, subject_id, marks, exam_type, academic_year]):
            flash('All fields are required.', 'error')
        else:
            try:
                marks = int(marks)
                subj = conn.execute("SELECT max_marks FROM subjects WHERE id=?", (subject_id,)).fetchone()
                if subj and marks > subj['max_marks']:
                    flash(f'Marks cannot exceed {subj["max_marks"]}.', 'error')
                else:
                    conn.execute(
                        "INSERT INTO results (student_id, subject_id, marks_obtained, exam_type, academic_year) VALUES (?,?,?,?,?)",
                        (student_id, subject_id, marks, exam_type, academic_year)
                    )
                    conn.commit()
                    flash('Result added successfully!', 'success')
                    conn.close()
                    return redirect(url_for('view_results'))
            except ValueError:
                flash('Marks must be a number.', 'error')
    conn.close()
    return render_template('add_result.html', students=students_list, subjects=subjects_list)

@app.route('/results')
def view_results():
    conn = get_db()
    search = request.args.get('search', '').strip()
    exam   = request.args.get('exam', '').strip()
    query = '''
        SELECT s.name, s.roll_no, s.class, s.section,
               sub.name as subject, r.marks_obtained, sub.max_marks,
               r.exam_type, r.academic_year, r.id
        FROM results r
        JOIN students s ON r.student_id = s.id
        JOIN subjects sub ON r.subject_id = sub.id
        WHERE 1=1
    '''
    params = []
    if search:
        query += " AND (s.name LIKE ? OR s.roll_no LIKE ?)"
        params += [f'%{search}%', f'%{search}%']
    if exam:
        query += " AND r.exam_type = ?"
        params.append(exam)
    query += " ORDER BY r.id DESC"
    results = conn.execute(query, params).fetchall()
    conn.close()
    return render_template('view_results.html', results=results, search=search, exam=exam)

@app.route('/results/report/<roll_no>')
def student_report(roll_no):
    conn = get_db()
    student = conn.execute("SELECT * FROM students WHERE roll_no=?", (roll_no,)).fetchone()
    if not student:
        flash('Student not found.', 'error')
        return redirect(url_for('view_results'))

    results = conn.execute('''
        SELECT sub.name as subject, r.marks_obtained, sub.max_marks, r.exam_type, r.academic_year,
               CASE WHEN r.marks_obtained >= sub.max_marks*0.33 THEN 'Pass' ELSE 'Fail' END as status
        FROM results r
        JOIN subjects sub ON r.subject_id = sub.id
        WHERE r.student_id = ?
        ORDER BY r.exam_type, sub.name
    ''', (student['id'],)).fetchall()

    # Group by exam_type
    exams = {}
    for r in results:
        key = (r['exam_type'], r['academic_year'])
        if key not in exams:
            exams[key] = {'results': [], 'total': 0, 'max': 0}
        exams[key]['results'].append(r)
        exams[key]['total'] += r['marks_obtained']
        exams[key]['max']   += r['max_marks']

    conn.close()
    return render_template('student_report.html', student=student, exams=exams)

# ─── SUBJECTS ────────────────────────────────────────────────────────────────
@app.route('/subjects')
def subjects():
    conn = get_db()
    all_subjects = conn.execute("SELECT * FROM subjects ORDER BY class, name").fetchall()
    conn.close()
    return render_template('subjects.html', subjects=all_subjects)

@app.route('/subjects/add', methods=['GET', 'POST'])
def add_subject():
    if request.method == 'POST':
        name      = request.form['name'].strip()
        cls       = request.form['class'].strip()
        max_marks = request.form['max_marks'].strip()
        if not all([name, cls, max_marks]):
            flash('All fields are required.', 'error')
        else:
            conn = get_db()
            conn.execute("INSERT INTO subjects (name, class, max_marks) VALUES (?, ?, ?)",
                         (name, cls, int(max_marks)))
            conn.commit()
            conn.close()
            flash(f'Subject "{name}" added!', 'success')
            return redirect(url_for('subjects'))
    return render_template('add_subject.html')

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
