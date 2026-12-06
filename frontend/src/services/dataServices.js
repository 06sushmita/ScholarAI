import { apiClient } from "@/services/apiClient";

const get = async (url, params) => (await apiClient.get(url, { params })).data;

export const profileService = {
  get: () => get("/student/profile"),
  create: async (body) => (await apiClient.post("/student/profile", body)).data,
  update: async (body) => (await apiClient.put("/student/profile", body)).data,
};

export const schemeService = {
  list: (params) => get("/schemes", params),
  get: (id) => get(`/schemes/${id}`),
  sources: (id) => get(`/schemes/${id}/sources`),
};

export const adminService = {
  schemes: (params) => get("/admin/schemes", params),
  logs: () => get("/admin/discovery-logs"),
  status: () => get("/admin/extraction-status"),
  dashboard: () => get("/admin/extraction-dashboard"),
  retryFailed: async () => (await apiClient.post("/admin/discovery/retry-failed")).data,
  runDiscovery: async () => (await apiClient.post("/admin/discovery/run")).data,
  retry: async (id) => (await apiClient.post(`/admin/schemes/${id}/retry`)).data,
  review: async (id, note) => (await apiClient.post(`/admin/schemes/${id}/review`, { note })).data,
  users: () => get("/users"),
  processingStatus: () => get("/admin/content-processing/status"),
  processContent: async (id) => (await apiClient.post(`/admin/schemes/${id}/process-content`)).data,
  retryProcessing: async (id) => (await apiClient.post(`/admin/schemes/${id}/retry-processing`)).data,
  extractRules: async (id) => (await apiClient.post(`/admin/schemes/${id}/extract-rules`)).data,
  documents: (id) => get(`/admin/schemes/${id}/documents`, { include_pages: true }),
  extractedContent: (id) => get(`/admin/schemes/${id}/extracted-content`),
  ruleDrafts: (id) => get(`/admin/schemes/${id}/rule-drafts`),
  unmapped: (id, status = "all") => get(`/admin/schemes/${id}/unmapped-conditions`, { status }),
  setRole: async (userId, role) => (await apiClient.patch(`/users/${userId}/role`, { role })).data,
};
