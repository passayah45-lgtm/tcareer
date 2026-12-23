"""Fixed PDF templates. Profile data is passed as JSON values, never as Typst source."""
import json
from pathlib import Path


def render(template, data):
    import typst

    source = Path(__file__).parent / "print_templates" / template
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False)
    if len(payload.encode()) > 512 * 1024:
        raise ValueError("Document too large")
    return typst.compile(source.read_bytes(), root=str(source.parent),
                         sys_inputs={"data": payload})


def certificate_pdf(student, course, issued, number, qr):
    return render("certificate.typ", dict(student=student, course=course, issued=issued,
                                          number=number, qr=list(qr)))


def resume_pdf(resume, skills, certificates):
    user = resume.user
    portfolio = getattr(user, "portfolio", None)

    def join(*values, sep=" | "):
        return sep.join(str(v) for v in values if v)

    entries = []
    for job in resume.experience or ():
        entries.append(dict(title=job.get("title") or "",
                            subtitle=join(job.get("company"), job.get("location")),
                            dates=join(job.get("start_date"), "Present" if job.get("is_current")
                                       else job.get("end_date"), sep=" - "),
                            description=job.get("description") or ""))
    education = []
    for item in resume.education or ():
        education.append(dict(title=item.get("institution") or "",
                              subtitle=join(item.get("degree"), item.get("field"), item.get("grade")),
                              dates=join(item.get("start_year"), item.get("end_year"), sep=" - "),
                              description=item.get("description") or ""))
    awards = [dict(title=c.course.title, subtitle=c.cert_number, dates=c.issued_at.strftime("%b %Y"),
                   description="T-Career") for c in certificates]
    return render("resume.typ", dict(
        name=user.get_full_name(), role=resume.target_role or "", summary=resume.summary or "",
        contact=join(user.email, *(getattr(portfolio, attr, "") for attr in
                                   ("location", "linkedin_url", "github_url"))),
        jobs=entries, education=education, skills=join(*skills), awards=awards,
    ))
