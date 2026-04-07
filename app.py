from contextlib import closing
from datetime import datetime
import csv
import io
import json
import os
import uuid

import mysql.connector
from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle
from werkzeug.utils import secure_filename

from config import Config

load_dotenv()

app = Flask(__name__)
app.config.from_object(Config)

UPLOAD_FOLDER = 'static/uploads/diplomas'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'pdf', 'doc', 'docx'}
DOCUMENT_TYPES = {
    'diploma': 'Диплом / сертификат',
    'certificate': 'Сертификат участника',
    'diploma_winner': 'Диплом победителя / призёра',
    'thankyou': 'Благодарственное письмо',
    'other': 'Другое подтверждение',
}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


class User(UserMixin):
    def __init__(self, id, username, role, student_id=None, teacher_id=None):
        self.id = id
        self.username = username
        self.role = role
        self.student_id = student_id
        self.teacher_id = teacher_id

    def is_admin(self):
        return self.role == 'admin'

    def is_teacher(self):
        return self.role in {'teacher', 'admin'}

    def is_student(self):
        return self.role == 'student'


def get_db_connection():
    return mysql.connector.connect(
        host=app.config.get('MYSQL_HOST', 'localhost'),
        user=app.config.get('MYSQL_USER', 'web_user'),
        password=app.config.get('MYSQL_PASSWORD', 'WebUser2026!@#Strong'),
        database=app.config.get('MYSQL_DB', 'student_achievements'),
    )


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_uploaded_file(file_storage, student_id, competition_id):
    if not file_storage or not file_storage.filename:
        return None, None
    if not allowed_file(file_storage.filename):
        return None, None

    original_name = secure_filename(file_storage.filename)
    extension = original_name.rsplit('.', 1)[1].lower()
    saved_name = f'doc_{student_id}_{competition_id}_{uuid.uuid4().hex[:8]}.{extension}'
    file_storage.save(os.path.join(app.config['UPLOAD_FOLDER'], saved_name))
    return saved_name, original_name


def delete_uploaded_file(filename):
    if not filename:
        return
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if os.path.exists(file_path):
        os.remove(file_path)


def require_teacher_redirect(endpoint='dashboard'):
    if not current_user.is_teacher():
        flash('Доступ запрещён', 'danger')
        return redirect(url_for(endpoint))
    return None


def require_admin_redirect(endpoint='dashboard'):
    if not current_user.is_admin():
        flash('Доступ запрещён', 'danger')
        return redirect(url_for(endpoint))
    return None


@login_manager.user_loader
def load_user(user_id):
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute('SELECT * FROM users WHERE user_id = %s', (user_id,))
            user = cursor.fetchone()
            if not user:
                return None
            return User(
                id=user['user_id'],
                username=user['user_name'],
                role=user['role'],
                student_id=user.get('student_id'),
                teacher_id=user.get('teacher_id'),
            )
    except Exception:
        return None


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        try:
            with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
                cursor.execute('SELECT * FROM users WHERE user_name = %s', (username,))
                user = cursor.fetchone()

            if user and user['role'] == password:
                login_user(
                    User(
                        id=user['user_id'],
                        username=user['user_name'],
                        role=user['role'],
                        student_id=user.get('student_id'),
                        teacher_id=user.get('teacher_id'),
                    )
                )
                flash(f'Добро пожаловать, {user["user_name"]}!', 'success')
                return redirect(url_for('dashboard'))

            flash('Неверное имя пользователя или пароль', 'danger')
        except Exception as exc:
            flash(f'Ошибка базы данных: {exc}', 'danger')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', user=current_user)


# ============= СТУДЕНТЫ =============
@app.route('/students')
@login_required
def students_list():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                '''
                SELECT
                    s.*,
                    COUNT(a.achievement_id) AS achievements_count
                FROM students s
                LEFT JOIN achievements a ON s.student_id = a.student_id
                GROUP BY s.student_id
                ORDER BY s.last_name, s.first_name
                '''
            )
            students = cursor.fetchall()
        return render_template('students.html', students=students)
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('dashboard'))


