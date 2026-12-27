// API istemcisi: aynı köken, /api/v1. Hata gövdesi K-40: {"error": {"code", "message", "job_id"}}.

const BASE = "/api/v1";

export class ApiFailure extends Error {
  constructor(status, code, message) {
    super(code);
    this.status = status;
    this.code = code;
    this.serverMessage = message;
  }
}

async function failure(response) {
  try {
    const body = await response.json();
    if (body && body.error && typeof body.error.code === "string") {
      return new ApiFailure(response.status, body.error.code, String(body.error.message ?? ""));
    }
  } catch {
    // gövde JSON değil
  }
  return new ApiFailure(response.status, "HTTP_" + response.status, "");
}

export async function getJson(path, params = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null) query.set(key, String(value));
  }
  const url = BASE + path + (query.size ? "?" + query.toString() : "");
  let response;
  try {
    response = await fetch(url, { headers: { Accept: "application/json" }, cache: "no-store" });
  } catch {
    throw new ApiFailure(0, "NETWORK", "");
  }
  if (!response.ok) throw await failure(response);
  return response.json();
}

/** Dosyayı multipart "file" alanıyla yükler (K-119); 202 {job_id, status}. */
export async function upload(file, name) {
  const form = new FormData();
  form.append("file", file, name);
  let response;
  try {
    response = await fetch(BASE + "/analyses", { method: "POST", body: form, cache: "no-store" });
  } catch {
    throw new ApiFailure(0, "NETWORK", "");
  }
  if (!response.ok) throw await failure(response);
  return response.json();
}

export function enc(value) {
  return encodeURIComponent(value);
}

/** İndirme adresleri (bağlantı olarak verilir, kendiliğinden indirilmez). */
export function reportUrl(jobId, format = "json", table = null) {
  const query = new URLSearchParams({ format });
  if (table) query.set("table", table);
  return `${BASE}/analyses/${enc(jobId)}/report?${query.toString()}`;
}
