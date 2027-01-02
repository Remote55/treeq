/**
 * Safe, bounded reproduction of W01-W04 in the web audit.
 * Run: node docs/audits/repro-web.cjs
 * Requires the existing apps/web TypeScript dependency. Never installs anything.
 * Actual TypeScript modules run inside a VM with fake auth and network functions.
 * W02 uses a small hook harness, not a DOM/browser integration test.
 * W03 intercepts the requested allocation BEFORE any large memory is allocated.
 */
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
const { createRequire } = require('node:module');

const root = path.resolve(__dirname, '../..');
const webRequire = createRequire(path.join(root, 'apps/web/package.json'));
const ts = webRequire('typescript');
const sourceHashes = {};

function load(relativePath, stubs = {}, additions = {}) {
  const source = fs.readFileSync(path.join(root, relativePath), 'utf8');
  sourceHashes[relativePath] = crypto.createHash('sha256').update(source).digest('hex');
  const compiled = ts.transpileModule(source, {
    fileName: relativePath,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX,
    },
  }).outputText;
  const exports = {};
  vm.runInNewContext(compiled, {
    exports,
    require(name) {
      if (Object.hasOwn(stubs, name)) return stubs[name];
      throw new Error(`Unexpected import blocked: ${name}`);
    },
    process: { env: {} },
    URL, URLSearchParams, Headers, FormData, File,
    TextDecoder, TextEncoder, Float32Array, Uint8Array, DataView, ArrayBuffer,
    ...additions,
  }, { filename: relativePath, timeout: 2000 });
  return exports;
}

async function reproduceW01() {
  const runtime = load('apps/web/src/lib/demo-runtime.ts');
  const values = new Map();
  const storage = {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key),
  };
  runtime.consumeRuntimeHandoff({
    location: {
      hash: '#api=https%3A%2F%2Faudit-owned.trycloudflare.com&token=' + 'a'.repeat(64),
      pathname: '/dashboard/viewer',
    },
    history: { replaceState() {} },
    storage,
  });
  let captured = null;
  const api = load('apps/web/src/lib/api.ts', {
    './demo-runtime': runtime,
    './supabase': {
      createClient: () => ({ auth: {
        getSession: async () => ({ data: { session: { access_token: 'FAKE_AUDIT_SESSION_TOKEN' } } }),
      } }),
    },
  }, {
    window: { sessionStorage: storage },
    fetch: async (url, init) => {
      captured = { url: String(url), authorization: new Headers(init.headers).get('Authorization') };
      return { ok: true, status: 200, json: async () => ({ species: [] }) };
    },
  });
  await api.fetchSpecies();
  return {
    reproduced: captured?.url === 'https://audit-owned.trycloudflare.com/api/v1/upload/species'
      && captured?.authorization === 'Bearer FAKE_AUDIT_SESSION_TOKEN',
    captured,
    scope: 'Actual runtime and API modules; fake session and mocked fetch only. No CORS/browser exploit tested.',
  };
}

function reproduceW03() {
  let requestedFloat32Values = null;
  const parser = load('apps/web/src/lib/ply-loader.ts', {}, {
    Float32Array: new Proxy(Float32Array, {
      construct(_target, args) {
        requestedFloat32Values = args[0];
        throw new Error('AUDIT_ALLOCATION_INTERCEPTED');
      },
    }),
  });
  const bytes = new TextEncoder().encode(
    'ply\nformat ascii 1.0\nelement vertex 1000000000\n'
    + 'property float x\nproperty float y\nproperty float z\nend_header\n1 2 3\n',
  );
  let caught = null;
  try { parser.parsePly(bytes.buffer); } catch (error) { caught = error.message; }
  return {
    reproduced: requestedFloat32Values === 3000000000 && caught === 'AUDIT_ALLOCATION_INTERCEPTED',
    inputBytes: bytes.byteLength,
    requestedFloat32Values,
    requestedBytes: requestedFloat32Values === null ? null : requestedFloat32Values * 4,
    largeMemoryAllocated: false,
    caught,
    scope: 'Actual PLY parser; Float32Array constructor intercepted before allocation. No large allocation executed.',
  };
}