@app.route('/students/<int:student_id>/documents')
@login_required
def student_documents(student_id):
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute('SELECT * FROM students WHERE student_id = %s', (student_id,))
            student = cursor.fetchone()
            if not student:
                flash('Студент не найден', 'danger')
                return redirect(url_for('students_list'))

            cursor.execute(
                '''
                SELECT
                    a.achievement_id,
                    a.diploma_path,
                    a.document_type,
                    a.document_original_name,
                    a.date_achieved,
                    a.result,
                    a.is_confirmed,
                    c.title AS competition_title
                FROM achievements a
                JOIN competitions c ON a.competition_id = c.competition_id
                WHERE a.student_id = %s AND a.diploma_path IS NOT NULL
                ORDER BY a.date_achieved DESC, a.achievement_id DESC
                ''',
                (student_id,),
            )
            documents = cursor.fetchall()

        return render_template(
            'student_documents.html',
            documents=documents,
            student=student,
            document_types=DOCUMENT_TYPES,
        )
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('students_list'))


@app.route('/students/add', methods=['POST'])
@login_required
def student_add():
    denied = require_teacher_redirect('students_list')
    if denied:
        return denied

    first_name = request.form.get('first_name', '').strip()
    last_name = request.form.get('last_name', '').strip()
    email = request.form.get('email', '').strip()
    group_name = request.form.get('group', '').strip()
    enrollment_year = request.form.get('enrollment_year', '').strip()

    if not all([first_name, last_name, email, group_name, enrollment_year]):
        flash('Заполните обязательные поля', 'danger')
        return redirect(url_for('students_list'))

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(
                '''
                INSERT INTO students (first_name, last_name, email, group_name, enrollment_year)
                VALUES (%s, %s, %s, %s, %s)
                ''',
                (first_name, last_name, email, group_name, enrollment_year),
            )
            conn.commit()
        flash('Студент успешно добавлен', 'success')
    except Exception as exc:
        flash(f'Ошибка при добавлении: {exc}', 'danger')

    return redirect(url_for('students_list'))


@app.route('/students/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def student_edit(id):
    denied = require_teacher_redirect('students_list')
    if denied:
        return denied

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            if request.method == 'POST':
                first_name = request.form.get('first_name', '').strip()
                last_name = request.form.get('last_name', '').strip()
                email = request.form.get('email', '').strip()
                group_name = request.form.get('group', '').strip()
                enrollment_year = request.form.get('enrollment_year', '').strip()

                if not all([first_name, last_name, email, group_name, enrollment_year]):
                    flash('Заполните обязательные поля', 'danger')
                    return redirect(url_for('students_list'))

                cursor.execute(
                    '''
                    UPDATE students
                    SET first_name = %s, last_name = %s, email = %s,
                        group_name = %s, enrollment_year = %s
                    WHERE student_id = %s
                    ''',
                    (first_name, last_name, email, group_name, enrollment_year, id),
                )
                conn.commit()
                flash('Студент успешно обновлён', 'success')
                return redirect(url_for('students_list'))

            cursor.execute('SELECT * FROM students WHERE student_id = %s', (id,))
            student = cursor.fetchone()

        if not student:
            return jsonify({'error': 'Student not found'}), 404
        return jsonify(student)
    except Exception as exc:
        if request.method == 'POST':
            flash(f'Ошибка при обновлении: {exc}', 'danger')
            return redirect(url_for('students_list'))
        return jsonify({'error': str(exc)}), 500


@app.route('/students/delete/<int:id>', methods=['POST'])
@login_required
def student_delete(id):
    denied = require_admin_redirect('students_list')
    if denied:
        return denied

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute('SELECT diploma_path FROM achievements WHERE student_id = %s', (id,))
            files = [row[0] for row in cursor.fetchall()]
            for filename in files:
                delete_uploaded_file(filename)

            cursor.execute('DELETE FROM students WHERE student_id = %s', (id,))
            conn.commit()
        flash('Студент удалён', 'success')
    except Exception as exc:
        flash(f'Ошибка при удалении: {exc}', 'danger')

    return redirect(url_for('students_list'))


@app.route('/students/<int:student_id>/achievements')
@login_required
def student_achievements(student_id):
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute('SELECT * FROM students WHERE student_id = %s', (student_id,))
            student = cursor.fetchone()
            if not student:
                flash('Студент не найден', 'danger')
                return redirect(url_for('students_list'))

            cursor.execute(
                '''
                SELECT
                    a.*,
                    c.title AS comp_title,
                    c.competition_type,
                    c.level,
                    c.start_date,
                    c.end_date,
                    t.first_name AS teacher_first,
                    t.last_name AS teacher_last
                FROM achievements a
                JOIN competitions c ON a.competition_id = c.competition_id
                LEFT JOIN teachers t ON a.teacher_id = t.teacher_id
                WHERE a.student_id = %s
                ORDER BY a.date_achieved DESC, a.achievement_id DESC
                ''',
                (student_id,),
            )
            achievements = cursor.fetchall()

        return render_template('student_profile.html', student=student, achievements=achievements)
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('students_list'))


