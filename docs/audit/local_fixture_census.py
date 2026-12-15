"""Read-only grant census of three allowlisted databases on the local QA container."""
import csv
import io
import os
from pathlib import Path
import subprocess

SQL = """
SELECT left(md5(u.id::text),16) AS qa_key, role, is_active, is_staff, is_superuser,
  (SELECT string_agg(g.name,',' ORDER BY g.name) FROM users_groups x JOIN auth_group g ON g.id=x.group_id WHERE x.user_id=u.id) AS groups,
  (SELECT string_agg(c.app_label||'.'||p.codename,',' ORDER BY c.app_label,p.codename) FROM users_user_permissions x
   JOIN auth_permission p ON p.id=x.permission_id JOIN django_content_type c ON c.id=p.content_type_id WHERE x.user_id=u.id) AS direct_grants,
  (SELECT string_agg(DISTINCT a.role||':'||a.state,',') FROM users_staffappointment a WHERE a.holder_id=u.id) AS appointments,
  (SELECT string_agg(DISTINCT o.role||':'||o.status,',') FROM organization_account_memberships o WHERE o.user_id=u.id) AS memberships,
  (SELECT r.reviewer_role||':'||r.is_active FROM academic_reviewer_profiles r WHERE r.user_id=u.id) AS lms_review,
  EXISTS(SELECT 1 FROM instructor_profiles i WHERE i.user_id=u.id) AS instructor_profile
FROM users u WHERE lower(u.email) ~ '@([a-z0-9-]+[.])*example[.]test$' ORDER BY role,qa_key
"""
root=Path(os.environ["TCAREER_EVIDENCE_DIR"])
assert root.is_relative_to(Path("D:/T-Career-Development/evidence"))
for db in ("tcareer_classroom_dev","tcareer_role_security_qa","tcareer_role_integrity_phase2_qa"):
    raw=subprocess.check_output(["docker","exec","-e","PGOPTIONS=-cdefault_transaction_read_only=on",
        "tcareer-english-s2-qa","psql","-X","-v","ON_ERROR_STOP=1","--csv","-U","postgres","-d",db,"-c",SQL],text=True)
    rows=list(csv.DictReader(io.StringIO(raw)))
    assert len({r["qa_key"] for r in rows})==len(rows)
    (root/(db+"-fixture-grants.csv")).write_text(raw,encoding="utf-8")
    print(db,len(rows),"records;",len({tuple(v for k,v in r.items() if k!="qa_key") for r in rows}),"distinct profiles")
print(root)
