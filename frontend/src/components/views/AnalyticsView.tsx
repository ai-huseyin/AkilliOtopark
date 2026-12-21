import React from "react";
import { Card, CardHeader, EmptyState } from "../ui";

export const AnalyticsView: React.FC = () => {
  return (
    <Card>
      <CardHeader
        title="Grafikler & ML Yoğunluk Tahmini"
        subtitle="Saatlik doluluk trendleri, 1-2 saatlik tahmin ve CSV/JSON dışa aktarma"
      />
      <div className="mt-4">
        <EmptyState
          title="Analitik Modülü Hazırlanıyor"
          description="Doluluk grafikleri, ML tahmin eğrileri ve dışa aktarma kontrolleri Faz 11 kapsamında bu görünümde yer alacaktır."
        />
      </div>
    </Card>
  );
};
