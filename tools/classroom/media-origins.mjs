// The pilot guard accepts exact, preapproved browser origins only.
export function mediaOrigins(env) {
  if (env.TCAREER_FREE_PILOT === "1") {
    const origin = new URL(env.PILOT_ORIGIN);
    if (origin.protocol !== "https:" || origin.origin !== env.PILOT_ORIGIN ||
        !origin.hostname.includes(".") || origin.hostname.includes("*") ||
        env.TCAREER_WORKSPACE_REVIEW === "1" || env.TCAREER_ACADEMIC_REVIEW === "1") {
      throw Error("Expected exactly one HTTPS pilot origin");
    }
    return new Set([origin.origin]);
  }
  const origins = new Set(["http://localhost:3457"]);
  if (env.TCAREER_WORKSPACE_REVIEW === "1") origins.add("http://localhost:3467");
  if (env.TCAREER_ACADEMIC_REVIEW === "1") origins.add("http://localhost:3481");
  return origins;
}
