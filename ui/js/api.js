export class ApiError extends Error {
  constructor(message, code, payload, status) {
    super(message);
    this.code = code || "error";
    this.payload = payload || {};
    this.status = status || 400;
  }
}

async function request(path, { method = "GET", body, headers } = {}) {
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  const response = await fetch(path, {
    method,
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    headers: isForm ? headers : { "Content-Type": "application/json", ...(headers || {}) },
  });
  const type = response.headers.get("content-type") || "";
  if (!response.ok) {
    let payload = {};
    try {
      payload = await response.json();
    } catch {
      payload = {};
    }
    throw new ApiError(payload.detail || "Não foi possível concluir a operação.", payload.code, payload, response.status);
  }
  if (type.includes("application/json")) return response.json();
  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") || "";
  const match = disposition.match(/filename="?([^"]+)"?/);
  return { blob, filename: match ? match[1] : "arquivo" };
}

export const api = {
  get: (path) => request(path),
  post: (path, body = {}) => request(path, { method: "POST", body }),
  put: (path, body = {}) => request(path, { method: "PUT", body }),
  patch: (path, body = {}) => request(path, { method: "PATCH", body }),
  del: (path) => request(path, { method: "DELETE" }),
  upload: (path, form) => request(path, { method: "POST", body: form }),
  download: (path) => request(path),
};

export function saveFile(download) {
  const url = URL.createObjectURL(download.blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = download.filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
