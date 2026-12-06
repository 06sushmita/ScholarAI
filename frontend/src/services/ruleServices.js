import { apiClient } from "@/services/apiClient";

const get = async (url, params) => (await apiClient.get(url, { params })).data;
const post = async (url, body = {}) => (await apiClient.post(url, body)).data;
const clean = (o) => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v !== "" && v !== null && v !== undefined && v !== "all"));

export const ruleService = {
  list: (filters) => get("/admin/rules", clean(filters)),
  facets: () => get("/admin/rules/facets"),
  detail: (id) => get(`/admin/rules/${id}`),
  importAllDrafts: () => post("/admin/rules/import-all-drafts"),
  importDrafts: (schemeId) => post(`/admin/schemes/${schemeId}/rules/import-drafts`),
  verifyScheme: (schemeId) => post(`/admin/schemes/${schemeId}/rules/verify`),
  reconcile: (schemeId) => post(`/admin/schemes/${schemeId}/rules/reconcile-versions`),
  verify: (id) => post(`/admin/rules/${id}/verify`),
  approve: (id, body) => post(`/admin/rules/${id}/approve`, body),
  reject: (id, note) => post(`/admin/rules/${id}/reject`, { note }),
  requestCorrection: (id, note) => post(`/admin/rules/${id}/request-correction`, { note }),
  closeCorrection: (id, note) => post(`/admin/rules/${id}/close-correction`, { note }),
  manualReview: (id, note) => post(`/admin/rules/${id}/manual-review`, { note }),
  edit: (id, body) => post(`/admin/rules/${id}/edit`, body),
  activate: (id, note) => post(`/admin/rules/${id}/activate`, note ? { note } : {}),
  deactivate: (id, note) => post(`/admin/rules/${id}/deactivate`, { note }),
  conflicts: (status = "open") => get("/admin/rule-conflicts", { status }),
  resolveConflict: (id, body) => post(`/admin/rule-conflicts/${id}/resolve`, body),
};

export const eligibilityService = {
  attributes: () => get("/admin/eligibility/attributes"),
  profiles: () => get("/admin/eligibility/profiles"),
  createProfile: (body) => post("/admin/eligibility/profiles", body),
  updateProfile: async (id, body) => (await apiClient.put(`/admin/eligibility/profiles/${id}`, body)).data,
  archiveProfile: async (id) => (await apiClient.delete(`/admin/eligibility/profiles/${id}`)).data,
  evaluate: (body) => post("/admin/eligibility/evaluate", body),
  evaluations: () => get("/admin/eligibility/evaluations"),
  evaluation: (id) => get(`/admin/eligibility/evaluations/${id}`),
  reproduce: (id) => post(`/admin/eligibility/evaluations/${id}/reproduce`),
};

export const userEligibilityService = {
  attributes: () => get("/eligibility/attributes"),
  check: (body) => post("/eligibility/check", body),
};
