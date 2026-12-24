"use client";

import { isAxiosError } from "axios";
import { useRouter, useSearchParams } from "next/navigation";
import { googleAuth, type GoogleRole } from "@/lib/api/auth.api";
import { currentSession, sessionGeneration } from "@/lib/api/client";
import { GoogleRoleDialog } from "./GoogleRoleDialog";
import { getPostAuthRedirect } from "@/lib/auth/role-redirects";
import { landing } from "@/lib/auth/workspaces";
import { useAuthStore } from "@/stores/auth.store";
import Script from "next/script";
import { useEffect, useRef, useState } from "react";
import styles from "../auth.module.css";

const clientId = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID?.trim();
const locale = "en";
const configured = clientId && /^\d+-[a-z0-9_-]+\.apps\.googleusercontent\.com$/i.test(clientId);

type Identity = {
  initialize(options: { client_id: string; ux_mode: "popup"; callback: (response: { credential?: string; state?: string }) => void }): void;
  renderButton(element: HTMLElement, options: {
    type: "standard"; size: "large"; theme: "outline"; text: "continue_with"; locale: string; width: number; state: string;
  }): void;
};

// Next may switch auth pages without reloading Google's document-wide client.
let initialized: Identity | undefined;
const buttons = new Map<string, (token?: string) => void>();

export function GoogleLogin({ busy, setPending, registration, remember }: {
  busy: boolean;
  setPending: (value: boolean) => void;
  registration?: boolean;
  remember?: () => boolean;
}) {
  const router = useRouter();
  const next = useSearchParams().get("next");
  const [error, setError] = useState("");
  const inFlight = useRef(false);
  const [choosing, setChoosing] = useState(false);
  // Never put a provider credential in the URL, browser storage or rendered form.
  const pending = useRef<{ token: string; rememberMe: boolean; generation: number } | null>(null);

  function cancelChoice() {
    pending.current = null;
    setChoosing(false);
    setError("");
  }

  function onCredential(credential?: string) {
    if (pending.current || busy || inFlight.current) return;
    if (!credential) return setError("Google did not complete sign-in. Please try again.");
    void authenticate({ token: credential, rememberMe: remember?.() ?? false, generation: sessionGeneration() });
  }

  async function authenticate(identity: NonNullable<typeof pending.current>, role?: GoogleRole) {
    if (busy || inFlight.current) return;
    if (!currentSession(identity.generation)) {
      cancelChoice();
      setError("Your session changed. Please sign in again.");
      return;
    }
    inFlight.current = true;
    setPending(true);
    setError("");
    try {
      const switching = Boolean(useAuthStore.getState().user);
      const data = await googleAuth(identity.token, identity.rememberMe, role);
      if ("role_required" in data) {
        pending.current = identity;
        setChoosing(true);
        return;
      }
      cancelChoice();
      useAuthStore.getState().setAuth(data.user, data.access);
      const destination = data.created
        ? data.user.role === "student" ? "/onboarding" : getPostAuthRedirect(data.user)
        : await landing(data.user, next);
      if (useAuthStore.getState().user?.id !== data.user.id) return;
      if (switching) window.location.replace(destination);
      else router.replace(destination);
    } catch (err) {
      const status = isAxiosError(err) ? err.response?.status : undefined;
      if (status === 400 || status === 401) cancelChoice();
      setError(status === 429 ? "Too many attempts. Please wait before signing in again."
        : "Google sign-in could not be completed. Try again or sign in with email and verify your address.");
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }

  const mount = useRef<HTMLDivElement>(null);
  const handler = useRef(onCredential);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [rendered, setRendered] = useState(false);

  // Keep the callback current without reinitializing Google's button on form edits.
  useEffect(() => { handler.current = onCredential; });

  useEffect(() => {
    const element = mount.current;
    if (!element || !clientId || !ready) return;
    const sdk = (window as Window & { google?: { accounts?: { id?: Identity } } }).google?.accounts?.id;
    if (!sdk) return;
    if (initialized !== sdk) {
      sdk.initialize({ client_id: clientId, ux_mode: "popup", callback: ({ credential, state }) => {
        if (state) buttons.get(state)?.(credential);
      } });
      initialized = sdk;
    }
    const state = crypto.randomUUID();
    buttons.set(state, token => handler.current(token));
    let previous = 0;
    const observer = new ResizeObserver(() => {
      const width = Math.min(400, element.clientWidth);
      if (!width || previous === width) return;
      previous = width;
      element.replaceChildren();
      sdk.renderButton(element, { type: "standard", size: "large", theme: "outline", text: "continue_with", locale, width, state });
      setRendered(element.childElementCount > 0);
    });
    observer.observe(element);
    return () => { buttons.delete(state); observer.disconnect(); element.replaceChildren(); };
  }, [ready]);

  if (!configured || failed) return null;
  return (
    <>
      <Script src={`https://accounts.google.com/gsi/client?hl=${locale}`} onReady={() => setReady(true)}
        onError={() => setFailed(true)} />
      {registration && rendered && <p className={styles.separator}>or</p>}
      <div className={styles.google} ref={mount} inert={busy} />
      {choosing ? (
        <GoogleRoleDialog busy={busy} error={error} onCancel={cancelChoice}
          onContinue={role => { if (pending.current) void authenticate(pending.current, role); }} />
      ) : error && <p className={styles.alert} role="alert">{error}</p>}
      {!registration && rendered && <p className={styles.separator}>or sign in with email</p>}
    </>
  );
}
