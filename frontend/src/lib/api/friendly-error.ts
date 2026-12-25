import {isAxiosError} from "axios";

export const messages: Record<number,string> = {
  "400": "Please check the highlighted information and try again.",
  "401": "Your session has ended. Please sign in again.",
  "403": "Access restricted. You do not have permission to access this page. Please sign in with an authorized account or contact T-Career support if you believe this is a mistake.",
  "404": "We couldn't find what you're looking for.",
  "409": "Your information has changed since you opened this page. Please reload and try again.",
  "429": "Please wait a moment before trying again.",
  "500": "Something went wrong. Please try again later."
};
const conflicts: Record<string,string> = {
  extension_conflict:"That extra time is unavailable because of a scheduling conflict. Try a shorter duration.",
  lesson_note_changed:"Your private notes were updated in another tab. Reload this lesson before saving again.",
  lesson_preparation_closed:"This lesson is no longer open for preparation.",
  lesson_changed:"This lesson has changed. Refresh its details before trying again.",
  lesson_cutoff:"The time limit for this change has passed.",
  lesson_expired:"The proposal expired. The original lesson time has not changed.",
  lesson_time_unavailable:"That time is no longer available. Choose another time.",
  "placement_unavailable": "The English assessment is not available yet. Questions and scoring must first pass academic review.",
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
  "review_required": "Review the current draft, answers and scoring before approval."
};
const labels: Record<string,string> = {
  "q": "teacher search",
  "level": "English level",
  "specialization": "specialization",
  "currency": "currency",
  "min_price": "minimum trial price",
  "max_price": "maximum trial price",
  "timezone": "timezone",
  "goal": "learning goal",
  "current_level": "current level",
  "target_level": "target level",
  "skills": "skills",
  "schedule": "study schedule",
  "preferences": "learning preferences",
  "display_name": "public teaching name",
  "biography": "biography",
  "qualifications": "qualifications",
  "experience_years": "teaching experience",
  "levels": "English levels",
  "specializations": "specializations",
  "exam_codes": "exam choices",
  "trial_minutes": "trial duration",
  "price": "trial price",
  "opted_in": "discovery preference",
  "reason": "decision reason",
  "items": "items",
  "deadline": "requested date",
  "responses": "assessment answers",
  "bands": "score thresholds",
  "version": "assessment version",
  "sort": "sort order",
  "non_field_errors": "form"
};
const hints = new Set<string>([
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
  "Use increasing reachable raw-score thresholds and levels, starting at zero."
]);

export function friendlyError(error: unknown) {
  const response = isAxiosError(error) ? error.response : undefined;
  const status = response?.status;
  const payload = response?.data?.errors;
  let message = messages[status ?? 500] ?? messages[500];
  let field: string | undefined;
  if (status === 400 && payload?.fields && typeof payload.fields === "object") {
    field = Object.keys(payload.fields).find(k => Object.hasOwn(labels,k));
    if (field) {
      const values = payload.fields[field];
      const hint = Array.isArray(values) ? values.find(v => typeof v === "string" && hints.has(v)) : undefined;
      message = hint ? (field === "non_field_errors" ? hint : labels[field][0].toUpperCase()+labels[field].slice(1)+": "+hint)
        : "Check the "+labels[field]+" and try again.";
    }
  } else if (status === 409 && typeof payload?.code === "string" && Object.hasOwn(conflicts,payload.code)) {
    message = conflicts[payload.code];
  } else if (!response && isAxiosError(error)) {
    message = "We couldn't reach T-Career. Check your connection and try again.";
  }
  return {message: String(message), field, retryable: !status || status === 429 || status >= 500};
}
