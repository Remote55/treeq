import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AnalyzeResponse } from "./api";
import { analyzePointCloud, isApiConfigured } from "./api";
import { RUNTIME_STORAGE_KEY } from "./demo-runtime";
import fixtures from '../../../../contracts/fixtures/legacy-analysis-v1.json';
import runBundleFixture from '../../../../contracts/fixtures/run-bundle-v1.json';

const { getSession } = vi.hoisted(() => ({ getSession: vi.fn() }));
vi.mock('./supabase', () => ({
  createClient: () => ({ auth: { getSession } }),
}));

describe("analyze diagnostics contract", () => {
  const base = {
    metadata: { status: "ok" },
    trees: [],
  } as unknown as AnalyzeResponse;

  it("carries excluded segments and counts that reconcile", () => {
    const result: AnalyzeResponse = {
      ...base,
      summary: {
        total_trees: 2,
        total_carbon_kg: 123.45,
        total_co2eq_kg: 452.6,
        detected_trees: 4,
        measured_trees: 2,
        excluded_trees: 2,
      },
      diagnostics: {
        excluded_segments: [
          { tree_id: 3, stage: "wood_leaf", reason_code: "WOOD_EMPTY" },
          { tree_id: 4, stage: "qsm", reason_code: "QSM_INVALID" },
        ],
      },
    };

    expect(result.summary.detected_trees).toBe(
      (result.summary.measured_trees ?? 0) + (result.summary.excluded_trees ?? 0),
    );
    expect(result.diagnostics?.excluded_segments).toHaveLength(
      result.summary.excluded_trees ?? 0,
    );
  });

  it("distinguishes a pre-0.4.0 result from one with nothing excluded", () => {
    const legacy: AnalyzeResponse = {
      ...base,
      summary: { total_trees: 2, total_carbon_kg: 123.45, total_co2eq_kg: 452.6 },
    };
    const nothingExcluded: AnalyzeResponse = {
      ...base,
      summary: {
        total_trees: 2,
        total_carbon_kg: 123.45,
        total_co2eq_kg: 452.6,
        detected_trees: 2,
        measured_trees: 2,
        excluded_trees: 0,
      },
      diagnostics: { excluded_segments: [] },
    };

    // Absent must stay absent: rendering it as 0 would claim an old run
    // excluded nothing, which it never reported either way.
    expect(legacy.summary.excluded_trees ?? null).toBeNull();
    expect(legacy.diagnostics ?? null).toBeNull();
    expect(nothingExcluded.summary.excluded_trees).toBe(0);
    expect(nothingExcluded.diagnostics?.excluded_segments).toEqual([]);
  });
});

