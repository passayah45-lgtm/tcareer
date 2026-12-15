from django.db import migrations


# Older notices stored the list URL. Only attach a booking when identity and
# participant role are known; a shared lesson time is never an identity.
LINKS = """
WITH notices AS (
    SELECT id, recipient_id, event_key, action_url, created_at, title, xmin AS row_tx
    FROM notifications
    WHERE notification_type = 'trial_lesson_activity'
      AND action_url IN ('/language-learning/lessons', '/instructor/language-teaching/lessons')
), candidates AS (
    SELECT n.id, b.id AS booking_id FROM notices n
    JOIN profiles_trialbooking b ON b.id::text = split_part(n.event_key, ':', 2)
    WHERE n.event_key LIKE 'trial:%:%:%'
    UNION ALL
    SELECT n.id, p.booking_id FROM notices n
    JOIN profiles_trialproposal p ON n.event_key = 'trial:proposal:' || p.id::text
    UNION ALL
    SELECT n.id, a.booking_id FROM notices n
    JOIN profiles_trialactivity a ON a.xmin = n.row_tx AND a.actor_id <> n.recipient_id
      AND a.created_at BETWEEN n.created_at - interval '1 minute' AND n.created_at
    WHERE n.event_key IS NULL AND n.title = 'Trial lesson cancelled' AND a.kind = 'cancelled'
), verified AS (
    SELECT n.id, min(c.booking_id::text) AS booking FROM candidates c
    JOIN notices n ON n.id = c.id
    JOIN profiles_trialbooking b ON b.id = c.booking_id
    JOIN instructor_profiles i ON i.id = b.instructor_id
    WHERE (n.action_url = '/language-learning/lessons' AND n.recipient_id = b.learner_id)
       OR (n.action_url = '/instructor/language-teaching/lessons' AND n.recipient_id = i.user_id)
    GROUP BY n.id HAVING count(DISTINCT c.booking_id) = 1
)
UPDATE notifications n SET action_url = n.action_url || '/' || v.booking
FROM verified v WHERE n.id = v.id
"""


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0011_lesson_email_event_recipient"),
        ("profiles", "0009_manage_trial_lessons"),
    ]
    operations = [migrations.RunSQL(LINKS, reverse_sql="""
        UPDATE notifications SET action_url = regexp_replace(action_url, '/[^/]+$', '')
        WHERE notification_type = 'trial_lesson_activity' AND action_url ~
          '^/(language-learning|instructor/language-teaching)/lessons/[0-9a-f-]{36}$'
    """)]
