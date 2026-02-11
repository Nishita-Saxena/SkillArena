from flask import Flask, render_template, request, redirect, url_for, session, Response
from google import genai
import json
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import os
from werkzeug.security import generate_password_hash


app = Flask(__name__)
app.secret_key = "hackathon-secret"


#upload folder 
UPLOAD_FOLDER = "uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

#db initialization
def init_db():
    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT,
        role TEXT,
        experience TEXT,
        resume_text TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS interviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user TEXT,
            clarity REAL,
            technical REAL,
            completeness REAL,
            confidence REAL
        )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS learning_topics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user TEXT,
        topic TEXT,
        status TEXT
        )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS scheduled_interviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user TEXT,
        interview_date TEXT,
        company TEXT,
        status TEXT
    )
    """)


    conn.commit()
    conn.close()

#course library
COURSES = {
    "JavaScript": {
        "title": "JavaScript Full Course",
        "video": "https://www.youtube.com/watch?v=PkZNo7MFNFg"
    },
    "DOM": {
        "title": "DOM Tutorial",
        "video": "https://www.youtube.com/watch?v=0ik6X4DJKCc"
    },
    "CSS": {
        "title": "CSS Full Course",
        "video": "https://www.youtube.com/watch?v=yfoY53QXEnI"
    }
}

# Gemini client
client = genai.Client(api_key="")


SYSTEM_PROMPT = """
You are an AI Interviewer.

Your job is to conduct a realistic interview.

Rules:
- Ask ONE question at a time
- Total questions = 5
- Increase difficulty gradually
- Do NOT evaluate during interview
- Use previous answers for follow-up questions

Resume-aware behavior:
- If resume mentions projects, ask about them
- If resume mentions technologies, ask technical questions
- Prefer asking about candidate's own experience
- Ask follow-up questions when possible

Examples:
Resume mentions Flask → ask about backend design
Resume mentions JavaScript → ask DOM or async questions
Resume mentions project → ask implementation details
"""

#---------------------report download--------------------------------
@app.route("/download")
def download_report():
    answers = session.get("answers", [])
    role = session.get("role", "")
    name = session.get("name", "")
    scores = evaluate_answers()

    report_text = f"Interview Report\n\nName: {name}\nRole: {role}\n\n"

    report_text += "Scores:\n"
    report_text += f"Clarity: {scores['clarity']}\n"
    report_text += f"Technical Accuracy: {scores['technical_accuracy']}\n"
    report_text += f"Completeness: {scores['completeness']}\n"
    report_text += f"Confidence: {scores['confidence']}\n\n"

    report_text += "Interview Responses:\n\n"

    for a in answers:
        report_text += f"Q: {a['question']}\n"
        report_text += f"A: {a['answer']}\n\n"

    return Response(
        report_text,
        mimetype="text/plain",
        headers={"Content-Disposition": "attachment;filename=report.txt"}
    )

# ---------------- HOME ----------------
@app.route("/")
def home():
    return render_template("home.html")


# ---------------- DASHBOARD ----------------
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
        SELECT clarity, technical, completeness, confidence
        FROM interviews
        WHERE user=?
    """, (session["user"],))

    rows = c.fetchall()
    conn.close()

    interview_count = len(rows)

    avg_score = 0
    strongest = "-"
    weakest = "-"

    if rows:
        clarity = sum(r[0] for r in rows) / len(rows)
        technical = sum(r[1] for r in rows) / len(rows)
        completeness = sum(r[2] for r in rows) / len(rows)
        confidence = sum(r[3] for r in rows) / len(rows)

        avg_score = round((clarity + technical + completeness + confidence) / 4, 1)

        scores = {
            "Clarity": clarity,
            "Technical": technical,
            "Completeness": completeness,
            "Confidence": confidence
        }

        strongest = max(scores, key=scores.get)
        weakest = min(scores, key=scores.get)

    return render_template(
        "dashboard.html",
        user=session["user"],
        interview_count=interview_count,
        avg_score=avg_score,
        strongest=strongest,
        weakest=weakest
    )


# ---------------- resume upload ----------------
import pdfplumber

def extract_text_from_pdf(file):
    text = ""

    with pdfplumber.open(file) as pdf:
        for page in pdf.pages:
            extracted = page.extract_text()
            if extracted:
                text += extracted + "\n"

    return text