describe('credential destination boundary', () => {
  const trustedOrigin = 'https://api.treeq.example';
  const tunnel = 'https://attacker-fixture.trycloudflare.com';
  const demoToken = 'a'.repeat(64);
  const fakeSessionToken = 'fake-session-token-not-a-real-jwt';

  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv('NEXT_PUBLIC_API_URL', trustedOrigin);
    vi.stubEnv('NEXT_PUBLIC_DEMO_TOKEN', '');
    getSession.mockReset().mockResolvedValue({
      data: { session: { access_token: fakeSessionToken } },
      error: null,
    });
    vi.stubGlobal('window', { sessionStorage: { getItem: () => null } });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  function stubFetch() {
    const fetchMock = vi.fn(async (_url: URL, _init: RequestInit) => new Response(JSON.stringify(fixtures.base)));
    vi.stubGlobal('fetch', fetchMock);
    return fetchMock;
  }

  it('never requests a session or sends its bearer to a runtime tunnel', async () => {
    vi.stubGlobal('window', {
      sessionStorage: { getItem: () => JSON.stringify({ endpoint: tunnel, token: demoToken }) },
    });
    const fetchMock = stubFetch();
    const { api } = await import('./api');

    await api.get('/upload/species');

    const [url, options] = fetchMock.mock.calls[0];
    expect(url.origin).toBe(tunnel);
    expect(new Headers(options.headers).has('Authorization')).toBe(false);
    expect(new Headers(options.headers).get('x-treeq-demo-token')).toBe(demoToken);
    expect(getSession).not.toHaveBeenCalled();
  });

  it('strips caller-supplied Authorization from runtime demo requests', async () => {
    getSession.mockResolvedValue({ data: { session: null }, error: null });
    vi.stubGlobal('window', {
      sessionStorage: { getItem: () => JSON.stringify({ endpoint: tunnel, token: demoToken }) },
    });
    const fetchMock = stubFetch();
    const { api } = await import('./api');

    await api.get('/upload/species', {
      headers: { aUtHoRiZaTiOn: 'Bearer fake-caller-token' },
      credentials: 'include',
    });

    expect(new Headers(fetchMock.mock.calls[0][1].headers).has('Authorization')).toBe(false);
    expect(fetchMock.mock.calls[0][1].credentials).toBe('omit');
    expect(getSession).not.toHaveBeenCalled();
  });

  it('does not grant runtime handoff auth even when it matches configured loopback', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_URL', 'http://localhost:8000');
    vi.stubGlobal('window', {
      sessionStorage: {
        getItem: () => JSON.stringify({ endpoint: 'http://localhost:8000', token: demoToken }),
      },
    });
    const fetchMock = stubFetch();
    const { api } = await import('./api');

    await api.get('/upload/species');

    expect(new Headers(fetchMock.mock.calls[0][1].headers).has('Authorization')).toBe(false);
    expect(getSession).not.toHaveBeenCalled();
  });

  it('authenticates only against the explicitly configured permanent origin', async () => {
    const fetchMock = stubFetch();
    const { api } = await import('./api');

    await api.get('/upload/species');

    const [url, options] = fetchMock.mock.calls[0];
    expect(url.origin).toBe(trustedOrigin);
    expect(new Headers(options.headers).get('Authorization')).toBe(`Bearer ${fakeSessionToken}`);
    expect(new Headers(options.headers).has('x-treeq-demo-token')).toBe(false);
    expect(getSession).toHaveBeenCalledTimes(1);
  });

  it.each([
    [trustedOrigin, demoToken],
    [tunnel, ''],
    [`${tunnel}.`, ''],
    ['http://api.treeq.example', ''],
    ['', ''],
  ])('does not request a bearer for demo or non-permanent config %s', async (endpoint, token) => {
    if (endpoint) vi.stubEnv('NEXT_PUBLIC_API_URL', endpoint);
    else delete process.env.NEXT_PUBLIC_API_URL;
    vi.stubEnv('NEXT_PUBLIC_DEMO_TOKEN', token);
    const fetchMock = stubFetch();
    const { api } = await import('./api');

    await api.get('/upload/species', { headers: { Authorization: 'Bearer fake-caller-token' } });

    expect(new Headers(fetchMock.mock.calls[0][1].headers).has('Authorization')).toBe(false);
    expect(getSession).not.toHaveBeenCalled();
  });

  it.each(['http://localhost:8000', 'http://127.0.0.1:8000'])(
    'allows auth for explicitly configured local development origin %s',
    async (endpoint) => {
      vi.stubEnv('NEXT_PUBLIC_API_URL', endpoint);
      const fetchMock = stubFetch();
      const { api, isApiConfigured: configured } = await import('./api');

      expect(configured()).toBe(true);

      await api.get('/upload/species');

      const [url, options] = fetchMock.mock.calls[0];
      expect(url.origin).toBe(endpoint);
      expect(new Headers(options.headers).get('Authorization')).toBe(`Bearer ${fakeSessionToken}`);
      expect(getSession).toHaveBeenCalledTimes(1);
    },
  );

  it('refuses redirects even when the caller asks to follow them', async () => {
    const fetchMock = stubFetch();
    const { api } = await import('./api');

    await api.get('/upload/species', { redirect: 'follow' });

    // This is the browser fetch policy: any 3xx rejects before a second request.
    expect(fetchMock.mock.calls[0][1].redirect).toBe('error');
  });

  it('passes cancellation through both analysis and segmented-cloud requests', async () => {
    const fetchMock = stubFetch();
    const { analyzePointCloud, fetchSegmentedCloud } = await import('./api');
    const controller = new AbortController();

    await analyzePointCloud(new File(['ply'], 'plot.ply'), 'plot', 'Tectona grandis', controller.signal);
    await fetchSegmentedCloud('fake-cloud-id', controller.signal);

    expect(fetchMock.mock.calls.map(([, options]) => options.signal)).toEqual([
      controller.signal,
      controller.signal,
    ]);
  });
});

