"use client";
import { RequiredFieldsKey } from "@/components/shared/FieldMark";
import { AuthField, AuthPanel } from "../AuthFields";
import styles from "../auth.module.css";
import { CircleCheck } from "lucide-react";

import { Suspense } from "react";
import { useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import api from "@/lib/api/client";

function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== confirm) {
      const field=document.getElementById("confirm") as HTMLInputElement | null;
      field?.setCustomValidity("Enter the same password in both fields.");
      field?.reportValidity(); field?.focus(); return;
    }
    if (password.length < 8) { setError("Password must be at least 8 characters."); return; }
    setLoading(true); setError("");
    try {
      await api.post("/auth/reset-password/", { token, password, password_confirm: confirm });
      setSuccess(true);
      setTimeout(() => router.push("/login"), 3000);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { errors?: { detail?: string } } } };
      setError(e?.response?.data?.errors?.detail || "Reset failed. The link may have expired.");
    } finally { setLoading(false); }
  }

  if (!token) return (
    <AuthPanel title="Reset password">
      <div className={styles.notice}>
        <p role="alert">Invalid reset link.</p>
        <Link href="/forgot-password">Request a new one</Link>
      </div>
    </AuthPanel>
  );

  return (
    <AuthPanel title="Set new password">
      {success ? (
        <div className={styles.notice} role="status">
          <CircleCheck aria-hidden="true" />
          <p>Password reset successfully. Redirecting to sign in...</p>
        </div>
      ) : (
        <form onSubmit={handleSubmit} aria-busy={loading}>
          <RequiredFieldsKey />
          {error && <p role="alert" className={styles.alert}>{error}</p>}
          <AuthField label="New password" input={{ id: "password", type: "password", value: password,
            autoComplete: "new-password", minLength: 8, placeholder: "At least 8 characters",
            onChange: e => {
              (document.getElementById("confirm") as HTMLInputElement | null)?.setCustomValidity("");
              setPassword(e.target.value);
            } }} />
          <AuthField label="Confirm password" input={{ id: "confirm", type: "password", value: confirm,
            autoComplete: "new-password", placeholder: "Repeat your password",
            onChange: e => { e.target.setCustomValidity(""); setConfirm(e.target.value); } }} />
          <button type="submit" disabled={loading} className={styles.primary}>
            {loading ? "Resetting..." : "Reset password"}
          </button>
        </form>
      )}
    </AuthPanel>
  );
}

export default function ResetPasswordPage() { return <Suspense><ResetPasswordForm /></Suspense>; }
