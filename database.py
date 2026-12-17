import os, mysql.connector
from dotenv import load_dotenv
load_dotenv()
def get_db():
    return mysql.connector.connect(host=os.getenv("DB_HOST","localhost"),port=int(os.getenv("DB_PORT","3306")),
      user=os.getenv("DB_USER","root"),password=os.getenv("DB_PASSWORD","ASDF1234"),database=os.getenv("DB_NAME","ai_placement_platform"))

def _deduplicate_companies(cursor):
    cursor.execute(
        "SELECT LOWER(TRIM(name)),LOWER(TRIM(role)) FROM companies "
        "GROUP BY LOWER(TRIM(name)),LOWER(TRIM(role)) HAVING COUNT(*)>1"
    )
    duplicate_groups=cursor.fetchall()
    for normalized_name,normalized_role in duplicate_groups:
        if normalized_name is None or normalized_role is None:
            continue
        cursor.execute(
            "SELECT id FROM companies WHERE LOWER(TRIM(name))=%s AND LOWER(TRIM(role))=%s ORDER BY id",
            (normalized_name,normalized_role),
        )
        company_ids=[row[0] for row in cursor.fetchall()]
        canonical_id,duplicate_ids=company_ids[0],company_ids[1:]
        placeholders=",".join(["%s"]*len(duplicate_ids))
        parameters=tuple(duplicate_ids)

        cursor.execute(
            "INSERT IGNORE INTO company_favorites(user_id,company_id,created_at) "
            "SELECT user_id,%s,created_at FROM company_favorites WHERE company_id IN ("+placeholders+")",
            (canonical_id,)+parameters,
        )
        cursor.execute("DELETE FROM company_favorites WHERE company_id IN ("+placeholders+")",parameters)

        cursor.execute(
            "SELECT user_id,status,applied_date,notes,created_at,updated_at "
            "FROM company_applications WHERE company_id IN ("+placeholders+") "
            "ORDER BY updated_at DESC",
            parameters,
        )
        for user_id,status,applied_date,notes,created_at,updated_at in cursor.fetchall():
            cursor.execute(
                "SELECT updated_at FROM company_applications WHERE user_id=%s AND company_id=%s LIMIT 1",
                (user_id,canonical_id),
            )
            existing=cursor.fetchone()
            if existing:
                if updated_at and (not existing[0] or updated_at>existing[0]):
                    cursor.execute(
                        "UPDATE company_applications SET status=%s,applied_date=%s,notes=%s,updated_at=%s "
                        "WHERE user_id=%s AND company_id=%s",
                        (status,applied_date,notes,updated_at,user_id,canonical_id),
                    )
            else:
                cursor.execute(
                    "INSERT INTO company_applications(user_id,company_id,status,applied_date,notes,created_at,updated_at) "
                    "VALUES(%s,%s,%s,%s,%s,%s,%s)",
                    (user_id,canonical_id,status,applied_date,notes,created_at,updated_at),
                )
        cursor.execute("DELETE FROM company_applications WHERE company_id IN ("+placeholders+")",parameters)

        cursor.execute(
            "SELECT user_id,item_key,completed,updated_at FROM company_checklists "
            "WHERE company_id IN ("+placeholders+")",
            parameters,
        )
        for user_id,item_key,completed,updated_at in cursor.fetchall():
            cursor.execute(
                "SELECT completed,updated_at FROM company_checklists "
                "WHERE user_id=%s AND company_id=%s AND item_key=%s LIMIT 1",
                (user_id,canonical_id,item_key),
            )
            existing=cursor.fetchone()
            if existing:
                cursor.execute(
                    "UPDATE company_checklists SET completed=%s,updated_at=%s "
                    "WHERE user_id=%s AND company_id=%s AND item_key=%s",
                    (
                        bool(existing[0] or completed),
                        max(existing[1],updated_at),
                        user_id,canonical_id,item_key,
                    ),
                )
            else:
                cursor.execute(
                    "INSERT INTO company_checklists(user_id,company_id,item_key,completed,updated_at) "
                    "VALUES(%s,%s,%s,%s,%s)",
                    (user_id,canonical_id,item_key,completed,updated_at),
                )
        cursor.execute("DELETE FROM company_checklists WHERE company_id IN ("+placeholders+")",parameters)
        cursor.execute("DELETE FROM companies WHERE id IN ("+placeholders+")",parameters)

