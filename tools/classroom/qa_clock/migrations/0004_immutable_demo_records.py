from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("qa_clock", "0003_local_lesson_commerce")]
    operations = [migrations.RunSQL(
        sql="""
        CREATE FUNCTION qa_clock_keep_commercial_record() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Local commercial records are append-only' USING ERRCODE = '23514';
        END;
        $$;
        CREATE TRIGGER qa_quote_immutable BEFORE UPDATE OR DELETE ON qa_clock_demoquote
        FOR EACH ROW EXECUTE FUNCTION qa_clock_keep_commercial_record();
        CREATE TRIGGER qa_result_immutable BEFORE UPDATE OR DELETE ON qa_clock_demoresult
        FOR EACH ROW EXECUTE FUNCTION qa_clock_keep_commercial_record();
        """,
        reverse_sql="""
        DROP TRIGGER qa_result_immutable ON qa_clock_demoresult;
        DROP TRIGGER qa_quote_immutable ON qa_clock_demoquote;
        DROP FUNCTION qa_clock_keep_commercial_record();
        """,
    )]

