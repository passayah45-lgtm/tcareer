import api from "./client";

export interface LanguageProfile {
  current_level: string | null;
  target_level: string;
  goal: string;
  skills: string[];
  preferences: string[];
  schedule: string;
  timezone: string;
}

export interface LanguageDashboard {
  language: { code: string; name: string };
  profile: LanguageProfile | null;
  options: { levels: string[]; goals: string[]; skills: string[]; preferences: string[] };
}

const path = "/profiles/me/languages/en/";
export async function loadLanguage(): Promise<LanguageDashboard> {
  return (await api.get(path)).data.data;
}
export async function saveLanguage(profile: LanguageProfile): Promise<LanguageDashboard> {
  return (await api.put(path, profile)).data.data;
}
