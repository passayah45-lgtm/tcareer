import type {User} from "@/types/user.types";

// Mirrors the internal-session boundary for self-owned career operations.
// A reviewer profile neither confers nor removes another account's career access.
export function hasPersonalCareer(user: Pick<User,"role"> | null) {
  return !!user && user.role !== "internal";
}

export function personalCareerPath(path: string) {
  return /^\/(saved-jobs|applications|career-profile|resume|resumes|portfolio)(?:\/|$)/.test(path);
}
