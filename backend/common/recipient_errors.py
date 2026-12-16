"""Opt-in public error projection. The exception handler still logs the original cause."""
from common.renderers import StandardRenderer

MESSAGES = {
    400: "Please check the highlighted information and try again.",
    401: "Your session has ended. Please sign in again.",
    403: "Access restricted. You do not have permission to access this page. Please sign in with an authorized account or contact T-Career support if you believe this is a mistake.",
    404: "We couldn't find what you're looking for.",
    409: "Your information has changed since you opened this page. Please reload and try again.",
    429: "Please wait a moment before trying again.",
    500: "Something went wrong. Please try again later.",
}
CONFLICTS = {
    "extension_conflict":"That extra time is unavailable because of a scheduling conflict. Try a shorter duration.",
    "lesson_changed": "This lesson has changed. Refresh its details before trying again.",
    "lesson_cutoff": "The time limit for this change has passed.",
    "lesson_expired": "The proposal expired. The original lesson time has not changed.",
    "lesson_time_unavailable": "That time is no longer available. Choose another time.",
    "trial_slot_taken": "That time was just booked. Please choose another.",
    "trial_terms_changed": "This offer has changed. Reload the profile and review the details.",
    "trial_unavailable": "This time is no longer available. Please choose another.",
    "trial_key_changed": "Please review your selected lesson again.",
    "placement_unavailable": "English placement is not available yet. Questions and scoring must first pass academic review.",
    "already_submitted": "This attempt was already submitted. Open your history to see the result.",
    "form_retired": "This assessment version has closed. Start a new attempt.",
    "offer_currency_unavailable": "The teacher must set a new GNF or USD price and submit the offer for review.",
    "offer_not_publishable": "Opt in and complete teacher verification and application approval before publishing.",
    "offer_updates_pending": "Wait for the teacher to resubmit the application.",
    "offer_update_required": "Make the requested updates before resubmitting.",
    "offer_revision_required": "The teacher must revise and resubmit this offer.",
    "offer_not_pending": "This application is no longer awaiting a decision.",
    "teacher_ineligible": "Current teacher verification and opt-in are required.",
    "version_exists": "Choose a new assessment version.",
    "review_required": "Review the current draft, answers and scoring before approval.",
}
FIELDS = set("q level specialization currency min_price max_price timezone goal current_level target_level skills schedule preferences display_name biography qualifications experience_years levels specializations exam_codes trial_minutes price opted_in reason items deadline responses bands version sort non_field_errors".split())
FIELDS.update({"name", "description", "parent", "industry", "position", "professional_categories", "professional_courses"})
HINTS = {
    "Select an available pricing currency: GNF or USD.",
    "Choose a currency to compare prices.",
    "Maximum price must not be below minimum.",
    "Enter a valid timezone, such as Asia/Kolkata.",
    "Remove contact details or links from public text.",
    "Select Exam Preparation to specify examinations.",
    "Choose each option only once.",
    "Use the selected currency's decimal places.",
    "Choose distinct areas and describe each update.",
    "Choose today or a future date.",
    "Choose a reason to share with the teacher.",
    "Select one listed answer for every assigned question.",
    "Select one of the available options.",
    "Complete this field.",
    "Supply distinct choices and a valid zero-based answer key.",
    "Use increasing reachable raw-score thresholds and levels, starting at zero.",
}


def field_hint(value):
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, (dict, list)):
            pending.extend(reversed(list(item.values()) if isinstance(item, dict) else item))
            continue
        if isinstance(item, str):
            if item in HINTS:
                return str(item)
            if item == "Select a valid timezone.":
                return "Enter a valid timezone, such as Asia/Kolkata."
            if getattr(item, "code", None) in {"required", "blank", "empty"}:
                return "Complete this field."
    return "Check this field and try again."


class RecipientErrorRenderer(StandardRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = (renderer_context or {}).get("response")
        if response is not None and response.status_code >= 400:
            status = response.status_code
            source = data if isinstance(data, dict) else {}
            data = {"detail": MESSAGES.get(status, MESSAGES[500])}
            if status == 400:
                data["code"] = "validation_error"
                fields = source.get("fields")
                if isinstance(fields, dict):
                    data["fields"] = {key: [field_hint(value)] for key, value in fields.items() if key in FIELDS}
            if status == 409:
                code = source.get("code")
                if isinstance(code, str) and code in (CONFLICTS.keys() | {"offer_changed", "draft_changed", "correction_not_pending"}):
                    data.update(code=code, detail=CONFLICTS.get(code, MESSAGES[409]))
        return super().render(data, accepted_media_type, renderer_context)
