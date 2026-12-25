import { Building2, GraduationCap, Presentation, UserRound } from "lucide-react";
import type { GoogleRole } from "@/lib/api/auth.api";
import styles from "./auth.module.css";

export const registrationRoles = [
  { value: "student", label: "Student", Icon: GraduationCap,
    description: "Learn new skills, study languages, enrol in courses and explore career opportunities." },
  { value: "instructor", label: "Instructor", Icon: Presentation,
    description: "Teach languages, publish courses, manage lessons and earn through teaching." },
  { value: "recruiter", label: "Organisation", Icon: Building2,
    description: "Publish job opportunities, recruit talent and manage recruitment activities." },
] as const satisfies readonly {
  value: GoogleRole; label: string; Icon: typeof GraduationCap; description: string;
}[];

export function RegistrationIcon({ role }: { role: typeof registrationRoles[number] }) {
  const { value, Icon } = role;
  return value === "instructor" ? (
    <span className={styles.teaching} aria-hidden="true"><UserRound /><Icon /></span>
  ) : <Icon aria-hidden="true" />;
}