describe("analyzePointCloud", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("POSTs the file as multipart FormData to /api/v1/upload/analyze", async () => {
    const fakeResult = structuredClone(fixtures.base);
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => fakeResult,
    }));
    vi.stubGlobal("fetch", fetchMock);

    const file = new File([new Uint8Array([1, 2, 3])], "plot.ply");
    const result = await analyzePointCloud(file, 'plot');

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(String(url)).toContain("/api/v1/upload/analyze");
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    expect(result.summary.total_trees).toBe(1);
  });

  it("sends what the file holds, and the species only when one is named", async () => {
    const measured = (input_mode: string) => ({
      ...fixtures.base, metadata: { ...fixtures.base.metadata, input_mode },
    });
    const fetchMock = vi.fn(async (_url: URL, init: RequestInit) => ({
      ok: true, status: 200,
      json: async () => measured(String((init.body as FormData).get("input_mode"))),
    }));
    vi.stubGlobal("fetch", fetchMock);

    const file = new File(["ply"], "tree.ply");
    const result = await analyzePointCloud(file, "single_tree");
    await analyzePointCloud(file, "plot", "Tectona grandis");

    const forms = fetchMock.mock.calls.map(([, init]) => init.body as FormData);
    expect(forms.map((form) => form.get("input_mode"))).toEqual(["single_tree", "plot"]);
    expect(forms.map((form) => form.get("species"))).toEqual([null, "Tectona grandis"]);
    expect(result.metadata.input_mode).toBe("single_tree");
  });

  // An API from before the field ignores it, runs the plot path and answers 200.
  // The site and the API are deployed apart, so this pairing does happen.
  it.each([undefined, null, "plot"])(
    "refuses a single-tree answer that was measured as %s", async (input_mode) => {
      vi.stubGlobal("fetch", vi.fn(async () => ({
        ok: true, status: 200,
        json: async () => ({
          ...fixtures.base, metadata: { ...fixtures.base.metadata, input_mode },
        }),
      })));
      await expect(analyzePointCloud(new File(["ply"], "tree.ply"), "single_tree"))
        .rejects.toThrow("Analysis response was invalid.");
    },
  );

  it("throws ApiError on a non-ok response", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: false,
      status: 400,
      statusText: "Bad Request",
      json: async () => ({ detail: "bad extension" }),
    }));
    vi.stubGlobal("fetch", fetchMock);

    const file = new File([new Uint8Array([1])], "photo.jpg");
    await expect(analyzePointCloud(file, 'plot')).rejects.toThrowError(/API Error 400/);
  });

  it.each([{}, null, { ...fixtures.base, summary: { ...fixtures.base.summary, total_trees: 99 } }])(
    'rejects an invalid successful response before it reaches the viewer', async (payload) => {
      vi.stubGlobal('fetch', vi.fn(async () => ({
        ok: true, status: 200, json: async () => payload,
      })));
      await expect(analyzePointCloud(new File(['ply'], 'plot.ply'), 'plot'))
        .rejects.toThrow('Analysis response was invalid.');
    },
  );

  it('does not expose raw body text from a JSON decoding error', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: true, status: 200,
      json: async () => { throw new SyntaxError('private-response-text'); },
    })));
    await expect(analyzePointCloud(new File(['ply'], 'plot.ply'), 'plot'))
      .rejects.toThrow('Analysis response was invalid.');
  });
});

