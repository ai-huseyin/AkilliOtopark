import type {
  BarrierControlResponse,
  DashboardStateOut,
  DemoModeResponse,
  SpotOverrideResponse,
} from "../types/telemetry";
import type {
  AnalyticsSummaryOut,
  AnalyticsTrendsOut,
  ExportDataset,
  ExportFormat,
  PredictionResponse,
  RetrainResponse,
  TrendRange,
} from "../types/analytics";
import type {
  MarkAllReadResponse,
  NotificationItem,
  NotificationLevel,
  NotificationListOut,
} from "../types/notifications";
import type { SpotCode } from "../types/roi";
import type {
  CameraSourceResponse,
  CameraSourceType,
  CameraValidateResponse,
  HardwareConfigureRequest,
  HardwareConfigureResponse,
  HardwarePortsOut,
  SettingsListOut,
  SystemSettingInput,
} from "../types/settings";

const TOKEN_STORAGE_KEY = "ai_park_api_token";
const DEFAULT_TIMEOUT_MS = 10_000;

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, message: string, detail?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail ?? message;
  }
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  return typeof configured === "string" ? configured.replace(/\/+$/, "") : "";
}

export function getApiToken(): string | null {
  try {
    const stored = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
    if (stored && stored.trim().length > 0) {
      return stored.trim();
    }
  } catch {
    // Ignore storage access errors in restricted contexts
  }

  const envToken = import.meta.env.VITE_API_TOKEN;
  if (typeof envToken === "string" && envToken.trim().length > 0) {
    return envToken.trim();
  }
  return null;
}

export function setApiToken(token: string): void {
  try {
    const clean = token.trim();
    if (clean) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, clean);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage access errors
  }
}

export function clearApiToken(): void {
  try {
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage access errors
  }
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  timeoutMs?: number;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, timeoutMs = DEFAULT_TIMEOUT_MS, headers, ...rest } = options;
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  const requestHeaders = new Headers(headers);
  if (body !== undefined && !requestHeaders.has("Content-Type")) {
    requestHeaders.set("Content-Type", "application/json");
  }

  const token = getApiToken();
  if (token && !requestHeaders.has("Authorization")) {
    requestHeaders.set("Authorization", `Bearer ${token}`);
  }

  const url = `${getApiBaseUrl()}${path}`;

  try {
    const response = await fetch(url, {
      ...rest,
      headers: requestHeaders,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const errJson = (await response.json()) as { detail?: string; message?: string };
        detail = errJson.detail || errJson.message || detail;
      } catch {
        // Response was not JSON
      }
      throw new ApiError(response.status, detail, detail);
    }

    if (response.status === 204) {
      return undefined as T;
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(408, "İstek zaman aşımına uğradı");
    }
    throw new ApiError(
      0,
      err instanceof Error ? err.message : "Sunucuya erişilemedi"
    );
  } finally {
    window.clearTimeout(timer);
  }
}

export const apiClient = {
  get: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "GET" }),

  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "POST", body }),

  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PUT", body }),

  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PATCH", body }),

  del: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "DELETE" }),

  getDashboardState: () => request<DashboardStateOut>("/api/dashboard/state"),

  toggleDemoMode: (enabled: boolean) =>
    request<DemoModeResponse>("/api/system/demo-mode", {
      method: "POST",
      body: { enabled },
    }),

  controlBarrier: (action: "open" | "close" | "auto") =>
    request<BarrierControlResponse>("/api/barrier/control", {
      method: "POST",
      body: { action },
    }),

  overrideSpot: (spotCode: SpotCode, isOccupied: boolean) =>
    request<SpotOverrideResponse>(`/api/spots/${spotCode}/override`, {
      method: "POST",
      body: { is_occupied: isOccupied },
    }),

  getAnalyticsSummary: () =>
    request<AnalyticsSummaryOut>("/api/analytics/summary"),

  getAnalyticsTrends: (range: TrendRange) =>
    request<AnalyticsTrendsOut>(`/api/analytics/trends?range=${range}`),

  getPrediction: () =>
    request<PredictionResponse>("/api/analytics/predict"),

  retrainModel: () =>
    request<RetrainResponse>("/api/analytics/predict/retrain", {
      method: "POST",
    }),

  getNotifications: (params?: {
    unreadOnly?: boolean;
    level?: NotificationLevel;
    limit?: number;
  }) => {
    const search = new URLSearchParams();
    if (params?.unreadOnly) {
      search.set("unread_only", "true");
    }
    if (params?.level) {
      search.set("level", params.level);
    }
    if (params?.limit != null) {
      search.set("limit", String(params.limit));
    }
    const qs = search.toString();
    return request<NotificationListOut>(
      `/api/notifications${qs ? `?${qs}` : ""}`
    );
  },

  markNotificationRead: (notificationId: number, isRead = true) =>
    request<NotificationItem>(`/api/notifications/${notificationId}/read`, {
      method: "PATCH",
      body: { is_read: isRead },
    }),

  markAllNotificationsRead: () =>
    request<MarkAllReadResponse>("/api/notifications/read-all", {
      method: "POST",
    }),

  getSettings: () => request<SettingsListOut>("/api/settings"),

  updateSettings: (settings: SystemSettingInput[]) =>
    request<SettingsListOut>("/api/settings", {
      method: "PUT",
      body: { settings },
    }),

  validateCameraSource: (sourceType: CameraSourceType, sourceUrl: string) =>
    request<CameraValidateResponse>("/api/camera/validate", {
      method: "POST",
      body: { source_type: sourceType, source_url: sourceUrl },
    }),

  switchCameraSource: (sourceType: CameraSourceType, sourceUrl: string) =>
    request<CameraSourceResponse>("/api/camera/source", {
      method: "POST",
      body: { source_type: sourceType, source_url: sourceUrl },
    }),

  getHardwarePorts: () => request<HardwarePortsOut>("/api/hardware/ports"),

  configureHardware: (payload: HardwareConfigureRequest) =>
    request<HardwareConfigureResponse>("/api/hardware/configure", {
      method: "POST",
      body: payload,
    }),

  downloadAnalyticsExport: async (params: {
    format: ExportFormat;
    dataset: ExportDataset;
    startDate?: string;
    endDate?: string;
    limit?: number;
  }): Promise<{ blob: Blob; filename: string }> => {
    const search = new URLSearchParams({
      format: params.format,
      dataset: params.dataset,
      limit: String(params.limit ?? 500),
    });
    if (params.startDate) {
      search.set("start_date", `${params.startDate}T00:00:00Z`);
    }
    if (params.endDate) {
      search.set("end_date", `${params.endDate}T23:59:59Z`);
    }

    const headers = new Headers();
    const token = getApiToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const url = `${getApiBaseUrl()}/api/analytics/export?${search.toString()}`;
    const response = await fetch(url, { method: "GET", headers });
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const errJson = (await response.json()) as { detail?: string };
        detail = errJson.detail || detail;
      } catch {
        // Ignore non-JSON error body
      }
      throw new ApiError(response.status, detail, detail);
    }

    const disposition = response.headers.get("Content-Disposition") ?? "";
    const match = disposition.match(/filename="([^"]+)"/);
    const fallbackName =
      params.dataset === "snapshots"
        ? `aipark-snapshots.${params.format}`
        : `aipark-analytics.${params.format}`;

    return {
      blob: await response.blob(),
      filename: match?.[1] ?? fallbackName,
    };
  },
};
