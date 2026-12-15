"""Recipient contracts for new and historical organization jobs. Never echo stored error text."""
from django.urls import reverse
from django.utils import timezone


ROW_FIELDS = set("email full_name department cohort_name team_name name description team_type manager_email program academic_year graduation_year skill category level title instructor_email short_description status course_id role".split())
COUNTS = ("success_count", "created_count", "updated_count", "skipped_count", "failed_count", "total_rows", "duplicates")
ROW_REVIEW = "We couldn't import this row. Check its values before submitting a correction."
KNOWN = {
    ("row", "invalid_csv"): "Check the commas and quotation marks, then save the file as CSV again.",
    ("row", "invalid_headers"): "Give each column a distinct, nonempty heading.",
    ("row", "extra_columns"): "Match the number of values to the headings. Put values containing commas in quotes.",
    ("row", "empty_csv"): "Add at least one row below the headings.",
    ("email", "User is not an active member of this organization."): "Enter the email of an active member of this organization.",
    ("instructor_email", "Instructor must be an organization member."): "Choose an instructor who belongs to this organization.",
    ("course_id", "Active organization member and valid course_id are required."): "Choose an available course and an active organization member.",
    ("cohort_name", "Cohort and organization membership are required."): "Choose a cohort and member from this organization.",
    ("graduation_year", "invalid_year"): "Enter a four-digit graduation year.",
    ("email", "invalid_email"): "Enter a valid email address.",
    ("instructor_email", "invalid_email"): "Enter a valid instructor email address.",
    ("manager_email", "invalid_email"): "Enter a valid manager email address.",
}


def public_rows(records):
    result = []
    for record in records if isinstance(records, list) else []:
        record = record if isinstance(record, dict) else {}
        row = record.get("row")
        field = record.get("field")
        field = field if isinstance(field, str) and field in ROW_FIELDS else "row"
        message = record.get("message")
        message = message if isinstance(message, str) else ""
        if field != "row" and message == f"Missing required column: {field}.":
            advice = f"Add the {field} column to your CSV."
        elif field != "row" and message == f"{field} is required.":
            advice = f"Enter a value for {field}."
        else:
            advice = KNOWN.get((field, message), ROW_REVIEW)
        result.append({"row": row if type(row) is int and row > 0 else None, "field": field, "message": advice})
    return result


def summary(job):
    records = job.partial_success_report
    record = records[0] if isinstance(records, list) and records and isinstance(records[0], dict) else {}
    return {key: record[key] for key in COUNTS if type(record.get(key)) is int and record[key] >= 0} | {
        "success_count": job.success_count, "error_count": job.error_count,
    }


def outcome(job):
    if job.status == "completed":
        if job.error_count:
            return "Some rows were imported. Correct only the rows listed below." if job.success_count else "No rows were imported. Review the row errors."
        return "Import complete."
    return {
        "failed_validation": "No rows were imported. Correct the highlighted information.",
        "previewed": "Preview only. No rows have been imported.",
        "cancelled": "Import cancelled. Check the results before submitting again.",
        "queued": "Waiting to import. Do not submit the same file again.",
        "processing": "Import in progress. Check history before submitting again.",
        "validating": "Checking the file. Do not submit it again.",
    }.get(job.status, "We couldn't confirm the import outcome. Check history before submitting again.")


def export_available(job):
    return (job.status == "completed" and bool(job.file) and not job.deleted_at and not job.file_deleted_at
            and job.file.name.startswith(f"organizations/{job.organization_id}/exports/")
            and (not job.expires_at or job.expires_at > timezone.now())
            and isinstance(job.metadata, dict) and job.metadata.get("recipient_format") == 1)


def import_url(job, kind):
    return reverse("organizations:enterprise-import-file-download", args=[job.organization_id, job.pk, kind])


def export_url(job):
    return reverse("organizations:enterprise-export-download", args=[job.organization_id, job.pk]) if export_available(job) else ""
