from flask import (
    Flask,
    render_template,
    render_template_string,
    request,
    redirect,
    url_for,
    flash,
    jsonify,
    send_file,
    session
)

import io
import os
import secrets

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Table,
    TableStyle,
    Paragraph,
    Spacer
)

import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from pathlib import Path
from io import BytesIO

# PDF imports
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate,
    Table,
    TableStyle,
    Paragraph,
    Spacer
)


# ============================================================
# APP CONFIGURATION
# ============================================================

app = Flask(__name__, template_folder="templates", static_folder="static")

app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = BASE_DIR / "templates"
DATABASE = BASE_DIR / "database.db"

# True  = har din (Monday - Saturday) ke saare slots bhar do
# False = sirf "lectures per week" jitne lectures banao (6 din me spread karke)
FILL_ALL_SLOTS = True


# ============================================================
# TEMPLATE DIRECTORY
# ============================================================

TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# DATABASE CONNECTION
# ============================================================

def get_db_connection():

    conn = sqlite3.connect(str(DATABASE))

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# ============================================================
# DATABASE HELPERS
# ============================================================

def table_exists(conn, table_name):

    row = conn.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
        """,
        (table_name,)
    ).fetchone()

    return row is not None


def get_columns(conn, table_name):

    if not table_exists(conn, table_name):
        return []

    rows = conn.execute(
        f"PRAGMA table_info({table_name})"
    ).fetchall()

    return [row["name"] for row in rows]


def add_column_if_missing(
    conn,
    table_name,
    column_name,
    column_definition
):

    columns = get_columns(conn, table_name)

    if column_name not in columns:

        conn.execute(
            f"""
            ALTER TABLE {table_name}
            ADD COLUMN {column_name}
            {column_definition}
            """
        )


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def init_database():

    conn = get_db_connection()

    # --------------------------------------------------------
    # TEACHERS
    # --------------------------------------------------------

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS teachers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            subjects TEXT DEFAULT '',
            subject TEXT DEFAULT '',
            required_lectures INTEGER DEFAULT 1
        )
        """
    )

    add_column_if_missing(
        conn,
        "teachers",
        "subjects",
        "TEXT DEFAULT ''"
    )

    add_column_if_missing(
        conn,
        "teachers",
        "subject",
        "TEXT DEFAULT ''"
    )

    add_column_if_missing(
        conn,
        "teachers",
        "required_lectures",
        "INTEGER DEFAULT 1"
    )

    # --------------------------------------------------------
    # TEACHER LOGIN ACCOUNTS
    # --------------------------------------------------------

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS teacher_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_id INTEGER NOT NULL UNIQUE,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            FOREIGN KEY(teacher_id) REFERENCES teachers(id) ON DELETE CASCADE
        )
        """
    )

    # Create a default login account for every existing teacher.
    # Default password: teacher123
    existing_teachers = conn.execute(
        "SELECT id, name FROM teachers ORDER BY id"
    ).fetchall()

    for teacher in existing_teachers:
        account = conn.execute(
            "SELECT id FROM teacher_users WHERE teacher_id = ?",
            (teacher["id"],)
        ).fetchone()

        if account is None:
            base_username = "".join(
                ch.lower() if ch.isalnum() else "_"
                for ch in str(teacher["name"])
            ).strip("_") or f"teacher_{teacher['id']}"

            username = base_username
            counter = 2

            while conn.execute(
                "SELECT id FROM teacher_users WHERE username = ?",
                (username,)
            ).fetchone() is not None:
                username = f"{base_username}_{counter}"
                counter += 1

            conn.execute(
                """
                INSERT INTO teacher_users
                (teacher_id, username, password_hash)
                VALUES (?, ?, ?)
                """,
                (
                    teacher["id"],
                    username,
                    generate_password_hash(secrets.token_hex(8))
                )
            )

    # --------------------------------------------------------
    # SUBJECTS
    # --------------------------------------------------------

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT DEFAULT ''
        )
        """
    )

    add_column_if_missing(
        conn,
        "subjects",
        "code",
        "TEXT DEFAULT ''"
    )

    # --------------------------------------------------------
    # ROOMS
    # --------------------------------------------------------

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_number TEXT NOT NULL,
            room_name TEXT DEFAULT '',
            room_type TEXT DEFAULT 'Classroom',
            capacity INTEGER DEFAULT 60
        )
        """
    )

    add_column_if_missing(
        conn,
        "rooms",
        "room_number",
        "TEXT DEFAULT ''"
    )

    add_column_if_missing(
        conn,
        "rooms",
        "room_name",
        "TEXT DEFAULT ''"
    )

    add_column_if_missing(
        conn,
        "rooms",
        "room_type",
        "TEXT DEFAULT 'Classroom'"
    )

    add_column_if_missing(
        conn,
        "rooms",
        "capacity",
        "INTEGER DEFAULT 60"
    )

    # --------------------------------------------------------
    # CLASSES
    # --------------------------------------------------------

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_name TEXT NOT NULL,
            section TEXT DEFAULT '',
            semester TEXT DEFAULT '',
            capacity INTEGER DEFAULT 60
        )
        """
    )

    add_column_if_missing(
        conn,
        "classes",
        "section",
        "TEXT DEFAULT ''"
    )

    add_column_if_missing(
        conn,
        "classes",
        "semester",
        "TEXT DEFAULT ''"
    )

    add_column_if_missing(
        conn,
        "classes",
        "capacity",
        "INTEGER DEFAULT 60"
    )

    # --------------------------------------------------------
    # CLASS SUBJECTS
    # --------------------------------------------------------

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS class_subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            lectures_per_week INTEGER DEFAULT 1,

            FOREIGN KEY(class_id)
                REFERENCES classes(id)
                ON DELETE CASCADE,

            FOREIGN KEY(subject_id)
                REFERENCES subjects(id)
                ON DELETE CASCADE
        )
        """
    )

    # --------------------------------------------------------
    # TIMETABLE
    # --------------------------------------------------------

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS timetable (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            class_id INTEGER,
            class_name TEXT NOT NULL,
            subject TEXT NOT NULL,
            teacher TEXT NOT NULL,
            room TEXT NOT NULL
        )
        """
    )

    add_column_if_missing(
        conn,
        "timetable",
        "class_id",
        "INTEGER"
    )

    # --------------------------------------------------------
    # INDEXES
    # --------------------------------------------------------

    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_timetable_day_time
        ON timetable(day, start_time, end_time)
        """
    )

    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_timetable_class
        ON timetable(class_id)
        """
    )

    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_class_subjects_class
        ON class_subjects(class_id)
        """
    )

    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_class_subjects_subject
        ON class_subjects(subject_id)
        """
    )

    # --------------------------------------------------------
    # MIGRATE OLD TEACHER SUBJECT DATA
    # --------------------------------------------------------

    try:

        conn.execute(
            """
            UPDATE teachers
            SET subjects = subject
            WHERE
                (subjects IS NULL OR TRIM(subjects) = '')
                AND subject IS NOT NULL
                AND TRIM(subject) != ''
            """
        )

    except sqlite3.OperationalError:

        pass

    conn.commit()
    conn.close()


# ============================================================
# NORMALIZATION
# ============================================================

def normalize_text(value):

    return str(value or "").strip().lower()


def normalize_subject(value):

    value = normalize_text(value)

    replacements = {
        "c plus plus": "c++",
        "cpp": "c++",
        "c++": "c++"
    }

    return replacements.get(value, value)


# ============================================================
# TEACHER SUBJECT PARSER
# ============================================================

def get_teacher_subjects(teacher):

    subjects_text = ""

    try:
        subjects_text = teacher["subjects"] or ""
    except Exception:
        pass

    if not str(subjects_text).strip():

        try:
            subjects_text = teacher["subject"] or ""
        except Exception:
            subjects_text = ""

    result = []

    for item in str(subjects_text).split(","):

        item = normalize_subject(item)

        if item:
            result.append(item)

    return result


# ============================================================
# TEACHER CAN TEACH
# ============================================================

def is_practical_subject(subject_name):
    return "[p]" in normalize_text(subject_name)


def get_computer_labs(rooms):
    labs = []
    for room in rooms:
        text = " ".join(normalize_text(room[k]) for k in ("room_type", "room_name", "room_number"))
        if "computer lab" in text:
            labs.append(room)
    return labs


