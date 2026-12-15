import { ShieldCheck, GraduationCap } from "lucide-react";
import { verifyCertificate } from "@/lib/api/public-discovery";
import { DiscoveryNotice } from "@/components/shared/DiscoveryNotice";
import { CopyCredential } from "@/components/shared/CopyCredential";

export default async function VerifyPage({params}:{params:Promise<{certNumber:string}>}) {
  const {certNumber} = await params;
  const result = await verifyCertificate(certNumber);
  const cert = result.kind === "valid" ? result.certificate : null;
  const fields = cert ? [
    ["Recipient", cert.student_name],
    ...(cert.demonstration ? [["Learning language",cert.language],["Proficiency framework",cert.framework],
      ["Assessed level",cert.level],["Assessed skills",cert.skills],["Communication context",cert.category],
      ["Issuing institution",cert.issuer]] : []),
    ["Issue date",new Intl.DateTimeFormat("en",{dateStyle:"long",timeZone:"UTC"}).format(new Date(cert.issued_at))],
  ].filter(([,value])=>value) : [];
  return <main className="mx-auto max-w-3xl px-5 py-10">
    <header className="rounded-t-lg border-b-4 border-amber-400 bg-[#142f59] text-white px-6 py-6">
      <div className="flex gap-2 items-center font-semibold"><GraduationCap aria-hidden/>T-Career</div>
      <h1 className="text-2xl font-semibold mt-3">Certificate verification</h1>
      {certNumber.startsWith("LQA-") && <p className="text-sm mt-1 text-amber-100">Local demonstration only · Not accredited</p>}
    </header>
    {cert ? <section className="border border-t-0 rounded-b-lg p-6 space-y-5">
      <p className="flex items-center gap-2 font-semibold text-green-800 dark:text-green-300">
        <ShieldCheck aria-hidden/>{cert.demonstration?"Valid demonstration record":"Certificate Valid"}</p>
      <h2 className="text-2xl font-serif break-words" dir="auto">{cert.course_title}</h2>
      <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-4 border-y py-4">
        {fields.map(([label,value])=><div key={label}><dt className="text-sm text-muted-foreground">{label}</dt>
          <dd className="font-medium break-words" dir="auto">{value}</dd></div>)}
      </dl>
      <div><h3 className="text-sm text-muted-foreground">Certificate identifier</h3><CopyCredential number={cert.cert_number}/></div>
      {cert.demonstration && <p className="text-sm">This record covers only the assessed skills listed above. It is not a professional licence.</p>}
      {cert.pdf_url && <a className="btn-base btn-secondary" href={cert.pdf_url} target="_blank" rel="noopener noreferrer">Download PDF certificate</a>}
    </section> : <DiscoveryNotice restricted={result.kind==="restricted"}
      message={result.kind==="revoked"?"This certificate has been revoked.":result.kind==="unknown"?"No certificate was found with that number.":"We can't verify this certificate right now. Please try again later."}
      retry={result.kind==="unavailable"?"/verify/"+encodeURIComponent(certNumber):undefined}
      back="/verify" label="Check another certificate"/>}
  </main>;
}