# ============= ПРЕПОДАВАТЕЛИ =============
@app.route('/teachers')
@login_required
def teachers_list():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                '''
                SELECT
                    t.*,
                    COUNT(DISTINCT a.student_id) AS students_count
                FROM teachers t
                LEFT JOIN achievements a ON t.teacher_id = a.teacher_id
                GROUP BY t.teacher_id
                ORDER BY t.last_name, t.first_name
                '''
            )
            teachers = cursor.fetchall()
        return render_template('teachers.html', teachers=teachers)
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('dashboard'))


@app.route('/teachers/add', methods=['POST'])
@login_required
def teacher_add():
    denied = require_admin_redirect('teachers_list')
    if denied:
        return denied

    first_name = request.form.get('first_name', '').strip()
    last_name = request.form.get('last_name', '').strip()
    email = request.form.get('email', '').strip()
    department = request.form.get('department', '').strip()

    if not all([first_name, last_name, email, department]):
        flash('Заполните обязательные поля', 'danger')
        return redirect(url_for('teachers_list'))

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(
                '''
                INSERT INTO teachers (first_name, last_name, email, department)
                VALUES (%s, %s, %s, %s)
                ''',
                (first_name, last_name, email, department),
            )
            conn.commit()
        flash('Преподаватель успешно добавлен', 'success')
    except Exception as exc:
        flash(f'Ошибка при добавлении: {exc}', 'danger')

    return redirect(url_for('teachers_list'))


@app.route('/teachers/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def teacher_edit(id):
    denied = require_admin_redirect('teachers_list')
    if denied:
        return denied

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            if request.method == 'POST':
                first_name = request.form.get('first_name', '').strip()
                last_name = request.form.get('last_name', '').strip()
                email = request.form.get('email', '').strip()
                department = request.form.get('department', '').strip()

                if not all([first_name, last_name, email, department]):
                    flash('Заполните обязательные поля', 'danger')
                    return redirect(url_for('teachers_list'))

                cursor.execute(
                    '''
                    UPDATE teachers
                    SET first_name = %s, last_name = %s, email = %s, department = %s
                    WHERE teacher_id = %s
                    ''',
                    (first_name, last_name, email, department, id),
                )
                conn.commit()
                flash('Преподаватель успешно обновлён', 'success')
                return redirect(url_for('teachers_list'))

            cursor.execute('SELECT * FROM teachers WHERE teacher_id = %s', (id,))
            teacher = cursor.fetchone()

        if not teacher:
            return jsonify({'error': 'Teacher not found'}), 404
        return jsonify(teacher)
    except Exception as exc:
        if request.method == 'POST':
            flash(f'Ошибка при обновлении: {exc}', 'danger')
            return redirect(url_for('teachers_list'))
        return jsonify({'error': str(exc)}), 500


# ============= МЕРОПРИЯТИЯ =============
@app.route('/competitions')
@login_required
def competitions_list():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                '''
                SELECT *
                FROM competitions
                ORDER BY start_date DESC, competition_id DESC
                '''
            )
            competitions = cursor.fetchall()
        return render_template('competitions.html', competitions=competitions)
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('dashboard'))


