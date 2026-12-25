import type {
  AgentCardData,
  AutoRunResponse,
  CreateSessionResponse,
  InvoiceData,
  InvoiceVerifyResponse,
  LanguageCode,
  PublicProduct,
  SessionMode,
  SummaryReport,
  TurnResponse,
} from './types';

const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/+$/, '') || 'http://127.0.0.1:8000';

export class ApiError extends Error {
  status: number;
  retryAfter?: string | null;

  constructor(message: string, status: number, retryAfter?: string | null) {
    super(message);
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(detail, res.status, res.headers.get('Retry-After'));
  }
  return (await res.json()) as T;
}

export function fetchHealth(): Promise<{ status: string; service?: string }> {
  return requestJson<{ status: string; service?: string }>('/api/health');
}

export function fetchVersion(): Promise<{ version: string; git_commit: string; build_time: string }> {
  return requestJson<{ version: string; git_commit: string; build_time: string }>('/api/version');
}

export function fetchProducts(params?: {
  category?: string;
  q?: string;
  max_price?: number;
}): Promise<PublicProduct[]> {
  const qs = new URLSearchParams();
  if (params?.category) qs.set('category', params.category);
  if (params?.q) qs.set('q', params.q);
  if (params?.max_price) qs.set('max_price', String(params.max_price));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return requestJson<PublicProduct[]>(`/api/products${suffix}`);
}

export function fetchSummary(): Promise<SummaryReport> {
  return requestJson<SummaryReport>('/api/results/summary');
}

export function fetchAgentCard(): Promise<AgentCardData> {
  return requestJson<AgentCardData>('/api/agent-card');
}

export function createSession(payload: {
  product_id: string;
  quantity: number;
  language: LanguageCode;
  mode: SessionMode;
  buyer_persona?: string;
  seed?: number;
}): Promise<CreateSessionResponse> {
  return requestJson<CreateSessionResponse>('/api/sessions', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function sendTurn(
  sessionId: string,
  payload: { message: string; offer_inr?: number; walk_away?: boolean }
): Promise<TurnResponse> {
  return requestJson<TurnResponse>(`/api/sessions/${sessionId}/turn`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function autoRunSession(sessionId: string): Promise<AutoRunResponse> {
  return requestJson<AutoRunResponse>(`/api/sessions/${sessionId}/auto-run`, {
    method: 'POST',
  });
}

export function createInvoice(
  sessionId: string,
  payload: { buyer_name?: string; buyer_note?: string }
): Promise<InvoiceData> {
  return requestJson<InvoiceData>(`/api/sessions/${sessionId}/invoice`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchInvoice(invoiceNumber: string): Promise<InvoiceData> {
  return requestJson<InvoiceData>(`/api/invoices/${encodeURIComponent(invoiceNumber)}`);
}

export function verifyInvoice(invoiceNumber: string): Promise<InvoiceVerifyResponse> {
  return requestJson<InvoiceVerifyResponse>(`/api/invoices/${encodeURIComponent(invoiceNumber)}/verify`);
}

export function formatInrFromPaise(paise: number): string {
  const rupees = paise / 100;
  return `₹${rupees.toLocaleString('en-IN', {
    minimumFractionDigits: paise % 100 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  })}`;
}
