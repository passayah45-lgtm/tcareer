"use client";
import { RequiredFieldsKey } from "@/components/shared/FieldMark";
import { AuthField, AuthPanel } from "../AuthFields";
import styles from "../auth.module.css";

import { useState } from "react";
import { MailCheck } from "lucide-react";
import { isAxiosError } from "axios";
import api from "@/lib/api/client";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault(); setLoading(true);
    setError("");
    try {
      await api.post("/auth/forgot-password/", { email });
      setSent(true);
    } catch (err) {
      const status = isAxiosError(err) ? err.response?.status : undefined;
      if (!status || status >= 500 || status === 429) setError("Unable to request a link right now. Please try again later.");
      else setSent(true); // Never disclose whether the address has an account.
    } finally { setLoading(false); }
  }

  return (
    <AuthPanel title="Reset password" subtitle="Enter your email and we will send a reset link.">
      {sent ? (
        <div role="status" className={styles.notice}>
          <MailCheck aria-hidden="true" />
          <p>If an account exists with that email, a reset link has been sent. Check your inbox.</p>
        </div>
      ) : (
        <form onSubmit={handleSubmit} aria-busy={loading}>
          <RequiredFieldsKey />
          {error && <p role="alert" className={styles.alert}>{error}</p>}
          <AuthField label="Email" input={{ id: "email", type: "email", value: email, autoComplete: "email",
            placeholder: "you@example.com", onChange: e => setEmail(e.target.value) }} />
          <button type="submit" disabled={loading} className={styles.primary}>
            {loading ? "Sending..." : "Send reset link"}
          </button>
        </form>
      )}
    </AuthPanel>
  );
}
