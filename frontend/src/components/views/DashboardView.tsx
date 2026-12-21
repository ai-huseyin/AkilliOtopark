import React from "react";
import { DashboardPage } from "../../pages/DashboardPage";
import type { DashboardStateOut } from "../../types/telemetry";

export interface DashboardViewProps {
  telemetry: DashboardStateOut | null;
  onOpenRoi: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  telemetry,
  onOpenRoi,
}) => {
  return <DashboardPage telemetry={telemetry} onOpenRoi={onOpenRoi} />;
};
