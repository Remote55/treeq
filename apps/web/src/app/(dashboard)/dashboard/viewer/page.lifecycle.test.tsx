import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import contractFixtures from '../../../../../../../contracts/fixtures/legacy-analysis-v1.json';
import { AnalyzeResponseSchema } from '@/lib/generated/legacy-analysis-v1';
import { parseAnalyzeResponse } from '@/lib/analysis-contract';

// Exercise the actual page's handlers with deferred I/O. This small hook host
// does not emulate a DOM or claim browser/E2E coverage; the renderer is mocked.
const host = vi.hoisted(() => {
  const values = new Map<number, unknown>();
  let cursor = 0;
  let first = true;
  let effects: Array<() => void | (() => void)> = [];
  let cleanups: Array<() => void> = [];
  return {
    reset() { values.clear(); cursor = 0; first = true; effects = []; cleanups = []; },
    start() { cursor = 0; },
    finish() {
      first = false;
      for (const effect of effects.splice(0)) {
        const cleanup = effect();
        if (cleanup) cleanups.push(cleanup);
      }
    },
    unmount() { for (const cleanup of cleanups.splice(0)) cleanup(); },
    useState<T>(initial: T | (() => T)) {
      const key = cursor++;
      if (!values.has(key)) values.set(key, typeof initial === 'function' ? (initial as () => T)() : initial);
      return [values.get(key) as T, (next: T | ((previous: T) => T)) => {
        values.set(key, typeof next === 'function' ? (next as (previous: T) => T)(values.get(key) as T) : next);
      }] as const;
    },
    useRef<T>(initial: T) {
      const key = cursor++;
      if (!values.has(key)) values.set(key, { current: initial });
      return values.get(key) as { current: T };
    },
    useEffect(effect: () => void | (() => void)) { cursor++; if (first) effects.push(effect); },
    useMemo<T>(fn: () => T) { cursor++; return fn(); },
    useCallback<T>(fn: T) { cursor++; return fn; },
  };
});

const calls = vi.hoisted(() => ({ analyze: vi.fn(), segmented: vi.fn(), species: vi.fn() }));
vi.mock('react', async (load) => ({ ...await load<typeof import('react')>(), ...host }));
vi.mock('@/lib/api', () => ({
  analyzePointCloud: calls.analyze, fetchSegmentedCloud: calls.segmented,
  fetchSpecies: calls.species, isApiConfigured: () => true,
  ApiError: class ApiError extends Error {},
}));
vi.mock('@/lib/demo-runtime', () => ({ consumeRuntimeHandoff: () => null }));
vi.mock('@/lib/upload-limits', () => ({
  rejectFileBeforeReading: () => null, rejectCloudAfterParsing: () => null, headerMismatchNote: () => null,
}));
vi.mock('@/lib/demo-pointcloud', () => ({ generateDemoTree: () => pointCloud(0) }));
vi.mock('@/lib/ply-loader', () => ({
  parsePly: (buffer: ArrayBuffer) => pointCloud(new Uint8Array(buffer)[0]), decimate: (cloud: unknown) => cloud,
}));
vi.mock('@/generated/core-demo-evidence', () => ({ CORE_DEMO_EVIDENCE: { coreDemo: {} } }));
vi.mock('@/lib/evidence', () => ({ formatBackendLabel: () => '', formatEvidenceStatus: () => '' }));
vi.mock('@/lib/result-view-model', () => ({ toResultViewModel: () => ({ counts: { measured: 1 }, countsLabel: { measured: 'count' } }) }));
vi.mock('@/components/ui/button', () => ({ Button: 'button' }));
vi.mock('@/components/ui/card', () => ({ Card: 'Card', CardHeader: 'CardHeader', CardTitle: 'CardTitle', CardDescription: 'CardDescription', CardContent: 'CardContent' }));
vi.mock('@/components/demo/result-rail', () => ({ ResultRail: 'ResultRail' }));
vi.mock('@/components/demo/mode-badge', () => ({ ViewerAnalysisBadge: 'ViewerAnalysisBadge' }));
vi.mock('@/components/demo/tree-result-table', () => ({ TreeResultTable: 'TreeResultTable' }));
vi.mock('@/components/layout/compact-workspace-header', () => ({ CompactWorkspaceHeader: 'CompactWorkspaceHeader' }));
vi.mock('@/components/layout/scroll-to-top', () => ({ ScrollToTop: 'ScrollToTop' }));
vi.mock('@/components/viewer/viewer-stage', () => ({ ViewerStage: 'ViewerStage' }));

