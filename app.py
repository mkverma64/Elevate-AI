import os, json
from pathlib import Path
from datetime import datetime, timezone
from functools import wraps
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from database import get_db, init_db
from services.resume_parser import extract_text
from services.ai_service import analyze_resume, generate_questions, generate_interview_questions, evaluate_interview, analyze_job_description, analyze_general_company
from services.coding_service import LANGUAGES as CODING_LANGUAGES, DIFFICULTIES as CODING_DIFFICULTIES, TOPICS as CODING_TOPICS, generate_problem, verify_test_oracle, assist_problem
from services.code_runner import RunnerError, RunnerInputError, configuration_error as code_runner_configuration_error, execute as execute_code
from services.company_criteria import OFFICIAL_CAREERS_SOURCES, check_official_criteria, validate_official_job_url
from routes.compiler_routes import compiler_bp

COMPANY_APPLICATION_STATUSES = ("Interested","Applied","Interviewing","Offer","Rejected")
COMPANY_CHECKLIST_ITEMS = (
    ("careers","Review the official careers page"),
    ("examples","Prepare role-relevant experience examples"),
    ("skills","Review skills from a current job posting"),
    ("questions","Prepare questions for the interviewer"),
)

load_dotenv()
app = Flask(__name__)
app.register_blueprint(compiler_bp)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "development-only-change-me")
app.config["UPLOAD_FOLDER"] = "static/uploads"
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
with app.app_context(): init_db()

