"use client";
import Image from "next/image";
import { Brand } from "@/components/shared/Brand";
import { AuthField } from "../AuthFields";
import { GoogleLogin } from "./GoogleLogin";
import styles from "../auth.module.css";
import { useState, Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { messages } from "@/lib/api/friendly-error";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft, X } from "lucide-react";
import { isAxiosError } from "axios";
import { login } from "@/lib/api/auth.api";
import { useAuthStore } from "@/stores/auth.store";
import { landing } from "@/lib/auth/workspaces";
import { loginSchema, type LoginFormValues } from "@/lib/validations/auth.schema";

function LoginForm() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { setAuth } = useAuthStore();
  const [serverError, setServerError] = useState("");
  const [googlePending, setGooglePending] = useState(false);
  const nextPath = searchParams.get("next");
  const registerHref = nextPath ? `/register?next=${encodeURIComponent(nextPath)}` : "/register";

  const {
    register, getValues,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    defaultValues: { remember_me: false },
    resolver: zodResolver(loginSchema),
  });

  const busy = googlePending || isSubmitting;
  async function signIn(values: LoginFormValues) {
    if (googlePending) return;
    setServerError("");
    try {
      const switchingSession = Boolean(useAuthStore.getState().user);
      const data = await login(values);
      setAuth(data.user, data.access);
      const destination = await landing(data.user, searchParams.get("next"));
      if(useAuthStore.getState().user?.id!==data.user.id)return;
      // A fresh login already has an access token. A document reload would start
      // a redundant cookie rotation that a second navigation can interrupt.
      if (switchingSession) window.location.replace(destination);
      else router.replace(destination);
    } catch (err: unknown) {
      const status = isAxiosError(err) ? err.response?.status : undefined;
      if (status === 401 || status === 400) setServerError("Unable to sign in. Check your email and password and try again.");
      else if (status === 429) setServerError("Too many sign-in attempts. Please wait before trying again.");
      else if (isAxiosError(err) && !err.response) setServerError("Could not reach T-Career. Check your connection and try again.");
      else setServerError("Sign-in is unavailable right now. Please try again shortly.");
    }
  }

  return (
    <div className={styles.canvas}>
      <div className={styles.login}>
        <Link href="/" className={styles.brand}><Brand /></Link>
        <div className={styles.intro}>
          <div className={styles.photo}>
            <Image src="/brand/learning.png" alt="Two students learning together at a laptop"
              width={1672} height={941} unoptimized loading="eager" />
          </div>
          <h2>Learn today. Build tomorrow.</h2>
          <p>Develop your skills, learn languages and connect with career opportunities.</p>
          <Link href="/" className={styles.back} aria-label="Back to home" title="Back to home"><ArrowLeft /></Link>
        </div>
        <section className={styles.signIn} aria-labelledby="login-title">
          <h1 id="login-title">Welcome back</h1>
          <p>Sign in to your T-Career account.</p>
          <GoogleLogin remember={() => !!getValues("remember_me")} busy={busy} setPending={setGooglePending} />
          {!serverError && searchParams.get("reason") === "session-ended" && <p role="status">{messages[401]}</p>}
          {serverError && (
            <div className={styles.alert}>
              <span role="alert">{serverError}</span>
              <button type="button" aria-label="Dismiss sign-in error" title="Dismiss sign-in error"
                onClick={() => setServerError("")}><X size={18} aria-hidden="true" /></button>
            </div>
          )}
          <form noValidate aria-busy={busy} onChange={() => setServerError("")}
            onSubmit={handleSubmit(signIn)}>
            <AuthField label="Email address" error={errors.email?.message} showKey
              input={{ ...register("email"), id: "login-email", type: "email", placeholder: "you@example.com", autoComplete: "email" }} />
            <AuthField label="Password" error={errors.password?.message}
              input={{ ...register("password"), id: "login-password", type: "password", placeholder: "Enter your password", autoComplete: "current-password" }} />
            <div className={styles.options}>
              <label><input type="checkbox" {...register("remember_me")} />Remember me</label>
              <Link href="/forgot-password">Forgot password?</Link>
            </div>
            <button type="submit" className={styles.primary} disabled={busy}>
              {busy ? "Signing in..." : "Sign in"}
            </button>
          </form>
          <p className={styles.foot}>New to T-Career? <Link href={registerHref}>Create an account</Link></p>
        </section>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return <Suspense><LoginForm /></Suspense>;
}