@app.route('/competitions/add', methods=['POST'])
@login_required
def competition_add():
    denied = require_teacher_redirect('competitions_list')
    if denied:
        return denied

    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    comp_type = request.form.get('comp_type', 'Other').strip() or 'Other'
    level = request.form.get('level', 'University').strip() or 'University'
    start_date = request.form.get('start_date') or None
    end_date = request.form.get('end_date') or None

    if not title or not start_date:
        flash('Заполните обязательные поля', 'danger')
        return redirect(url_for('competitions_list'))

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(
                '''
                INSERT INTO competitions (title, description, competition_type, level, start_date, end_date)
                VALUES (%s, %s, %s, %s, %s, %s)
                ''',
                (title, description, comp_type, level, start_date, end_date),
            )
            conn.commit()
        flash('Мероприятие успешно добавлено', 'success')
    except Exception as exc:
        flash(f'Ошибка при добавлении: {exc}', 'danger')

    return redirect(url_for('competitions_list'))


@app.route('/competitions/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def competition_edit(id):
    denied = require_teacher_redirect('competitions_list')
    if denied:
        return denied

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            if request.method == 'POST':
                title = request.form.get('title', '').strip()
                description = request.form.get('description', '').strip()
                comp_type = request.form.get('comp_type', 'Other').strip() or 'Other'
                level = request.form.get('level', 'University').strip() or 'University'
                start_date = request.form.get('start_date') or None
                end_date = request.form.get('end_date') or None

                if not title or not start_date:
                    flash('Заполните обязательные поля', 'danger')
                    return redirect(url_for('competitions_list'))

                cursor.execute(
                    '''
                    UPDATE competitions
                    SET title = %s, description = %s, competition_type = %s,
                        level = %s, start_date = %s, end_date = %s
                    WHERE competition_id = %s
                    ''',
                    (title, description, comp_type, level, start_date, end_date, id),
                )
                conn.commit()
                flash('Мероприятие успешно обновлено', 'success')
                return redirect(url_for('competitions_list'))

            cursor.execute('SELECT * FROM competitions WHERE competition_id = %s', (id,))
            competition = cursor.fetchone()

        if not competition:
            return jsonify({'error': 'Competition not found'}), 404
        if competition['start_date']:
            competition['start_date'] = competition['start_date'].strftime('%Y-%m-%d')
        if competition['end_date']:
            competition['end_date'] = competition['end_date'].strftime('%Y-%m-%d')
        return jsonify(competition)
    except Exception as exc:
        if request.method == 'POST':
            flash(f'Ошибка при обновлении: {exc}', 'danger')
            return redirect(url_for('competitions_list'))
        return jsonify({'error': str(exc)}), 500


# ============= ДОСТИЖЕНИЯ =============
@app.route('/achievements')
@login_required
def achievements_list():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                '''
                SELECT
                    a.*,
                    s.first_name AS student_first,
                    s.last_name AS student_last,
                    s.group_name,
                    c.title AS comp_title,
                    c.competition_type,
                    c.level,
                    t.first_name AS teacher_first,
                    t.last_name AS teacher_last
                FROM achievements a
                JOIN students s ON a.student_id = s.student_id
                JOIN competitions c ON a.competition_id = c.competition_id
                LEFT JOIN teachers t ON a.teacher_id = t.teacher_id
                ORDER BY a.date_achieved DESC, a.achievement_id DESC
                '''
            )
            achievements = cursor.fetchall()
        return render_template('achievements.html', achievements=achievements)
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('dashboard'))


