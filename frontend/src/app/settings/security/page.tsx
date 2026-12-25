"use client";

import Image from "next/image";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ShieldCheck } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { FieldMark, RequiredFieldsKey } from "@/components/shared/FieldMark";
import { currentSession, getAccessToken, getAuthCsrfHeader, SESSION_EVENT, sessionGeneration } from "@/lib/api/client";
import { useAuthStore } from "@/stores/auth.store";

type DeviceStep = "register" | "prove" | "verify_recovery";
type Screen =
  | { step: "check" | "begin" | "recheck" | "waiting" | "sign_in" | "pending" | "verified_inactive" | "confirm_codes" | "closed" }
  | { step: DeviceStep; backup: boolean; options: unknown }
  | { step: "totp"; qr?: string }
  | { step: "codes"; codes: string[] };

const messages = {
  check: "Check whether this session can set up additional sign-in methods.",
  begin: "Confirm your password. You will need two different passkeys, Google Authenticator and a safe place for your recovery codes.",
  register: "Save a passkey and confirm it on your device.",
  prove: "Verify the passkey you just saved.",
  totp: "Scan the QR code in Google Authenticator. Never share it or send a screenshot.",
  codes: "Write down all eight recovery codes offline. Each code can be used once. They will not be shown again.",
  confirm_codes: "Enter one saved code to confirm your copy. Mark it used after confirmation.",
  waiting: "Your recovery check is on hold for 48 hours after confirmation. Sign in again after that period. MFA is not active.",
  sign_in: "Sign out and start a new session before checking recovery.",
  recheck: "Confirm your password to start the recovery check. Have your backup passkey and a different unused recovery code ready.",
  verify_recovery: "Enter a different unused recovery code and confirm with your backup passkey.",
  pending: "An earlier attempt is still pending. Return to the original tab or wait for the challenge to expire before checking again.",
  verified_inactive: "Recovery verified. MFA is not active. Your access has not changed.",
  closed: "This setup session has ended. Reload to check your status.",
};

function supported() {
  return window.top === window && ["https://tcareerjobs.com", "https://www.tcareerjobs.com"].includes(location.origin)
    && typeof PublicKeyCredential !== "undefined" && !!PublicKeyCredential.parseCreationOptionsFromJSON
    && !!PublicKeyCredential.parseRequestOptionsFromJSON && !!PublicKeyCredential.prototype.toJSON;
}

async function passkey(screen: Extract<Screen, { step: DeviceStep }>, signal: AbortSignal) {
  const credential = screen.step === "register"
    ? await navigator.credentials.create({ signal, publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(
      screen.options as PublicKeyCredentialCreationOptionsJSON) })
    : await navigator.credentials.get({ signal, publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(
      screen.options as PublicKeyCredentialRequestOptionsJSON) });
  if (!(credential instanceof PublicKeyCredential)) throw new Error();
  return credential.toJSON();
}

function nextScreen(previous: Screen, result: unknown): Screen {
  if (result === "begin" || result === "pending" || result === "sign_in" || result === "recheck"
      || result === "waiting" || result === "verified_inactive") return { step: result };
  if (result === "next_code") return { step: "totp" };
  if (result && typeof result === "object") {
    if ("qr_png" in result && typeof result.qr_png === "string") return { step: "totp", qr: result.qr_png };
    if ("recovery_codes" in result && Array.isArray(result.recovery_codes) && result.recovery_codes.length === 8
        && result.recovery_codes.every((c, i) => typeof c === "string" && c.startsWith(i + "-") && /^[0-7]-[0-9a-f]{32}$/.test(c))) {
      return { step: "codes", codes: result.recovery_codes };
    }
    if ("publicKey" in result) {
      const options = result.publicKey;
      if (previous.step === "begin" || previous.step === "prove") {
        return { step: "register", options, backup: previous.step === "prove" };
      }
      if (previous.step === "register") return { step: "prove", options, backup: previous.backup };
      if (previous.step === "recheck") return { step: "verify_recovery", options, backup: true };
    }
  }
  throw new Error();
}

