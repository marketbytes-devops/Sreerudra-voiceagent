const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK !== 'false';

let memoryToken: string | null = null;

export function setAuthToken(token: string | null) {
  memoryToken = token;
  if (typeof window !== 'undefined') {
    if (token) {
      window.sessionStorage.setItem('sr_access_token', token);
    } else {
      window.sessionStorage.removeItem('sr_access_token');
    }
  }
}

export function getAuthToken(): string | null {
  if (memoryToken) return memoryToken;
  if (typeof window !== 'undefined') {
    return window.sessionStorage.getItem('sr_access_token');
  }
  return null;
}

export class ApiClientError extends Error {
  code: string;
  status: number;
  details: unknown;

  constructor(status: number, code: string, message: string, details: unknown = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getAuthToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  });

  if (!res.ok) {
    let payload: { code?: string; message?: string; details?: unknown } = {};
    try {
      payload = await res.json();
    } catch {
      payload = {};
    }
    throw new ApiClientError(
      res.status,
      payload.code || 'HTTP_ERROR',
      payload.message || `Request failed (${res.status})`,
      payload.details ?? null
    );
  }

  return res.json() as Promise<T>;
}

export interface ApiLoginResponse {
  mfa_required: boolean;
  mfa_token?: string;
  access_token?: string;
  role?: string;
  user_name?: string;
  user?: {
    id: string;
    tenant_id: string;
    name: string;
    email: string;
    phone: string;
    role: string;
    designation: string;
    branch_ids: string[];
  };
}
