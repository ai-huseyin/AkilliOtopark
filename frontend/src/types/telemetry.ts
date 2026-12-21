import type { NotificationItem } from "./notifications";
import type { SpotCode } from "./roi";

export type NavTabId = "dashboard" | "analytics" | "notifications" | "settings";

export type BarrierState = "OPEN" | "CLOSED" | "AUTO" | "ERROR";

export interface ParkingSpotOut {
  id: number;
  code: SpotCode;
  name: string;
  is_occupied: boolean;
  confidence: number;
  roi_polygon_json: string;
  last_changed_at: string | null;
  updated_at: string;
}

export interface DashboardStateOut {
  spots: ParkingSpotOut[];
  occupied_count: number;
  free_count: number;
  total_capacity: number;
  occupancy_rate: number;
  barrier_state: BarrierState;
  ultrasonic_cm: number | null;
  gate_trigger: boolean;
  hardware_mode: "serial" | "simulated";
  hardware_connected: boolean;
  lcd_line1: string;
  lcd_line2: string;
  led_green: boolean;
  led_red: boolean;
  fps: number;
  camera_source_type: string;
  camera_connected: boolean;
  demo_mode: boolean;
  unread_notifications?: number;
  timestamp: string;
}

export interface DemoModeResponse {
  demo_mode: boolean;
  camera_source_type: string;
  hardware_mode: "serial" | "simulated";
  message: string;
}

export interface BarrierControlResponse {
  accepted: boolean;
  action: "open" | "close" | "auto";
  barrier_state: BarrierState;
  free_count: number;
  message: string;
}

export interface SpotOverrideResponse {
  spot: ParkingSpotOut;
  free_count: number;
  occupied_count: number;
  message: string;
}

export type TelemetrySocketMessage =
  | { type: "telemetry"; data: DashboardStateOut }
  | { type: "notification"; data: NotificationItem }
  | { type: "pong" }
  | { type: "error"; detail?: string };
