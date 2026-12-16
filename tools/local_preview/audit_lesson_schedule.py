"""Read-only: aggregate legacy schedule overlaps without exposing participant IDs."""
from pathlib import Path
import os
import portable_role_gate as qa

CONFLICTS = """
WITH occupied AS (
 SELECT id,instructor_id,learner_id,
 tstzmultirange(tstzrange(coalesce(scheduled_start,start),coalesce(scheduled_end,"end"),'[)'),
 tstzrange(coalesce(extra_from,start),coalesce(extra_until,start),'[)')) AS times
 FROM profiles_trialbooking WHERE status='confirmed'
) SELECT count(*) FROM occupied a JOIN occupied b ON a.id<b.id AND
 (a.instructor_id=b.instructor_id OR a.learner_id=b.learner_id) AND a.times && b.times
"""


def db(name):
    return qa.psycopg2.connect(host=qa.HOST,port=qa.PORT,user=qa.USER,dbname=name,
        password=qa.PASS.read_text().strip(),options="-c default_transaction_read_only=on -c statement_timeout=15000")


if __name__=="__main__":
    if not Path(os.environ["TCAREER_EVIDENCE_DIR"]).is_relative_to(qa.BASE.parent/"evidence"):
        raise SystemExit("Use development storage")
    qa.check()
    with db("postgres") as conn,conn.cursor() as c:
        c.execute("select datname from pg_database where datallowconn and not datistemplate order by datname")
        names=[r[0] for r in c]
    count=total=conflicts=0
    for name in names:
        with db(name) as conn,conn.cursor() as c:
            c.execute("select to_regclass('profiles_trialbooking')")
            if not c.fetchone()[0]:
                continue
            c.execute("select count(*) from profiles_trialbooking")
            size=c.fetchone()[0]
            c.execute(CONFLICTS)
            n=c.fetchone()[0]
            count+=1;total+=size;conflicts+=n
            print(name,size,n)
    print("Inspected databases with bookings:",count,"historical rows:",total,"conflict pairs:",conflicts)
    if conflicts:
        raise SystemExit("Do not migrate conflicted databases.")