def init_db():
    db=get_db(); c=db.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS users(id INT AUTO_INCREMENT PRIMARY KEY,name VARCHAR(120),email VARCHAR(190) UNIQUE,password_hash VARCHAR(255),created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    c.execute("CREATE TABLE IF NOT EXISTS companies(id INT AUTO_INCREMENT PRIMARY KEY,name VARCHAR(120),role VARCHAR(120),criteria TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS company_favorites(user_id INT NOT NULL,company_id INT NOT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(user_id,company_id),FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,FOREIGN KEY(company_id) REFERENCES companies(id) ON DELETE CASCADE)")
    c.execute("CREATE TABLE IF NOT EXISTS company_applications(id INT AUTO_INCREMENT PRIMARY KEY,user_id INT NOT NULL,company_id INT NOT NULL,status VARCHAR(32) NOT NULL,applied_date DATE NULL,notes VARCHAR(1000) NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,UNIQUE KEY uniq_company_application_user(user_id,company_id),FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,FOREIGN KEY(company_id) REFERENCES companies(id) ON DELETE CASCADE)")
    c.execute("CREATE TABLE IF NOT EXISTS company_checklists(user_id INT NOT NULL,company_id INT NOT NULL,item_key VARCHAR(40) NOT NULL,completed BOOLEAN NOT NULL DEFAULT FALSE,updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,PRIMARY KEY(user_id,company_id,item_key),FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,FOREIGN KEY(company_id) REFERENCES companies(id) ON DELETE CASCADE)")
    _deduplicate_companies(c)
    c.execute("SHOW INDEX FROM companies WHERE Key_name=%s",("uniq_company_name_role",))
    if not c.fetchall():
        c.execute("CREATE UNIQUE INDEX uniq_company_name_role ON companies(name,role)")
    c.execute("CREATE TABLE IF NOT EXISTS resumes(id INT AUTO_INCREMENT PRIMARY KEY,user_id INT,filename VARCHAR(255),score INT,report_json JSON,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)")
    c.execute("CREATE TABLE IF NOT EXISTS attempts(id INT AUTO_INCREMENT PRIMARY KEY,user_id INT,topic VARCHAR(120),score INT,total INT,result_json JSON,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)")
    c.execute("CREATE TABLE IF NOT EXISTS mock_interviews(id INT AUTO_INCREMENT PRIMARY KEY,user_id INT NOT NULL,topic VARCHAR(120) NOT NULL,score INT NOT NULL,result_json JSON NOT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,INDEX idx_mock_interviews_user_date(user_id,created_at),FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)")
    c.execute("CREATE TABLE IF NOT EXISTS coding_problems(id CHAR(36) PRIMARY KEY,user_id INT NOT NULL,title VARCHAR(180) NOT NULL,language VARCHAR(20) NOT NULL,difficulty VARCHAR(12) NOT NULL,topic VARCHAR(40) NOT NULL,problem_json JSON NOT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,INDEX idx_coding_problem_user_date(user_id,created_at),FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)")
    c.execute("SHOW COLUMNS FROM coding_problems LIKE 'reference_code'")
    if c.fetchone(): c.execute("ALTER TABLE coding_problems MODIFY COLUMN reference_code MEDIUMTEXT NULL")
    c.execute("CREATE TABLE IF NOT EXISTS coding_submissions(id BIGINT AUTO_INCREMENT PRIMARY KEY,user_id INT NOT NULL,problem_id CHAR(36) NOT NULL,kind VARCHAR(8) NOT NULL,language VARCHAR(20) NOT NULL,source_code MEDIUMTEXT NOT NULL,status VARCHAR(32) NOT NULL,passed INT NOT NULL DEFAULT 0,total INT NOT NULL DEFAULT 0,execution_time DECIMAL(10,4) NULL,memory_kb INT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,INDEX idx_coding_submission_user_date(user_id,created_at),INDEX idx_coding_submission_problem(user_id,problem_id),FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,FOREIGN KEY(problem_id) REFERENCES coding_problems(id) ON DELETE CASCADE)")
    c.execute("SHOW COLUMNS FROM coding_submissions LIKE 'kind'")
    if not c.fetchone(): c.execute("ALTER TABLE coding_submissions ADD COLUMN kind VARCHAR(8) NOT NULL DEFAULT 'submit' AFTER problem_id")
    c.execute("CREATE TABLE IF NOT EXISTS coding_api_events(id BIGINT AUTO_INCREMENT PRIMARY KEY,user_id INT NOT NULL,action VARCHAR(24) NOT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,INDEX idx_coding_event_user_action_date(user_id,action,created_at),FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)")
    companies=[
        ("TCS","Ninja / Digital","Illustrative role example. Check the linked official careers page for current requirements."),
        ("Infosys","Systems Engineer","Illustrative role example. Check the linked official careers page for current requirements."),
        ("Accenture","Associate Software Engineer","Illustrative role example. Check the linked official careers page for current requirements."),
        ("Amazon","Software Development Engineer — University Graduate","Early-career role example. Requirements vary by posting and location."),
        ("Google","Software Engineer — Early Career","Early-career role example. Requirements vary by posting and location."),
        ("Microsoft","Software Engineer — University Graduate","Early-career role example. Requirements vary by posting and location."),
        ("Wipro","Project Engineer — Early Careers","Early-career role example. Requirements vary by posting and location."),
        ("Apple","Software Engineer — Early Careers","Illustrative role example. Check the linked official careers page for current openings and requirements."),
        ("IBM","Entry-Level Software Developer","Illustrative role example. Check the linked official careers page for current openings and requirements."),
        ("Oracle","Software Developer — Students and Graduates","Illustrative role example. Check the linked official careers page for current openings and requirements."),
        ("Adobe","Software Engineer — University Graduate","Illustrative role example. Check the linked official careers page for current openings and requirements."),
    ]
    for company in companies:
        c.execute("SELECT id FROM companies WHERE name=%s AND role=%s LIMIT 1",(company[0],company[1]))
        if not c.fetchone():
            c.execute("INSERT INTO companies(name,role,criteria) VALUES(%s,%s,%s)",company)
    db.commit(); c.close(); db.close()