def find_practical_room(labs, busy_rooms):
    for room in labs:
        number = str(room["room_number"]).strip()
        if number and number not in busy_rooms:
            return room
    return None


def teacher_can_teach(teacher, subject_name):

    wanted = normalize_subject(subject_name)

    teacher_subjects = get_teacher_subjects(
        teacher
    )

    return wanted in teacher_subjects


# ============================================================
# GET ELIGIBLE TEACHERS
# ============================================================

def get_eligible_teachers(
    teachers,
    subject_name,
    busy_teachers,
    teacher_load
):

    eligible = []

    for teacher in teachers:

        teacher_name = str(
            teacher["name"]
        ).strip()

        if not teacher_name:
            continue

        if teacher_name in busy_teachers:
            continue

        if not teacher_can_teach(
            teacher,
            subject_name
        ):
            continue

        eligible.append(teacher)

    eligible.sort(
        key=lambda teacher: (
            teacher_load.get(
                str(teacher["name"]).strip(),
                0
            ),
            int(teacher["id"])
        )
    )

    return eligible


# ============================================================
# DAYS
# ============================================================

DEFAULT_SETTINGS = {
    "college_start": "09:00", "college_end": "17:00",
    "lecture_duration": 60, "break_start": "13:00", "break_end": "14:00",
    "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday"
}


def get_schedule_settings():
    conn = get_db_connection()
    conn.execute(
        """CREATE TABLE IF NOT EXISTS schedule_settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            college_start TEXT, college_end TEXT, lecture_duration INTEGER,
            break_start TEXT, break_end TEXT, working_days TEXT)"""
    )
    row = conn.execute("SELECT * FROM schedule_settings WHERE id = 1").fetchone()
    conn.close()
    if row is None:
        return dict(DEFAULT_SETTINGS)
    data = dict(DEFAULT_SETTINGS)
    data.update({k: row[k] for k in row.keys() if k != "id" and row[k]})
    return data


def time_to_minutes(time_value):
    hour, minute = map(int, str(time_value).split(":"))
    return hour * 60 + minute


def minutes_to_time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def get_week_days():
    days = [d.strip() for d in str(get_schedule_settings()["working_days"]).split(",") if d.strip()]
    return days or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def get_time_slots():
    st = get_schedule_settings()
    start = time_to_minutes(st["college_start"])
    end = time_to_minutes(st["college_end"])
    duration = int(st["lecture_duration"] or 60)
    b_start = time_to_minutes(st["break_start"])
    b_end = time_to_minutes(st["break_end"])
    slots, cur = [], start
    while cur + duration <= end:
        if cur < b_end and cur + duration > b_start:
            cur = b_end
            continue
        slots.append((minutes_to_time(cur), minutes_to_time(cur + duration)))
        cur += duration
    return slots


def is_inside_teaching_time(start_time, end_time):
    st = get_schedule_settings()
    start, end = time_to_minutes(start_time), time_to_minutes(end_time)
    if start < time_to_minutes(st["college_start"]) or end > time_to_minutes(st["college_end"]):
        return False
    if start < time_to_minutes(st["break_end"]) and end > time_to_minutes(st["break_start"]):
        return False
    return True


@app.route("/schedule-settings", methods=["GET", "POST"])
def schedule_settings_page():
    if request.method == "POST":
        f = request.form
        days = ",".join(f.getlist("working_days")) or DEFAULT_SETTINGS["working_days"]
        get_schedule_settings()
        conn = get_db_connection()
        conn.execute(
            """INSERT OR REPLACE INTO schedule_settings
            (id, college_start, college_end, lecture_duration, break_start, break_end, working_days)
            VALUES (1, ?, ?, ?, ?, ?, ?)""",
            (f.get("college_start", "09:00"), f.get("college_end", "17:00"),
             int(f.get("lecture_duration", 60) or 60), f.get("break_start", "13:00"),
             f.get("break_end", "14:00"), days)
        )
        conn.commit()
        conn.close()
        flash("Schedule settings saved.", "success")
        return redirect(url_for("schedule_settings_page"))
    st = get_schedule_settings()
    chosen = [d.strip() for d in st["working_days"].split(",")]
    all_days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return render_template("schedule_settings.html", st=st, chosen=chosen, all_days=all_days)





# ============================================================
# DAY ORDER
# ============================================================

def day_order():

    return """
        CASE day
            WHEN 'Monday' THEN 1
            WHEN 'Tuesday' THEN 2
            WHEN 'Wednesday' THEN 3
            WHEN 'Thursday' THEN 4
            WHEN 'Friday' THEN 5
            WHEN 'Saturday' THEN 6
            ELSE 7
        END
    """


# ============================================================
# SUBJECTS FOR CLASS
# ============================================================

def get_subjects_for_class(
    conn,
    class_id
):

    rows = conn.execute(
        """
        SELECT
            s.id,
            s.name,
            s.code,
            cs.lectures_per_week
        FROM class_subjects cs
        INNER JOIN subjects s
            ON s.id = cs.subject_id
        WHERE cs.class_id = ?
        ORDER BY s.name
        """,
        (class_id,)
    ).fetchall()

    return rows


# ============================================================
# ROOM PREFERENCE
# ============================================================

def preferred_room_index(
    class_index,
    room_count
):

    if room_count <= 0:
        return 0

    if class_index < room_count:
        return class_index

    return class_index % room_count


# ============================================================
# FIND ROOM
# ============================================================

def find_room(
    rooms,
    class_capacity,
    class_index,
    busy_rooms
):

    if not rooms:
        return None

    preferred_index = preferred_room_index(
        class_index,
        len(rooms)
    )

    if 0 <= preferred_index < len(rooms):

        room = rooms[preferred_index]

        room_number = str(
            room["room_number"]
        ).strip()

        try:
            capacity = int(
                room["capacity"] or 0
            )
        except Exception:
            capacity = 0

        if (
            room_number
            and room_number not in busy_rooms
            and capacity >= class_capacity
        ):
            return room

    suitable = []

    for room in rooms:

        room_number = str(
            room["room_number"]
        ).strip()

        if not room_number:
            continue

        if room_number in busy_rooms:
            continue

        try:
            capacity = int(
                room["capacity"] or 0
            )
        except Exception:
            capacity = 0

        if capacity >= class_capacity:
            suitable.append(room)

    if not suitable:
        return None

    suitable.sort(
        key=lambda room: (
            int(room["capacity"] or 0),
            int(room["id"])
        )
    )

    return suitable[0]


# ============================================================
# CLASS SUBJECT AUTO SETUP
# ============================================================

def ensure_class_has_subjects(
    conn,
    class_id
):

    existing = conn.execute(
        """
        SELECT COUNT(*)
        FROM class_subjects
        WHERE class_id = ?
        """,
        (class_id,)
    ).fetchone()[0]

    if existing > 0:
        return

    subjects = conn.execute(
        """
        SELECT id
        FROM subjects
        ORDER BY id
        """
    ).fetchall()

    if not subjects:
        return

    for subject in subjects:

        conn.execute(
            """
            INSERT INTO class_subjects
            (
                class_id,
                subject_id,
                lectures_per_week
            )
            VALUES (?, ?, ?)
            """,
            (
                class_id,
                int(subject["id"]),
                1
            )
        )


# ============================================================
# DASHBOARD
# ============================================================

@app.route("/")
def dashboard():

    conn = get_db_connection()

    total_teachers = conn.execute(
        """
        SELECT COUNT(*)
        FROM teachers
        """
    ).fetchone()[0]

    total_subjects = conn.execute(
        """
        SELECT COUNT(*)
        FROM subjects
        """
    ).fetchone()[0]

    total_rooms = conn.execute(
        """
        SELECT COUNT(*)
        FROM rooms
        """
    ).fetchone()[0]

    total_classes = conn.execute(
        """
        SELECT COUNT(*)
        FROM classes
        """
    ).fetchone()[0]

    total_lectures = conn.execute(
        """
        SELECT COUNT(*)
        FROM timetable
        """
    ).fetchone()[0]

    recent_timetable = conn.execute(
        f"""
        SELECT *
        FROM timetable
        ORDER BY
            {day_order()},
            start_time,
            class_name,
            id
        LIMIT 20
        """
    ).fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        total_teachers=total_teachers,
        total_subjects=total_subjects,
        total_rooms=total_rooms,
        total_classes=total_classes,
        total_lectures=total_lectures,
        recent_timetable=recent_timetable
    )


# ============================================================
# TEACHERS LIST
# ============================================================

