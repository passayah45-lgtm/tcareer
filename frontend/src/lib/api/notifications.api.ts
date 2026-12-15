import api from "./client";

function unwrap<T>(payload: { data?: T } | T): T {
  if (payload && typeof payload === "object" && "data" in payload) {
    return (payload as { data: T }).data;
  }
  return payload as T;
}

export interface Notification {
  context_name: string;
  unavailable: boolean;
  id: string;
  notification_type: string;
  category: string;
  title: string;
  body: string;
  action_url: string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationsResponse {
  unread_by_context: Record<string,number>;
  has_next: boolean;
  unread_count: number;
  notifications: Notification[];
}

export async function getNotifications(context = "all", page = 1, signal?: AbortSignal): Promise<NotificationsResponse> {
  const res = await api.get("/notifications/", {params:{context,page},signal});
  return unwrap<NotificationsResponse>(res.data);
}

export async function markRead(notificationId: string, context = "all") {
  const res = await api.post(`/notifications/${notificationId}/read/`, {}, {params:{context}});
  return unwrap<{action_url:string}>(res.data).action_url;
}

export async function markAllRead(context = "all"): Promise<void> {
  await api.post("/notifications/read-all/", {}, {params:{context}});
}

export interface NotificationPreference {
  category: string;
  category_display: string;
  in_app_enabled: boolean;
  email_enabled: boolean;
}

export interface EmailDeliveryHistory {
  id: string;
  category: string;
  category_display: string;
  subject: string;
  status: string;
  created_at: string;
  sent_at: string | null;
  failed_at: string | null;
  message?: { body: string; action_url: "/instructor/language-teaching" | "/language-learning/lessons" | "/instructor/language-teaching/lessons" } | null;
}

export async function getNotificationPreferences(): Promise<{
  preferences: NotificationPreference[];
  suppressed_categories: string[];
}> {
  const res = await api.get("/notifications/preferences/");
  return unwrap<{ preferences: NotificationPreference[]; suppressed_categories: string[] }>(res.data);
}

export async function updateNotificationPreferences(preferences: Partial<NotificationPreference>[]): Promise<{
  preferences: NotificationPreference[];
}> {
  const res = await api.patch("/notifications/preferences/", { preferences });
  return unwrap<{ preferences: NotificationPreference[] }>(res.data);
}

export async function getEmailDeliveryHistory(): Promise<{ deliveries: EmailDeliveryHistory[] }> {
  const res = await api.get("/notifications/delivery-history/");
  return unwrap<{ deliveries: EmailDeliveryHistory[] }>(res.data);
}

export async function unsubscribeCategory(category: string): Promise<void> {
  await api.post("/notifications/unsubscribe/", { category });
}

export async function resubscribeCategory(category: string): Promise<void> {
  await api.post("/notifications/resubscribe/", { category });
}
