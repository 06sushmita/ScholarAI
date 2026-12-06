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
  runDiscovery: async () => (await apiClient.post("/admin/discovery/run")).data,
  retry: async (id) => (await apiClient.post(`/admin/schemes/${id}/retry`)).data,
  review: async (id, note) => (await apiClient.post(`/admin/schemes/${id}/review`, { note })).data,
  users: () => get("/users"),
  setRole: async (userId, role) => (await apiClient.patch(`/users/${userId}/role`, { role })).data,
};
