import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient, getApiBaseUrl, getApiToken } from "../services/apiClient";
import type { NotificationItem } from "../types/notifications";
import type { DashboardStateOut, TelemetrySocketMessage } from "../types/telemetry";

export type WsConnectionStatus = "connecting" | "connected" | "disconnected" | "error";

export interface UseTelemetrySocketOptions {
  onNotification?: (notification: NotificationItem) => void;
}

export interface UseTelemetrySocketResult {
  telemetry: DashboardStateOut | null;
  wsStatus: WsConnectionStatus;
  lastUpdated: string | null;
  error: string | null;
  reconnect: () => void;
  refreshNow: () => Promise<void>;
}

const MIN_RECONNECT_MS = 1000;
const MAX_RECONNECT_MS = 15000;
const HEARTBEAT_MS = 25000;
const FALLBACK_POLL_MS = 5000;

function buildWsUrl(): string {
  const base = getApiBaseUrl();
  let wsBase: string;
  if (base.startsWith("http://")) {
    wsBase = `ws://${base.slice("http://".length)}`;
  } else if (base.startsWith("https://")) {
    wsBase = `wss://${base.slice("https://".length)}`;
  } else {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    wsBase = `${proto}//${window.location.host}`;
  }

  const token = getApiToken();
  const query = token ? `?token=${encodeURIComponent(token)}` : "";
  return `${wsBase}/ws/telemetry${query}`;
}

export function useTelemetrySocket(
  options?: UseTelemetrySocketOptions
): UseTelemetrySocketResult {
  const [telemetry, setTelemetry] = useState<DashboardStateOut | null>(null);
  const [wsStatus, setWsStatus] = useState<WsConnectionStatus>("connecting");
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const onNotificationRef = useRef(options?.onNotification);
  useEffect(() => {
    onNotificationRef.current = options?.onNotification;
  }, [options?.onNotification]);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const heartbeatTimerRef = useRef<number | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const retryDelayRef = useRef<number>(MIN_RECONNECT_MS);
  const unmountedRef = useRef<boolean>(false);
  const lastTimestampRef = useRef<string>("");

  const applyTelemetry = useCallback((next: DashboardStateOut) => {
    // Selective update: skip identical timestamped payloads to avoid redundant renders
    if (next.timestamp && next.timestamp === lastTimestampRef.current) {
      return;
    }
    lastTimestampRef.current = next.timestamp;
    setTelemetry(next);
    setLastUpdated(next.timestamp || new Date().toISOString());
    setError(null);
  }, []);

  const refreshNow = useCallback(async () => {
    try {
      const state = await apiClient.getDashboardState();
      if (!unmountedRef.current) {
        applyTelemetry(state);
      }
    } catch (err) {
      if (!unmountedRef.current) {
        setError(err instanceof Error ? err.message : "Telemetri alınamadı");
      }
    }
  }, [applyTelemetry]);

  const clearTimers = useCallback(() => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (heartbeatTimerRef.current !== null) {
      window.clearInterval(heartbeatTimerRef.current);
      heartbeatTimerRef.current = null;
    }
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const startFallbackPolling = useCallback(() => {
    if (pollTimerRef.current !== null) return;
    void refreshNow();
    pollTimerRef.current = window.setInterval(() => {
      void refreshNow();
    }, FALLBACK_POLL_MS);
  }, [refreshNow]);

  const stopFallbackPolling = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const connect = useCallback(() => {
    if (unmountedRef.current) return;

    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    setWsStatus("connecting");
    const ws = new WebSocket(buildWsUrl());
    wsRef.current = ws;

    ws.onopen = () => {
      if (unmountedRef.current) return;
      retryDelayRef.current = MIN_RECONNECT_MS;
      setWsStatus("connected");
      setError(null);
      stopFallbackPolling();

      if (heartbeatTimerRef.current !== null) {
        window.clearInterval(heartbeatTimerRef.current);
      }
      heartbeatTimerRef.current = window.setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send("ping");
        }
      }, HEARTBEAT_MS);
    };

    ws.onmessage = (event: MessageEvent<string>) => {
      if (unmountedRef.current) return;
      try {
        const msg = JSON.parse(event.data) as TelemetrySocketMessage;
        if (msg.type === "telemetry" && msg.data) {
          applyTelemetry(msg.data);
        } else if (msg.type === "notification" && msg.data) {
          onNotificationRef.current?.(msg.data);
        }
      } catch {
        // Ignore malformed non-JSON frames
      }
    };

    ws.onerror = () => {
      if (unmountedRef.current) return;
      setWsStatus("error");
    };

    ws.onclose = () => {
      if (unmountedRef.current) return;
      if (heartbeatTimerRef.current !== null) {
        window.clearInterval(heartbeatTimerRef.current);
        heartbeatTimerRef.current = null;
      }
      setWsStatus("disconnected");
      startFallbackPolling();

      const delay = retryDelayRef.current;
      retryDelayRef.current = Math.min(MAX_RECONNECT_MS, delay * 2);
      reconnectTimerRef.current = window.setTimeout(() => {
        connect();
      }, delay);
    };
  }, [applyTelemetry, startFallbackPolling, stopFallbackPolling]);

  const reconnect = useCallback(() => {
    clearTimers();
    retryDelayRef.current = MIN_RECONNECT_MS;
    connect();
  }, [clearTimers, connect]);

  useEffect(() => {
    unmountedRef.current = false;
    void refreshNow();
    connect();

    return () => {
      unmountedRef.current = true;
      clearTimers();
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [clearTimers, connect, refreshNow]);

  return {
    telemetry,
    wsStatus,
    lastUpdated,
    error,
    reconnect,
    refreshNow,
  };
}
