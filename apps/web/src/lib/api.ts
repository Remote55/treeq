/**
 * API client for TreeQ Carbon Platform Backend (FastAPI).
 *
 * Uses native fetch with type-safe wrappers.
 * Session bearer is attached only to the explicitly configured trusted origin.
 */

import { readRuntimeCredentials } from './demo-runtime';
import { createClient } from './supabase';
import { AnalysisContractError, parseAnalyzeResponse } from './analysis-contract';
import { digest, digestBytes, parseRunBundle, parseRunRequest } from './run-contract';
import type { RunBundle } from './run-contract';
import type {
  AnalyzeExcludedSegment, AnalyzeMetadata, AnalyzeResponse,
} from './generated/legacy-analysis-v1';

const BUILT_IN_API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

/**
 * The demo token this deployment was built with, published alongside the tunnel
 * URL on every Auto run.
 *
 * It is deliberately public. The API's upload guard wants a token, and a
 * visitor who simply opens the site was never handed one - so without this, the
 * only person who could run an analysis is whoever is sitting at the laptop
 * that started the launcher, which defeats the point of deploying at all.
 *
 * What it still buys: the guard turns away anything that finds the tunnel
 * hostname without reading the site. The token rotates every run, so it is a
 * key to one demo session rather than a standing credential.
 *
 * ⚠️ Leave this UNSET for a permanent backend. There the API runs with
 * TREEQ_DEMO_MODE off and asks for no token, so baking one in publishes a
 * credential that buys nothing and never rotates. The per-client upload rate
 * limit does not depend on it - it used to live inside the demo-mode branch,
 * which is why turning demo mode off once removed the limit as well.
 */
const BUILT_IN_DEMO_TOKEN = process.env.NEXT_PUBLIC_DEMO_TOKEN || null;

const ENV_API_CONFIGURED =
  typeof process.env.NEXT_PUBLIC_API_URL === 'string' &&
  process.env.NEXT_PUBLIC_API_URL.trim().length > 0;

type Backend = Readonly<{
  url: string;
  demoToken: string | null;
  authOrigin: string | null;
}>;

/** Runtime links and public demo credentials cannot grant session access. */
function configuredAuthOrigin(): string | null {
  if (!process.env.NEXT_PUBLIC_API_URL || BUILT_IN_DEMO_TOKEN) return null;
  try {
    const url = new URL(BUILT_IN_API_URL);
    const hostname = url.hostname.replace(/\.$/, '');
    if (
      url.username ||
      url.password ||
      hostname === 'trycloudflare.com' ||
      hostname.endsWith('.trycloudflare.com')
    ) {
      return null;
    }

    const configuredLocalDev =
      url.protocol === 'http:' &&
      (url.hostname === 'localhost' || url.hostname === '127.0.0.1') &&
      url.port === '8000';
    return url.protocol === 'https:' || configuredLocalDev ? url.origin : null;
  } catch {
    return null;
  }
}

const CONFIGURED_AUTH_ORIGIN = configuredAuthOrigin();

/**
 * Where to send this request, decided per call rather than at build time.
 *
 * NEXT_PUBLIC_* is baked in when the site is built, but a quick tunnel gets a
 * new hostname every time it starts. A deployed page pinned to one of those
 * hostnames is pointing at a dead backend by the second run, which is exactly
 * what happened: the viewer kept calling a tunnel that no longer existed.
 *
 * So prefer the runtime handoff the launcher already hands to /demo. It is
 * validated on the way in - only a trycloudflare host or 127.0.0.1:8000 is
 * accepted - and it travels with the visitor, so anyone who opens the launcher
 * link reaches whichever backend is live right now, with no redeploy.
 */
function resolveBackend(): Backend {
  if (typeof window !== 'undefined') {
    const runtime = readRuntimeCredentials(window.sessionStorage);
    if (runtime) return { url: runtime.endpoint, demoToken: runtime.token, authOrigin: null };
  }
  return {
    url: BUILT_IN_API_URL,
    demoToken: BUILT_IN_DEMO_TOKEN,
    authOrigin: CONFIGURED_AUTH_ORIGIN,
  };
}