describe("backend resolution", () => {
  const TUNNEL = "https://green-tree.trycloudflare.com";
  const TOKEN = "e".repeat(64);

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  // These tests run in the node environment, like the rest of this file, so the
  // browser has to be supplied rather than assumed. Stubbing just the surface
  // the client touches keeps this file free of a jsdom dependency that nothing
  // else here needs.
  function stubBrowser(stored?: { endpoint: string; token: string }) {
    const values = new Map<string, string>();
    if (stored) values.set(RUNTIME_STORAGE_KEY, JSON.stringify(stored));
    vi.stubGlobal("window", {
      sessionStorage: { getItem: (key: string) => values.get(key) ?? null },
    });
  }

  function stubOkFetch() {
    const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => fixtures.base }));
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("sends the request to the handed-off tunnel, not the built-in URL", async () => {
    // The whole point of the change: NEXT_PUBLIC_API_URL is fixed at build
    // time, and a quick tunnel is not. A request that ignored the handoff would
    // go to whichever tunnel happened to be alive on the day of the build.
    stubBrowser({ endpoint: TUNNEL, token: TOKEN });
    const fetchMock = stubOkFetch();

    await analyzePointCloud(new File([new Uint8Array([1])], "plot.ply"), "plot");

    const [url] = fetchMock.mock.calls[0] as unknown as [URL];
    expect(url.origin).toBe(TUNNEL);
  });

  it("carries the demo token, which the API's upload guard requires", async () => {
    stubBrowser({ endpoint: TUNNEL, token: TOKEN });
    const fetchMock = stubOkFetch();

    await analyzePointCloud(new File([new Uint8Array([1])], "plot.ply"), "plot");

    const [, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(new Headers(init.headers).get("x-treeq-demo-token")).toBe(TOKEN);
  });

  it("sends no demo token when neither a handoff nor a built-in one exists", async () => {
    // NEXT_PUBLIC_DEMO_TOKEN is unset in this test environment, so nothing is
    // available to send. Inventing a header here would put a value on the wire
    // that this browser was never given.
    stubBrowser();
    const fetchMock = stubOkFetch();

    await analyzePointCloud(new File([new Uint8Array([1])], "plot.ply"), "plot");

    const [, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(new Headers(init.headers).has("x-treeq-demo-token")).toBe(false);
  });

  it("reports itself configured once a handoff is stored", () => {
    stubBrowser();
    expect(isApiConfigured()).toBe(false);

    stubBrowser({ endpoint: TUNNEL, token: TOKEN });
    expect(isApiConfigured()).toBe(true);
  });

  it("ignores a stored endpoint that is not an allowed demo origin", async () => {
    stubBrowser({ endpoint: "https://attacker.test", token: TOKEN });
    const fetchMock = stubOkFetch();

    await analyzePointCloud(new File([new Uint8Array([1])], "plot.ply"), "plot");

    const [url, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(url.origin).not.toBe("https://attacker.test");
    expect(new Headers(init.headers).has("x-treeq-demo-token")).toBe(false);
  });
});

describe('analyzeIsolatedTree', () => {
  const tunnel = 'https://green-tree.trycloudflare.com';
  const token = 'e'.repeat(64);
  const bundle = runBundleFixture.base;

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('uses the shared demo transport and validates the bundle against the uploaded bytes', async () => {
    getSession.mockClear();
    vi.stubGlobal('window', {
      sessionStorage: {
        getItem: (key: string) => key === RUNTIME_STORAGE_KEY
          ? JSON.stringify({ endpoint: tunnel, token })
          : null,
      },
    });
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(bundle)));
    vi.stubGlobal('fetch', fetchMock);
    const { analyzeIsolatedTree } = await import('./api');
    const file = new File([
      'ply\nformat ascii 1.0\nelement vertex 2\nproperty double x\nproperty double y\nproperty double z\nend_header\n0 0 0\n0 0 4\n',
    ], 'tree.ply', { type: 'application/octet-stream' });

    const result = await analyzeIsolatedTree(file, bundle.report.request);

    expect(result.report.execution).toBe('completed');
    expect(result.report.completeness).toBe('refused');
    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, options] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(url.origin).toBe(tunnel);
    expect(url.pathname).toBe('/api/v1/runs/analyze');
    expect(new Headers(options.headers).get('x-treeq-demo-token')).toBe(token);
    expect(new Headers(options.headers).has('Authorization')).toBe(false);
    const form = options.body as FormData;
    expect(form.get('file')).toMatchObject({ name: 'tree.ply', type: 'application/octet-stream' });
    expect(JSON.parse(String(form.get('request_json')))).toEqual(bundle.report.request);
    expect(getSession).not.toHaveBeenCalled();
  });

  it('refuses an invalid bundle returned with HTTP 200 before it reaches a view', async () => {
    const altered = structuredClone(bundle);
    altered.runtime_manifest.environment.packages.numpy = '0.0.0-forged';
    vi.stubGlobal('window', {
      sessionStorage: {
        getItem: (key: string) => key === RUNTIME_STORAGE_KEY
          ? JSON.stringify({ endpoint: tunnel, token })
          : null,
      },
    });
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(altered))));
    const { analyzeIsolatedTree } = await import('./api');
    const file = new File([
      'ply\nformat ascii 1.0\nelement vertex 2\nproperty double x\nproperty double y\nproperty double z\nend_header\n0 0 0\n0 0 4\n',
    ], 'tree.ply', { type: 'application/octet-stream' });

    await expect(analyzeIsolatedTree(file, bundle.report.request))
      .rejects.toThrow('Run data was invalid.');
  });
});

