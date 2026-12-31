-- Candidate for a separate owner reporting database only. The migration owner
-- is neither runtime role. A repeat install or a pre-existing schema must fail.
CREATE SCHEMA owner_custody;
REVOKE ALL ON SCHEMA owner_custody FROM PUBLIC;
CREATE TABLE owner_custody.enrolled_pair (
    seat_id smallint PRIMARY KEY CHECK (seat_id = 1)
        REFERENCES public.owner_reporting_seat(id) ON DELETE RESTRICT,
    policy_pin text NOT NULL UNIQUE CHECK (policy_pin ~ '^[0-9a-f]{64}$'),
    enrollment_tx text NOT NULL UNIQUE
        REFERENCES public.owner_reporting_decision("transaction") ON DELETE RESTRICT,
    first_public bytea NOT NULL CHECK (octet_length(first_public) BETWEEN 1 AND 16384),
    second_public bytea NOT NULL CHECK (octet_length(second_public) BETWEEN 1 AND 16384),
    CHECK (first_public <> second_public)
);
-- The seat is initially dormant. The service writes the decision, credentials
-- and activation in one transaction; reject a missing capture handler at commit.
ALTER TABLE public.owner_reporting_seat
    ADD COLUMN activated_pair text GENERATED ALWAYS AS
        (CASE WHEN activated IS NOT NULL THEN policy ELSE NULL END) STORED,
    ADD CONSTRAINT activated_requires_pair FOREIGN KEY (activated_pair)
        REFERENCES owner_custody.enrolled_pair(policy_pin) DEFERRABLE INITIALLY DEFERRED;
REVOKE ALL ON TABLE owner_custody.enrolled_pair FROM PUBLIC;
GRANT USAGE ON SCHEMA owner_custody TO tc_owner_enroll, tc_owner_runtime;
GRANT INSERT ON owner_custody.enrolled_pair TO tc_owner_enroll;
GRANT SELECT ON owner_custody.enrolled_pair TO tc_owner_runtime;

-- Django saves whole Seat rows. Limit what can actually change, including
-- when metadata is written back unchanged by a normal login or logout.
CREATE FUNCTION owner_custody.guard_seat() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF current_user IN ('tc_owner_enroll','tc_owner_runtime') THEN
        IF NEW.id <> OLD.id OR NEW.policy <> OLD.policy
           OR NEW.suspended <> OLD.suspended OR OLD.suspended
           OR NEW.revision NOT BETWEEN OLD.revision AND OLD.revision + 1 THEN
            RAISE insufficient_privilege;
        END IF;
        IF current_user = 'tc_owner_enroll' THEN
            IF OLD.activated IS NOT NULL OR NEW.session <> '' OR NEW.mailbox_until IS NOT NULL
               OR NEW.expires IS NOT NULL OR NEW.choices <> '{}'::jsonb
               OR (NEW.activated IS NOT NULL AND NEW.revision <> 1) THEN
                RAISE insufficient_privilege;
            END IF;
        ELSIF OLD.activated IS NULL OR NEW.activated IS DISTINCT FROM OLD.activated THEN
            RAISE insufficient_privilege;
        END IF;
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER protect_owner_seat BEFORE UPDATE ON public.owner_reporting_seat
    FOR EACH ROW EXECUTE FUNCTION owner_custody.guard_seat();
