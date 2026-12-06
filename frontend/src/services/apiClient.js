import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

export const apiClient = axios.create({
  baseURL: `${BACKEND_URL}/api`,
  timeout: 20000,
  headers: { "Content-Type": "application/json" },
});

// Turns any axios error into { httpStatus, message, data } for UI states.
export const normalizeError = (error) => {
  if (error?.response) {
    const data = error.response.data;
    const message = data?.error?.message || data?.error || `Request failed (${error.response.status})`;
    return { httpStatus: error.response.status, message: String(message), data };
  }
  if (error?.code === "ECONNABORTED") {
    return { httpStatus: null, message: "The server took too long to respond.", data: null };
  }
  return { httpStatus: null, message: "Cannot reach the server. Check your connection.", data: null };
};
