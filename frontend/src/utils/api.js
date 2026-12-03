const apiOrigin = (import.meta.env?.VITE_API_ORIGIN ?? "").trim().replace(/\/+$/, "");

export function apiUrl(path) {
  if (!path?.startsWith("/api/")) return path;
  return apiOrigin + path;
}

export function apiFetch(path, options) {
  return fetch(apiUrl(path), options);
}