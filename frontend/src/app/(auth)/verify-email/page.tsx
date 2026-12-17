"use client";

import { useEffect, useState, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { CircleCheck, CircleX, LoaderCircle } from "lucide-react";
import { AuthPanel } from "../AuthFields";
import styles from "../auth.module.css";
import Link from "next/link";
import api from "@/lib/api/client";

function VerifyEmailForm() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!token) return;

    api.post("/auth/verify-email/", { token })
      .then((res) => {
        setStatus("success");
        setMessage(res.data?.data?.detail || res.data?.detail || "Your email address has been verified.");
      })
      .catch((err) => {
        setStatus("error");
        setMessage(
          err?.response?.data?.detail ||
          "This verification link is invalid or has expired."
        );
      });
  }, [token]);

  if (!token) {
    return (
      <VerificationShell
        status="error"
        message="Invalid verification link."
      />
    );
  }

  return <VerificationShell status={status} message={message} />;
}

function VerificationShell({
  status,
  message,
}: {
  status: "loading" | "success" | "error";
  message: string;
}) {
  const success = status === "success";
  const loading = status === "loading";
  return (
    <AuthPanel title={loading ? "Verify email" : success ? "Email verified" : "Verification failed"}
      footer={success ? <Link href="/dashboard">Go to dashboard</Link> : undefined}>
      <div className={styles.notice} role={status === "error" ? "alert" : "status"}>
        {loading ? <LoaderCircle className="motion-safe:animate-spin" aria-hidden="true" />
          : success ? <CircleCheck aria-hidden="true" /> : <CircleX aria-hidden="true" />}
        <p>{loading ? "Verifying your email..." : message}</p>
      </div>
    </AuthPanel>
  );
}

export default function VerifyEmailPage() { return <Suspense><VerifyEmailForm /></Suspense>; }