@app.route('/achievements/add', methods=['GET', 'POST'])
@login_required
def achievement_add():
    denied = require_teacher_redirect('achievements_list')
    if denied:
        return denied

    if request.method == 'POST':
        student_id = request.form.get('student_id')
        competition_id = request.form.get('competition_id')
        teacher_id = request.form.get('teacher_id') or None

        if request.form.get('create_new_student') == '1':
            student_data = json.loads(request.form.get('new_student_data', '{}'))
            try:
                with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
                    cursor.execute(
                        '''
                        INSERT INTO students (first_name, last_name, email, group_name, enrollment_year)
                        VALUES (%s, %s, %s, %s, %s)
                        ''',
                        (
                            student_data.get('first_name', '').strip(),
                            student_data.get('last_name', '').strip(),
                            student_data.get('email', '').strip(),
                            student_data.get('group', '').strip(),
                            student_data.get('enrollment_year', 2024),
                        ),
                    )
                    student_id = cursor.lastrowid
                    conn.commit()
            except Exception as exc:
                flash(f'Ошибка при создании студента: {exc}', 'danger')
                return redirect(url_for('achievement_add'))

        if request.form.get('create_new_competition') == '1':
            comp_data = json.loads(request.form.get('new_competition_data', '{}'))
            try:
                with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
                    cursor.execute(
                        '''
                        INSERT INTO competitions (title, description, competition_type, level, start_date, end_date)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ''',
                        (
                            comp_data.get('title', '').strip(),
                            comp_data.get('description', '').strip(),
                            comp_data.get('comp_type', 'Other'),
                            comp_data.get('level', 'University'),
                            comp_data.get('start_date') or None,
                            comp_data.get('end_date') or None,
                        ),
                    )
                    competition_id = cursor.lastrowid
                    conn.commit()
            except Exception as exc:
                flash(f'Ошибка при создании мероприятия: {exc}', 'danger')
                return redirect(url_for('achievement_add'))

        if request.form.get('create_new_teacher') == '1':
            teacher_data = json.loads(request.form.get('new_teacher_data', '{}'))
            try:
                with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
                    cursor.execute(
                        '''
                        INSERT INTO teachers (first_name, last_name, email, department)
                        VALUES (%s, %s, %s, %s)
                        ''',
                        (
                            teacher_data.get('first_name', '').strip(),
                            teacher_data.get('last_name', '').strip(),
                            teacher_data.get('email', '').strip(),
                            teacher_data.get('department', '').strip(),
                        ),
                    )
                    teacher_id = cursor.lastrowid
                    conn.commit()
            except Exception as exc:
                flash(f'Ошибка при создании преподавателя: {exc}', 'danger')
                return redirect(url_for('achievement_add'))

        result = request.form.get('result', '').strip()
        date_achieved = request.form.get('date_achieved') or None
        document_type = request.form.get('document_type', 'other').strip() or 'other'

        if not all([student_id, competition_id, result, date_achieved]):
            flash('Заполните все обязательные поля', 'danger')
            return redirect(url_for('achievement_add'))

        uploaded_file = request.files.get('diploma_file')
        diploma_path, original_filename = save_uploaded_file(uploaded_file, student_id, competition_id)

        if uploaded_file and uploaded_file.filename and not diploma_path:
            flash('Недопустимый формат файла', 'danger')
            return redirect(url_for('achievement_add'))

        try:
            with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
                cursor.execute(
                    '''
                    INSERT INTO achievements (
                        student_id, competition_id, result, teacher_id, date_achieved,
                        diploma_path, document_type, document_original_name
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ''',
                    (
                        student_id,
                        competition_id,
                        result,
                        teacher_id,
                        date_achieved,
                        diploma_path,
                        document_type,
                        original_filename,
                    ),
                )
                conn.commit()
            flash('Достижение успешно добавлено', 'success')
            return redirect(url_for('achievements_list'))
        except Exception as exc:
            delete_uploaded_file(diploma_path)
            flash(f'Ошибка при добавлении достижения: {exc}', 'danger')
            return redirect(url_for('achievement_add'))

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute('SELECT * FROM students ORDER BY last_name, first_name')
            students = cursor.fetchall()
            cursor.execute('SELECT * FROM competitions ORDER BY start_date DESC, competition_id DESC')
            competitions = cursor.fetchall()
            cursor.execute('SELECT * FROM teachers ORDER BY last_name, first_name')
            teachers = cursor.fetchall()
        return render_template('add_achievement.html', students=students, competitions=competitions, teachers=teachers)
    except Exception as exc:
        flash(f'Ошибка при загрузке формы: {exc}', 'danger')
        return redirect(url_for('dashboard'))


# ============= ОТЧЁТЫ =============
@app.route('/reports')
@login_required
def reports():
    return render_template('reports.html')