async function reproduceW04() {
  const callback = load('apps/web/src/app/auth/callback/route.ts', {
    '@/lib/supabase-server': {
      createClient: () => ({ auth: { exchangeCodeForSession: async () => ({ error: null }) } }),
    },
    'next/server': { NextResponse: { redirect: (url) => ({ url: new URL(url).href }) } },
  });
  const result = await callback.GET({
    url: 'https://treeqcarbon.vercel.app/auth/callback?code=fake-success&next=%40example.invalid',
  });
  return {
    reproduced: new URL(result.url).hostname === 'example.invalid',
    redirectUrl: result.url,
    scope: 'Actual callback module with mocked successful exchange and redirect. No real confirmation code or navigation.',
  };
}

async function reproduceW02() {
  let cursor = 0;
  let firstRender = true;
  const states = [];
  const effects = [];
  const react = {
    useState(initial) {
      const index = cursor++;
      if (firstRender) states[index] = initial;
      return [states[index], (value) => {
        states[index] = typeof value === 'function' ? value(states[index]) : value;
      }];
    },
    useRef(initial) {
      const index = cursor++;
      if (firstRender) states[index] = { current: initial };
      return states[index];
    },
    useEffect(fn) { cursor++; if (firstRender) effects.push(fn); },
    useMemo(fn) { cursor++; return fn(); },
    useCallback(fn) { cursor++; return fn; },
  };
  const jsx = (type, props) => ({ type, props });
  let resolveAnalysis;
  const pending = new Promise((resolve) => { resolveAnalysis = resolve; });
  function cloud(x, labelled) {
    return { positions: new Float32Array([x, x + 1, x + 2]), classes: new Uint8Array([0]), labelled };
  }
  const clouds = { demo: cloud(0, true), A: cloud(1, false), B: cloud(4, false), segmentedA: cloud(7, true) };
  const stubs = {
    react,
    'react/jsx-runtime': { jsx, jsxs: jsx, Fragment: 'Fragment' },
    '@/lib/api': {
      isApiConfigured: () => true,
      fetchSpecies: async () => ({ species: [] }),
      analyzePointCloud: () => pending,
      fetchSegmentedCloud: async () => 'segmentedA',
      ApiError: class extends Error {},
    },
    '@/lib/demo-runtime': { consumeRuntimeHandoff: () => null },
    '@/lib/upload-limits': {
      rejectFileBeforeReading: () => null,
      rejectCloudAfterParsing: () => null,
      headerMismatchNote: () => null,
    },
    '@/generated/core-demo-evidence': { CORE_DEMO_EVIDENCE: { coreDemo: {} } },
    '@/lib/demo-pointcloud': { generateDemoTree: () => clouds.demo },
    '@/lib/evidence': { formatBackendLabel: () => '', formatEvidenceStatus: () => '' },
    '@/lib/ply-loader': { parsePly: (key) => clouds[key], decimate: (value) => value },
    '@/lib/result-view-model': { toResultViewModel: (result) => ({
      counts: { measured: result.summary.total_trees }, countsLabel: { measured: 'count' },
    }) },
  };
  for (const [moduleName, names] of Object.entries({
    '@/components/ui/button': ['Button'],
    '@/components/ui/card': ['Card', 'CardContent', 'CardDescription', 'CardHeader', 'CardTitle'],
    '@/components/demo/result-rail': ['ResultRail'],
    '@/components/demo/mode-badge': ['ViewerAnalysisBadge'],
    '@/components/demo/tree-result-table': ['TreeResultTable'],
    '@/components/layout/compact-workspace-header': ['CompactWorkspaceHeader'],
    '@/components/layout/scroll-to-top': ['ScrollToTop'],
    '@/components/viewer/viewer-stage': ['ViewerStage'],
  })) stubs[moduleName] = Object.fromEntries(names.map((name) => [name, name]));
  const page = load('apps/web/src/app/(dashboard)/dashboard/viewer/page.tsx', stubs, {
    window: { location: {}, history: {}, sessionStorage: {} },
  });
  function render() {
    cursor = 0;
    const tree = page.default();
    firstRender = false;
    return tree;
  }
  function find(node, predicate) {
    if (Array.isArray(node)) {
      for (const child of node) { const result = find(child, predicate); if (result) return result; }
    } else if (node && typeof node === 'object') {
      if (predicate(node)) return node;
      return find(node.props?.children, predicate);
    }
    return null;
  }
  const flush = () => new Promise((resolve) => setImmediate(resolve));
  let tree = render();
  effects.forEach((effect) => effect());
  await flush();
  tree = render();
  async function select(name) {
    find(tree, (node) => node.type === 'input').props.onChange({
      target: { files: [{ name: `${name}.ply`, arrayBuffer: async () => name }] },
    });
    await flush();
    tree = render();
  }
  await select('A');
  const button = find(tree, (node) => node.type === 'Button' && node.props.children === 'วิเคราะห์คาร์บอน');
  const request = button.props.onClick();
  tree = render();
  const picker = find(tree, (node) => node.type === 'Button' && node.props.children === 'เลือกไฟล์ .ply');
  const pickerDisabledDuringAnalysis = picker.props.disabled;
  await select('B');
  resolveAnalysis({
    metadata: {
      pipeline_version: 'audit', git_commit: 'a'.repeat(40), git_dirty: false,
      input_sha256: 'a'.repeat(64), algorithms: { species: 'stub' }, checkpoint_sha256: null,
    },
    summary: { total_trees: 1 }, trees: [], segmented_cloud_id: 'A-id',
  });
  await request;
  tree = render();
  const viewer = find(tree, (node) => node.type === 'ViewerStage');
  return {
    reproduced: pickerDisabledDuringAnalysis === false && viewer.props.title === 'B.ply'
      && viewer.props.positions === clouds.segmentedA.positions,
    pickerDisabledDuringAnalysis,
    displayedFile: viewer.props.title,
    displayedCloudCoordinates: Array.from(viewer.props.positions),
    resultWasFromFile: 'A.ply',
    evidenceLabel: viewer.props.evidenceLabel,
    scope: 'Actual viewer handlers under a small hook harness; fake one-point files and API promises. No DOM/browser verification.',
  };
}

