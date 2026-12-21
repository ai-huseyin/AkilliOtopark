import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Skeleton,
  useToast,
  type BadgeVariant,
} from "../components/ui";
import { apiClient } from "../services/apiClient";
import type {
  NotificationItem,
  NotificationLevel,
} from "../types/notifications";

type LevelFilter = "ALL" | NotificationLevel;

const LEVEL_FILTERS: { id: LevelFilter; label: string }[] = [
  { id: "ALL", label: "Tümü" },
  { id: "CRITICAL", label: "Kritik" },
  { id: "WARNING", label: "Uyarı" },
  { id: "INFO", label: "Bilgi" },
];

const LEVEL_META: Record<
  NotificationLevel,
  { label: string; variant: BadgeVariant }
> = {
  CRITICAL: { label: "Kritik", variant: "danger" },
  WARNING: { label: "Uyarı", variant: "warning" },
  INFO: { label: "Bilgi", variant: "info" },
};

const CATEGORY_LABELS: Record<string, string> = {
  capacity: "Kapasite",
  camera: "Kamera",
  barrier: "Bariyer",
  system: "Sistem",
  hardware: "Donanım",
};

function formatDateTime(iso: string): string {
  try {
    return new Intl.DateTimeFormat("tr-TR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

export interface NotificationsPageProps {
  lastNotification?: NotificationItem | null;
  onUnreadCountChange?: (count: number) => void;
}

export const NotificationsPage: React.FC<NotificationsPageProps> = ({
  lastNotification,
  onUnreadCountChange,
}) => {
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [levelFilter, setLevelFilter] = useState<LevelFilter>("ALL");
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [markingAll, setMarkingAll] = useState(false);
  const [pendingId, setPendingId] = useState<number | null>(null);

  const { showToast } = useToast();

  const syncUnreadCount = useCallback(
    (nextCount: number) => {
      const safe = Math.max(0, nextCount);
      setUnreadCount(safe);
      onUnreadCountChange?.(safe);
    },
    [onUnreadCountChange]
  );

  const fetchNotifications = useCallback(
    async (silent = false) => {
      if (!silent) {
        setLoading(true);
      }
      setError(null);
      try {
        const res = await apiClient.getNotifications({ limit: 100 });
        setItems(res.items);
        syncUnreadCount(res.unread_count);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Bildirimler yüklenemedi."
        );
      } finally {
        if (!silent) {
          setLoading(false);
        }
      }
    },
    [syncUnreadCount]
  );

  useEffect(() => {
    void fetchNotifications();
  }, [fetchNotifications]);

  // Prepend or refresh when a live WebSocket notification arrives
  useEffect(() => {
    if (!lastNotification) return;
    setItems((prev) => {
      if (prev.some((item) => item.id === lastNotification.id)) {
        return prev;
      }
      return [lastNotification, ...prev];
    });
  }, [lastNotification]);

  const handleToggleRead = useCallback(
    async (notification: NotificationItem) => {
      const nextReadState = !notification.is_read;
      setPendingId(notification.id);
      try {
        const updated = await apiClient.markNotificationRead(
          notification.id,
          nextReadState
        );
        setItems((prev) =>
          prev.map((item) => (item.id === updated.id ? updated : item))
        );
        syncUnreadCount(unreadCount + (nextReadState ? -1 : 1));
      } catch (err) {
        showToast(
          err instanceof Error
            ? err.message
            : "Bildirim durumu güncellenemedi.",
          "error",
          "İşlem Başarısız"
        );
      } finally {
        setPendingId(null);
      }
    },
    [showToast, syncUnreadCount, unreadCount]
  );

  const handleMarkAllRead = useCallback(async () => {
    if (unreadCount === 0) return;
    setMarkingAll(true);
    try {
      const res = await apiClient.markAllNotificationsRead();
      setItems((prev) => prev.map((item) => ({ ...item, is_read: true })));
      syncUnreadCount(0);
      showToast(
        `${res.updated} bildirim okundu olarak işaretlendi.`,
        "success",
        "Bildirimler"
      );
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Tüm bildirimler okundu işaretlenemedi.",
        "error",
        "İşlem Başarısız"
      );
    } finally {
      setMarkingAll(false);
    }
  }, [showToast, syncUnreadCount, unreadCount]);

  const filteredItems = useMemo(() => {
    return items.filter((item) => {
      if (levelFilter !== "ALL" && item.level !== levelFilter) {
        return false;
      }
      if (unreadOnly && item.is_read) {
        return false;
      }
      return true;
    });
  }, [items, levelFilter, unreadOnly]);

  const emptyStateText = useMemo(() => {
    if (items.length === 0) {
      return {
        title: "Henüz Bildirim Yok",
        description:
          "Kapasite doluluğu, kamera bağlantısı ve bariyer güvenlik olayları burada listelenecektir.",
      };
    }
    return {
      title: "Filtreye Uygun Bildirim Bulunamadı",
      description:
        "Seçili seviye veya okunmamış filtresine uyan kayıt yok. Filtreleri temizleyerek tüm bildirimleri görebilirsiniz.",
    };
  }, [items.length]);

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader
          title="Bildirim Merkezi"
          subtitle="Otomatik olay kuralları, sistem uyarıları ve okundu yönetimi"
          action={
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={unreadCount > 0 ? "danger" : "neutral"} dot={unreadCount > 0} pulse={unreadCount > 0}>
                {unreadCount} Okunmamış
              </Badge>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void fetchNotifications()}
                disabled={loading}
              >
                Yenile
              </Button>
              <Button
                variant="primary"
                size="sm"
                loading={markingAll}
                disabled={unreadCount === 0 || loading}
                onClick={() => void handleMarkAllRead()}
              >
                Tümünü Okundu İşaretle
              </Button>
            </div>
          }
        />

        {/* Filters toolbar */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#1F2937] pt-3">
          <div
            role="tablist"
            aria-label="Bildirim seviye filtreleri"
            className="flex flex-wrap items-center gap-1.5"
          >
            {LEVEL_FILTERS.map((filter) => {
              const active = levelFilter === filter.id;
              return (
                <button
                  key={filter.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setLevelFilter(filter.id)}
                  className={[
                    "min-h-[36px] rounded border px-3 py-1.5 text-xs font-medium transition-colors",
                    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#38BDF8]",
                    active
                      ? "border-[#38BDF8]/50 bg-[#38BDF8]/15 text-[#38BDF8]"
                      : "border-[#1F2937] bg-[#0B0F14] text-[#9CA3AF] hover:border-[#374151] hover:text-[#F3F4F6]",
                  ].join(" ")}
                >
                  {filter.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            role="switch"
            aria-checked={unreadOnly}
            onClick={() => setUnreadOnly((prev) => !prev)}
            className={[
              "inline-flex min-h-[36px] items-center gap-2 rounded border px-3 py-1.5 text-xs font-medium transition-colors",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#38BDF8]",
              unreadOnly
                ? "border-[#EF4444]/50 bg-[#EF4444]/15 text-[#EF4444]"
                : "border-[#1F2937] bg-[#0B0F14] text-[#9CA3AF] hover:border-[#374151] hover:text-[#F3F4F6]",
            ].join(" ")}
          >
            <span
              aria-hidden="true"
              className={[
                "h-2 w-2 rounded-full",
                unreadOnly ? "bg-[#EF4444]" : "bg-[#4B5563]",
              ].join(" ")}
            />
            Okunmamış
          </button>
        </div>

        {/* Content */}
        <div className="mt-4">
          {loading ? (
            <div className="space-y-2.5">
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </div>
          ) : error ? (
            <ErrorState
              title="Bildirimler Alınamadı"
              message={error}
              onRetry={() => void fetchNotifications()}
            />
          ) : filteredItems.length === 0 ? (
            <EmptyState
              title={emptyStateText.title}
              description={emptyStateText.description}
              actionLabel={
                (levelFilter !== "ALL" || unreadOnly) && items.length > 0
                  ? "Filtreleri Temizle"
                  : undefined
              }
              onAction={
                (levelFilter !== "ALL" || unreadOnly) && items.length > 0
                  ? () => {
                      setLevelFilter("ALL");
                      setUnreadOnly(false);
                    }
                  : undefined
              }
            />
          ) : (
            <ul className="space-y-2.5" aria-label="Bildirim listesi">
              {filteredItems.map((item) => {
                const meta = LEVEL_META[item.level] ?? LEVEL_META.INFO;
                const categoryLabel =
                  CATEGORY_LABELS[item.category] ?? item.category;
                const isPending = pendingId === item.id;

                return (
                  <li
                    key={item.id}
                    className={[
                      "flex flex-col justify-between gap-3 rounded-lg border p-3.5 transition-colors sm:flex-row sm:items-center",
                      item.is_read
                        ? "border-[#1F2937] bg-[#0B0F14]/70 opacity-80"
                        : "border-[#38BDF8]/30 bg-[#161E2E]",
                    ].join(" ")}
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        {!item.is_read && (
                          <span
                            aria-label="Okunmamış"
                            className="h-2 w-2 shrink-0 rounded-full bg-[#38BDF8]"
                          />
                        )}
                        <Badge variant={meta.variant}>{meta.label}</Badge>
                        <Badge variant="neutral">{categoryLabel}</Badge>
                        <span className="font-mono text-[11px] tabular-nums text-[#9CA3AF]">
                          {formatDateTime(item.created_at)}
                        </span>
                      </div>

                      <h3 className="text-sm font-semibold text-[#F3F4F6]">
                        {item.title}
                      </h3>
                      <p className="text-xs leading-relaxed text-[#9CA3AF]">
                        {item.message}
                      </p>
                    </div>

                    <div className="flex shrink-0 items-center justify-end gap-2">
                      <Button
                        variant={item.is_read ? "ghost" : "secondary"}
                        size="sm"
                        loading={isPending}
                        onClick={() => void handleToggleRead(item)}
                      >
                        {item.is_read ? "Okunmadı Yap" : "Okundu İşaretle"}
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </Card>
    </div>
  );
};