@app.route('/reports/department')
@login_required
def report_department():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                '''
                SELECT
                    s.group_name,
                    COUNT(DISTINCT s.student_id) AS students_count,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS achievements_count,
                    COUNT(DISTINCT CASE WHEN a.is_confirmed = TRUE THEN c.competition_id END) AS competitions_count,
                    (
                        SELECT CONCAT(s2.last_name, ' ', s2.first_name)
                        FROM students s2
                        LEFT JOIN achievements a2
                            ON s2.student_id = a2.student_id
                           AND a2.is_confirmed = TRUE
                        WHERE s2.group_name = s.group_name
                        GROUP BY s2.student_id
                        ORDER BY COUNT(a2.achievement_id) DESC, s2.last_name, s2.first_name
                        LIMIT 1
                    ) AS top_student
                FROM students s
                LEFT JOIN achievements a
                    ON s.student_id = a.student_id
                   AND a.is_confirmed = TRUE
                LEFT JOIN competitions c ON a.competition_id = c.competition_id
                GROUP BY s.group_name
                ORDER BY achievements_count DESC, s.group_name
                '''
            )
            department_stats = cursor.fetchall()
        return render_template('report_department.html', stats=department_stats)
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('reports'))


@app.route('/reports/teachers')
@login_required
def report_teachers():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                '''
                SELECT
                    t.first_name,
                    t.last_name,
                    t.department,
                    COUNT(DISTINCT CASE WHEN a.is_confirmed = TRUE THEN a.student_id END) AS students_prepared,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS total_achievements,
                    COUNT(
                        CASE
                            WHEN a.is_confirmed = TRUE
                             AND (a.result LIKE '%1%' OR LOWER(a.result) LIKE '%перв%')
                            THEN 1
                        END
                    ) AS first_places,
                    GROUP_CONCAT(
                        DISTINCT CASE WHEN a.is_confirmed = TRUE THEN CONCAT(s.first_name, ' ', s.last_name) END
                        SEPARATOR ', '
                    ) AS students_list
                FROM teachers t
                LEFT JOIN achievements a ON t.teacher_id = a.teacher_id
                LEFT JOIN students s ON a.student_id = s.student_id
                GROUP BY t.teacher_id
                ORDER BY total_achievements DESC, students_prepared DESC, t.last_name, t.first_name
                '''
            )
            teachers_stats = cursor.fetchall()
        return render_template('report_teachers.html', stats=teachers_stats)
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('reports'))


@app.route('/reports/competitions')
@login_required
def report_competitions():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                '''
                SELECT
                    c.competition_id,
                    c.title,
                    c.competition_type,
                    c.level,
                    c.start_date,
                    c.end_date,
                    COUNT(DISTINCT CASE WHEN a.is_confirmed = TRUE THEN a.student_id END) AS participants_count,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS achievements_count,
                    GROUP_CONCAT(
                        DISTINCT CASE WHEN a.is_confirmed = TRUE THEN CONCAT(s.last_name, ' ', s.first_name) END
                        SEPARATOR ', '
                    ) AS participants
                FROM competitions c
                LEFT JOIN achievements a ON c.competition_id = a.competition_id
                LEFT JOIN students s ON a.student_id = s.student_id
                GROUP BY c.competition_id
                ORDER BY c.start_date DESC, c.competition_id DESC
                '''
            )
            competitions = cursor.fetchall()
        return render_template('report_competitions.html', competitions=competitions)
    except Exception as exc:
        flash(f'Ошибка: {exc}', 'danger')
        return redirect(url_for('reports'))


# ============= API =============
@app.route('/api/stats')
@login_required
def api_stats():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute('SELECT COUNT(*) AS count FROM students')
            students = cursor.fetchone()['count']
            cursor.execute('SELECT COUNT(*) AS count FROM competitions')
            competitions = cursor.fetchone()['count']
            cursor.execute('SELECT COUNT(*) AS count FROM achievements WHERE is_confirmed = TRUE')
            achievements = cursor.fetchone()['count']
            cursor.execute('SELECT COUNT(*) AS count FROM teachers')
            teachers = cursor.fetchone()['count']
        return jsonify(
            {
                'students': students,
                'competitions': competitions,
                'achievements': achievements,
                'teachers': teachers,
            }
        )
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.route('/api/achievements/<int:id>/confirm', methods=['POST'])
@login_required
def api_confirm_achievement(id):
    denied = require_teacher_redirect('achievements_list')
    if denied:
        return jsonify({'error': 'Access denied'}), 403

    confirmed_by = current_user.teacher_id or None
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(
                '''
                UPDATE achievements
                SET is_confirmed = TRUE,
                    confirmed_by = %s,
                    confirmed_at = NOW()
                WHERE achievement_id = %s
                ''',
                (confirmed_by, id),
            )
            conn.commit()
        return jsonify({'success': True})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.route('/api/achievements/<int:id>/delete', methods=['POST'])