@app.route("/teachers")
def teachers():

    search = request.args.get(
        "search",
        ""
    ).strip()

    conn = get_db_connection()

    if search:

        teacher_list = conn.execute(
            """
            SELECT *
            FROM teachers
            WHERE
                name LIKE ?
                OR subjects LIKE ?
                OR subject LIKE ?
            ORDER BY id DESC
            """,
            (
                f"%{search}%",
                f"%{search}%",
                f"%{search}%"
            )
        ).fetchall()

    else:

        teacher_list = conn.execute(
            """
            SELECT *
            FROM teachers
            ORDER BY id DESC
            """
        ).fetchall()

    total_teachers = conn.execute(
        """
        SELECT COUNT(*)
        FROM teachers
        """
    ).fetchone()[0]

    conn.close()

    return render_template(
        "teachers.html",
        teachers=teacher_list,
        total_teachers=total_teachers,
        search=search
    )


# ============================================================
# ADD TEACHER
# ============================================================

@app.route(
    "/teachers/add",
    methods=["POST"]
)
def add_teacher():

    name = request.form.get(
        "name",
        ""
    ).strip()

    subjects = request.form.get(
        "subjects",
        ""
    ).strip()

    if not subjects:

        subjects = request.form.get(
            "subject",
            ""
        ).strip()

    required_lectures = request.form.get(
        "required_lectures",
        "1"
    ).strip()

    try:
        required_lectures = int(
            required_lectures
        )
    except Exception:
        required_lectures = 1

    if required_lectures < 1:
        required_lectures = 1

    if not name:

        flash(
            "Teacher name is required.",
            "error"
        )

        return redirect(
            url_for("teachers")
        )

    if not subjects:

        flash(
            "Teacher Can Teach subjects are required.",
            "error"
        )

        return redirect(
            url_for("teachers")
        )

    conn = get_db_connection()

    conn.execute(
        """
        INSERT INTO teachers
        (
            name,
            subjects,
            subject,
            required_lectures
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            name,
            subjects,
            subjects,
            required_lectures
        )
    )

    conn.commit()
    conn.close()

    flash(
        f"Teacher {name} added successfully.",
        "success"
    )

    return redirect(
        url_for("teachers")
    )


# ============================================================
# EDIT TEACHER
# ============================================================

@app.route(
    "/teachers/edit/<int:teacher_id>",
    methods=["GET", "POST"]
)
def edit_teacher(teacher_id):

    conn = get_db_connection()

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        subjects = request.form.get(
            "subjects",
            ""
        ).strip()

        if not subjects:

            subjects = request.form.get(
                "subject",
                ""
            ).strip()

        required_lectures = request.form.get(
            "required_lectures",
            "1"
        ).strip()

        try:
            required_lectures = int(
                required_lectures
            )
        except Exception:
            required_lectures = 1

        if required_lectures < 1:
            required_lectures = 1

        conn.execute(
            """
            UPDATE teachers
            SET
                name = ?,
                subjects = ?,
                subject = ?,
                required_lectures = ?
            WHERE id = ?
            """,
            (
                name,
                subjects,
                subjects,
                required_lectures,
                teacher_id
            )
        )

        conn.commit()
        conn.close()

        flash(
            "Teacher updated successfully.",
            "success"
        )

        return redirect(
            url_for("teachers")
        )

    teacher = conn.execute(
        """
        SELECT *
        FROM teachers
        WHERE id = ?
        """,
        (teacher_id,)
    ).fetchone()

    conn.close()

    if teacher is None:

        flash(
            "Teacher not found.",
            "error"
        )

        return redirect(
            url_for("teachers")
        )

    return render_template(
        "edit_teacher.html",
        teacher=teacher
    )


# ============================================================
# DELETE TEACHER
# ============================================================

@app.route(
    "/teachers/delete/<int:teacher_id>",
    methods=["GET", "POST"]
)
def delete_teacher(teacher_id):

    conn = get_db_connection()

    conn.execute(
        """
        DELETE FROM teachers
        WHERE id = ?
        """,
        (teacher_id,)
    )

    conn.commit()
    conn.close()

    flash(
        "Teacher deleted.",
        "success"
    )

    return redirect(
        url_for("teachers")
    )


# ============================================================
# SUBJECTS LIST
# ============================================================

@app.route("/subjects")
def subjects():

    search = request.args.get(
        "search",
        ""
    ).strip()

    conn = get_db_connection()

    if search:

        subject_list = conn.execute(
            """
            SELECT *
            FROM subjects
            WHERE
                name LIKE ?
                OR code LIKE ?
            ORDER BY id DESC
            """,
            (
                f"%{search}%",
                f"%{search}%"
            )
        ).fetchall()

    else:

        subject_list = conn.execute(
            """
            SELECT *
            FROM subjects
            ORDER BY id DESC
            """
        ).fetchall()

    total_subjects = conn.execute(
        """
        SELECT COUNT(*)
        FROM subjects
        """
    ).fetchone()[0]

    conn.close()

    return render_template(
        "subjects.html",
        subjects=subject_list,
        total_subjects=total_subjects,
        search=search
    )


# ============================================================
# ADD SUBJECT
# ============================================================

@app.route(
    "/subjects/add",
    methods=["POST"]
)
def add_subject():

    name = request.form.get(
        "name",
        ""
    ).strip()

    code = request.form.get(
        "code",
        ""
    ).strip()

    if not name:

        flash(
            "Subject name is required.",
            "error"
        )

        return redirect(
            url_for("subjects")
        )

    conn = get_db_connection()

    conn.execute(
        """
        INSERT INTO subjects
        (
            name,
            code
        )
        VALUES (?, ?)
        """,
        (
            name,
            code
        )
    )

    conn.commit()
    conn.close()

    flash(
        f"Subject {name} added.",
        "success"
    )

    return redirect(
        url_for("subjects")
    )


# ============================================================
# DELETE SUBJECT
# ============================================================

@app.route(
    "/subjects/delete/<int:subject_id>",
    methods=["GET", "POST"]
)
def delete_subject(subject_id):

    conn = get_db_connection()

    conn.execute(
        """
        DELETE FROM class_subjects
        WHERE subject_id = ?
        """,
        (subject_id,)
    )

    conn.execute(
        """
        DELETE FROM subjects
        WHERE id = ?
        """,
        (subject_id,)
    )

    conn.commit()
    conn.close()

    flash(
        "Subject deleted.",
        "success"
    )

    return redirect(
        url_for("subjects")
    )


# ============================================================
# ROOMS LIST
# ============================================================

@app.route("/rooms")
def rooms():

    search = request.args.get(
        "search",
        ""
    ).strip()

    conn = get_db_connection()

    if search:

        room_list = conn.execute(
            """
            SELECT *
            FROM rooms
            WHERE
                room_number LIKE ?
                OR room_name LIKE ?
                OR room_type LIKE ?
            ORDER BY id DESC
            """,
            (
                f"%{search}%",
                f"%{search}%",
                f"%{search}%"
            )
        ).fetchall()

    else:

        room_list = conn.execute(
            """
            SELECT *
            FROM rooms
            ORDER BY id
            """
        ).fetchall()

    total_rooms = conn.execute(
        """
        SELECT COUNT(*)
        FROM rooms
        """
    ).fetchone()[0]

    conn.close()

    return render_template(
        "rooms.html",
        rooms=room_list,
        total_rooms=total_rooms,
        search=search
    )


# ============================================================
# ADD ROOM
# ============================================================

@app.route(
    "/rooms/add",
    methods=["POST"]
)
def add_room():

    room_number = request.form.get(
        "room_number",
        ""
    ).strip()

    room_name = request.form.get(
        "room_name",
        ""
    ).strip()

    room_type = request.form.get(
        "room_type",
        "Classroom"
    ).strip()

    capacity = request.form.get(
        "capacity",
        "60"
    ).strip()

    try:
        capacity = int(capacity)
    except Exception:
        capacity = 60

    if capacity < 1:
        capacity = 60

    if not room_number:

        flash(
            "Room number is required.",
            "error"
        )

        return redirect(
            url_for("rooms")
        )

    if not room_name:
        room_name = room_number

    conn = get_db_connection()

    conn.execute(
        """
        INSERT INTO rooms
        (
            room_number,
            room_name,
            room_type,
            capacity
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            room_number,
            room_name,
            room_type,
            capacity
        )
    )

    conn.commit()
    conn.close()

    flash(
        f"Room {room_number} added.",
        "success"
    )

    return redirect(
        url_for("rooms")
    )


