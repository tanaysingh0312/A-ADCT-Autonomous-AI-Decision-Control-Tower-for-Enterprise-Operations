import axios, { AxiosInstance } from "axios";

function createClient(port: number): AxiosInstance {
  const isCustomHost = typeof window !== "undefined" && 
    window.location.hostname !== "localhost" && 
    window.location.hostname !== "127.0.0.1";
  // In cloud deployments or remote domains, use Nginx reverse proxy (relative root); locally use direct port
  const baseURL = isCustomHost ? "" : `http://${typeof window !== "undefined" ? window.location.hostname : "127.0.0.1"}:${port}`;
  const client = axios.create({
    baseURL,
    timeout: 90000,
    headers: { "Content-Type": "application/json" },
  });
  client.interceptors.response.use(
    (r) => r,
    (err) => {
      let msg = err.response?.data?.detail || err.response?.data?.message || err.message || "Service unavailable";
      if (typeof msg !== 'string') {
        msg = JSON.stringify(msg);
      }
      return Promise.reject(new Error(msg));
    }
  );
  return client;
}

export const telemetryApi = createClient(8001);
export const anomalyApi = createClient(8002);
export const opsApi = createClient(8003);
export const riskApi = createClient(8004);
export const costApi = createClient(8005);
export const criticApi = createClient(8006);
export const orchestratorApi = createClient(8007);
export const executionApi = createClient(8008);
export const auditApi = createClient(8009);