@login_required
def api_delete_achievement(id):
    denied = require_teacher_redirect('achievements_list')
    if denied:
        return jsonify({'error': 'Access denied'}), 403

    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute('SELECT diploma_path FROM achievements WHERE achievement_id = %s', (id,))
            row = cursor.fetchone()
            if row:
                delete_uploaded_file(row[0])
            cursor.execute('DELETE FROM achievements WHERE achievement_id = %s', (id,))
            conn.commit()
        return jsonify({'success': True})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.route('/api/reports/top-students')
@login_required
def api_top_students():
    try:
        with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                '''
                SELECT
                    s.student_id,
                    s.first_name,
                    s.last_name,
                    s.group_name,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS achievements_count,
                    SUM(
                        CASE
                            WHEN a.is_confirmed = TRUE
                             AND (a.result LIKE '%1%' OR LOWER(a.result) LIKE '%перв%')
                            THEN 1 ELSE 0
                        END
                    ) AS first_places
                FROM students s
                LEFT JOIN achievements a ON s.student_id = a.student_id
                GROUP BY s.student_id
                ORDER BY achievements_count DESC, first_places DESC, s.last_name, s.first_name
                LIMIT 10
                '''
            )
            students = cursor.fetchall()
        return jsonify(students)
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


# ============= ЭКСПОРТ =============
def export_report_csv(report_type):
    output = io.StringIO()
    writer = csv.writer(output)

    with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
        if report_type == 'department':
            cursor.execute(
                '''
                SELECT
                    s.group_name,
                    COUNT(DISTINCT s.student_id) AS students_count,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS achievements_count,
                    COUNT(DISTINCT CASE WHEN a.is_confirmed = TRUE THEN c.competition_id END) AS competitions_count
                FROM students s
                LEFT JOIN achievements a ON s.student_id = a.student_id
                LEFT JOIN competitions c ON a.competition_id = c.competition_id
                GROUP BY s.group_name
                ORDER BY achievements_count DESC, s.group_name
                '''
            )
            rows = cursor.fetchall()
            writer.writerow(['Группа', 'Студентов', 'Подтверждённых достижений', 'Мероприятий'])
            for row in rows:
                writer.writerow([
                    row['group_name'],
                    row['students_count'],
                    row['achievements_count'],
                    row['competitions_count'],
                ])
            filename = 'department_report.csv'

        elif report_type == 'teachers':
            cursor.execute(
                '''
                SELECT
                    t.last_name,
                    t.first_name,
                    t.department,
                    COUNT(DISTINCT CASE WHEN a.is_confirmed = TRUE THEN a.student_id END) AS students_prepared,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS total_achievements
                FROM teachers t
                LEFT JOIN achievements a ON t.teacher_id = a.teacher_id
                GROUP BY t.teacher_id
                ORDER BY total_achievements DESC, students_prepared DESC, t.last_name, t.first_name
                '''
            )
            rows = cursor.fetchall()
            writer.writerow(['Фамилия', 'Имя', 'Кафедра', 'Подготовлено студентов', 'Подтверждённых достижений'])
            for row in rows:
                writer.writerow([
                    row['last_name'],
                    row['first_name'],
                    row['department'],
                    row['students_prepared'],
                    row['total_achievements'],
                ])
            filename = 'teachers_report.csv'

        elif report_type == 'competitions':
            cursor.execute(
                '''
                SELECT
                    c.title,
                    c.competition_type,
                    c.level,
                    COUNT(DISTINCT CASE WHEN a.is_confirmed = TRUE THEN a.student_id END) AS participants_count,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS achievements_count
                FROM competitions c
                LEFT JOIN achievements a ON c.competition_id = a.competition_id
                GROUP BY c.competition_id
                ORDER BY c.start_date DESC, c.competition_id DESC
                '''
            )
            rows = cursor.fetchall()
            writer.writerow(['Мероприятие', 'Тип', 'Уровень', 'Участников', 'Подтверждённых достижений'])
            for row in rows:
                writer.writerow([
                    row['title'],
                    row['competition_type'],
                    row['level'],
                    row['participants_count'],
                    row['achievements_count'],
                ])
            filename = 'competitions_report.csv'
        else:
            filename = 'report.csv'

    output.seek(0)
    return Response(
        output.getvalue().encode('utf-8-sig'),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename={filename}'},
    )


