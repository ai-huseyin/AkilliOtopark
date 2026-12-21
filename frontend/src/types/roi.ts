export type SpotCode = "P1" | "P2" | "P3" | "P4";

export const PARKING_SLOTS: readonly SpotCode[] = ["P1", "P2", "P3", "P4"];

export type NormalizedPoint = [number, number];

export type ROIMap = Record<SpotCode, NormalizedPoint[]>;

export interface FrameResolution {
  width: number;
  height: number;
}

export interface ROIStateResponse {
  rois: ROIMap;
  resolution: FrameResolution;
  version: number;
}

export interface ROIUpdateRequest {
  rois: ROIMap;
}
