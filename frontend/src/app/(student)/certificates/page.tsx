"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { Navbar } from "@/components/layout/Navbar";
import {friendlyError} from "@/lib/api/friendly-error";
import api from "@/lib/api/client";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import {LanguageAwards} from "@/components/english/LanguageAwards";

interface Certificate {
  cert_number: string; course_title: string;
  pdf_url: string; verify_url: string; issued_at: string;
}

export default function CertificatesPage() {
  const directory = useWorkspaceDirectory();
  const [certificates, setCertificates] = useState<Certificate[]>([]);
  const [loading, setLoading] = useState(true);

  const [error, setError] = useState<ReturnType<typeof friendlyError> | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    api.get("/certificates/")
      .then((res) => {
        if (res.data?.success !== true || !Array.isArray(res.data.data)) throw new Error();
        if (active) setCertificates(res.data.data);
      })
      .catch((cause: unknown) => { if (active) setError(friendlyError(cause)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [attempt]);

  return (
    <>
      <Navbar />
      <main className="max-w-4xl mx-auto px-4 py-8">
        <h1 className="text-2xl font-bold mb-6">My Certificates</h1>
        {!directory.isError && directory.data?.navigation.certification && <LanguageAwards/>}
        <h2 className="text-xl font-semibold mb-4">Course completion</h2>
        {loading ? (
          <div className="space-y-3">{[...Array(3)].map((_, i) => <div key={i} className="h-24 bg-muted rounded-xl animate-pulse" />)}</div>
        ) : error ? (
          <section role="status" className="space-y-3">
            <p>{error.message}</p>
            {error.retryable && <button className="btn-base btn-primary" onClick={() => {
              setLoading(true);
              setError(null);
              setAttempt(n => n + 1);
            }}>Try again</button>}
          </section>
        ) : certificates.length === 0 ? (
          <div className="border rounded-xl p-12 text-center text-muted-foreground">
            <div className="text-4xl mb-3">🏅</div>
            <p className="mb-3">No course completion certificates yet.</p>
            <p className="text-sm mb-4">Course certificates recognize completion, not language proficiency.</p>
            <Link href="/courses" className="text-sm bg-primary text-primary-foreground px-4 py-2 rounded-lg hover:bg-primary/90 transition-colors">Browse courses</Link>
          </div>
        ) : (
          <div className="space-y-4">
            {certificates.map((cert) => (
              <div key={cert.cert_number} className="border rounded-xl p-5 bg-card flex items-center gap-4">
                <div className="w-12 h-12 bg-primary/10 rounded-xl flex items-center justify-center text-2xl flex-shrink-0">🏅</div>
                <div className="flex-1 min-w-0">
                  <h3 className="font-medium truncate">{cert.course_title}</h3>
                  <p className="text-xs text-muted-foreground font-mono mt-0.5">{cert.cert_number}</p>
                  <p className="text-xs text-muted-foreground mt-0.5">Issued {new Date(cert.issued_at).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" })}</p>
                </div>
                <div className="flex gap-2 flex-shrink-0">
                  <Link href={`/verify/${cert.cert_number}`} className="text-xs border rounded-lg px-3 py-1.5 hover:bg-muted transition-colors">Verify</Link>
                  {cert.pdf_url && <a href={cert.pdf_url} target="_blank" rel="noopener noreferrer" className="text-xs bg-primary text-primary-foreground rounded-lg px-3 py-1.5 hover:bg-primary/90 transition-colors">Download</a>}
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </>
  );
}