import ViewerPage from './page';

function pointCloud(x: number) {
  return { positions: new Float32Array([x, 0, 1]), classes: new Uint8Array([0]), labelled: x === 3 };
}
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}
function bytes(id: number) { return new Uint8Array([id]).buffer; }
function file(name: string, contents: Promise<ArrayBuffer>): File {
  return { name, size: 1, arrayBuffer: () => contents } as File;
}
function result(id = 'segmented-A') {
  return AnalyzeResponseSchema.parse({ ...contractFixtures.base, segmented_cloud_id: id });
}
function emptyResult() {
  return AnalyzeResponseSchema.parse({
    ...contractFixtures.base,
    summary: { total_trees: 0, total_carbon_kg: 0, total_co2eq_kg: 0 },
    trees: [], diagnostics: null,
  });
}
type Node = { type: unknown; props: Record<string, unknown> };
function find(node: unknown, predicate: (node: Node) => boolean): Node | undefined {
  if (Array.isArray(node)) {
    for (const child of node) { const match = find(child, predicate); if (match) return match; }
  } else if (node && typeof node === 'object' && 'props' in node) {
    const element = node as Node;
    if (predicate(element)) return element;
    // Everything the page imports is mocked to a string except the input-mode
    // control, which is rendered for real so these tests still see its radios.
    if (typeof element.type === 'function') return find(element.type(element.props), predicate);
    return find(element.props.children, predicate);
  }
  return undefined;
}
function render(): ReactNode { host.start(); const tree = ViewerPage(); host.finish(); return tree; }
function stage() { return find(render(), (node) => node.type === 'ViewerStage')!.props; }
async function flush() { for (let i = 0; i < 8; i++) await Promise.resolve(); }
async function select(next: File) {
  const input = find(render(), (node) => node.type === 'input')!;
  (input.props.onChange as (event: unknown) => void)({ target: { files: [next] } });
  await flush();
}
function radio(mode: 'plot' | 'single_tree') {
  return find(render(), (node) => node.type === 'input' && node.props.value === mode)!;
}
function choose(mode: 'plot' | 'single_tree') {
  (radio(mode).props.onChange as () => void)();
}
/** Load a file and say what it holds, which is what analysis now waits for. */
async function open(next: File, mode: 'plot' | 'single_tree' = 'plot') {
  await select(next);
  choose(mode);
}
function analyze() {
  const button = find(render(), (node) => node.type === 'button' && String(node.props.children).includes('วิเคราะห์คาร์บอน'))!;
  return (button.props.onClick as () => Promise<void>)();
}
function reset() {
  const button = find(render(), (node) => node.type === 'button' && node.props.children === 'กลับไปตัวอย่างจำลอง')!;
  (button.props.onClick as () => void)();
}

beforeEach(() => {
  host.reset();
  calls.analyze.mockReset(); calls.segmented.mockReset(); calls.species.mockReset();
  calls.species.mockResolvedValue({ species: [{ name_sci: 'Tectona grandis', name_th: 'teak', wood_density_kg_m3: 525 }] });
  calls.segmented.mockResolvedValue(bytes(3));
  vi.stubGlobal('window', { location: {}, history: {}, sessionStorage: {} });
});
afterEach(() => { host.unmount(); vi.unstubAllGlobals(); });

