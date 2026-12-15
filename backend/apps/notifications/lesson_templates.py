"""Recipient-facing content shared by the local capture and delivery history."""

LEARNER_PATH = "/language-learning/lessons"
TEACHER_PATH = "/instructor/language-teaching/lessons"
COPY = {
    "confirmed": (
        "Your English trial lesson is confirmed",
        "Your free English trial lesson has been confirmed.",
        "Confirmed",
    ),
    "cancelled": (
        "Your English trial lesson was cancelled",
        "The lesson shown below has been cancelled.",
        "Cancelled",
    ),
    "proposed": (
        "A new time was proposed for your English trial",
        "Review the proposed time in My Lessons. Your original time stays confirmed unless you accept.",
        "Confirmed; proposal pending",
    ),
    "accepted": (
        "Your new English trial lesson time is confirmed",
        "Both participants have agreed to the new lesson time.",
        "Confirmed at the new time",
    ),
    "declined": (
        "The proposed English trial lesson time was declined",
        "The proposed time was declined. This decision did not change the original lesson time.",
        "Proposal declined; original time unchanged",
    ),
    "expired": (
        "Your English trial time proposal expired",
        "The response deadline passed. No change was made by this proposal.",
        "Proposal expired; original time unchanged",
    ),
}
LESSON_KEYS = tuple("english_trial_" + kind for kind in COPY)


def templates():
    result = {}
    for kind, (title, intro, status) in COPY.items():
        times = (
            "Lesson: {original}"
            if kind in ("confirmed", "cancelled")
            else "Original time: {original}\nProposed time: {proposed}"
        )
        info = (
            "Teacher: {teacher}\nLearner: {learner}\n"
            + times
            + "\nTimezone: {zone}\nDuration: {minutes} minutes\nStatus: "
            + status
        )
        result["english_trial_" + kind] = {
            "subject": "T-Career: " + title,
            "body": "Hello,\n\n"
            + intro
            + "\n\n"
            + info
            + "\n\nThank you,\nThe T-Career Team\n\n{workspace_url}",
            "html": "<h1>"
            + title
            + "</h1><p>Hello,</p><p>"
            + intro
            + "</p><p>"
            + info.replace("\n", "<br>")
            + '</p><p>Thank you,<br>The T-Career Team</p><p><a href="{workspace_url}">Open My Lessons</a></p>',
        }
    return result
