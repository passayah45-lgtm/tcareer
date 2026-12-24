import api, { endSession, LOGIN_PATH, refreshAccessToken, signInOperation } from "./client";
import type { AuthResponse, User, UserRole } from "@/types/user.types";
import type { ApiResponse } from "@/types/api.types";

export type PublicRegistrationRole = Extract<UserRole, "student" | "instructor" | "mentor" | "recruiter">;

export interface RegisterPayload {
  email: string;
  password: string;
  password_confirm: string;
  full_name: string;
  role?: PublicRegistrationRole;
}

export interface LoginPayload {
  email: string;
  password: string;
  remember_me?: boolean;
}

export async function register(payload: RegisterPayload): Promise<AuthResponse> {
  return signInOperation(async () => (await api.post<ApiResponse<AuthResponse>>("/auth/register/", payload)).data.data);
}

export async function login(payload: LoginPayload): Promise<AuthResponse> {
  return signInOperation(async () => (await api.post<ApiResponse<AuthResponse>>(LOGIN_PATH, payload)).data.data);
}

export const logout = endSession;

export async function getMe(): Promise<User> {
  const res = await api.get<ApiResponse<User>>("/auth/me/");
  return res.data.data;
}

export type GoogleRole = Exclude<PublicRegistrationRole, "mentor">;
type GoogleResult = AuthResponse | { role_required: true };

export async function googleAuth(
  idToken: string, rememberMe = true, role?: GoogleRole
): Promise<GoogleResult> {
  return signInOperation(async () => (await api.post<ApiResponse<GoogleResult>>("/auth/google/", {
    id_token: idToken,
    remember_me: rememberMe,
    role,
  })).data.data);
}

export async function refreshToken(): Promise<{ access: string }> {
  return { access: await refreshAccessToken() };
}