@app.route("/resume", methods=["GET", "POST"])
def resume():
    extracted_text = ""
    saved = False
    editing = False

    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("SELECT resume_text FROM users WHERE email=?", (session["user"],))
    result = c.fetchone()

    if result and result[0]:
        extracted_text = result[0]
        saved = True

    conn.close()

    if request.method == "POST":

        # Save resume
        if "save_resume" in request.form:
            extracted_text = request.form["resume_text"]

            conn = sqlite3.connect("users.db")
            c = conn.cursor()
            c.execute("""
                UPDATE users
                SET resume_text=?
                WHERE email=?
            """, (extracted_text, session["user"]))
            conn.commit()
            conn.close()

            saved = True

        # Enter update mode
        elif "update_resume" in request.form:
            editing = True

        # Upload file
        elif "resume_file" in request.files:
            file = request.files["resume_file"]
            if file:
                extracted_text = extract_text_from_pdf(file)
                editing = True

    return render_template(
        "resume.html",
        extracted_text=extracted_text,
        saved=saved,
        editing=editing
    )

#----------------------schedule--------------------------
@app.route("/schedule")
def schedule_page():
    return render_template("schedule.html")
#add interview
@app.route("/add_interview", methods=["POST"])
def add_interview():
    data = request.get_json()

    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
        INSERT INTO scheduled_interviews
        (user, interview_date, company, status)
        VALUES (?, ?, ?, 'upcoming')
    """, (session["user"], data["date"], data["company"]))

    conn.commit()
    conn.close()

    return {"success": True}
#get interviews
@app.route("/get_interviews")
def get_interviews():
    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
        SELECT interview_date, company
        FROM scheduled_interviews
        WHERE user=?
        ORDER BY interview_date
    """, (session["user"],))

    rows = c.fetchall()
    conn.close()

    return {"data": rows}

# ---------------- SIGNUP ----------------
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]
        experience = request.form["experience"]

        conn = sqlite3.connect("users.db")
        c = conn.cursor()

        try:
            c.execute("""
                INSERT INTO users (name, email, password, role, experience)
                VALUES (?, ?, ?, ?, ?)
            """, (name, email, password, role, experience))

            conn.commit()

            session["user"] = email
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
            return "User already exists"

        finally:
            conn.close()

    return render_template("signup.html")

#------------- LOGIN ----------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect("users.db")
        c = conn.cursor()

        c.execute("""
            SELECT name, role
            FROM users
            WHERE email=? AND password=?
        """, (email, password))

        user = c.fetchone()
        conn.close()

        if user:
            session["user"] = email
            session["name"] = user[0]
            session["role"] = user[1]

            return redirect(url_for("dashboard"))
        else:
            return "Invalid login"

    return render_template("login.html")

# ---------------- SETUP ----------------
@app.route("/setup", methods=["GET", "POST"])
def setup():

    # ---------- POST: start interview ----------
    if request.method == "POST":
        session["name"] = request.form["name"]
        session["role"] = request.form["role"]
        session["resume_text"] = request.form.get("resume_text", "")

        session["answers"] = []
        session["questions"] = []
        session["q_index"] = 0

        return redirect(url_for("interview"))

    # ---------- GET: load user profile ----------
    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
        SELECT name, role, resume_text
        FROM users
        WHERE email=?
    """, (session["user"],))

    user_data = c.fetchone()
    conn.close()

    if user_data:
        name, role, resume_text = user_data
    else:
        name, role, resume_text = "", "", ""

    return render_template(
        "setup.html",
        name=name,
        role=role,
        resume_text=resume_text or ""
    )

# -------- QUESTION GENERATION ----------
def generate_question():
    role = session["role"]
    resume_text = session.get("resume_text", "")

    history = "\n".join(
        [f"Q:{a['question']}\nA:{a['answer']}" for a in session["answers"]]
    )

    prompt = f"""
{SYSTEM_PROMPT}

ROLE: {role}

CANDIDATE RESUME:
{resume_text if resume_text else "No resume provided"}

QUESTION NUMBER: {session['q_index'] + 1}

INTERVIEW HISTORY:
{history}

Ask follow-up questions based on INTERVIEW HISTORY if possible.

Generate the next interview question.
Output ONLY the question text.
Do not include labels like "Question 1".
Do not include commentary.
"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )

    text = response.text.strip()

    # minimal cleanup only
    text = text.replace("**", "").strip()

    return text

