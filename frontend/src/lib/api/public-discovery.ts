import type { CareerTrack } from "@/types/track.types";
import type { Course } from "@/types/course.types";

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

async function readPublic(path: string) {
  const base = process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";
  try {
    const response = await fetch(base.replace(/\/$/, "") + path, {
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(10000),
    });
    const json: unknown = await response.json().catch(() => null);
    return { status: response.status, body: record(json) ? json : null };
  } catch {
    return { status: 0, body: null };
  }
}

const unavailable = { kind: "unavailable" } as const;
function failure(status: number) {
  return status === 401 || status === 403 ? { kind: "restricted" } as const : unavailable;
}

export async function verifyCertificate(number: string) {
  if (!number || number === "." || number === "..") return unavailable;
  const { status, body } = await readPublic("/certificates/verify/" + encodeURIComponent(number) + "/");
  const decision = status === 200 && body?.success === true ? body.data
    : status === 404 && body?.success === false && body.data === null ? body.errors : null;
  if (!record(decision)) return failure(status);
  if (status === 404 && decision.valid === false && decision.certificate === null) {
    if (decision.outcome === "revoked") return { kind: "revoked" } as const;
    if (decision.outcome === "unknown") return { kind: "unknown" } as const;
  }
  const cert = decision.certificate;
  if (status !== 200 || decision.outcome !== "valid" || decision.valid !== true || !record(cert)
    || cert.cert_number !== number || typeof cert.student_name !== "string" || !cert.student_name.trim()
    || typeof cert.course_title !== "string" || !cert.course_title.trim()
    || typeof cert.issued_at !== "string" || !Number.isFinite(Date.parse(cert.issued_at))) return unavailable;
  return { kind: "valid", certificate: {
    cert_number: number, student_name: cert.student_name, course_title: cert.course_title, issued_at: cert.issued_at,
    demonstration:cert.demonstration===true,
    language:typeof cert.language === "string" ? cert.language : "",
    framework:typeof cert.scale === "string" ? cert.scale : "",
    level:typeof cert.level === "string" ? cert.level : "",
    issuer:typeof cert.institution === "string" ? cert.institution : "",
    category:typeof cert.category === "string" ? cert.category : "",
    scope:cert.demonstration===true?[cert.language,cert.scale,cert.level,cert.category,cert.institution].filter(v=>typeof v==="string" && v).join(" · "):"",
    skills:cert.demonstration===true&&Array.isArray(cert.skills)?cert.skills.filter(v=>typeof v==="string").join(", "):"",
    pdf_url: typeof cert.pdf_url === "string" && /^https?:\/\//i.test(cert.pdf_url) ? cert.pdf_url : null,
  }} as const;
}

function courseCard(value: unknown): value is Course {
  return record(value) && value.status === "published" && typeof value.id === "string"
    && typeof value.slug === "string" && typeof value.title === "string" && typeof value.short_description === "string"
    && typeof value.level === "string" && (typeof value.price === "string" || typeof value.price === "number");
}

export async function discoverCourses(filters: URLSearchParams) {
  const { status, body } = await readPublic("/courses/?" + filters);
  if (status !== 200 || body?.success !== true || !Array.isArray(body.data) || !body.data.every(courseCard)) return failure(status);
  return { kind: "available", courses: body.data } as const;
}

export async function discoverTracks() {
  const { status, body } = await readPublic("/tracks/");
  if (status !== 200 || body?.success !== true || !Array.isArray(body.data)
    || !body.data.every((row: unknown) => record(row) && typeof row.id === "string" && typeof row.title === "string" && typeof row.slug === "string" && ["tech","data_ai","design","business"].includes(String(row.category)))) return failure(status);
  return { kind: "available", tracks: body.data as CareerTrack[] } as const;
}

export async function discoverTrack(slug: string) {
  if (!/^[-\w]+$/.test(slug)) return {kind:"missing"} as const;
  const {status,body}=await readPublic("/tracks/"+encodeURIComponent(slug)+"/");
  if(status===404 && body?.success===false && body.data===null && record(body.errors)) return {kind:"missing"} as const;
  const item=body?.data;
  if(status!==200 || body?.success!==true || !record(item) || item.slug!==slug || typeof item.title!=="string" || typeof item.difficulty!=="string"
    || !Array.isArray(item.skills_acquired) || !Array.isArray(item.target_job_titles)
    || !Array.isArray(item.courses_by_stage) || !item.courses_by_stage.every(s=>record(s)&&Array.isArray(s.courses))) return failure(status);
  return {kind:"available",track:item as unknown as CareerTrack} as const;
}

export async function discoverCourse(slug: string) {
  if (!/^[-\w]+$/.test(slug)) return { kind: "missing" } as const;
  const { status, body } = await readPublic("/courses/" + encodeURIComponent(slug) + "/");
  if (status === 404 && body?.success === false && body.data === null && record(body.errors)
    && typeof body.errors.detail === "string") return { kind: "missing" } as const;
  const course = body?.data;
  if (status !== 200 || body?.success !== true || !courseCard(course) || course.slug !== slug
    || !Array.isArray(course.lessons) || !course.lessons.every(l => record(l) && typeof l.id === "string" && typeof l.title === "string")
    || !Array.isArray(course.what_you_learn) || !course.what_you_learn.every(x => typeof x === "string")) return failure(status);
  return { kind: "available", course } as const;
}