def auth(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        if not session.get("uid"): return redirect(url_for("login"))
        return fn(*a, **kw)
    return wrapped

def coding_api_auth():
    if not session.get("uid"):
        return jsonify(error="Sign in to use Coding Practice."), 401
    return None

def company_api_auth():
    if not session.get("uid"):
        return jsonify(error="Sign in to use the company explorer."), 401
    return None

def coding_rate_limit(action, limit, minutes):
    db=get_db(); cur=db.cursor()
    try:
        cur.execute("DELETE FROM coding_api_events WHERE user_id=%s AND created_at < DATE_SUB(NOW(), INTERVAL 1 DAY)",(session["uid"],))
        cur.execute("SELECT COUNT(*) FROM coding_api_events WHERE user_id=%s AND action=%s AND created_at >= DATE_SUB(NOW(), INTERVAL %s MINUTE)",(session["uid"],action,minutes))
        if cur.fetchone()[0] >= limit:
            db.rollback()
            return jsonify(error="You’ve reached the short-term limit for this action. Please try again later."), 429
        cur.execute("INSERT INTO coding_api_events(user_id,action) VALUES(%s,%s)",(session["uid"],action))
        db.commit()
        return None
    finally:
        cur.close(); db.close()

def coding_problem_for_user(problem_id, include_reference=False):
    db=get_db(); cur=db.cursor(dictionary=True)
    fields="id,user_id,title,language,difficulty,topic,problem_json"+(",reference_code" if include_reference else "")
    cur.execute(f"SELECT {fields} FROM coding_problems WHERE id=%s AND user_id=%s",(problem_id,session["uid"]))
    row=cur.fetchone(); cur.close(); db.close()
    if not row: return None
    problem=row["problem_json"]
    if isinstance(problem,str): problem=json.loads(problem)
    row["problem"]=problem
    return row

def save_coding_attempt(problem_id, kind, language, source, status, passed, total, elapsed, memory):
    db=get_db(); cur=db.cursor()
    try:
        cur.execute("INSERT INTO coding_submissions(user_id,problem_id,kind,language,source_code,status,passed,total,execution_time,memory_kb) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (session["uid"],problem_id,kind,language,source,status,passed,total,elapsed,memory))
        db.commit()
    finally:
        cur.close(); db.close()

@app.route("/")
def index(): return render_template("index.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name,email,pw = (request.form.get(x,"").strip() for x in ("name","email","password"))
        if not name or not email or len(pw)<8:
            flash("Enter all details; password must be at least 8 characters."); return redirect(url_for("register"))
        db=get_db(); cur=db.cursor()
        try:
            cur.execute("INSERT INTO users(name,email,password_hash) VALUES(%s,%s,%s)",(name,email,generate_password_hash(pw)))
            db.commit(); session["uid"]=cur.lastrowid; session["name"]=name
            return redirect(url_for("dashboard"))
        except Exception:
            db.rollback(); flash("Email may already be registered.")
        finally: cur.close(); db.close()
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        db=get_db(); cur=db.cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE email=%s",(request.form.get("email",""),)); u=cur.fetchone()
        cur.close(); db.close()
        if u and check_password_hash(u["password_hash"],request.form.get("password","")):
            session["uid"],session["name"]=u["id"],u["name"]; return redirect(url_for("dashboard"))
        flash("Incorrect email or password.")
    return render_template("login.html")

@app.route("/logout")
def logout(): session.clear(); return redirect(url_for("index"))

@app.route("/dashboard")
@auth
def dashboard():
    db=get_db(); cur=db.cursor(dictionary=True)
    cur.execute("SELECT * FROM resumes WHERE user_id=%s ORDER BY id DESC LIMIT 5",(session["uid"],)); resumes=cur.fetchall()
    cur.execute("SELECT * FROM attempts WHERE user_id=%s ORDER BY id DESC LIMIT 5",(session["uid"],)); attempts=cur.fetchall()
    cur.execute("SELECT topic,score,created_at FROM mock_interviews WHERE user_id=%s ORDER BY id DESC LIMIT 5",(session["uid"],)); interviews=cur.fetchall()
    cur.execute("SELECT COUNT(*) AS n, AVG(score) AS avg_score FROM resumes WHERE user_id=%s",(session["uid"],)); resume_stats=cur.fetchone()
    cur.execute("SELECT COUNT(*) AS n, AVG(score/total*100) AS avg_score FROM attempts WHERE user_id=%s AND total>0",(session["uid"],)); practice_stats=cur.fetchone()
    cur.close(); db.close()
    return render_template("dashboard.html",resumes=resumes,attempts=attempts,interviews=interviews,resume_stats=resume_stats,practice_stats=practice_stats)

@app.route("/companies")
@auth
def companies():
    db=get_db(); cur=db.cursor(dictionary=True); cur.execute("SELECT * FROM companies ORDER BY name")
    rows=cur.fetchall()
    cur.execute("SELECT company_id FROM company_favorites WHERE user_id=%s",(session["uid"],))
    favorites={row["company_id"] for row in cur.fetchall()}
    cur.execute("SELECT company_id,status,applied_date,notes FROM company_applications WHERE user_id=%s",(session["uid"],))
    applications={row["company_id"]:row for row in cur.fetchall()}
    cur.execute("SELECT company_id,item_key,completed FROM company_checklists WHERE user_id=%s",(session["uid"],))
    completed={(row["company_id"],row["item_key"]) for row in cur.fetchall() if row["completed"]}
    cur.close(); db.close()
    for row in rows:
        source=OFFICIAL_CAREERS_SOURCES.get(row["name"])
        row["official_url"]=source["url"] if source else None
        row["is_favorite"]=row["id"] in favorites
        row["application"]=applications.get(row["id"])
        if row["application"] and row["application"]["applied_date"]:
            row["application"]["applied_date"]=row["application"]["applied_date"].isoformat()
        row["checklist"]=[
            {"key":key,"label":label,"completed":(row["id"],key) in completed}
            for key,label in COMPANY_CHECKLIST_ITEMS
        ]
    return render_template(
        "companies.html",
        companies=rows,
        application_statuses=COMPANY_APPLICATION_STATUSES,
    )

@app.post("/api/companies/<int:company_id>/favorite")
def api_company_favorite(company_id):
    denied=company_api_auth()
    if denied:return denied
    db=get_db(); cur=db.cursor()
    try:
        cur.execute("SELECT id FROM companies WHERE id=%s",(company_id,))
        if not cur.fetchone():return jsonify(error="Company not found."),404
        cur.execute("SELECT company_id FROM company_favorites WHERE user_id=%s AND company_id=%s",(session["uid"],company_id))
        is_favorite=cur.fetchone() is not None
        if is_favorite:
            cur.execute("DELETE FROM company_favorites WHERE user_id=%s AND company_id=%s",(session["uid"],company_id))
        else:
            cur.execute("INSERT INTO company_favorites(user_id,company_id) VALUES(%s,%s)",(session["uid"],company_id))
        db.commit()
        return jsonify(is_favorite=not is_favorite)
    finally:
        cur.close(); db.close()

@app.post("/api/companies/<int:company_id>/checklist")
def api_company_checklist(company_id):
    denied=company_api_auth()
    if denied:return denied
    payload=request.get_json(silent=True) or {}
    item_key=payload.get("item_key")
    completed=payload.get("completed")
    if item_key not in {key for key,_ in COMPANY_CHECKLIST_ITEMS} or not isinstance(completed,bool):
        return jsonify(error="Choose a valid checklist item and completion state."),400
    db=get_db(); cur=db.cursor()
    try:
        cur.execute("SELECT id FROM companies WHERE id=%s",(company_id,))
        if not cur.fetchone():return jsonify(error="Company not found."),404
        cur.execute(
            "INSERT INTO company_checklists(user_id,company_id,item_key,completed) VALUES(%s,%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE completed=VALUES(completed)",
            (session["uid"],company_id,item_key,completed),
        )
        db.commit()
        return jsonify(item_key=item_key,completed=completed)
    finally:
        cur.close(); db.close()

@app.post("/companies/<int:company_id>/application")
@auth
def save_company_application(company_id):
    status=request.form.get("status","")
    if status not in COMPANY_APPLICATION_STATUSES and status!="Not tracking":
        flash("Choose a valid application status.")
        return redirect(url_for("companies"))
    applied_date=request.form.get("applied_date","").strip()
    try:
        applied_date=datetime.strptime(applied_date,"%Y-%m-%d").date() if applied_date else None
    except ValueError:
        flash("Enter a valid application date.")
        return redirect(url_for("companies")+"#company-{}".format(company_id))
    notes=request.form.get("notes","").strip()[:1000]
    db=get_db(); cur=db.cursor()
    try:
        cur.execute("SELECT id FROM companies WHERE id=%s",(company_id,))
        if not cur.fetchone():abort(404)
        if status=="Not tracking":
            cur.execute("DELETE FROM company_applications WHERE user_id=%s AND company_id=%s",(session["uid"],company_id))
        else:
            cur.execute(
                "INSERT INTO company_applications(user_id,company_id,status,applied_date,notes) VALUES(%s,%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE status=VALUES(status),applied_date=VALUES(applied_date),notes=VALUES(notes)",
                (session["uid"],company_id,status,applied_date,notes),
            )
        db.commit()
    finally:
        cur.close(); db.close()
    flash("Application tracker updated.")
    return redirect(url_for("companies")+"#company-{}".format(company_id))

@app.post("/api/companies/<int:company_id>/analyze-description")
def api_company_analyze_description(company_id):
    denied=company_api_auth()
    if denied:return denied
    payload=request.get_json(silent=True) or {}
    description=payload.get("description")
    profile=payload.get("profile","")
    if not isinstance(description,str) or len(description.strip())<100:
        return jsonify(error="Paste a job description with at least 100 characters."),400
    if len(description)>12000:
        return jsonify(error="Job descriptions must be 12,000 characters or fewer."),400
    if not isinstance(profile,str) or len(profile)>5000:
        return jsonify(error="Your skills and experience must be 5,000 characters or fewer."),400
    db=get_db(); cur=db.cursor(dictionary=True)
    try:
        cur.execute("SELECT id,name,role FROM companies WHERE id=%s",(company_id,))
        company=cur.fetchone()
    finally:
        cur.close(); db.close()
    if not company:return jsonify(error="Company not found."),404
    limited=coding_rate_limit("company-jd",10,60)
    if limited:return limited
    try:
        result=analyze_job_description(company["name"],company["role"],description,profile)
        return jsonify(company=company["name"],role=company["role"],**result)
    except RuntimeError as exc:
        return jsonify(error=str(exc)),503
    except ValueError as exc:
        return jsonify(error=str(exc)),502
    except Exception:
        app.logger.exception("Job description analysis failed for company %s",company["name"])
        return jsonify(error="Could not analyze this job description right now. Please try again."),502

@app.post("/api/companies/<int:company_id>/check-criteria")
def api_company_check_criteria(company_id):
    denied=company_api_auth()
    if denied:return denied
    db=get_db(); cur=db.cursor(dictionary=True)
    try:
        cur.execute("SELECT id,name,role FROM companies WHERE id=%s",(company_id,))
        company=cur.fetchone()
    finally:
        cur.close(); db.close()
    if not company:return jsonify(error="Company not found."),404
    payload=request.get_json(silent=True) or {}
    if not isinstance(payload,dict):
        return jsonify(error="Provide a valid official job posting URL."),400
    posting_url=payload.get("posting_url")
    if posting_url is not None and not isinstance(posting_url,str):
        return jsonify(error="Provide a valid official job posting URL."),400
    if posting_url:
        try:
            validate_official_job_url(company["name"],posting_url)
        except ValueError as exc:
            return jsonify(error=str(exc)),400
    limited=coding_rate_limit("company-check",8,60)
    if limited:return limited
    try:
        if not posting_url:
            result=analyze_general_company(company["name"],company["role"])
            return jsonify(company=company["name"],role=company["role"],checked_at=datetime.now(timezone.utc).isoformat(),**result)
        source=OFFICIAL_CAREERS_SOURCES.get(company["name"])
        if not source:return jsonify(error="No official posting domain is configured for this company. Paste the job description below instead."),400
        result=check_official_criteria(company["name"],company["role"],posting_url)
        return jsonify(company=company["name"],role=company["role"],checked_at=datetime.now(timezone.utc).isoformat(),**result)
    except RuntimeError as exc:
        return jsonify(error=str(exc)+" You can paste the posting text in Analyze a job description below."),503
    except ValueError as exc:
        return jsonify(error=str(exc)+" You can paste the posting text in Analyze a job description below."),502
    except Exception:
        app.logger.exception("Official criteria check failed for company %s",company["name"])
        return jsonify(error="Could not check the official criteria right now.",source_url=source["url"]),502

@app.route("/resume",methods=["GET","POST"])
@auth
def resume():
    if request.method=="POST":
        f=request.files.get("resume")
        if not f or Path(f.filename).suffix.lower() not in (".pdf",".docx"):
            flash("Upload a PDF or DOCX resume."); return redirect(url_for("resume"))
        filename=f"{session['uid']}_{secure_filename(f.filename)}"; path=Path(app.config["UPLOAD_FOLDER"])/filename
        f.save(path)
        try:
            txt=extract_text(path)
            if len(txt.strip())<80: raise ValueError("Could not read enough text. Scanned PDFs are not supported yet.")
            report=analyze_resume(txt)
            db=get_db(); cur=db.cursor()
            cur.execute("INSERT INTO resumes(user_id,filename,score,report_json) VALUES(%s,%s,%s,%s)",
                        (session["uid"],f.filename,report.get("overall_score",0),json.dumps(report)))
            db.commit(); cur.close(); db.close()
            return render_template("resume_result.html",report=report)
        except Exception as e:
            path.unlink(missing_ok=True); flash("Analysis error: "+str(e))
    return render_template("resume.html")

@app.route("/practice",methods=["GET","POST"])
@auth
def practice():
    company=request.args.get("company","").strip()[:120]
    role=request.args.get("role","").strip()[:120]
    skills=request.args.get("skills","").strip()[:400]
    mode=request.args.get("mode","").strip()[:32]
    context=" · ".join(part for part in (company,role,skills) if part)
    topic=request.args.get("topic",context or "Python programming").strip()[:120] or "Python programming"
    if context:
        topic=(f"{company} {role}: {skills}".strip())[:120]
    session["practice_context"]={"company":company,"role":role,"skills":skills,"mode":mode}
    if request.method=="POST":
        topic=request.form.get("topic",topic).strip()[:120] or topic; level=request.form.get("level","Intermediate")
        try:
            qs=generate_questions(topic,level,5); session["quiz"]={"topic":topic,"questions":qs}
            return render_template("quiz.html",topic=topic,questions=qs)
        except Exception as e: flash(str(e))
    return render_template("practice.html",topic=topic)

@app.route("/mock-interview",methods=["GET","POST"])
@auth
def mock_interview():
    active=session.get("mock_interview")
    if request.method=="GET" and active:
        return render_template(
            "mock_interview.html",
            interview=active,
            deadline=(active["started_at"]+30*60)*1000,
            draft_answers=["","",""],
            auto_submit=True,
        )
    if request.method=="POST":
        topic=request.form.get("topic","Software engineering").strip()[:120] or "Software engineering"
        level=request.form.get("level","Intermediate")
        if level not in ("Beginner","Intermediate","Advanced"):
            flash("Choose a valid interview difficulty.")
            return redirect(url_for("mock_interview"))
        try:
            questions=generate_interview_questions(topic,level)
            interview={
                "topic":topic,
                "level":level,
                "questions":questions,
                "started_at":datetime.now(timezone.utc).timestamp(),
            }
            session["mock_interview"]=interview
            return render_template(
                "mock_interview.html",
                interview=interview,
                deadline=(interview["started_at"]+30*60)*1000,
                draft_answers=["","",""],
                auto_submit=True,
            )
        except (RuntimeError,ValueError) as exc:
            flash(str(exc))
        except Exception:
            app.logger.exception("Mock interview question generation failed")
            flash("Could not generate interview questions right now. Please try again.")
    return render_template("mock_interview_setup.html")

@app.post("/mock-interview/submit")
@auth
def submit_mock_interview():
    interview=session.get("mock_interview")
    if not interview or len(interview.get("questions",[]))!=3:
        flash("Start a mock interview before submitting answers.")
        return redirect(url_for("mock_interview"))
    answers=[
        request.form.get(f"answer_{index}","").strip()[:5000]
        for index in range(3)
    ]
    timed_out=datetime.now(timezone.utc).timestamp() >= interview["started_at"]+30*60
    try:
        evaluation=evaluate_interview(interview["questions"],answers)
    except (RuntimeError,ValueError) as exc:
        return render_template(
            "mock_interview.html",
            interview=interview,
            deadline=(interview["started_at"]+30*60)*1000,
            draft_answers=answers,
            auto_submit=False,
            scoring_error=str(exc),
        ),502
    except Exception:
        app.logger.exception("Mock interview evaluation failed")
        return render_template(
            "mock_interview.html",
            interview=interview,
            deadline=(interview["started_at"]+30*60)*1000,
            draft_answers=answers,
            auto_submit=False,
            scoring_error="Could not score this interview right now. Your answers are preserved; please retry.",
        ),502
    score=round(sum(item["score"] for item in evaluation["scores"])/3)
    result={
        "topic":interview["topic"],
        "level":interview["level"],
        "score":score,
        "timed_out":timed_out,
        "overall_feedback":evaluation["overall_feedback"],
        "strengths":evaluation["strengths"],
        "improvements":evaluation["improvements"],
        "details":[
            {
                "question":question["question"],
                "focus":question["focus"],
                "answer":answers[index],
                **evaluation["scores"][index],
            }
            for index,question in enumerate(interview["questions"])
        ],
    }
    db=get_db(); cur=db.cursor()
    try:
        cur.execute(
            "INSERT INTO mock_interviews(user_id,topic,score,result_json) VALUES(%s,%s,%s,%s)",
            (session["uid"],interview["topic"],score,json.dumps(result)),
        )
        db.commit()
    finally:
        cur.close(); db.close()
    session.pop("mock_interview",None)
    return render_template("mock_interview_result.html",result=result)

@app.route("/submit",methods=["POST"])
@auth
def submit():
    quiz=session.pop("quiz",None)
    if not quiz: return redirect(url_for("practice"))
    qs=quiz["questions"]; details=[]; score=0
    for i,q in enumerate(qs):
        try: choice=int(request.form.get(f"q{i}","-1"))
        except ValueError: choice=-1
        ok=choice==q["answer"]; score+=ok
        details.append({"question":q["question"],"correct":ok,"explanation":q["explanation"],"skill":q.get("skill","General")})
    result={"score":score,"total":len(qs),"percent":round(score/len(qs)*100),"details":details}
    db=get_db(); cur=db.cursor()
    cur.execute("INSERT INTO attempts(user_id,topic,score,total,result_json) VALUES(%s,%s,%s,%s,%s)",
                (session["uid"],quiz["topic"],score,len(qs),json.dumps(result)))
    db.commit(); cur.close(); db.close()
    return render_template("result.html",result=result)

@app.route("/coding/legacy")
@auth
def coding_home_legacy():
    db=get_db(); cur=db.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS generated_count FROM coding_problems WHERE user_id=%s",(session["uid"],)); stats=cur.fetchone()
    cur.execute("SELECT COUNT(DISTINCT problem_id) AS attempted,COUNT(DISTINCT CASE WHEN status='Accepted' THEN problem_id END) AS solved,COUNT(CASE WHEN status='Accepted' THEN 1 END) AS accepted_runs,COUNT(*) AS submissions FROM coding_submissions WHERE user_id=%s AND kind='submit'",(session["uid"],)); stats.update(cur.fetchone())
    cur.execute("SELECT p.id,p.title,p.difficulty,p.topic,s.language,s.kind,s.status,s.created_at FROM coding_submissions s JOIN coding_problems p ON p.id=s.problem_id WHERE s.user_id=%s ORDER BY s.created_at DESC LIMIT 5",(session["uid"],)); recent=cur.fetchall()
    cur.execute("SELECT difficulty FROM coding_problems WHERE user_id=%s ORDER BY created_at DESC LIMIT 1",(session["uid"],)); current_level=cur.fetchone()
    cur.execute("SELECT id,title,difficulty,topic FROM coding_problems WHERE user_id=%s AND DATE(created_at)=CURRENT_DATE ORDER BY created_at DESC LIMIT 1",(session["uid"],)); daily=cur.fetchone()
    cur.execute("SELECT p.id,p.title,p.difficulty,p.topic FROM coding_problems p WHERE p.user_id=%s AND NOT EXISTS (SELECT 1 FROM coding_submissions s WHERE s.user_id=%s AND s.problem_id=p.id AND s.kind='submit' AND s.status='Accepted') ORDER BY p.created_at DESC LIMIT 4",(session["uid"],session["uid"])); recommended=cur.fetchall()
    cur.execute("SELECT p.topic,COUNT(DISTINCT s.problem_id) AS attempted,COUNT(DISTINCT CASE WHEN s.status='Accepted' THEN s.problem_id END) AS solved FROM coding_submissions s JOIN coding_problems p ON p.id=s.problem_id WHERE s.user_id=%s AND s.kind='submit' GROUP BY p.topic ORDER BY attempted DESC LIMIT 6",(session["uid"],)); topic_progress=cur.fetchall()
    cur.close(); db.close()
    return render_template("coding_home.html",stats=stats,recent=recent,current_level=current_level["difficulty"] if current_level else None,daily=daily,recommended=recommended,topic_progress=topic_progress,languages=CODING_LANGUAGES,difficulties=CODING_DIFFICULTIES,topics=CODING_TOPICS,runner_configured=not bool(code_runner_configuration_error()))

@app.route("/coding")
@auth
def coding_home():
    return redirect(url_for("coding_practice"))

@app.route("/coding-practice")
def coding_practice():
    return render_template(
        "coding_practice.html",
        languages=CODING_LANGUAGES,
        difficulties=CODING_DIFFICULTIES,
        topics=CODING_TOPICS,
    )

@app.route("/coding/progress")
@auth
def coding_progress():
    db=get_db(); cur=db.cursor(dictionary=True); uid=session["uid"]
    cur.execute("SELECT COUNT(*) AS attempts,COUNT(DISTINCT problem_id) AS problems,COUNT(CASE WHEN status='Accepted' THEN 1 END) AS accepted_attempts,COUNT(DISTINCT CASE WHEN status='Accepted' THEN problem_id END) AS solved,ROUND(100*SUM(status='Accepted')/NULLIF(COUNT(*),0)) AS accuracy FROM coding_submissions WHERE user_id=%s AND kind='submit'",(uid,)); stats=cur.fetchone()
    cur.execute("SELECT p.difficulty,COUNT(*) AS attempts,SUM(s.status='Accepted') AS accepted FROM coding_submissions s JOIN coding_problems p ON p.id=s.problem_id WHERE s.user_id=%s AND s.kind='submit' GROUP BY p.difficulty",(uid,)); difficulties=cur.fetchall()
    cur.execute("SELECT p.topic,COUNT(*) AS attempts,SUM(s.status='Accepted') AS accepted FROM coding_submissions s JOIN coding_problems p ON p.id=s.problem_id WHERE s.user_id=%s AND s.kind='submit' GROUP BY p.topic ORDER BY attempts DESC",(uid,)); topics=cur.fetchall()
    cur.execute("SELECT language,COUNT(*) AS uses FROM coding_submissions WHERE user_id=%s GROUP BY language ORDER BY uses DESC",(uid,)); languages=cur.fetchall()
    cur.execute("SELECT s.id,s.problem_id,p.title,s.language,s.kind,s.status,s.passed,s.total,s.execution_time,s.memory_kb,s.created_at FROM coding_submissions s JOIN coding_problems p ON p.id=s.problem_id WHERE s.user_id=%s ORDER BY s.created_at DESC LIMIT 30",(uid,)); history=cur.fetchall()
    cur.close(); db.close()
    return render_template("coding_progress.html",stats=stats,difficulties=difficulties,topics=topics,languages=languages,history=history)

@app.route("/coding/<problem_id>")
@auth
def coding_workspace(problem_id):
    row=coding_problem_for_user(problem_id)
    if not row: abort(404)
    public_problem={key:value for key,value in row["problem"].items() if key not in ("hidden_tests","reference_solution")}
    db=get_db(); cur=db.cursor(dictionary=True)
    cur.execute("SELECT id,language,kind,status,passed,total,execution_time,memory_kb,source_code,created_at FROM coding_submissions WHERE user_id=%s AND problem_id=%s ORDER BY created_at DESC LIMIT 10",(session["uid"],problem_id)); history=cur.fetchall()
    cur.close(); db.close()
    return render_template("coding_workspace.html",problem=public_problem,history=history,languages=CODING_LANGUAGES,runner_configured=not bool(code_runner_configuration_error()))

@app.post("/api/coding/generate")
def api_coding_generate():
    denied=coding_api_auth()
    if denied:return denied
    payload=request.get_json(silent=True) or {}
    language,difficulty,topic=(payload.get(k) for k in ("language","difficulty","topic"))
    if language not in CODING_LANGUAGES or difficulty not in CODING_DIFFICULTIES or topic not in CODING_TOPICS:
        return jsonify(error="Choose a supported language, difficulty, and topic."),400
    runner_error=code_runner_configuration_error()
    if runner_error:
        return jsonify(error=runner_error+" Generated questions need verified tests, so configure the runner before generation."),503
    limited=coding_rate_limit("generate",8,60)
    if limited:return limited
    db=get_db(); cur=db.cursor(dictionary=True)
    cur.execute("SELECT title FROM coding_problems WHERE user_id=%s ORDER BY created_at DESC LIMIT 30",(session["uid"],)); recent_titles=[row["title"] for row in cur.fetchall()]
    cur.close(); db.close()
    try:
        problem,reference=generate_problem(language,difficulty,topic,recent_titles)
        if problem["title"].casefold() in {title.casefold() for title in recent_titles}:
            return jsonify(error="Gemini generated a question you have already seen. Please generate another."),502
        verify_test_oracle(language,reference,problem)
        db=get_db(); cur=db.cursor()
        cur.execute("INSERT INTO coding_problems(id,user_id,title,language,difficulty,topic,problem_json) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                    (problem["id"],session["uid"],problem["title"],language,difficulty,topic,json.dumps(problem)))
        db.commit(); cur.close(); db.close()
        return jsonify(id=problem["id"],url=url_for("coding_workspace",problem_id=problem["id"])),201
    except (ValueError,RunnerError) as exc:
        return jsonify(error=str(exc)),503 if isinstance(exc,RunnerError) else 502
    except Exception:
        app.logger.exception("Coding problem generation failed for user %s",session["uid"])
        return jsonify(error="Could not generate a verified problem right now. Please try again."),502

@app.post("/api/coding-practice/generate")
def api_coding_practice_generate():
    denied=coding_api_auth()
    if denied:return denied
    payload=request.get_json(silent=True) or {}
    language,difficulty,topic=(payload.get(k) for k in ("language","difficulty","topic"))
    if language not in CODING_LANGUAGES or difficulty not in CODING_DIFFICULTIES or topic not in CODING_TOPICS:
        return jsonify(error="Choose a supported language, difficulty, and topic."),400
    limited=coding_rate_limit("generate",8,60)
    if limited:return limited
    try:
        problem,_reference=generate_problem(language,difficulty,topic)
        problem.pop("hidden_tests",None)
        return jsonify(problem=problem),201
    except ValueError as exc:
        return jsonify(error=str(exc)),502
    except RuntimeError as exc:
        return jsonify(error=str(exc)),503
    except Exception:
        app.logger.exception("Open runner question generation failed for user %s",session["uid"])
        return jsonify(error="Could not generate a question right now. Please try again."),502

@app.post("/api/coding/run")
def api_coding_run():
    denied=coding_api_auth()
    if denied:return denied
    payload=request.get_json(silent=True) or {}; problem_id=payload.get("problem_id"); language=payload.get("language"); source=payload.get("source_code"); stdin=payload.get("stdin")
    if not isinstance(problem_id,str) or not isinstance(source,str) or language not in CODING_LANGUAGES or not isinstance(stdin,str):
        return jsonify(error="Provide a problem, supported language, code, and input."),400
    row=coding_problem_for_user(problem_id)
    if not row:return jsonify(error="Coding problem not found."),404
    if stdin is None: stdin=row["problem"]["samples"][0]["input"] if row["problem"].get("samples") else ""
    limited=coding_rate_limit("run",20,5)
    if limited:return limited
    try:
        result=execute_code(source,language,stdin)
        for field in ("stdout","stderr","compile_output","message"):
            result[field]=result[field][:10000]
        save_coding_attempt(problem_id,"run",language,source,"Run: "+result["status"],0,0,result["time"],result["memory"])
        return jsonify(result)
    except RunnerInputError as exc:return jsonify(error=str(exc)),400
    except RunnerError as exc:return jsonify(error=str(exc)),503
    except Exception:
        app.logger.exception("Code run failed for user %s",session["uid"])
        return jsonify(error="Code execution failed. Please try again."),502

@app.post("/api/coding/submit")
def api_coding_submit():
    denied=coding_api_auth()
    if denied:return denied
    payload=request.get_json(silent=True) or {}; problem_id=payload.get("problem_id"); language=payload.get("language"); source=payload.get("source_code")
    if not isinstance(problem_id,str) or not isinstance(source,str) or language not in CODING_LANGUAGES:
        return jsonify(error="Provide a problem, supported language, and code."),400
    row=coding_problem_for_user(problem_id)
    if not row:return jsonify(error="Coding problem not found."),404
    limited=coding_rate_limit("submit",20,5)
    if limited:return limited
    problem=row["problem"]; cases=[("Sample",case) for case in problem["samples"]]+[("Hidden",case) for case in problem["hidden_tests"]]
    results=[None]*len(cases); errors=[]
    from concurrent.futures import ThreadPoolExecutor,as_completed
    elapsed=0.0; memory=0
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures={pool.submit(execute_code,source,language,case["input"]):index for index,(_,case) in enumerate(cases)}
            for future in as_completed(futures):
                index=futures[future]; kind,case=cases[index]
                result=future.result(); elapsed+=result["time"] or 0; memory=max(memory,result["memory"] or 0)
                passed=result["status"]=="Accepted" and result["stdout"].strip()==case["output"].strip()
                status=result["status"] if result["status"]!="Accepted" else ("Accepted" if passed else "Wrong Answer")
                results[index]={"kind":kind,"status":status,"passed":passed,"stdout":result["stdout"][:4000] if kind=="Sample" else None,"stderr":(result["compile_output"] or result["stderr"] or result["message"])[:4000] if kind=="Sample" else None}
    except RunnerInputError as exc:return jsonify(error=str(exc)),400
    except RunnerError as exc:return jsonify(error=str(exc)),503
    except Exception:
        app.logger.exception("Code submission failed for user %s",session["uid"])
        return jsonify(error="The code runner failed while checking this submission."),502
    passed_count=sum(1 for result in results if result and result["passed"])
    status="Accepted" if passed_count==len(cases) else next((r["status"] for r in results if r and r["status"] not in ("Accepted",)),"Wrong Answer")
    save_coding_attempt(problem_id,"submit",language,source,status,passed_count,len(cases),elapsed,memory or None)
    safe_cases=[{"case":f"{result['kind']} {index+1}" if result["kind"]=="Sample" else f"Hidden test {index-len(problem['samples'])+1}","status":result["status"],"passed":result["passed"],"stdout":result["stdout"],"stderr":result["stderr"]} for index,result in enumerate(results)]
    return jsonify(status=status,passed=passed_count,total=len(cases),time=round(elapsed,4),memory=memory or None,cases=safe_cases)

@app.post("/api/coding/assist")
def api_coding_assist():
    denied=coding_api_auth()
    if denied:return denied
    payload=request.get_json(silent=True) or {}; problem_id=payload.get("problem_id"); action=payload.get("action"); source=payload.get("source_code","")
    if not isinstance(problem_id,str) or not isinstance(source,str) or len(source)>12000:
        return jsonify(error="Provide a valid problem and code under 12,000 characters."),400
    row=coding_problem_for_user(problem_id)
    if not row:return jsonify(error="Coding problem not found."),404
    limited=coding_rate_limit("assist",20,60)
    if limited:return limited
    try:return jsonify(answer=assist_problem(action,row["problem"],source))
    except ValueError as exc:return jsonify(error=str(exc)),400
    except Exception:
        app.logger.exception("Coding AI assistance failed for user %s",session["uid"])
        return jsonify(error="AI assistance is unavailable right now. Please try again."),502

@app.get("/api/coding/history")
def api_coding_history():
    denied=coding_api_auth()
    if denied:return denied
    db=get_db(); cur=db.cursor(dictionary=True)
    cur.execute("SELECT s.id,s.problem_id,p.title,p.topic,p.difficulty,s.kind,s.language,s.status,s.passed,s.total,s.execution_time,s.memory_kb,s.created_at FROM coding_submissions s JOIN coding_problems p ON p.id=s.problem_id WHERE s.user_id=%s ORDER BY s.created_at DESC LIMIT 50",(session["uid"],)); rows=cur.fetchall()
    cur.close(); db.close()
    for row in rows: row["created_at"]=row["created_at"].isoformat() if row["created_at"] else None
    return jsonify(history=rows)

@app.get("/api/coding/progress")
def api_coding_progress():
    denied=coding_api_auth()
    if denied:return denied
    db=get_db(); cur=db.cursor(dictionary=True); uid=session["uid"]
    cur.execute("SELECT COUNT(*) AS attempts,COUNT(DISTINCT problem_id) AS problems,COUNT(CASE WHEN status='Accepted' THEN 1 END) AS accepted_attempts,COUNT(DISTINCT CASE WHEN status='Accepted' THEN problem_id END) AS solved,ROUND(100*SUM(status='Accepted')/NULLIF(COUNT(*),0)) AS accuracy FROM coding_submissions WHERE user_id=%s AND kind='submit'",(uid,)); stats=cur.fetchone()
    cur.execute("SELECT p.difficulty,COUNT(*) AS attempts,SUM(s.status='Accepted') AS accepted FROM coding_submissions s JOIN coding_problems p ON p.id=s.problem_id WHERE s.user_id=%s AND s.kind='submit' GROUP BY p.difficulty",(uid,)); difficulties=cur.fetchall()
    cur.execute("SELECT p.topic,COUNT(*) AS attempts,SUM(s.status='Accepted') AS accepted FROM coding_submissions s JOIN coding_problems p ON p.id=s.problem_id WHERE s.user_id=%s AND s.kind='submit' GROUP BY p.topic ORDER BY attempts DESC",(uid,)); topics=cur.fetchall()
    cur.execute("SELECT language,COUNT(*) AS uses FROM coding_submissions WHERE user_id=%s GROUP BY language ORDER BY uses DESC",(uid,)); languages=cur.fetchall()
    cur.close(); db.close()
    return jsonify(stats=stats,difficulties=difficulties,topics=topics,languages=languages)

@app.route("/scorecard")
@auth
def scorecard():
    db=get_db(); cur=db.cursor(dictionary=True)
    cur.execute("SELECT AVG(score) avg_score,COUNT(*) n FROM resumes WHERE user_id=%s",(session["uid"],)); r=cur.fetchone()
    cur.execute("SELECT AVG(score/total*100) avg_score,COUNT(*) n FROM attempts WHERE user_id=%s AND total>0",(session["uid"],)); t=cur.fetchone()
    cur.execute("SELECT AVG(score) avg_score,COUNT(*) n FROM mock_interviews WHERE user_id=%s",(session["uid"],)); m=cur.fetchone()
    cur.close(); db.close(); return render_template("scorecard.html",r=r,t=t,m=m)

@app.errorhandler(413)
def too_large(e): flash("Maximum upload size is 5 MB."); return redirect(url_for("resume"))

if __name__=="__main__": app.run(debug=os.getenv("FLASK_DEBUG","false")=="true")
