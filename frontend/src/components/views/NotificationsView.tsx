import React from "react";
import { Card, CardHeader, EmptyState } from "../ui";

export const NotificationsView: React.FC = () => {
  return (
    <Card>
      <CardHeader
        title="Bildirim Merkezi"
        subtitle="Sistem olay günlüğü, kapasite uyarıları ve okundu yönetimi"
      />
      <div className="mt-4">
        <EmptyState
          title="Bildirim Akışı Hazır"
          description="Olay kuralları motoru ve filtrelenebilir bildirim listesi Faz 12 kapsamında bu sekmede etkinleştirilecektir."
        />
      </div>
    </Card>
  );
};
