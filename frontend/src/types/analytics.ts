export type TrendRange = "1h" | "today" | "7d";
export type ExportDataset = "logs" | "snapshots";
export type ExportFormat = "csv" | "json";
export type DensityLevel = "DÜŞÜK" | "ORTA" | "YÜKSEK";
export type ModelMode = "cold_start" | "trained";

export interface SpotSummaryOut {
  spot_code: string;
  is_occupied: boolean;
  total_events: number;
  enter_events: number;
  avg_duration_seconds: number | null;
}

export interface AnalyticsSummaryOut {
  total_events: number;
  enter_events: number;
  exit_events: number;
  avg_duration_seconds: number | null;
  current_occupied: number;
  current_free: number;
  occupancy_rate: number;
  snapshot_count: number;
  spots: SpotSummaryOut[];
}

export interface TrendPointOut {
  timestamp: string;
  label: string;
  occupied_count: number;
  free_count: number;
  occupancy_rate: number;
}

export interface AnalyticsTrendsOut {
  range: TrendRange;
  points: TrendPointOut[];
  total_snapshots: number;
  has_data: boolean;
}

export interface ConfidenceIntervalOut {
  low_count: number;
  high_count: number;
  low_percent: number;
  high_percent: number;
}

export interface HorizonPredictionOut {
  horizon_hours: number;
  target_timestamp: string;
  predicted_occupied_count: number;
  predicted_occupied_float: number;
  occupancy_percent: number;
  confidence_interval: ConfidenceIntervalOut;
  density_level: DensityLevel;
}

export interface PredictionResponse {
  generated_at: string;
  model_mode: ModelMode;
  sample_count: number;
  cached: boolean;
  inference_ms: number;
  predictions: HorizonPredictionOut[];
}

export interface RetrainResponse {
  status: "ok";
  model_mode: ModelMode;
  sample_count: number;
  retrained_at: string;
  train_mae: number;
}
