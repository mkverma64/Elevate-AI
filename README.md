# AI Placement Preparation Platform
Flask + MySQL starter app for engineering students.

## Setup (Windows / VS Code)
1. Install Python 3.10+, MySQL (XAMPP is supported), VS Code.
2. Start MySQL in XAMPP. Create database `ai_placement_platform` in phpMyAdmin or import `schema.sql`.
3. Open this folder in VS Code and run:
   ```powershell
   py -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env`; set a long random `FLASK_SECRET_KEY` and your Gemini API key. Existing OpenAI configuration is supported as a fallback for older installations.
#5. Configure `JUDGE0_API_URL` in `.env` to a secured Judge0 instance to enable Coding Practice. Set `JUDGE0_API_KEY` if your instance requires a token. The app sends submitted code to that isolated service and never runs student code inside Flask. Use HTTPS except for a local development instance.
6. Run `python app.py`, then open http://127.0.0.1:5000.

## Included
- Student signup/login with hashed passwords
- Company explorer with official-career-page AI checks, optional exact official job-posting checks (eligibility, skills, experience, location, assessments, and application steps), role comparison, saved favorites, an application-stage tracker, persistent preparation checklists, and job-description analysis
- PDF/DOCX resume text extraction and AI feedback
- AI-generated MCQ practice, answer checking and explanations
- Timed AI mock interviews with three generated questions, automatic 30-minute submission, AI feedback and saved scorecards
- AI-generated coding challenges, Monaco editor, Judge0 execution, hidden-test submissions, AI help and per-student progress (requires a configured Judge0 instance)
- Saved resume/test history and preparation scorecard

## Next development milestones
1. Add company criteria editor and role-specific question blueprints.
2. Add more interview formats and role-specific question blueprints.
3. Add admin roles, email verification, password reset, CSRF protection and audit logs.
4. Add secure cloud file storage, privacy controls, deletion/export, backups and deployment hardening.

Company criteria in this starter are illustrative, not current official hiring rules. Verify each company's live eligibility and recruitment pattern on its official careers site. AI scores are coaching estimates, not an official ATS score or hiring decision. Scanned PDFs/OCR, live voice interviews and proctoring are not included yet.

Never commit `.env`, API keys, resumes or database dumps to GitHub.
