// サーバー(Flask)のAPIを呼ぶための小さなラッパー

async function request(method, url, body) {
  const workspace = document.body.dataset.workspaceId;
  if (workspace) {
    const separator = url.includes('?') ? '&' : '?';
    url += `${separator}workspace=${encodeURIComponent(workspace)}`;
  }
  const headers = {};
  if (body) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') {
    headers['X-CSRFToken'] = document.body.dataset.csrfToken;
  }
  const res = await fetch(url, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || res.statusText);
    err.status = res.status;
    throw err;
  }
  return data;
}

export const api = {
  get: (url) => request('GET', url),
  post: (url, body = {}) => request('POST', url, body),
  patch: (url, body) => request('PATCH', url, body),
  put: (url, body) => request('PUT', url, body),
  del: (url) => request('DELETE', url),
};
