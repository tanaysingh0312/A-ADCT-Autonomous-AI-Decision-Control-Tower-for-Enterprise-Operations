import { useQuery, useMutation } from "@tanstack/react-query";
import {
  telemetryApi,
  anomalyApi,
  opsApi,
  riskApi,
  costApi,
  criticApi,
  orchestratorApi,
  executionApi,
  auditApi,
} from "@/lib/api";

// Telemetry
export const useTelemetry = (interval = 3000) =>
  useQuery({
    queryKey: ["telemetry"],
    queryFn: () => telemetryApi.get("/v1/telemetry/state").then((r) => r.data),
    refetchInterval: interval,
    retry: 1,
  });

// Anomaly
export const useAnomalyStatus = (interval = 3000) =>
  useQuery({
    queryKey: ["anomaly-status"],
    queryFn: () => anomalyApi.get("/v1/anomaly/status").then((r) => r.data),
    refetchInterval: interval,
    retry: 1,
  });

// Agents
export const useOpsAnalyze = () =>
  useMutation({
    mutationFn: (data?: any) =>
      opsApi.post("/v1/ops/analyze", data).then((r) => r.data),
  });

export const useRiskEvaluate = () =>
  useMutation({
    mutationFn: (data?: any) =>
      riskApi.post("/v1/risk/evaluate", data).then((r) => r.data),
  });

export const useCostEvaluate = () =>
  useMutation({
    mutationFn: (data?: any) =>
      costApi.post("/v1/cost/evaluate", data).then((r) => r.data),
  });

export const useCriticValidate = () =>
  useMutation({
    mutationFn: (data?: any) =>
      criticApi.post("/v1/critic/validate", data).then((r) => r.data),
  });

// Orchestrator
export const useOrchestrateDecide = () =>
  useMutation({
    mutationFn: (data?: any) =>
      orchestratorApi.post("/v1/orchestrate/decide", data).then((r) => r.data),
  });

// Execution
export const useExecuteAction = () =>
  useMutation({
    mutationFn: (data?: any) =>
      executionApi.post("/v1/execute/action", data).then((r) => r.data),
  });

export const useHumanAction = () =>
  useMutation({
    mutationFn: (data: { decision: any; action_type: "approve" | "reject" | "override"; reason?: string }) =>
      executionApi.post("/v1/execute/human-action", data).then((r) => r.data),
  });

// Audit
export const useAuditLogs = (interval = 2500, filters?: { service?: string; status?: string }) =>
  useQuery({
    queryKey: ["audit-logs", filters],
    queryFn: () => {
      const params = new URLSearchParams();
      if (filters?.service && filters.service !== "all") params.set("service", filters.service);
      if (filters?.status && filters.status !== "all") params.set("status", filters.status);
      const q = params.toString();
      return auditApi.get(`/v1/audit/query${q ? `?${q}` : ""}`).then((r) => r.data);
    },
    refetchInterval: interval,
    retry: 1,
  });

export const useAuditStats = () =>
  useQuery({
    queryKey: ["audit-stats"],
    queryFn: () => auditApi.get("/v1/audit/stats").then((r) => r.data),
    refetchInterval: 4000,
    retry: 1,
  });

export const useAuditVerify = () =>
  useQuery({
    queryKey: ["audit-verify"],
    queryFn: () => auditApi.get("/v1/audit/verify").then((r) => r.data),
    refetchInterval: 8000,
    retry: 1,
  });

// Interactive Demo Simulation
export const useInjectAnomaly = () =>
  useMutation({
    mutationFn: (data: { scenario: string; target_service?: string }) =>
      telemetryApi.post("/v1/telemetry/inject-anomaly", data).then((r) => r.data),
  });

export const useResetTelemetry = () =>
  useMutation({
    mutationFn: () =>
      telemetryApi.post("/v1/telemetry/reset").then((r) => r.data),
  });
