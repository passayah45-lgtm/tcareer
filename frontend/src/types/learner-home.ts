import type { StudentDashboard } from "./student-career.types";

export interface CourseSummary {
  id: string; course__title: string; course__slug: string; status: "active" | "completed";
  total_lessons: number; completed_lessons: number; percentage: number;
  next: { id: string; title: string } | null;
}
export interface AgendaItem {
  id: string; kind: "interview" | "lesson" | "homework";
  at: string; end?: string | null; zone: string; href: string; title: string;
  subtitle?: string; live?: boolean; on_demand?: boolean; synthetic?: boolean;
}
type Progress = { title: string; progress_percentage: number };
type Mode = "disabled" | "simulation" | "available" | "unavailable";
type Credit = {
  source: "package" | "cycle"; teacher: string; language: string; valid_until: string; zone: string;
  balance: Record<"available" | "reserved" | "restricted" | "consumed" | "allocated", number>;
};
export interface LearnerHome extends Pick<StudentDashboard, "profile_completion" | "resume_completion" |
  "portfolio_completion" | "skills_summary" | "certificates_earned" | "applications_submitted" | "student_analytics"> {
  skills_total: number; resume_source: "managed" | "original" | "none"; resume_id: string | null;
  resume_title: string; resume_count: number; has_original: boolean;
  career_goals: StudentDashboard["career_goals"] & {public_profile: boolean};
  recent_recruiter_activity: {id: string; name: string; occurred_at: string}[];
  ai_usage_summary: {resume: Mode; portfolio: Mode; tutor: Mode; ai_tutor_used: number};
  courses: {active: number; completed: number; page: number; items: CourseSummary[]};
  schedule: {now: string; zone: string; totals: Record<AgendaItem["kind"],number>; events: AgendaItem[]};
  languages: {code:string; name:string; current:string; target:string; goal:string}[];
  english: {
    suggested:string|null; placement_id:string|null; measured:string[]; unmeasured:string[];
    pathways:{id:string; title:string; goal_match:boolean}[];
    priorities:string[]; timezone:string; week_start:string; active_days:number; first_completions:number;
    reviews:number; submitted:number; by_skill:Record<string,number>; verified_seconds:number|null;
    curriculum:null | {unavailable:true} | {
      unavailable:false; title:string; edition:number; total:number; finished:number; blocked:boolean; newer:boolean;
      next:{id:string;title:string;module:string;href:string|null}|null;
    };
  } | null;
  practice: {id:string; resource__title:string} | null;
  vocabulary_due:number;
  tasks: {homework:{new:number; in_progress:number; history:number}; feedback:{new:number; previous:number}};
  credits: {synthetic:true; active:number; agreements:number; packages:number; items:Credit[]} | null;
  tracks: {track__title:string; track__slug:string}[];
  awards: {course__title:string; issued_at:string}[];
  development: {goal:Progress | null; roadmap:(Progress & {next_step:string|null}) | null; priority_skills:string[];
    courses:{id:string; title:string; slug:string}[]};
  applications: {id:string; job_title:string; company_name:string; stage:string; stage_display:string}[];
  saved_jobs: {id:string; job_id:string; title:string; company_name:string; available:boolean}[];
  recommended_jobs: {id:string; title:string; company_name:string; recommendation_reasons:string[]; applied:boolean}[];
}