/**
 * Whether a backend destination was explicitly configured. This is not a
 * health probe and does not prove the server is reachable or ready.
 *
 * A function, not a constant: a handoff can arrive after the module loads, and
 * a constant captured at import time would answer for the wrong moment. Callers
 * use it to explain themselves up front instead of letting someone press a
 * button that can only fail.
 */
export function isApiConfigured(): boolean {
  if (typeof window !== 'undefined' && readRuntimeCredentials(window.sessionStorage)) {
    return true;
  }
  return ENV_API_CONFIGURED;
}

class ApiError extends Error {
  constructor(
    public status: number,
    public statusText: string,
    public body: unknown,
  ) {
    super(`API Error ${status}: ${statusText}`);
    this.name = 'ApiError';
  }
}

type RequestOptions = RequestInit & {
  params?: Record<string, string | number | boolean | undefined>;
};

/** Bearer token for authenticated endpoints (Supabase session; browser only). */
async function getAccessToken(): Promise<string | null> {
  if (typeof window === 'undefined') return null;
  try {
    const { data } = await createClient().auth.getSession();
    return data.session?.access_token ?? null;
  } catch {
    return null;
  }
}

/**
 * Everything a call needs except deciding how to read the body.
 *
 * Split out because the segmented point cloud comes back as bytes, not JSON, and
 * it must travel with the same base URL, session token and demo token as the
 * analysis that produced it. Duplicating that header logic for one binary route
 * is how a route ends up quietly unauthenticated.
 */
async function requestRaw(path: string, options: RequestOptions = {}): Promise<Response> {
  const { params, ...init } = options;

  const backend = resolveBackend();

  // Build URL with query params
  const url = new URL(`/api/v1${path}`, backend.url);
  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined) {
        url.searchParams.set(key, String(value));
      }
    });
  }

  // Determine destination trust before even reading a Supabase session. A
  // caller-supplied header must not bypass the same boundary for demo traffic.
  const headers = new Headers(init.headers);
  const mayAuthenticate = backend.authOrigin !== null && url.origin === backend.authOrigin;
  if (mayAuthenticate) {
    const token = await getAccessToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);
  } else {
    headers.delete('Authorization');
  }

  // The demo API guards its synchronous upload route with this header. It is a
  // separate secret from the Supabase session: one says who the visitor is, the
  // other says this browser was handed the running demo.
  if (backend.demoToken) headers.set('x-treeq-demo-token', backend.demoToken);

  // Default content type for JSON requests
  if (init.body && !headers.has('Content-Type') && typeof init.body === 'string') {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(url, {
    ...init,
    headers,
    credentials: mayAuthenticate ? init.credentials : 'omit',
    // A trusted origin's redirect cannot authorize another credential recipient.
    // Also keeps the public demo token on the selected demo origin.
    redirect: 'error',
  });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, response.statusText, body);
  }

  return response;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await requestRaw(path, options);

  // Handle empty responses (204 No Content)
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: 'GET' }),

  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, {
      ...options,
      method: 'POST',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),

  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, {
      ...options,
      method: 'PUT',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),

  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, {
      ...options,
      method: 'PATCH',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),

  delete: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: 'DELETE' }),

  /** Upload FormData (e.g., file uploads). */
  upload: <T>(path: string, formData: FormData, options?: RequestOptions) =>
    request<T>(path, {
      ...options,
      method: 'POST',
      body: formData,
      // Don't set Content-Type — browser sets it automatically with boundary
    }),
};

export { ApiError };