# ============================================================
# EDIT ROOM
# ============================================================

@app.route(
    "/rooms/edit/<int:room_id>",
    methods=["GET", "POST"]
)
def edit_room(room_id):

    conn = get_db_connection()

    if request.method == "POST":

        room_number = request.form.get(
            "room_number",
            ""
        ).strip()

        room_name = request.form.get(
            "room_name",
            ""
        ).strip()

        room_type = request.form.get(
            "room_type",
            "Classroom"
        ).strip()

        capacity = request.form.get(
            "capacity",
            "60"
        ).strip()

        try:
            capacity = int(capacity)
        except Exception:
            capacity = 60

        if capacity < 1:
            capacity = 60

        if not room_name:
            room_name = room_number

        conn.execute(
            """
            UPDATE rooms
            SET
                room_number = ?,
                room_name = ?,
                room_type = ?,
                capacity = ?
            WHERE id = ?
            """,
            (
                room_number,
                room_name,
                room_type,
                capacity,
                room_id
            )
        )

        conn.commit()
        conn.close()

        flash(
            "Room updated.",
            "success"
        )

        return redirect(
            url_for("rooms")
        )

    room = conn.execute(
        """
        SELECT *
        FROM rooms
        WHERE id = ?
        """,
        (room_id,)
    ).fetchone()

    conn.close()

    if room is None:

        return redirect(
            url_for("rooms")
        )

    return render_template(
        "edit_room.html",
        room=room
    )


# ============================================================
# DELETE ROOM
# ============================================================

@app.route(
    "/rooms/delete/<int:room_id>",
    methods=["GET", "POST"]
)
def delete_room(room_id):

    conn = get_db_connection()

    conn.execute(
        """
        DELETE FROM rooms
        WHERE id = ?
        """,
        (room_id,)
    )

    conn.commit()
    conn.close()

    flash(
        "Room deleted.",
        "success"
    )

    return redirect(
        url_for("rooms")
    )


# ============================================================
# CLASSES LIST
# ============================================================

@app.route("/classes")
def classes():

    search = request.args.get(
        "search",
        ""
    ).strip()

    conn = get_db_connection()

    if search:

        class_list = conn.execute(
            """
            SELECT *
            FROM classes
            WHERE
                class_name LIKE ?
                OR section LIKE ?
                OR semester LIKE ?
            ORDER BY class_name, section
            """,
            (
                f"%{search}%",
                f"%{search}%",
                f"%{search}%"
            )
        ).fetchall()

    else:

        class_list = conn.execute(
            """
            SELECT *
            FROM classes
            ORDER BY class_name, section
            """
        ).fetchall()

    total_classes = conn.execute(
        """
        SELECT COUNT(*)
        FROM classes
        """
    ).fetchone()[0]

    conn.close()

    return render_template(
        "classes.html",
        classes=class_list,
        total_classes=total_classes,
        search=search
    )


# ============================================================
# ADD CLASS
# ============================================================

