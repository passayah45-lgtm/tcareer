"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";


import { useState, Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { messages } from "@/lib/api/friendly-error";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, X } from "lucide-react";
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
  const [showPassword, setShowPassword] = useState(false);
  const nextPath = searchParams.get("next");
  const registerHref = nextPath ? `/register?next=${encodeURIComponent(nextPath)}` : "/register";

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
  });

  async function onSubmit(values: LoginFormValues) {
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
    <div className="min-h-screen flex items-center justify-center px-4 bg-gradient-to-br from-primary/5 via-background to-background">
      <div className="w-full max-w-sm">

        {/* Logo */}
        <div className="text-center mb-8">
          <Link href="/" className="inline-block text-xl font-bold text-primary mb-6 hover:opacity-80 transition-opacity">
            T-Career
          </Link>
          <h1 className="text-2xl font-bold tracking-tight">Welcome back</h1>
          <p className="text-sm text-muted-foreground mt-1.5">
            Sign in to continue learning
          </p>
        </div>

        {/* Card */}
        <div className="bg-card border border-border rounded-xl p-6 shadow-sm">

          {!serverError && searchParams.get("reason") === "session-ended" && <p role="status" className="mb-4">{messages[401]}</p>}
          {serverError && (
            <div className="mb-5 flex items-start gap-3 p-3 rounded-lg bg-destructive/10 border border-destructive/20 text-destructive text-sm">
              <svg className="w-4 h-4 flex-shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
              </svg>
              <span role="alert">{serverError}</span>
              <button type="button" aria-label="Dismiss sign-in error" onClick={() => setServerError("")}
                className="ml-auto shrink-0 rounded p-1 focus-visible:outline-2"><X size={16} aria-hidden="true" /></button>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} onChange={() => setServerError("")} className="space-y-4"><RequiredFieldsKey/>
            <div className="space-y-1.5">
              <label htmlFor="login-email" className="block text-sm font-medium"><span>Email<FieldMark required={true}/></span></label>
              <input aria-required={true}
                {...register("email")}
                id="login-email" aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? "login-email-error" : undefined}
                type="email"
                placeholder="you@example.com"
                autoComplete="email"
                className={`w-full h-10 px-3 text-sm rounded-lg border bg-background text-foreground placeholder:text-muted-foreground transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-ring focus:border-transparent ${errors.email ? "border-destructive" : "border-input"}`}
              />
              {errors.email && (
                <p id="login-email-error" role="alert" className="text-xs text-destructive">{errors.email.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label htmlFor="login-password" className="block text-sm font-medium"><span>Password<FieldMark required={true}/></span></label>
                <Link href="/forgot-password" className="text-xs text-primary hover:text-primary-600 transition-colors">
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <input aria-required={true}
                  {...register("password")}
                  id="login-password" aria-invalid={Boolean(errors.password)} aria-describedby={errors.password ? "login-password-error" : undefined}
                  type={showPassword ? "text" : "password"}
                  placeholder="Enter your password"
                  autoComplete="current-password"
                  className={`w-full h-10 pl-3 pr-11 text-sm rounded-lg border bg-background text-foreground placeholder:text-muted-foreground transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-ring focus:border-transparent ${errors.password ? "border-destructive" : "border-input"}`}
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  onClick={() => setShowPassword((current) => !current)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 inline-flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground hover:text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <Eye className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>
              {errors.password && (
                <p id="login-password-error" role="alert" className="text-xs text-destructive">{errors.password.message}</p>
              )}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full h-10 flex items-center justify-center gap-2 bg-primary text-primary-foreground rounded-lg text-sm font-medium hover:bg-primary-600 active:bg-primary-700 disabled:opacity-50 disabled:pointer-events-none transition-colors duration-150 mt-2"
            >
              {isSubmitting ? (
                <>
                  <svg className="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                  </svg>
                  Signing in...
                </>
              ) : (
                "Sign in"
              )}
            </button>
          </form>
        </div>

        <p className="text-center text-sm text-muted-foreground mt-5">
          No account yet?{" "}
          <Link href={registerHref} className="text-primary hover:text-primary-600 font-medium transition-colors">
            Create one free
          </Link>
        </p>
      </div>
    </div>
  );
}

export default function LoginPage() { return <Suspense><LoginForm /></Suspense>; }