function Enrollment() {
  const [screen, setScreen] = useState<Screen>({ step: "check" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [generation] = useState(sessionGeneration);
  const pending = useRef<AbortController | null>(null);
  const form = useRef<HTMLFormElement>(null);

  useEffect(() => {
    function close() {
      pending.current?.abort();
      form.current?.reset();
      setScreen({ step: "closed" });
      setBusy(false);
      setError("");
    }
    function changed(e: StorageEvent) { if (e.key === SESSION_EVENT || !e.key) close(); }
    const timer = window.setTimeout(close, 15 * 60 * 1000);
    window.addEventListener("pagehide", close);
    window.addEventListener("storage", changed);
    return () => {
      pending.current?.abort();
      clearTimeout(timer);
      window.removeEventListener("pagehide", close);
      window.removeEventListener("storage", changed);
    };
  }, []);

  const { step } = screen;
  const password = step === "begin" || step === "recheck";
  const code = step === "totp" || step === "confirm_codes" || step === "verify_recovery";
  const final = ["closed", "waiting", "sign_in", "verified_inactive"].includes(step);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current || final) return;
    if (step === "codes") { setScreen({ step: "confirm_codes" }); return; }
    const controller = new AbortController();
    pending.current = controller;
    const { signal } = controller;
    setBusy(true);
    setError("");
    try {
      const token = getAccessToken();
      if (!supported() || !token || !currentSession(generation)) throw new Error();
      const action = step === "check" || step === "pending" ? "status" : step;
      const body: Record<string, unknown> = { action };
      if (password || code) body[password ? "password" : "code"] = new FormData(event.currentTarget).get("value");
      event.currentTarget.reset();
      if ("options" in screen) body.response = await passkey(screen, signal);
      if (signal.aborted || !currentSession(generation)) return;
      // Never refresh and replay a credential-bearing request.
      const reply = await fetch("/api/v1/auth/me/security-enrollment/", {
        method: "POST", cache: "no-store", credentials: "same-origin", mode: "same-origin",
        redirect: "error", referrerPolicy: "no-referrer", signal,
        headers: { Authorization: "Bearer " + token, "Content-Type": "application/json", ...getAuthCsrfHeader() },
        body: JSON.stringify(body),
      });
      if (!reply.ok) throw new Error();
      const { result } = await reply.json();
      if (!signal.aborted && currentSession(generation)) setScreen(nextScreen(screen, result));
    } catch {
      if (!signal.aborted) {
        setError(step === "check" ? "Setup is unavailable for this session or browser."
          : "Verification did not finish. Check your status before trying again.");
        if (step !== "totp" && step !== "confirm_codes") setScreen({ step: "check" });
      }
    } finally {
      pending.current = null;
      setBusy(false);
    }
  }

  return (
    <form ref={form} onSubmit={submit} autoComplete="off" className="mt-5 space-y-5" aria-busy={busy}>
      <p role="status">
        {"options" in screen && <strong className="block">{screen.backup ? "Backup passkey" : "Primary passkey"}</strong>}
        {screen.step === "totp" && !screen.qr ? "Wait for the next six-digit code, then enter it." : messages[step]}
      </p>
      {screen.step === "totp" && screen.qr &&
        <Image unoptimized className="mx-auto" alt="Private T-Career authenticator setup" width={240} height={240}
          src={"data:image/png;base64," + screen.qr} />}
      {screen.step === "codes" && <ul className="space-y-2 break-all font-mono text-sm" translate="no">
        {screen.codes.map((value, i) => <li key={i}>{value}</li>)}
      </ul>}
      {(password || code) && <RequiredFieldsKey />}
      {(password || code) && <label key={step} className="block font-medium">
        {password ? "Current password" : step === "totp" ? "Authenticator code" : "Recovery code"}<FieldMark required />
        <input required name="value" type="password" autoComplete={password ? "current-password" : "off"}
          inputMode={step === "totp" ? "numeric" : "text"} spellCheck={false}
          pattern={step === "totp" ? "[0-9]{6}" : code ? "[0-7]-[0-9a-f]{32}" : undefined}
          maxLength={password ? 1024 : step === "totp" ? 6 : 34}
          className="mt-2 block min-h-11 w-full rounded-md border border-slate-400 bg-transparent px-3" />
      </label>}
      {error && <p role="alert" className="text-red-700 dark:text-red-300">{error}</p>}
      {!final && <button disabled={busy} className="min-h-11 rounded-md bg-[#07367a] px-5 font-semibold text-white disabled:opacity-60">
        {busy ? "Checking..." : step === "codes" ? "Hide codes and confirm" : step === "register" ? "Save passkey"
          : step === "check" || step === "pending" ? "Check status" : "Verify"}
      </button>}
    </form>
  );
}

export default function SecuritySettingsPage() {
  const { user, isLoading, isAuthenticated } = useAuthStore();
  return (
    <>
      <Navbar />
      <main className="mx-auto max-w-xl px-5 py-10 text-slate-900 dark:text-slate-100">
        <h1 className="flex items-center gap-3 border-b-2 border-amber-500 pb-4 text-2xl font-bold">
          <ShieldCheck aria-hidden /> Administrator security
        </h1>
        {isLoading ? <p role="status">Checking session...</p> :
          isAuthenticated && user?.role === "super_admin" ? <Enrollment key={user.id} /> :
            <p className="mt-5">Setup is unavailable for this account.</p>}
      </main>
    </>
  );
}