@app.route(
    "/classes/add",
    methods=["POST"]
)
def add_class():

    class_name = request.form.get(
        "class_name",
        ""
    ).strip()

    section = request.form.get(
        "section",
        ""
    ).strip()

    semester = request.form.get(
        "semester",
        ""
    ).strip()

    capacity = request.form.get(
        "capacity",
        "60"
    ).strip()

    try:
        capacity = int(capacity)
    except Exception:
        capacity = 60

    if capacity < 1:
        capacity = 60

    if not class_name:

        flash(
            "Class name is required.",
            "error"
        )

        return redirect(
            url_for("classes")
        )

    conn = get_db_connection()

    cursor = conn.execute(
        """
        INSERT INTO classes
        (
            class_name,
            section,
            semester,
            capacity
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            class_name,
            section,
            semester,
            capacity
        )
    )

    class_id = cursor.lastrowid

    selected_subjects = request.form.getlist(
        "subject_ids"
    )

    for subject_id in selected_subjects:

        lectures = request.form.get(
            f"lectures_{subject_id}",
            "1"
        )

        try:
            lectures = int(lectures)
        except Exception:
            lectures = 1

        if lectures < 1:
            lectures = 1

        conn.execute(
            """
            INSERT INTO class_subjects
            (
                class_id,
                subject_id,
                lectures_per_week
            )
            VALUES (?, ?, ?)
            """,
            (
                class_id,
                int(subject_id),
                lectures
            )
        )

    conn.commit()
    conn.close()

    flash(
        f"Class {class_name} created successfully.",
        "success"
    )

    return redirect(
        url_for(
            "class_subjects",
            class_id=class_id
        )
    )


# ============================================================
# EDIT CLASS
# ============================================================

@app.route(
    "/classes/edit/<int:class_id>",
    methods=["GET", "POST"]
)
def edit_class(class_id):

    conn = get_db_connection()

    if request.method == "POST":

        class_name = request.form.get(
            "class_name",
            ""
        ).strip()

        section = request.form.get(
            "section",
            ""
        ).strip()

        semester = request.form.get(
            "semester",
            ""
        ).strip()

        capacity = request.form.get(
            "capacity",
            "60"
        ).strip()

        try:
            capacity = int(capacity)
        except Exception:
            capacity = 60

        if capacity < 1:
            capacity = 60

        conn.execute(
            """
            UPDATE classes
            SET
                class_name = ?,
                section = ?,
                semester = ?,
                capacity = ?
            WHERE id = ?
            """,
            (
                class_name,
                section,
                semester,
                capacity,
                class_id
            )
        )

        conn.commit()
        conn.close()

        flash(
            "Class updated.",
            "success"
        )

        return redirect(
            url_for("classes")
        )

    class_data = conn.execute(
        """
        SELECT *
        FROM classes
        WHERE id = ?
        """,
        (class_id,)
    ).fetchone()

    conn.close()

    if class_data is None:

        return redirect(
            url_for("classes")
        )

    return render_template(
        "edit_class.html",
        class_data=class_data
    )


# ============================================================
# DELETE CLASS
# ============================================================

@app.route(
    "/classes/delete/<int:class_id>",
    methods=["GET", "POST"]
)
def delete_class(class_id):

    conn = get_db_connection()

    conn.execute(
        """
        DELETE FROM class_subjects
        WHERE class_id = ?
        """,
        (class_id,)
    )

    conn.execute(
        """
        DELETE FROM timetable
        WHERE class_id = ?
        """,
        (class_id,)
    )

    conn.execute(
        """
        DELETE FROM classes
        WHERE id = ?
        """,
        (class_id,)
    )

    conn.commit()
    conn.close()

    flash(
        "Class deleted.",
        "success"
    )

    return redirect(
        url_for("classes")
    )


# ============================================================
# CLASS SUBJECT MANAGEMENT
# ============================================================

@app.route(
    "/classes/<int:class_id>/subjects",
    methods=["GET", "POST"]
)
def class_subjects(class_id):

    conn = get_db_connection()

    class_data = conn.execute(
        """
        SELECT *
        FROM classes
        WHERE id = ?
        """,
        (class_id,)
    ).fetchone()

    if class_data is None:

        conn.close()

        flash(
            "Class not found.",
            "error"
        )

        return redirect(
            url_for("classes")
        )

    all_subjects = conn.execute(
        """
        SELECT *
        FROM subjects
        ORDER BY name
        """
    ).fetchall()

    if request.method == "POST":

        conn.execute(
            """
            DELETE FROM class_subjects
            WHERE class_id = ?
            """,
            (class_id,)
        )

        selected_subjects = request.form.getlist(
            "subject_ids"
        )

        for subject_id in selected_subjects:

            lectures = request.form.get(
                f"lectures_{subject_id}",
                "1"
            )

            try:
                lectures = int(lectures)
            except Exception:
                lectures = 1

            if lectures < 1:
                lectures = 1

            conn.execute(
                """
                INSERT INTO class_subjects
                (
                    class_id,
                    subject_id,
                    lectures_per_week
                )
                VALUES (?, ?, ?)
                """,
                (
                    class_id,
                    int(subject_id),
                    lectures
                )
            )

        conn.commit()
        conn.close()

        flash(
            "Class subjects updated successfully.",
            "success"
        )

        return redirect(
            url_for("classes")
        )

    selected_rows = conn.execute(
        """
        SELECT
            subject_id,
            lectures_per_week
        FROM class_subjects
        WHERE class_id = ?
        """,
        (class_id,)
    ).fetchall()

    selected_map = {}

    for row in selected_rows:

        selected_map[
            int(row["subject_id"])
        ] = int(
            row["lectures_per_week"]
        )

    conn.close()

    return render_template(
        "class_subjects.html",
        class_data=class_data,
        subjects=all_subjects,
        selected_subjects=selected_map
    )


# ============================================================
# GENERATE TIMETABLE PAGE
# ============================================================

@app.route(
    "/generate-timetable",
    methods=["GET"],
    endpoint="generate_timetable_route"
)
@app.route(
    "/generate",
    methods=["GET"]
)
def generate_page():

    conn = get_db_connection()

    classes_list = conn.execute(
        """
        SELECT *
        FROM classes
        ORDER BY class_name, section, id
        """
    ).fetchall()

    teachers_list = conn.execute(
        """
        SELECT *
        FROM teachers
        ORDER BY name
        """
    ).fetchall()

    rooms_list = conn.execute(
        """
        SELECT *
        FROM rooms
        ORDER BY id
        """
    ).fetchall()

    subjects_list = conn.execute(
        """
        SELECT *
        FROM subjects
        ORDER BY name
        """
    ).fetchall()

    conn.close()

    return render_template(
        "generate_timetable.html",
        classes=classes_list,
        teachers=teachers_list,
        rooms=rooms_list,
        subjects=subjects_list
    )


# ============================================================
# GENERATE TIMETABLE
# ============================================================

@app.route(
    "/generate-timetable",
    methods=["POST"]
)
def generate_timetable():

    conn = get_db_connection()

    # --------------------------------------------------------
    # Load resources
    # --------------------------------------------------------

    teachers = conn.execute(
        """
        SELECT *
        FROM teachers
        ORDER BY id
        """
    ).fetchall()

    rooms = conn.execute(
        """
        SELECT *
        FROM rooms
        ORDER BY id
        """
    ).fetchall()

    classes_list = conn.execute(
        """
        SELECT *
        FROM classes
        ORDER BY class_name, section, id
        """
    ).fetchall()

    subjects = conn.execute(
        """
        SELECT *
        FROM subjects
        ORDER BY name
        """
    ).fetchall()

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    if not classes_list:

        conn.close()

        flash(
            "No classes found. Create classes first.",
            "error"
        )

        return redirect(
            url_for("generate_timetable_route")
        )

    if not teachers:

        conn.close()

        flash(
            "No teachers found. Add teachers first.",
            "error"
        )

        return redirect(
            url_for("generate_timetable_route")
        )

    if not rooms:

        conn.close()

        flash(
            "No rooms found. Add rooms first.",
            "error"
        )

        return redirect(
            url_for("generate_timetable_route")
        )

    if not subjects:

        conn.close()

        flash(
            "No subjects found. Add subjects first.",
            "error"
        )

        return redirect(
            url_for("generate_timetable_route")
        )

    # --------------------------------------------------------
    # Clear old timetable
    # --------------------------------------------------------

    conn.execute(
        """
        DELETE FROM timetable
        """
    )

    conn.commit()

    # --------------------------------------------------------
    # Class positions
    # --------------------------------------------------------

    class_positions = {}

    for index, class_data in enumerate(
        classes_list
    ):

        class_positions[
            int(class_data["id"])
        ] = index

    # --------------------------------------------------------
    # Prepare subject mappings
    # --------------------------------------------------------

    class_subject_data = {}

    for class_data in classes_list:

        class_id = int(
            class_data["id"]
        )

        mapped = get_subjects_for_class(
            conn,
            class_id
        )

        if not mapped:

            ensure_class_has_subjects(
                conn,
                class_id
            )

            mapped = get_subjects_for_class(
                conn,
                class_id
            )

        class_subject_data[
            class_id
        ] = mapped

    conn.commit()

    # --------------------------------------------------------
    # Remaining weekly lectures
    # --------------------------------------------------------

    remaining = {}

    for class_data in classes_list:

        class_id = int(
            class_data["id"]
        )

        remaining[class_id] = {}

        for subject in class_subject_data.get(
            class_id,
            []
        ):

            subject_name = str(
                subject["name"]
            ).strip()

            subject_key = normalize_subject(
                subject_name
            )

            try:
                lectures = int(
                    subject["lectures_per_week"]
                )
            except Exception:
                lectures = 1

            if lectures < 1:
                lectures = 1

            remaining[
                class_id
            ][
                subject_key
            ] = lectures

    # --------------------------------------------------------
    # Teacher workload
    # --------------------------------------------------------

    teacher_load = {}

    for teacher in teachers:

        name = str(
            teacher["name"]
        ).strip()

        teacher_load[name] = 0

    # --------------------------------------------------------
    # Generate days
    # --------------------------------------------------------

    days = get_week_days()

    time_slots = get_time_slots()

    generated = 0

    # --------------------------------------------------------
    # MAIN GENERATOR
    # --------------------------------------------------------

    # Busy trackers per (day, start_time) so multiple passes stay conflict-free
    busy_teachers_at = {}
    busy_rooms_at = {}
    busy_classes_at = {}
    busy_subjects_at = {}
    computer_labs = get_computer_labs(rooms)

    # Per class: subjects already taught on each day, lectures per day
    done_on_day = {}
    count_on_day = {}
    week_count = {}

    for class_data in classes_list:
        cid = int(class_data["id"])
        done_on_day[cid] = {d: set() for d in days}
        count_on_day[cid] = {d: 0 for d in days}
        week_count[cid] = {}

    valid_slots = [
        (s, e) for s, e in time_slots
        if is_inside_teaching_time(s, e)
    ]

    def class_capacity_of(class_data):
        try:
            cap = int(class_data["capacity"] or 0)
        except Exception:
            cap = 0
        return cap if cap > 0 else 1

    def try_place(day, start_time, end_time, class_data,
                  candidates, allow_repeat_today=False):
        """Try to place one lecture for a class in a slot.
        Returns subject_key if placed, else None."""

        nonlocal generated

        cid = int(class_data["id"])
        key = (day, start_time)

        busy_t = busy_teachers_at.setdefault(key, set())
        busy_r = busy_rooms_at.setdefault(key, set())
        busy_c = busy_classes_at.setdefault(key, set())
        busy_s = busy_subjects_at.setdefault(key, set())

        if cid in busy_c:
            return None

        for subject in candidates:

            subject_name = str(subject["name"]).strip()
            subject_key = normalize_subject(subject_name)

            if (not allow_repeat_today
                    and subject_key in done_on_day[cid][day]):
                continue

            if is_practical_subject(subject_name) and subject_key in busy_s:
                continue

            eligible = get_eligible_teachers(
                teachers, subject_name, busy_t, teacher_load
            )
            if not eligible:
                continue

            if is_practical_subject(subject_name):
                room = find_practical_room(computer_labs, busy_r)
                if room is None:
                    continue
            else:
                room = find_room(
                    rooms,
                    class_capacity_of(class_data),
                    class_positions.get(cid, 0),
                    busy_r
                )
            if room is None:
                return None  # no room free for this class in this slot

            teacher_name = str(eligible[0]["name"]).strip()
            room_number = str(room["room_number"]).strip()

            conn.execute(
                """
                INSERT INTO timetable
                (day, start_time, end_time, class_id,
                 class_name, subject, teacher, room)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    day, start_time, end_time, cid,
                    str(class_data["class_name"]).strip(),
                    subject_name, teacher_name, room_number
                )
            )

            busy_t.add(teacher_name)
            busy_r.add(room_number)
            busy_c.add(cid)
            if is_practical_subject(subject_name):
                busy_s.add(subject_key)

            done_on_day[cid][day].add(subject_key)
            count_on_day[cid][day] += 1
            week_count[cid][subject_key] = (
                week_count[cid].get(subject_key, 0) + 1
            )
            teacher_load[teacher_name] = (
                teacher_load.get(teacher_name, 0) + 1
            )
            generated += 1
            return subject_key

        return None

    # --------------------------------------------------------
    # PASS 1: spread required weekly lectures evenly
    #         across Monday - Saturday
    # --------------------------------------------------------

    daily_cap = {}
    for class_data in classes_list:
        cid = int(class_data["id"])
        total = sum(remaining.get(cid, {}).values())
        daily_cap[cid] = max(1, -(-total // len(days)))  # ceil

    def required_pass(use_cap, allow_repeat_today):
        for day_index, day in enumerate(days):
            for start_time, end_time in valid_slots:
                for class_data in classes_list:
                    cid = int(class_data["id"])
                    class_remaining = remaining.get(cid, {})

                    if sum(class_remaining.values()) <= 0:
                        continue
                    if use_cap and count_on_day[cid][day] >= daily_cap[cid]:
                        continue

                    subs = class_subject_data.get(cid, [])
                    candidates = [
                        s for s in subs
                        if class_remaining.get(
                            normalize_subject(s["name"]), 0) > 0
                    ]
                    if not candidates:
                        continue

                    # Most remaining first; rotate ties by day
                    # so each day gets a different mix
                    n = len(subs) or 1
                    order = {
                        normalize_subject(s["name"]): i
                        for i, s in enumerate(subs)
                    }
                    candidates.sort(key=lambda s: (
                        -class_remaining.get(
                            normalize_subject(s["name"]), 0),
                        (order[normalize_subject(s["name"])]
                         - day_index) % n
                    ))

                    placed = try_place(
                        day, start_time, end_time, class_data,
                        candidates, allow_repeat_today
                    )
                    if placed:
                        class_remaining[placed] -= 1

    required_pass(use_cap=True, allow_repeat_today=False)
    # Leftovers: drop the daily cap, then allow same subject twice a day
    required_pass(use_cap=False, allow_repeat_today=False)

    # --------------------------------------------------------
    # PASS 2: fill remaining empty slots Monday - Saturday
    #         (rotating subjects, least-taught first)
    # --------------------------------------------------------

    if FILL_ALL_SLOTS:
        for day_index, day in enumerate(days):
            for start_time, end_time in valid_slots:
                for class_data in classes_list:
                    cid = int(class_data["id"])
                    subs = list(class_subject_data.get(cid, []))
                    if not subs:
                        continue

                    n = len(subs)
                    order = {
                        normalize_subject(s["name"]): i
                        for i, s in enumerate(subs)
                    }
                    subs.sort(key=lambda s: (
                        week_count[cid].get(
                            normalize_subject(s["name"]), 0),
                        (order[normalize_subject(s["name"])]
                         - day_index) % n
                    ))

                    try_place(day, start_time, end_time,
                              class_data, subs, False)

    # --------------------------------------------------------
    # Commit
    # --------------------------------------------------------

    conn.commit()

    # --------------------------------------------------------
    # Check remaining lectures
    # --------------------------------------------------------

    incomplete = []

    for class_data in classes_list:

        class_id = int(
            class_data["id"]
        )

        left = sum(
            remaining.get(
                class_id,
                {}
            ).values()
        )

        if left > 0:

            incomplete.append(
                f"{class_data['class_name']}: {left}"
            )

    conn.close()

    # --------------------------------------------------------
    # Message
    # --------------------------------------------------------

    if generated <= 0:

        flash(
            "No lectures were generated. "
            "Check class subjects, teacher Can Teach subjects "
            "and room capacity.",
            "error"
        )

    else:

        flash(
            f"{generated} lectures generated successfully.",
            "success"
        )

        if incomplete:

            flash(
                "Some lectures could not be placed: "
                + ", ".join(incomplete),
                "warning"
            )

    return redirect(
        url_for("view_timetable")
    )


# ============================================================
# VIEW FULL TIMETABLE
# ============================================================

@app.route("/timetable")
def view_timetable():

    conn = get_db_connection()

    timetable_data = conn.execute(
        f"""
        SELECT *
        FROM timetable
        ORDER BY
            {day_order()},
            start_time,
            class_name,
            id
        """
    ).fetchall()

    classes_list = conn.execute(
        """
        SELECT *
        FROM classes
        ORDER BY class_name, section
        """
    ).fetchall()

    conn.close()

    return render_template(
        "timetable.html",
        timetable=timetable_data,
        generated_count=len(
            timetable_data
        ),
        classes=classes_list
    )


# ============================================================
# PDF GENERATOR
# ============================================================

@app.route("/timetable/pdf")
def timetable_pdf():
    """Generate the complete timetable as a downloadable PDF."""

    conn = get_db_connection()
    try:
        timetable_data = conn.execute(
            f"""
            SELECT day, start_time, end_time, class_name,
                   subject, teacher, room
            FROM timetable
            ORDER BY {day_order()}, start_time, class_name, id
            """
        ).fetchall()
    finally:
        conn.close()

    if not timetable_data:
        flash("No timetable available. Generate timetable first.", "error")
        return redirect(url_for("view_timetable"))

    from xml.sax.saxutils import escape

    pdf_buffer = BytesIO()

    document = SimpleDocTemplate(
        pdf_buffer,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="College Timetable",
        author="College Timetable Generator"
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "PDFTitle", parent=styles["Title"],
        fontName="Helvetica-Bold", fontSize=18, leading=22,
        alignment=TA_CENTER, textColor=colors.HexColor("#1e3a8a"),
        spaceAfter=8
    )

    subtitle_style = ParagraphStyle(
        "PDFSubtitle", parent=styles["Normal"],
        fontName="Helvetica", fontSize=9, leading=11,
        alignment=TA_CENTER, textColor=colors.HexColor("#555555"),
        spaceAfter=12
    )

    cell_style = ParagraphStyle(
        "PDFCell", parent=styles["Normal"],
        fontName="Helvetica", fontSize=7, leading=9,
        alignment=TA_CENTER, wordWrap="CJK"
    )

    header_style = ParagraphStyle(
        "PDFHeader", parent=styles["Normal"],
        fontName="Helvetica-Bold", fontSize=7, leading=9,
        alignment=TA_CENTER, textColor=colors.white
    )

    elements = [
        Paragraph("COLLEGE TIMETABLE", title_style),
        Paragraph(
            f"Generated on: {datetime.now().strftime('%d-%m-%Y %H:%M')}",
            subtitle_style
        ),
    ]

    headers = ["Day", "Time", "Class", "Subject", "Teacher", "Room"]
    table_data = [[Paragraph(escape(h), header_style) for h in headers]]

    for row in timetable_data:
        day = escape(str(row["day"] or ""))
        start_time = escape(str(row["start_time"] or ""))
        end_time = escape(str(row["end_time"] or ""))
        class_name = escape(str(row["class_name"] or ""))
        subject = escape(str(row["subject"] or ""))
        teacher = escape(str(row["teacher"] or ""))
        room = escape(str(row["room"] or ""))

        table_data.append([
            Paragraph(day, cell_style),
            Paragraph(f"{start_time} - {end_time}", cell_style),
            Paragraph(class_name, cell_style),
            Paragraph(subject, cell_style),
            Paragraph(teacher, cell_style),
            Paragraph(room, cell_style),
        ])

    table = Table(
        table_data,
        repeatRows=1,
        colWidths=[
            60 * mm, 28 * mm, 35 * mm,
            50 * mm, 48 * mm, 22 * mm
        ],
        hAlign="CENTER"
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563eb")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9ca3af")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#eff6ff")]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))

    elements.append(table)
    document.build(elements)
    pdf_buffer.seek(0)

    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name="college_timetable.pdf",
        mimetype="application/pdf",
        max_age=0
    )


# ============================================================
# CLASS-WISE TIMETABLE
# ============================================================

@app.route("/class-timetable")
def class_timetable():

    selected_class = request.args.get(
        "class_name",
        ""
    ).strip()

    selected_class_id = request.args.get(
        "class_id",
        ""
    ).strip()

    conn = get_db_connection()

    classes_list = conn.execute(
        """
        SELECT *
        FROM classes
        ORDER BY class_name, section
        """
    ).fetchall()

    rows = []

    if selected_class_id:

        try:
            class_id_value = int(
                selected_class_id
            )
        except ValueError:
            class_id_value = 0

        rows = conn.execute(
            f"""
            SELECT *
            FROM timetable
            WHERE class_id = ?
            ORDER BY
                {day_order()},
                start_time,
                id
            """,
            (class_id_value,)
        ).fetchall()

    elif selected_class:

        rows = conn.execute(
            f"""
            SELECT *
            FROM timetable
            WHERE class_name = ?
            ORDER BY
                {day_order()},
                start_time,
                id
            """,
            (selected_class,)
        ).fetchall()

    conn.close()

    return render_template(
        "class_timetable.html",
        classes=classes_list,
        timetable=rows,
        selected_class=selected_class,
        selected_class_id=selected_class_id
    )


# ============================================================
# TEACHER-WISE TIMETABLE
# ============================================================

@app.route("/teacher-timetable")
def teacher_timetable():

    selected_teacher = request.args.get(
        "teacher",
        ""
    ).strip()

    conn = get_db_connection()

    teachers_list = conn.execute(
        """
        SELECT *
        FROM teachers
        ORDER BY name
        """
    ).fetchall()

    rows = []

    if selected_teacher:

        rows = conn.execute(
            f"""
            SELECT *
            FROM timetable
            WHERE teacher = ?
            ORDER BY
                {day_order()},
                start_time,
                class_name,
                id
            """,
            (selected_teacher,)
        ).fetchall()

    conn.close()

    return render_template(
        "teacher_timetable.html",
        teachers=teachers_list,
        timetable=rows,
        selected_teacher=selected_teacher
    )


# ============================================================
# SUBJECT-WISE TIMETABLE
# ============================================================

@app.route("/subject-timetable")
def subject_timetable():

    selected_subject = request.args.get(
        "subject",
        ""
    ).strip()

    conn = get_db_connection()

    subjects_list = conn.execute(
        """
        SELECT *
        FROM subjects
        ORDER BY name
        """
    ).fetchall()

    rows = []

    if selected_subject:

        rows = conn.execute(
            f"""
            SELECT *
            FROM timetable
            WHERE subject = ?
            ORDER BY
                {day_order()},
                start_time,
                class_name,
                id
            """,
            (selected_subject,)
        ).fetchall()

    conn.close()

    return render_template(
        "subject_timetable.html",
        subjects=subjects_list,
        timetable=rows,
        selected_subject=selected_subject
    )


# ============================================================
# DELETE ALL TIMETABLE
# ============================================================

@app.route(
    "/timetable/delete-all",
    methods=["POST"]
)
def delete_all_timetable():

    conn = get_db_connection()

    conn.execute(
        """
        DELETE FROM timetable
        """
    )

    conn.commit()
    conn.close()

    flash(
        "Entire timetable deleted.",
        "success"
    )

    return redirect(
        url_for("view_timetable")
    )


# ============================================================
# LIVE CLASSES
# ============================================================

def get_current_live_slot(now=None):
    """Return the slot currently active for the application schedule."""
    now = now or datetime.now()
    day = now.strftime("%A")
    current_minutes = now.hour * 60 + now.minute

    if day == "Sunday":
        return day, None, None, "Sunday - Holiday", False, True

    # Lunch break
    st = get_schedule_settings()
    b_start = time_to_minutes(st["break_start"])
    b_end = time_to_minutes(st["break_end"])
    if b_start <= current_minutes < b_end:
        return day, None, None, f"{st['break_start']} - {st['break_end']} BREAK", True, False

    for start_time, end_time in get_time_slots():
        start = time_to_minutes(start_time)
        end = time_to_minutes(end_time)
        if start <= current_minutes < end:
            return day, start_time, end_time, f"{start_time} - {end_time}", False, False

    return day, None, None, "Outside Schedule", False, False


def build_live_data(conn, now=None):
    """Build one consistent live-class snapshot for page and API."""
    now = now or datetime.now()
    current_day, current_start, current_end, current_slot, is_break, is_sunday = get_current_live_slot(now)

    if current_start is not None and current_end is not None:
        rows = conn.execute(
            """
            SELECT * FROM timetable
            WHERE day = ? AND start_time = ? AND end_time = ?
            ORDER BY class_name, id
            """,
            (current_day, current_start, current_end)
        ).fetchall()
    else:
        rows = []

    return {
        "day": current_day,
        "time": now.strftime("%H:%M:%S"),
        "slot": current_slot,
        "break": is_break,
        "sunday": is_sunday,
        "start": current_start,
        "end": current_end,
        "rows": rows,
    }


@app.route("/live-classes")
def live_classes():
    conn = get_db_connection()
    try:
        now = datetime.now()
        data = build_live_data(conn, now)

        rooms_list = conn.execute(
            "SELECT * FROM rooms ORDER BY id"
        ).fetchall()
        teachers_list = conn.execute(
            "SELECT * FROM teachers ORDER BY name"
        ).fetchall()
        classes_list = conn.execute(
            "SELECT * FROM classes ORDER BY class_name, section"
        ).fetchall()

        live_timetable = data["rows"]

        current_classes = {}
        busy_rooms = set()
        busy_teacher_names = set()
        busy_class_ids = set()

        for item in live_timetable:
            room_number = str(item["room"] or "").strip()
            if room_number:
                current_classes[room_number] = item
                busy_rooms.add(room_number)

            teacher_name = str(item["teacher"] or "").strip()
            if teacher_name:
                busy_teacher_names.add(teacher_name)

            if item["class_id"] is not None:
                try:
                    busy_class_ids.add(int(item["class_id"]))
                except (TypeError, ValueError):
                    pass

        room_status = []
        for room in rooms_list:
            room_number = str(room["room_number"] or "").strip()
            lecture = current_classes.get(room_number)
            room_status.append({
                "room": room,
                "status": "Occupied" if lecture else "Available",
                "class": lecture
            })

        available_rooms = [
            str(room["room_number"] or "").strip()
            for room in rooms_list
            if str(room["room_number"] or "").strip() not in busy_rooms
        ]

        teacher_status = []
        for teacher in teachers_list:
            teacher_name = str(teacher["name"] or "").strip()
            teacher_lecture = next(
                (item for item in live_timetable
                 if str(item["teacher"] or "").strip() == teacher_name),
                None
            )
            teacher_status.append({
                "teacher": teacher,
                "status": "Taking Class" if teacher_lecture else "Available",
                "class": teacher_lecture
            })

        class_status = []
        for class_data in classes_list:
            try:
                class_id = int(class_data["id"])
            except (TypeError, ValueError):
                class_id = None

            class_lecture = next(
                (item for item in live_timetable
                 if item["class_id"] is not None
                 and class_id is not None
                 and int(item["class_id"]) == class_id),
                None
            )
            class_status.append({
                "class": class_data,
                "status": "Live Class" if class_lecture else "Free",
                "lecture": class_lecture
            })

        return render_template(
            "live_classes.html",
            rooms=rooms_list,
            teachers=teachers_list,
            classes=classes_list,
            timetable=live_timetable,
            live_timetable=live_timetable,
            current_slot=data["slot"],
            current_day=data["day"],
            current_time=data["time"],
            current_start=data["start"],
            current_end=data["end"],
            busy_rooms=busy_rooms,
            available_rooms=available_rooms,
            current_classes=current_classes,
            room_status=room_status,
            teacher_status=teacher_status,
            class_status=class_status,
            current_class_count=len(live_timetable),
            is_break=data["break"],
            is_sunday=data["sunday"]
        )
    finally:
        conn.close()


# ============================================================
# LIVE API
# ============================================================

@app.route("/api/live-classes")
def live_classes_api():
    conn = get_db_connection()
    try:
        data = build_live_data(conn)
        lectures = [
            {
                "id": row["id"],
                "class": row["class_name"],
                "subject": row["subject"],
                "teacher": row["teacher"],
                "room": row["room"],
                "start_time": row["start_time"],
                "end_time": row["end_time"]
            }
            for row in data["rows"]
        ]

        return jsonify({
            "success": True,
            "day": data["day"],
            "time": data["time"],
            "slot": data["slot"],
            "break": data["break"],
            "sunday": data["sunday"],
            "lectures": lectures
        })
    finally:
        conn.close()


# ============================================================
# TEACHER PORTAL
# ============================================================

@app.route("/teacher-login", methods=["GET", "POST"])
def teacher_login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_db_connection()

        try:
            account = conn.execute(
                """
                SELECT
                    teacher_users.id,
                    teacher_users.username,
                    teacher_users.password_hash,
                    teachers.id AS teacher_id,
                    teachers.name AS teacher_name
                FROM teacher_users
                JOIN teachers
                    ON teachers.id = teacher_users.teacher_id
                WHERE teacher_users.username = ?
                """,
                (username,)
            ).fetchone()
        finally:
            conn.close()

        if account and check_password_hash(
            account["password_hash"],
            password
        ):
            session["teacher_logged_in"] = True
            session["teacher_id"] = account["teacher_id"]
            session["teacher_name"] = account["teacher_name"]

            return redirect(url_for("teacher_dashboard"))
            

        flash("Invalid username or password.", "error")

    conn = get_db_connection()

    try:
        teachers = conn.execute(
            """
            SELECT username, teacher_id
            FROM teacher_users
            ORDER BY username
            """
        ).fetchall()
    finally:
        conn.close()

    return render_template(
        "teacher_login.html",
        teachers=teachers
    )


def teacher_login_required():

    return bool(session.get("teacher_logged_in") and session.get("teacher_id"))


def normalize_teacher_name(value):

    # Handles case differences and extra/multiple spaces.
    return " ".join(str(value or "").strip().lower().split())


@app.route("/teacher-dashboard")
def teacher_dashboard():

    if not teacher_login_required():
        return redirect(url_for("teacher_login"))

    teacher_id = session.get("teacher_id")
    session_teacher_name = session.get("teacher_name", "")
    today = datetime.now().strftime("%A")
    today_date = datetime.now().strftime("%d %B %Y")

    conn = get_db_connection()

    try:
        # Get the canonical teacher name from the teacher account.
        teacher_row = None
        if teacher_id:
            teacher_row = conn.execute(
                "SELECT id, name FROM teachers WHERE id = ?",
                (teacher_id,)
            ).fetchone()

        teacher_name = (
            teacher_row["name"]
            if teacher_row and teacher_row["name"]
            else session_teacher_name
        )

        normalized_teacher = normalize_teacher_name(teacher_name)
        normalized_today = normalize_text(today)

        # Do not depend on exact capitalization/spacing in timetable.teacher/day.
        all_classes = conn.execute(
            """
            SELECT id, day, start_time, end_time,
                   class_name, subject, room, teacher
            FROM timetable
            ORDER BY start_time, id
            """
        ).fetchall()

        teacher_classes = [
            row for row in all_classes
            if normalize_teacher_name(row["teacher"]) == normalized_teacher
        ]

        today_classes = [
            row for row in teacher_classes
            if normalize_text(row["day"]) == normalized_today
        ]

        day_order = {
            "monday": 1,
            "tuesday": 2,
            "wednesday": 3,
            "thursday": 4,
            "friday": 5,
            "saturday": 6,
            "sunday": 7
        }

        weekly_classes = sorted(
            teacher_classes,
            key=lambda row: (
                day_order.get(normalize_text(row["day"]), 99),
                row["start_time"] or "",
                row["id"]
            )
        )

    finally:
        conn.close()

    return render_template(
        "teacher_dashboard.html",
        teacher_name=teacher_name,
        today=today,
        today_date=today_date,
        today_classes=today_classes,
        weekly_classes=weekly_classes
    )


@app.route("/teacher-logout")
def teacher_logout():

    session.pop("teacher_logged_in", None)
    session.pop("teacher_id", None)
    session.pop("teacher_name", None)

    return redirect(url_for("teacher_login"))



# ============================================================
# ADMIN AUTH & TEACHER ACCOUNTS
# ============================================================

PUBLIC_ENDPOINTS = {
    "static", "admin_login", "admin_logout", "teacher_login",
    "teacher_logout", "teacher_dashboard", "health"
}
DEFAULT_ADMIN_PASSWORD = "admin123"
_admin_ready = False


def ensure_admin_table():
    global _admin_ready
    if _admin_ready:
        return
    conn = get_db_connection()
    conn.execute(
        """CREATE TABLE IF NOT EXISTS admin_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL)"""
    )
    if conn.execute("SELECT COUNT(*) FROM admin_users").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO admin_users (username, password_hash) VALUES (?, ?)",
            (os.environ.get("ADMIN_USERNAME", "admin"),
             generate_password_hash(os.environ.get("ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)))
        )
    conn.commit()
    conn.close()
    _admin_ready = True


@app.before_request
def require_login():
    ensure_admin_table()
    if request.endpoint is None or request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if session.get("admin_logged_in"):
        return None
    if session.get("teacher_logged_in"):
        return redirect(url_for("teacher_dashboard"))
    return redirect(url_for("admin_login"))


@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if session.get("admin_logged_in"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db_connection()
        row = conn.execute(
            "SELECT * FROM admin_users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()
        if row and check_password_hash(row["password_hash"], password):
            session.clear()
            session["admin_logged_in"] = True
            session["admin_id"] = row["id"]
            session["admin_name"] = row["username"]
            return redirect(url_for("dashboard"))
        flash("Invalid admin username or password.", "error")
    return render_template("admin_login.html")


@app.route("/admin-logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    session.pop("admin_id", None)
    session.pop("admin_name", None)
    return redirect(url_for("admin_login"))


@app.route("/admin/accounts")
def admin_accounts():
    conn = get_db_connection()
    rows = conn.execute(
        """SELECT t.id, t.name, u.username
           FROM teachers t
           LEFT JOIN teacher_users u ON u.teacher_id = t.id
           ORDER BY t.name"""
    ).fetchall()
    admin = conn.execute(
        "SELECT * FROM admin_users WHERE id = ?", (session.get("admin_id"),)
    ).fetchone()
    conn.close()
    default_pw = bool(admin and check_password_hash(admin["password_hash"], DEFAULT_ADMIN_PASSWORD))
    return render_template("admin_accounts.html", teachers=rows, default_pw=default_pw)


@app.route("/admin/accounts/save", methods=["POST"])
def admin_account_save():
    teacher_id = request.form.get("teacher_id", type=int)
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if not teacher_id or not username or len(password) < 6:
        flash("Username and a password of at least 6 characters are required.", "error")
        return redirect(url_for("admin_accounts"))
    conn = get_db_connection()
    try:
        exists = conn.execute(
            "SELECT id FROM teacher_users WHERE teacher_id = ?", (teacher_id,)
        ).fetchone()
        if exists:
            conn.execute(
                "UPDATE teacher_users SET username = ?, password_hash = ? WHERE teacher_id = ?",
                (username, generate_password_hash(password), teacher_id)
            )
        else:
            conn.execute(
                "INSERT INTO teacher_users (teacher_id, username, password_hash) VALUES (?, ?, ?)",
                (teacher_id, username, generate_password_hash(password))
            )
        conn.commit()
        flash("Teacher login saved.", "success")
    except sqlite3.IntegrityError:
        flash("This username is already used. Choose another.", "error")
    finally:
        conn.close()
    return redirect(url_for("admin_accounts"))


@app.route("/admin/accounts/delete/<int:teacher_id>", methods=["POST"])
def admin_account_delete(teacher_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM teacher_users WHERE teacher_id = ?", (teacher_id,))
    conn.commit()
    conn.close()
    flash("Teacher login removed.", "success")
    return redirect(url_for("admin_accounts"))


@app.route("/admin/password", methods=["POST"])
def admin_password():
    new = request.form.get("new_password", "")
    if len(new) < 6:
        flash("Password must be at least 6 characters.", "error")
        return redirect(url_for("admin_accounts"))
    conn = get_db_connection()
    conn.execute(
        "UPDATE admin_users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new), session.get("admin_id"))
    )
    conn.commit()
    conn.close()
    flash("Admin password changed.", "success")
    return redirect(url_for("admin_accounts"))


# ============================================================
# HEALTH CHECK
# ============================================================

@app.route("/health")
def health():

    return jsonify(
        {
            "status": "ok",
            "application": "College Timetable Generator"
        }
    )


# ============================================================
# ERROR HANDLERS
# ============================================================

@app.errorhandler(404)
def page_not_found(error):

    return """
    <h2>404 - Page Not Found</h2>
    <p>The requested page does not exist.</p>
    <a href="/">Go to Dashboard</a>
    """, 404


@app.errorhandler(500)
def internal_error(error):

    return """
    <h2>500 - Internal Server Error</h2>
    <p>Please check the terminal for the exact error.</p>
    <a href="/">Go to Dashboard</a>
    """, 500


# ============================================================
# START APPLICATION
# ============================================================

# Initialize database for python app.py, flask run, and WSGI servers.
init_database()

if __name__ == "__main__":

    print()
    print("=" * 60)
    print("COLLEGE TIMETABLE GENERATOR")
    print("=" * 60)
    print("Database :", DATABASE)
    print("Schedule : 09:00 - 18:00")
    print("Break    : 13:00 - 15:00")
    print("Days     : Monday - Saturday")
    print("PDF      : Enabled")
    print("=" * 60)
    print()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )