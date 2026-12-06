export const formatMs = (ms) => (typeof ms === "number" && Number.isFinite(ms) ? `${Math.round(ms)} ms` : "—");

export const formatDateTime = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-IN", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
};

export const formatUptime = (seconds) => {
  if (typeof seconds !== "number") return "—";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return h ? `${h}h ${m}m` : `${m}m ${Math.floor(seconds % 60)}s`;
};

export const humanizeStatus = (status) => (status ? status.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()) : "Unknown");
