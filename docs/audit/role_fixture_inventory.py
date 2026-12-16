"""Inventory fixture constructors/role evidence without exporting test data or credentials."""
import ast
import csv
import os
import re
import subprocess
from collections import Counter
from pathlib import Path


def inventory():
    root = Path(__file__).resolve().parents[2]
    out = Path(os.environ["TCAREER_EVIDENCE_DIR"])
    assert out.is_relative_to(Path("D:/T-Career-Development/evidence"))
    paths = subprocess.check_output(["rg","--files","backend","frontend/tests","tools","docs/audit"],cwd=root,text=True)
    counts = Counter()
    known = {"student","mentor","instructor","recruiter","admin","content_moderator","company_admin",
             "university_admin","platform_admin","finance_admin","super_admin"}
    with (out/"fixture-inventory.tsv").open("w",encoding="utf-8",newline="") as stream:
        w=csv.writer(stream,delimiter="\t")
        w.writerow(["path","line","kind","constructor_or_marker","primary_role","framework_flags"])
        for path in sorted(map(Path,paths.splitlines())):
            if path.suffix not in {".py",".mjs",".ts",".js",".cjs",".ps1"}:
                continue
            if not ("tests" in path.parts or path.name.startswith(("test_", "prepare_", "seed_"))
                    or "fixtures" in path.parts or "local_preview" in path.parts or path.name=="conftest.py"):
                continue
            counts["files"]+=1
            content=(root/path).read_text(encoding="utf-8-sig")
            w.writerow([path.as_posix(),"","file","","",""])
            if path.suffix!=".py":
                for i,line in enumerate(content.splitlines(),1):
                    for marker in ("reviewer-phase2","lead-phase2","/login?next=", "AdminFactory", "ROLE_AUDIT_USERS"):
                        if marker in line:
                            w.writerow([path.as_posix(),i,"reference",marker,"",""]);counts["references"]+=1
                continue
            for node in ast.walk(ast.parse(content)):
                if not isinstance(node,ast.Call):
                    continue
                token=ast.unparse(node.func)
                if not (re.search(r"(UserFactory|AdminFactory|InstructorFactory|RecruiterFactory|create_user|create_superuser)$",token)
                        or re.search(r"(StaffAppointment|AcademicReviewerProfile|OrganizationMembership)\.objects\.(create|get_or_create|update_or_create)$",token)):
                    continue
                args={k.arg:k.value for k in node.keywords if k.arg}
                role=args.get("role")
                literal=role.value if isinstance(role,ast.Constant) and isinstance(role.value,str) else None
                primary=literal if literal in known else ("dynamic" if role is not None else "default/unspecified")
                flags=[k+"="+str(v.value) if isinstance(v,ast.Constant) and isinstance(v.value,bool)
                       else k+"=dynamic" for k,v in args.items() if k in {"is_staff","is_superuser"}]
                w.writerow([path.as_posix(),node.lineno,"constructor",token,primary,",".join(flags)])
                counts["constructors"]+=1
                counts["AdminFactory"]+=token.endswith("AdminFactory")
                counts["default_UserFactory"]+=token=="UserFactory" and role is None
    print(out)
    print(dict(counts))


if __name__=="__main__":
    inventory()