def export_report_pdf(report_type):
    try:
        pdfmetrics.registerFont(TTFont('DejaVuSans', 'DejaVuSans.ttf'))
        font_name = 'DejaVuSans'
    except Exception:
        font_name = 'Helvetica'

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setFont(font_name, 10)

    title_map = {
        'department': 'Отчёт по кафедре',
        'teachers': 'Отчёт по преподавателям',
        'competitions': 'Отчёт по мероприятиям',
    }
    title = title_map.get(report_type, 'Отчёт')

    pdf.setFont(font_name, 16)
    pdf.drawString(50, 800, title)
    pdf.setFont(font_name, 10)
    pdf.drawString(50, 780, f'Сгенерировано: {datetime.now().strftime("%d.%m.%Y %H:%M")}')

    data = [['Нет данных']]
    with closing(get_db_connection()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
        if report_type == 'department':
            cursor.execute(
                '''
                SELECT
                    s.group_name,
                    COUNT(DISTINCT s.student_id) AS students_count,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS achievements_count
                FROM students s
                LEFT JOIN achievements a ON s.student_id = a.student_id
                GROUP BY s.group_name
                ORDER BY achievements_count DESC, s.group_name
                '''
            )
            rows = cursor.fetchall()
            data = [['Группа', 'Студентов', 'Подтверждённых достижений']]
            for row in rows:
                data.append([row['group_name'] or 'Не указано', str(row['students_count']), str(row['achievements_count'])])

        elif report_type == 'teachers':
            cursor.execute(
                '''
                SELECT
                    t.last_name,
                    t.first_name,
                    COUNT(DISTINCT CASE WHEN a.is_confirmed = TRUE THEN a.student_id END) AS students_prepared,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS total_achievements
                FROM teachers t
                LEFT JOIN achievements a ON t.teacher_id = a.teacher_id
                GROUP BY t.teacher_id
                ORDER BY total_achievements DESC, students_prepared DESC, t.last_name, t.first_name
                '''
            )
            rows = cursor.fetchall()
            data = [['Преподаватель', 'Студентов', 'Подтв. достижений']]
            for row in rows:
                data.append([
                    f"{row['last_name']} {row['first_name']}",
                    str(row['students_prepared']),
                    str(row['total_achievements']),
                ])

        elif report_type == 'competitions':
            cursor.execute(
                '''
                SELECT
                    c.title,
                    COUNT(DISTINCT CASE WHEN a.is_confirmed = TRUE THEN a.student_id END) AS participants_count,
                    COUNT(CASE WHEN a.is_confirmed = TRUE THEN 1 END) AS achievements_count
                FROM competitions c
                LEFT JOIN achievements a ON c.competition_id = a.competition_id
                GROUP BY c.competition_id
                ORDER BY c.start_date DESC, c.competition_id DESC
                LIMIT 20
                '''
            )
            rows = cursor.fetchall()
            data = [['Мероприятие', 'Участников', 'Подтв. достижений']]
            for row in rows:
                data.append([row['title'], str(row['participants_count']), str(row['achievements_count'])])

    table = Table(data)
    table.setStyle(
        TableStyle(
            [
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, -1), font_name),
                ('FONTSIZE', (0, 0), (-1, 0), 11),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ]
        )
    )
    table.wrapOn(pdf, 500, 600)
    table.drawOn(pdf, 40, 620 - max(0, len(data) - 10) * 12)

    pdf.save()
    buffer.seek(0)
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f'report_{report_type}_{datetime.now().strftime("%Y%m%d")}.pdf',
        mimetype='application/pdf',
    )


@app.route('/reports/export/<string:report_type>')
@login_required
def export_report(report_type):
    if request.args.get('format', 'pdf') == 'csv':
        return export_report_csv(report_type)
    return export_report_pdf(report_type)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