# -------- SCORECARD GENERATION ----------
def evaluate_answers():
    role = session["role"]

    qa_text = "\n".join(
        [f"Q:{a['question']}\nA:{a['answer']}" for a in session["answers"]]
    )

    prompt = f"""
Return ONLY valid JSON.

Evaluate this interview for role: {role}

{qa_text}

IMPORTANT:
- weak_topics must be single-word or short skill names
- Examples: JavaScript, CSS, DOM, API, React, SQL
- Do NOT return sentences
- Do NOT explain just for weak topics

JSON format:
{{
  "clarity": 1-10,
  "technical_accuracy": 1-10,
  "completeness": 1-10,
  "confidence": 1-10,
  "strengths": ["point", "point"],
  "improvements": ["point", "point"],
  "weak_topics": ["topic"],
  "feedback": "short summary"
}}
"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )

    print(response.text)

    text = response.text.strip()
    text = text.replace("```json", "").replace("```", "").strip()

    try:
        return json.loads(text)
    except Exception as e:
        print("JSON parse failed:", e)
        print("RAW:", text)
        return {
            "clarity": "",
            "technical_accuracy": "",
            "completeness": "",
            "confidence": "",
            "strengths": [],
            "improvements": [],
            "feedback": text
        }
#role suggestion
def suggest_roles():
    qa_text = "\n".join(
        [f"Q:{a['question']}\nA:{a['answer']}" for a in session["answers"]]
    )

    resume_text = session.get("resume_text", "")

    prompt = f"""
Based on the candidate interview answers and resume, suggest
3 suitable job roles.

Resume:
{resume_text}

Interview:
{qa_text}

Return only a bullet list of roles.
"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )

    return response.text


# ---------------- INTERVIEW ----------------
@app.route("/interview", methods=["GET", "POST"])
def interview():

    # Ensure first question exists
    if len(session["questions"]) == 0:
        session["questions"].append(generate_question())

    if request.method == "POST":
        answer = request.form.get("answer")

        session["answers"].append({
            "question": session["questions"][session["q_index"]],
            "answer": answer
        })

        session["q_index"] += 1

        if session["q_index"] >= 5:
            return redirect(url_for("scorecard"))

        # Generate next question
        session["questions"].append(generate_question())

    return render_template(
        "interview.html",
        question=session["questions"][session["q_index"]],
        history=session["answers"]
    )


# ---------------- SCORECARD ----------------
@app.route("/scorecard")
def scorecard():
    scores = evaluate_answers()

    # SAVE INTERVIEW RESULT TO DATABASE
    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
        INSERT INTO interviews (user, clarity, technical, completeness, confidence)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session.get("user"),
        scores.get("clarity", 0),
        scores.get("technical_accuracy", 0),
        scores.get("completeness", 0),
        scores.get("confidence", 0)
    ))
    roles = suggest_roles()
    conn.commit()
    conn.close()

    weak_topics = scores.get("weak_topics", [])


    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    for topic in weak_topics:
            c.execute("""
                INSERT INTO learning_topics (user, topic, status)
                VALUES (?, ?, 'active')
            """, (session["user"], topic))
    conn.commit()
    conn.close()

    return render_template(
        "scorecard.html",
        name=session.get("name"),
        role=session.get("role"),
        scores=scores,
        answers=session.get("answers"),
        roles=roles
    )

#---------- REPORTS ----------------
@app.route("/reports")
def reports():
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
        SELECT clarity, technical, completeness, confidence
        FROM interviews
        WHERE user=?
    """, (session["user"],))

    rows = c.fetchall()
    conn.close()

    return render_template("reports.html", interviews=rows)

#---------learn------------------ 
@app.route("/learn")
def learn():
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
        SELECT topic FROM learning_topics
        WHERE user=? AND status='active'
    """, (session["user"],))

    topics = [row[0] for row in c.fetchall()]
    conn.close()

    recommendations = []
    added_skills = set()

    for t in topics:
        for skill in COURSES:
            if skill.lower() in t.lower() and skill not in added_skills:
                course = COURSES[skill].copy()
                course["skill"] = skill
                recommendations.append(course)
                added_skills.add(skill)
    return render_template("learn.html", recs=recommendations)

#update topics
@app.route("/update_topic/<topic>/<status>")
def update_topic(topic, status):
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("users.db")
    c = conn.cursor()

    c.execute("""
        UPDATE learning_topics
        SET status=?
        WHERE user=? AND topic=?
    """, (status, session["user"], topic))

    conn.commit()
    conn.close()

    return redirect(url_for("learn"))



#----------- logout -----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)