/** Upload one isolated-tree PLY and verify all returned identities before use. */
export async function analyzeIsolatedTree(
  file: File,
  untrustedRequest: unknown,
  signal?: AbortSignal,
): Promise<RunBundle> {
  const request = parseRunRequest(untrustedRequest);
  const [requestDigest, originalFileSha256] = await Promise.all([
    digest(request),
    digestBytes(await file.arrayBuffer()),
  ]);
  const formData = new FormData();
  formData.append('file', file);
  formData.append('request_json', JSON.stringify(request));
  const payload = await api.upload<unknown>('/runs/analyze', formData, { signal });
  return parseRunBundle(payload, {
    requestId: request.request_id,
    requestDigest,
    originalFileSha256,
  });
}

// --- Point-cloud analysis (sync MVP: POST /api/v1/upload/analyze) ---

// Generated from the canonical legacy Python DTO. Runtime parsing is mandatory
// at the analysis boundary; these types alone are not validation.
export type {
  AnalyzeTree, AnalyzeExcludedSegment, AnalyzeDiagnostics, AnalyzeSummary,
  AnalyzeMetadata, AnalyzeResponse,
} from './generated/legacy-analysis-v1';
export type ExcludedReasonCode = AnalyzeExcludedSegment['reason_code'];
/** What an uploaded file holds: a whole plot, or one tree on its own. */
export type InputMode = NonNullable<AnalyzeMetadata['input_mode']>;

export interface SpeciesOption {
  name_sci: string;
  name_th: string;
  name_en: string;
  wood_density_kg_m3: number;
  /**
   * Whether the species' own allometric equation has been checked against the
   * paper it cites. False on every row today, so naming a species buys its wood
   * density and not its equation.
   */
  coefficients_verified: boolean;
}

/** The species this backend can cost, for a picker. */
export function fetchSpecies(): Promise<{ species: SpeciesOption[]; note: string }> {
  return api.get<{ species: SpeciesOption[]; note: string }>('/upload/species');
}

/**
 * Upload a point-cloud file to the backend, run the pipeline, get carbon results.
 *
 * `inputMode` has no default here on purpose. The API has one, for callers that
 * predate the field, and it returns nothing for a single tree.
 *
 * `speciesSci` selects a catalogue density estimate. It does not measure the
 * uploaded tree's density or imply a fixed reduction in prediction error.
 */
export async function analyzePointCloud(
  file: File,
  inputMode: InputMode,
  speciesSci?: string | null,
  signal?: AbortSignal,
): Promise<AnalyzeResponse> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('input_mode', inputMode);
  if (speciesSci) formData.append('species', speciesSci);
  let payload: unknown;
  try {
    payload = await api.upload<unknown>('/upload/analyze', formData, { signal });
  } catch (error) {
    if (error instanceof SyntaxError) throw new AnalysisContractError();
    throw error;
  }
  const result = parseAnalyzeResponse(payload);
  // An API older than this field ignores it, measures the file as a plot and
  // says nothing, so a missing mode means "plot" and not "as requested".
  if ((result.metadata.input_mode ?? 'plot') !== inputMode) throw new AnalysisContractError();
  return result;
}

/**
 * Download the segmented PLY an analysis produced, as bytes for the PLY loader.
 *
 * Carries the wood/leaf/ground label of every point — the labels the DBH, volume
 * and carbon figures came from, not a second opinion computed for display.
 */
export async function fetchSegmentedCloud(
  cloudId: string,
  signal?: AbortSignal,
): Promise<ArrayBuffer> {
  const response = await requestRaw(`/upload/segmented/${encodeURIComponent(cloudId)}`, {
    method: 'GET',
    signal,
  });
  return response.arrayBuffer();
}

// submitAnalyzeJob / getJob / pollJobUntilDone lived here, wrapping an async
// queue on the API. Nothing in this app ever imported them except their own
// tests, and the endpoints they called could not complete: no deployment
// started the worker meant to drain the queue, so POST /jobs/analyze answered
// 202 "queued" forever. The queue has been removed on the API side too.
//
// analyzePointCloud below is the path that works. It is synchronous because the
// work is short — the pipeline measured a 16-tree plot of 447,089 points in
// 10 seconds, and the API caps an analysis at 200,000 points.
