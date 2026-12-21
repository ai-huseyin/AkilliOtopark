export type NotificationLevel = "INFO" | "WARNING" | "CRITICAL";

export interface NotificationItem {
  id: number;
  level: NotificationLevel;
  category: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationListOut {
  items: NotificationItem[];
  unread_count: number;
  total: number;
}

export interface MarkAllReadResponse {
  updated: number;
}
