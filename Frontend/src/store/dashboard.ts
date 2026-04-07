import { create } from "zustand";

interface TelemetrySnapshot {
  cpu: number;
  latency: number;
  error_rate: number;
  mrr: number;
  roes: number;
  ltv: number;
  cac: number;
  timestamp: string;
}

interface DashboardStore {
  telemetryHistory: TelemetrySnapshot[];
  addTelemetry: (snap: TelemetrySnapshot) => void;
  lastDecision: any | null;
  setLastDecision: (d: any) => void;
  lastExecution: any | null;
  setLastExecution: (e: any) => void;
  autonomousMode: boolean;
  setAutonomousMode: (v: boolean) => void;
}

export const useDashboardStore = create<DashboardStore>((set) => ({
  telemetryHistory: [],
  addTelemetry: (snap) =>
    set((s) => ({
      telemetryHistory: [...s.telemetryHistory.slice(-59), snap],
    })),
  lastDecision: null,
  setLastDecision: (d) => set({ lastDecision: d }),
  lastExecution: null,
  setLastExecution: (e) => set({ lastExecution: e }),
  autonomousMode: false,
  setAutonomousMode: (v) => set({ autonomousMode: v }),
}));
