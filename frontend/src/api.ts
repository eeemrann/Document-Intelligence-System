import type {Document, Page, UploadResponse} from './types';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || body.title || response.statusText);
  return body as T;
}

export const api = {
  health: () => request<{status: string; checks: Record<string, string>}>('/api/v1/health/ready'),
  list: (query: string, status: string) => request<Page>(`/api/v1/documents?query=${encodeURIComponent(query)}&status=${encodeURIComponent(status)}&limit=100`),
  detail: (id: string) => request<Document>(`/api/v1/documents/${id}`),
  upload: (files: File[], onProgress: (value: number) => void) => new Promise<UploadResponse>((resolve, reject) => {
    const form = new FormData(); files.forEach(file => form.append('files', file)); const xhr = new XMLHttpRequest();
    xhr.upload.onprogress = event => event.lengthComputable && onProgress(Math.round(event.loaded / event.total * 100));
    xhr.onload = () => {try {const body = JSON.parse(xhr.responseText); if (xhr.status >= 300) throw new Error(body.detail || body.title); resolve(body);} catch (error) {reject(error);}};
    xhr.onerror = () => reject(new Error('Upload failed')); xhr.open('POST', '/api/v1/documents'); xhr.send(form);
  }),
  correct: (id: string, changes: Record<string, unknown>) => request<Document>(`/api/v1/documents/${id}/corrections`, {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({changes, reason: 'Reviewed in workspace'})}),
  reprocess: (id: string) => request(`/api/v1/documents/${id}/reprocess`, {method: 'POST'}),
};
