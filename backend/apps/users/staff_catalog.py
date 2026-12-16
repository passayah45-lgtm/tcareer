"""Internal titles are not external UserRole values or general Django groups."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Title:
    department: str
    label: str
    capabilities: tuple[str, ...]
    status: str


DEPARTMENTS = {
    "executive": ("Executive administration", ("Platform Super Admin", "Platform Administrator")),
    "academic": ("Academic", ("Academic Director", "Academic Author", "Academic Reviewer", "Academic Publisher")),
    "technology": ("Technology", ("Technical Director", "Developer", "DevOps Engineer", "QA Engineer")),
    "data": ("Data and analytics", ("Data Analyst", "Data Engineer", "Data Scientist")),
    "finance": ("Finance", ("Finance Director", "Accountant", "Payment Operations Officer", "Financial Auditor")),
    "operations": ("Operations", ("Operations Director", "Teacher Verification Officer", "Course Quality Officer")),
    "trust": ("Trust, security and compliance", ("Security Officer", "Compliance Officer", "Content Moderator", "Privacy Officer")),
    "support": ("Customer support", ("Support Manager", "Support Agent", "Dispute Resolution Officer")),
    "career": ("Career and partnerships", ("Career Director", "Recruiter Verification Officer", "Partnership Manager")),
    "marketing": ("Marketing and growth", ("Marketing Manager", "Content Manager", "Communications Officer")),
    "hr": ("Human resources", ("HR Manager", "Staff Administrator")),
}

CAPABILITIES = {
    "staff.review": "Review staff access within the assigned department",
    "academic.overview": "Review English curriculum coverage and editorial queues",
    "profiles.add_academicitem": "Create and submit your own English materials",
    "profiles.approve_english_resource": "Independently review English materials",
    "profiles.publish_academicitem": "Publish an independently approved English edition",
}
_CAPS = {
    "platform_administrator": ("staff.review",),
    "academic_director": ("staff.review", "academic.overview"),
    "academic_author": ("profiles.add_academicitem",),
    "academic_reviewer": ("profiles.approve_english_resource",),
    "academic_publisher": ("profiles.publish_academicitem",),
}
TITLES = {}
for department, (_, labels) in DEPARTMENTS.items():
    for label in labels:
        key = label.lower().replace(" ", "_")
        status = "protected" if key == "platform_super_admin" else "operational" if key in _CAPS else "reserved"
        TITLES[key] = Title(department, label, _CAPS.get(key, ()), status)