describe('viewer active input and run ownership', () => {
  it('identifies invalid analysis data without claiming the backend is offline', async () => {
    calls.analyze.mockImplementationOnce(async () => parseAnalyzeResponse({
      operator_detail: 'PRIVATE_OPERATOR_PATH',
    }));
    await open(file('A.ply', Promise.resolve(bytes(1))));
    await analyze();

    const tree = render();
    const message = find(tree, (node) => node.props.role === 'alert')!.props.children;
    expect(message).toContain('ข้อมูลผลวิเคราะห์ไม่ผ่านการตรวจสอบ');
    expect(message).toContain('ไม่แสดงผลลัพธ์');
    expect(message).not.toContain('เชื่อมต่อ');
    expect(message).not.toContain('PRIVATE_OPERATOR_PATH');
    expect(find(tree, (node) => node.type === 'ResultRail')).toBeUndefined();
    expect(stage().analysed).toBe(false);
  });

  it('still describes a transport failure as a connection problem', async () => {
    calls.analyze.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await open(file('A.ply', Promise.resolve(bytes(1))));
    await analyze();

    const message = find(render(), (node) => node.props.role === 'alert')!.props.children;
    expect(message).toContain('ยังเชื่อมต่อเซิร์ฟเวอร์ประมวลผลไม่ได้');
    expect(message).not.toContain('ไม่ผ่านการตรวจสอบ');
  });

  it('discards analysis A when file B becomes active, even if the request ignores abort', async () => {
    const pending = deferred<ReturnType<typeof result>>();
    calls.analyze.mockReturnValueOnce(pending.promise);
    await open(file('A.ply', Promise.resolve(bytes(1))));
    const running = analyze();
    await select(file('B.ply', Promise.resolve(bytes(2))));
    pending.resolve(result()); await running;
    expect(stage().title).toBe('B.ply');
    expect(stage().analysed).toBe(false);
    expect((stage().positions as Float32Array)[0]).toBe(2);
    expect(calls.segmented).not.toHaveBeenCalled();
    expect(calls.analyze.mock.calls[0][3]?.aborted).toBe(true);
  });

  it('discards segmented A that finishes after loading B', async () => {
    const download = deferred<ArrayBuffer>();
    calls.analyze.mockResolvedValueOnce(result());
    calls.segmented.mockReturnValueOnce(download.promise);
    await open(file('A.ply', Promise.resolve(bytes(1))));
    const running = analyze(); await flush();
    expect(stage().analysed).toBe(true);
    await select(file('B.ply', Promise.resolve(bytes(2))));
    download.resolve(bytes(3)); await running;
    expect(stage().title).toBe('B.ply');
    expect(stage().analysed).toBe(false);
    expect((stage().positions as Float32Array)[0]).toBe(2);
  });

  it('keeps the latest file when file reads complete in reverse order', async () => {
    const first = deferred<ArrayBuffer>();
    await select(file('A.ply', first.promise));
    await select(file('B.ply', Promise.resolve(bytes(2))));
    first.resolve(bytes(1)); await flush();
    expect(stage().title).toBe('B.ply');
    expect((stage().positions as Float32Array)[0]).toBe(2);
  });

  it('reset invalidates both pending file reads and a pending analysis', async () => {
    const pending = deferred<ReturnType<typeof result>>();
    calls.analyze.mockReturnValueOnce(pending.promise);
    await open(file('A.ply', Promise.resolve(bytes(1))));
    const running = analyze();
    reset(); pending.resolve(result()); await running;
    expect(stage().analysed).toBe(false);
    expect((stage().positions as Float32Array)[0]).toBe(0);
    await select(file('A.ply', Promise.resolve(bytes(1))));
    const reading = deferred<ArrayBuffer>();
    await select(file('B.ply', reading.promise));
    reset(); reading.resolve(bytes(2)); await flush();
    expect((stage().positions as Float32Array)[0]).toBe(0);
  });

  it('clears completed results and classified points when species changes', async () => {
    calls.analyze.mockResolvedValueOnce(result());
    await open(file('A.ply', Promise.resolve(bytes(1)))); await analyze();
    expect(stage().analysed).toBe(true);
    const selectNode = find(render(), (node) => node.type === 'select')!;
    (selectNode.props.onChange as (event: unknown) => void)({ target: { value: 'Tectona grandis' } });
    expect(stage().analysed).toBe(false);
    expect((stage().positions as Float32Array)[0]).toBe(1);
  });

  it('does not publish a stale error and aborts pending transport on unmount', async () => {
    const pending = deferred<ReturnType<typeof result>>();
    calls.analyze.mockReturnValueOnce(pending.promise);
    await open(file('A.ply', Promise.resolve(bytes(1))));
    const running = analyze();
    await select(file('B.ply', Promise.resolve(bytes(2))));
    pending.reject(new Error('old network error')); await running;
    expect(find(render(), (node) => node.props.role === 'alert')).toBeUndefined();
    const second = deferred<ReturnType<typeof result>>();
    calls.analyze.mockReturnValueOnce(second.promise);
    choose('plot');
    const active = analyze(); host.unmount();
    expect(calls.analyze.mock.calls[1][3]?.aborted).toBe(true);
    second.resolve(result()); await active;
    expect(calls.segmented).not.toHaveBeenCalled();
  });
});

