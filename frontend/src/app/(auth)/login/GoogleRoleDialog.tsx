import { useEffect, useRef, useState } from "react";
import type { GoogleRole } from "@/lib/api/auth.api";
import { FieldMark } from "@/components/shared/FieldMark";
import { RegistrationIcon, registrationRoles } from "../RegistrationRoles";
import styles from "../auth.module.css";

export function GoogleRoleDialog({ busy, error, onCancel, onContinue }: {
  busy: boolean;
  error: string;
  onCancel: () => void;
  onContinue: (role: GoogleRole) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [choice, setChoice] = useState<GoogleRole>();

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    element.showModal();
    return () => element.close();
  }, []);

  return (
    <dialog ref={dialog} className={styles.join} aria-labelledby="join-title"
      onCancel={event => { event.preventDefault(); if (!busy) onCancel(); }}>
      <form aria-busy={busy} onSubmit={event => {
        event.preventDefault();
        if (choice && !busy) onContinue(choice);
      }}>
        <fieldset className={styles.roles} disabled={busy}>
          <legend><h2 id="join-title">I am joining as:<FieldMark required /></h2></legend>
          {registrationRoles.map(role => (
            <label key={role.value}>
              <RegistrationIcon role={role} />
              <span>
                {role.label}
                <span id={"join-" + role.value}>{role.description}</span>
              </span>
              <input type="radio" name="google-role" required value={role.value}
                aria-label={role.label} aria-describedby={"join-" + role.value}
                checked={choice === role.value} onChange={() => setChoice(role.value)} />
            </label>
          ))}
        </fieldset>
        {error && <p className={styles.alert} role="alert">{error}</p>}
        <div className={styles.joinActions}>
          <button type="button" disabled={busy} onClick={onCancel}>Cancel</button>
          <button type="submit" className={styles.primary} disabled={!choice || busy}>
            {busy ? "Continuing..." : "Continue"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
