"use client";
import { FieldMark, RequiredFieldsKey } from "@/components/shared/FieldMark";
import { Building2, GraduationCap, Presentation, UserRound } from "lucide-react";
import { isAxiosError } from "axios";
import { GoogleLogin } from "../login/GoogleLogin";
import { AuthPanel, AuthField } from "../AuthFields";
import styles from "../auth.module.css";
import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { register as registerUser } from "@/lib/api/auth.api";
import { useAuthStore } from "@/stores/auth.store";
import { getPostAuthRedirect } from "@/lib/auth/role-redirects";
import { registerSchema, type RegisterFormInput, type RegisterFormValues } from "@/lib/validations/auth.schema";

const roles = [
  { value: "student", label: "Student", Icon: GraduationCap },
  { value: "instructor", label: "Instructor", Icon: Presentation },
  { value: "recruiter", label: "Organisation", Icon: Building2 },
] as const;

function RegisterForm() {
  const searchParams = useSearchParams();
  const { setAuth } = useAuthStore();
  const [serverError, setServerError] = useState("");

  const [googlePending, setGooglePending] = useState(false);
  const { register, getValues, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<RegisterFormInput, unknown, RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { role: "student" },
  });

  const busy = googlePending || isSubmitting;
  async function onSubmit(values: RegisterFormValues) {
    if (googlePending) return;
    setServerError("");
    try {
      const data = await registerUser(values);
      setAuth(data.user, data.access);
      const nextPath = searchParams.get("next");
      window.location.replace(
        nextPath
          ? getPostAuthRedirect(data.user, nextPath)
          : data.user.role === "student"
          ? "/onboarding"
          : getPostAuthRedirect(data.user)
      );
    } catch (err: unknown) {
      const response = isAxiosError(err) ? err.response : undefined;
      const details = response?.data?.errors ?? response?.data;
      let focused = false;
      for (const key of ["full_name", "email", "password", "password_confirm", "role"] as const) {
        const issue = details?.[key];
        const message = Array.isArray(issue) ? issue[0] : issue;
        if (typeof message === "string") {
          setError(key, { type: "server", message }, { shouldFocus: !focused });
          focused = true;
        }
      }
      if (!focused) setServerError(response?.status === 429 ? "Too many attempts. Please wait and try again."
        : typeof details?.detail === "string" && response?.status === 400 ? details.detail
        : "Registration failed. Please try again.");
    }
  }

  const next = searchParams.get("next");
  return (
    <AuthPanel title="Create your account" subtitle="Start learning and building your career."
      footer={<>Already have an account? <Link href={next ? "/login?next=" + encodeURIComponent(next) : "/login"}>Sign in</Link></>}>
      <form noValidate onSubmit={handleSubmit(onSubmit)} aria-busy={busy}>
        <RequiredFieldsKey />
        {serverError && <p className={styles.alert} role="alert">{serverError}</p>}
        <AuthField label="Full name" error={errors.full_name?.message}
          input={{ ...register("full_name"), id: "full_name", type: "text", placeholder: "Your full name", autoComplete: "name" }} />
        <AuthField label="Email" error={errors.email?.message}
          input={{ ...register("email"), id: "email", type: "email", placeholder: "you@example.com", autoComplete: "email" }} />
        <AuthField label="Password" error={errors.password?.message}
          input={{ ...register("password"), id: "password", type: "password", placeholder: "At least 8 characters", autoComplete: "new-password" }} />
        <AuthField label="Confirm password" error={errors.password_confirm?.message}
          input={{ ...register("password_confirm"), id: "password_confirm", type: "password", placeholder: "Repeat your password", autoComplete: "new-password" }} />
        <fieldset aria-describedby={errors.role ? "role-error" : undefined}>
          <legend>I am joining as<FieldMark required /></legend>
          <div className={styles.roles}>
            {roles.map(({ value, Icon, label }) => (
              <label key={value}>
                <input type="radio" value={value} {...register("role")} required />
                {value === "instructor" ? (
                  <span className={styles.teaching} aria-hidden="true"><UserRound /><Icon /></span>
                ) : <Icon aria-hidden="true" />}
                {label}
              </label>
            ))}
          </div>
          {errors.role && <p className={styles.invalid} id="role-error" role="alert">{errors.role.message}</p>}
        </fieldset>
        <button type="submit" disabled={busy} className={styles.primary}>
          {isSubmitting ? "Creating account..." : "Create account"}
        </button>
      </form>
      <GoogleLogin getRole={() => roles.find(option => option.value === getValues("role"))?.value}
        busy={busy} setPending={setGooglePending} />
      {googlePending && <p className={styles.foot} role="status">Signing in with Google...</p>}
    </AuthPanel>
  );
}

export default function RegisterPage() {
  return <Suspense><RegisterForm /></Suspense>;
}