async function main() {
  const findings = {};
  for (const [id, reproduce] of Object.entries({ W01: reproduceW01, W02: reproduceW02, W03: reproduceW03, W04: reproduceW04 })) {
    try { findings[id] = await reproduce(); }
    catch (error) { findings[id] = { reproduced: false, harnessError: error.message }; }
  }
  const report = {
    generatedAt: new Date().toISOString(),
    nodeVersion: process.version,
    safety: { realCredentialsUsed: false, realNetworkRequests: 0, largeAllocationsExecuted: false, productionFilesEdited: false },
    sourceSha256: sourceHashes,
    findings,
  };
  // Preserve previous evidence: every rerun writes a new report.
  const stamp = report.generatedAt.replace(/[:.]/g, '-');
  const outputPath = process.argv[2]
    ? path.resolve(process.argv[2])
    : path.join(__dirname, `web-repro-${stamp}.json`);
  fs.writeFileSync(outputPath, JSON.stringify(report, null, 2) + '\n', { encoding: 'utf8', flag: 'wx' });
  console.log(JSON.stringify(report, null, 2));
  // Nonzero means the historical behavior was not reproduced or the harness
  // needs updating after a fix; it does not by itself establish correctness.
  if (!Object.values(findings).every((finding) => finding.reproduced)) process.exitCode = 1;
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