describe('saying whether the file is one tree or a plot', () => {
  const analyzeButton = () => find(render(), (node) =>
    node.type === 'button' && String(node.props.children).includes('วิเคราะห์คาร์บอน'))!;
  const otherChoiceNote = () => find(render(), (node) =>
    node.props.role === 'status' && JSON.stringify(node.props.children).includes('ต้นไม้ต้นเดียว'));

  it('starts unanswered and will not send the file until it is', async () => {
    await select(file('A.ply', Promise.resolve(bytes(1))));

    expect(radio('plot').props.checked).toBe(false);
    expect(radio('single_tree').props.checked).toBe(false);
    expect(analyzeButton().props.disabled).toBe(true);
    const reason = find(render(), (node) => node.props.id === analyzeButton().props['aria-describedby']);
    expect(reason?.props.children).toContain('ต้นไม้ต้นเดียวหรือทั้งแปลง');
    await analyze();
    expect(calls.analyze).not.toHaveBeenCalled();
  });

  it('is one labelled group of radio buttons', async () => {
    await select(file('A.ply', Promise.resolve(bytes(1))));

    const group = find(render(), (node) => node.type === 'fieldset')!;
    expect(find(group, (node) => node.type === 'legend')!.props.children)
      .toBe('ไฟล์นี้เป็นต้นไม้ต้นเดียวหรือทั้งแปลง');
    for (const mode of ['single_tree', 'plot'] as const) {
      const option = find(group, (node) => node.type === 'label'
        && find(node, (child) => child.props.value === mode) !== undefined);
      expect(option).toBeDefined();
      expect(radio(mode).props).toMatchObject({ type: 'radio', name: 'input-mode' });
    }
  });

  it('sends the answer it was given', async () => {
    calls.analyze.mockResolvedValue(result());
    await open(file('A.ply', Promise.resolve(bytes(1))), 'single_tree');
    await analyze();
    expect(calls.analyze.mock.calls[0][1]).toBe('single_tree');
    choose('plot');
    await analyze();
    expect(calls.analyze.mock.calls[1][1]).toBe('plot');
  });

  it('drops a finished result and its picture when the answer changes', async () => {
    calls.analyze.mockResolvedValueOnce(result());
    await open(file('A.ply', Promise.resolve(bytes(1)))); await analyze();
    expect(stage().analysed).toBe(true);
    expect((stage().positions as Float32Array)[0]).toBe(3);
    choose('single_tree');
    expect(stage().analysed).toBe(false);
    expect((stage().positions as Float32Array)[0]).toBe(1);
  });

  it('ignores a running analysis that finishes after the answer changed', async () => {
    const pending = deferred<ReturnType<typeof result>>();
    calls.analyze.mockReturnValueOnce(pending.promise);
    await open(file('A.ply', Promise.resolve(bytes(1))));
    const running = analyze();
    choose('single_tree');
    pending.resolve(result()); await running;
    expect(stage().analysed).toBe(false);
    expect(calls.analyze.mock.calls[0][3]?.aborted).toBe(true);
    expect(calls.segmented).not.toHaveBeenCalled();
  });

  it('asks again for the next file instead of carrying the answer over', async () => {
    await open(file('A.ply', Promise.resolve(bytes(1))), 'single_tree');
    await select(file('B.ply', Promise.resolve(bytes(2))));
    expect(radio('single_tree').props.checked).toBe(false);
    expect(analyzeButton().props.disabled).toBe(true);
  });

  it('points to the other choice when a plot analysis finds no trees', async () => {
    calls.analyze.mockResolvedValue(emptyResult());
    await open(file('A.ply', Promise.resolve(bytes(1))), 'plot'); await analyze();
    expect(otherChoiceNote()).toBeDefined();

    choose('single_tree');
    expect(otherChoiceNote()).toBeUndefined();
    await analyze();
    expect(otherChoiceNote()).toBeUndefined();
  });

  it('says nothing of the kind when the plot did have trees', async () => {
    calls.analyze.mockResolvedValueOnce(result());
    await open(file('A.ply', Promise.resolve(bytes(1))), 'plot'); await analyze();
    expect(otherChoiceNote()).toBeUndefined();
  });
});
