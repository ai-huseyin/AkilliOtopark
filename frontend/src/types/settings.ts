export type CameraSourceType = "ip_webcam" | "rtsp" | "usb" | "demo";
export type HardwareMode = "serial" | "simulated";
export type UiDensity = "comfortable" | "compact";

export interface CameraSourceResponse {
  source_type: string;
  connected: boolean;
  resolution: string;
  target_fps: number;
}

export interface CameraValidateResponse {
  valid: boolean;
  source_type: string;
  normalized_target: string;
  message: string;
}

export interface SerialPortOut {
  device: string;
  description: string;
  hwid: string;
}

export interface HardwarePortsOut {
  ports: SerialPortOut[];
  current_port: string | null;
  current_baudrate: number;
  mode: HardwareMode;
  connected: boolean;
  ultrasonic_threshold_cm: number;
  buzzer_enabled: boolean;
}

export interface HardwareConfigureRequest {
  mode: HardwareMode;
  port: string;
  baudrate: number;
  ultrasonic_threshold_cm: number;
  buzzer_enabled: boolean;
}

export interface HardwareConfigureResponse {
  mode: HardwareMode;
  connected: boolean;
  port: string | null;
  baudrate: number;
  ultrasonic_threshold_cm: number;
  buzzer_enabled: boolean;
  message: string;
}

export type SettingValueType = "string" | "int" | "float" | "bool" | "json";

export interface SystemSettingItem {
  key: string;
  value: string;
  value_type: SettingValueType;
  updated_at: string;
}

export interface SystemSettingInput {
  key: string;
  value: string;
  value_type: SettingValueType;
}

export interface SettingsListOut {
  items: SystemSettingItem[];
}
