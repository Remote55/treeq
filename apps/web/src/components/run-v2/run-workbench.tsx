'use client';

import { useEffect, useRef, useState, type FormEvent } from 'react';

import { ApiError, analyzeIsolatedTree, isApiConfigured } from '@/lib/api';
import { consumeRuntimeHandoff } from '@/lib/demo-runtime';
import { RunContractError, type RunBundle } from '@/lib/run-contract';
import {
  buildRunRequest,
  RUN_QUANTITIES,
  RunRequestInputError,
  type RunQuantity,
  type RunRequestDraft,
  type SourceUnits,
} from '@/lib/run-v2-request';

const STATUS_LABELS = {
  accepted: 'ผ่านเกณฑ์ protocol ที่ระบุ',
  provisional: 'ชั่วคราว',
  refused: 'ปฏิเสธตามหลักฐานหรือ QC',
  unsupported: 'ยังไม่รองรับ',
} as const;

const EXECUTION_LABELS = {
  completed: 'ประมวลผลเสร็จ',
  failed: 'ประมวลผลไม่สำเร็จ',
  interrupted: 'การประมวลผลถูกขัดจังหวะ',
} as const;

const COMPLETENESS_LABELS = {
  complete: 'ครบตามรายการที่ร้องขอ',
  partial: 'มีบางรายการผ่านเกณฑ์',
  refused: 'ไม่มีรายการที่ยอมรับได้',
} as const;

const emptyDraft: Omit<RunRequestDraft, 'requestId'> = {
  units: '',
  axesDeclared: false,
  isolatedTreeDeclared: false,
  acquisition: 'unknown',
  leafState: 'unknown',
  datumStrategy: '',
  sourceZ: '',
  sourceReference: '',
  requestedQuantities: [],
};

export function runV2ErrorMessage(error: unknown): string {
  if (error instanceof RunContractError) {
    return 'คำตอบจากบริการไม่ผ่านการตรวจสอบความถูกต้อง จึงไม่นำมาแสดงหรือส่งออก';
  }
  if (error instanceof ApiError) {
    if (error.status === 404) return 'บริการ Run v2 ยังไม่เปิดใช้งานบน API ปลายทางนี้';
    if (error.status === 401) return 'สิทธิ์รอบสาธิตหมดอายุ โปรดเปิดลิงก์จาก launcher อีกครั้ง';
    if (error.status === 413) return 'ไฟล์เกินขนาดที่ API ปลายทางกำหนด';
    if (error.status === 429) return 'คำขอถี่เกินไป โปรดรอสักครู่แล้วลองใหม่';
    if (error.status === 400 || error.status === 422) return 'API ปฏิเสธไฟล์หรือคำประกาศ ตรวจไฟล์ PLY และข้อมูลที่กรอก';
    if (error.status >= 500) return 'API ประมวลผลไม่สำเร็จ รายงานนี้ยังไม่มีผลลัพธ์ให้ตรวจ';
  }
  return 'ติดต่อ API ไม่สำเร็จ ตรวจการเชื่อมต่อและสถานะ backend แล้วลองใหม่';
}

function downloadRunBundle(bundle: RunBundle): void {
  const body = new Blob([`${JSON.stringify(bundle, null, 2)}\n`], { type: 'application/json' });
  const url = URL.createObjectURL(body);
  const link = document.createElement('a');
  const safeRunId = bundle.report.run_id.replace(/[^A-Za-z0-9_.-]/g, '_');
  link.href = url;
  link.download = `treeq-run-${safeRunId}.json`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

function displayValue(value: number | null, unit: string): string {
  if (value === null) return 'ไม่มีค่าตัวเลข';
  return `${new Intl.NumberFormat('en-US', { maximumSignificantDigits: 10 }).format(value)} ${unit}`;
}

export function RunWorkbench() {
  const [apiReady, setApiReady] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [draft, setDraft] = useState(emptyDraft);
  const [bundle, setBundle] = useState<RunBundle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const requestSerial = useRef(0);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => {
    try {
      consumeRuntimeHandoff({
        location: window.location,
        history: window.history,
        storage: window.sessionStorage,
      });
      setApiReady(isApiConfigured());
    } catch {
      setApiReady(false);
    }
    return () => {
      requestSerial.current += 1;
      controller.current?.abort();
      controller.current = null;
    };
  }, []);

  function updateDraft<K extends keyof typeof emptyDraft>(key: K, value: (typeof emptyDraft)[K]) {
    setDraft((previous) => ({ ...previous, [key]: value }));
    setBundle(null);
    setError(null);
  }

  function chooseFile(next: File | undefined) {
    controller.current?.abort();
    requestSerial.current += 1;
    setBusy(false);
    setBundle(null);
    setError(null);
    if (!next) {
      setFile(null);
      return;
    }
    if (!next.name.toLowerCase().endsWith('.ply')) {
      setFile(null);
      setError('Run v2 รับเฉพาะไฟล์นามสกุล .ply');
      return;
    }
    setFile(next);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBundle(null);
    if (!apiReady) {
      setError('ยังไม่ได้กำหนด API ปลายทาง โปรดเปิดรอบสาธิตจาก launcher หรือกำหนด API');
      return;
    }
    if (!file) {
      setError('โปรดเลือกไฟล์ PLY');
      return;
    }

    let request;
    try {
      request = buildRunRequest({
        ...draft,
        requestId: `run-${Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('')}`,
      });
    } catch (caught) {
      setError(caught instanceof RunRequestInputError ? caught.message : 'คำประกาศไม่ผ่าน Run v2 contract');
      return;
    }

    requestSerial.current += 1;
    const serial = requestSerial.current;
    const nextController = new AbortController();
    controller.current?.abort();
    controller.current = nextController;
    setBusy(true);
    try {
      const result = await analyzeIsolatedTree(file, request, nextController.signal);
      if (requestSerial.current === serial) setBundle(result);
    } catch (caught) {
      if (requestSerial.current === serial && !(caught instanceof Error && caught.name === 'AbortError')) {
        setError(runV2ErrorMessage(caught));
      }
    } finally {
      if (requestSerial.current === serial) {
        setBusy(false);
        controller.current = null;
      }
    }
  }

  function toggleQuantity(quantity: RunQuantity, checked: boolean) {
    const next = checked
      ? [...draft.requestedQuantities, quantity]
      : draft.requestedQuantities.filter((selected) => selected !== quantity);
    updateDraft('requestedQuantities', next);
  }

  return (
    <main className="container mx-auto max-w-6xl px-4 py-10 sm:py-14">
      <header className="max-w-3xl">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">Run v2 · ทดลอง</p>
        <h1 className="mt-3 font-display text-3xl font-bold tracking-tight sm:text-4xl">
          วิเคราะห์ point cloud ของต้นไม้เดี่ยว
        </h1>
        <p className="mt-4 leading-7 text-muted-foreground">
          เส้นทางทดลองสำหรับไฟล์ PLY หนึ่งต้นต่อคำขอ ระบบจะตรวจ request และ provenance ของคำตอบก่อนแสดงผล
          ค่านี้ไม่ใช่การรับรองความแม่นยำรายต้นหรือคาร์บอนเครดิต
        </p>
      </header>

      <div className="mt-7 rounded-xl border border-amber-300/60 bg-amber-50/70 p-4 text-sm leading-6 text-amber-950 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-100">
        <strong>ขอบเขตปัจจุบัน:</strong> DBH candidate และ observed vertical extent เป็น provisional;
        total-tree height ถูกปฏิเสธเมื่อหลักฐานยอด/ฐานไม่ครบ ส่วน wood density, biomass และ carbon ยังไม่รองรับ
        ผลตอบกลับไม่ถูกเก็บถาวรบน server
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1.05fr)_minmax(20rem,0.95fr)]">
        <form onSubmit={submit} className="space-y-6 rounded-2xl border border-border bg-card p-5 sm:p-7">
          <section aria-labelledby="run-file-heading">
            <h2 id="run-file-heading" className="text-lg font-semibold">1. เลือกไฟล์ต้นฉบับ</h2>
            <p className="mt-1 text-sm leading-6 text-muted-foreground">
              ต้องเป็น PLY ที่เก็บพิกัด x, y, z; API เป็นผู้ตรวจรูปแบบและเพดานขนาดจริง
            </p>
            <label className="mt-4 block text-sm font-medium" htmlFor="run-v2-file">ไฟล์ PLY</label>
            <input
              id="run-v2-file"
              className="mt-2 block w-full rounded-lg border border-input bg-background px-3 py-2 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-muted file:px-3 file:py-1.5 file:text-sm file:font-medium"
              type="file"
              accept=".ply"
              disabled={busy}
              onChange={(event) => chooseFile(event.currentTarget.files?.[0])}
            />
            {file && <p className="mt-2 break-all text-xs text-muted-foreground">เลือก: {file.name} · {file.size.toLocaleString()} bytes</p>}
          </section>

          <section aria-labelledby="run-declarations-heading" className="border-t border-border pt-6">
            <h2 id="run-declarations-heading" className="text-lg font-semibold">2. ระบุข้อมูลที่ทราบ</h2>
            <p className="mt-1 text-sm leading-6 text-muted-foreground">
              ระบบไม่เดาหน่วยหรือ datum จากชื่อไฟล์ รูปร่าง หรือขนาดต้นไม้
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <label className="text-sm font-medium" htmlFor="run-v2-units">
                หน่วยพิกัดในไฟล์
                <select
                  id="run-v2-units"
                  className="mt-2 block w-full rounded-lg border border-input bg-background px-3 py-2 font-normal"
                  value={draft.units}
                  disabled={busy}
                  onChange={(event) => updateDraft('units', event.currentTarget.value as SourceUnits)}
                >
                  <option value="">เลือกจาก metadata ต้นทาง</option>
                  <option value="m">เมตร (m)</option>
                  <option value="cm">เซนติเมตร (cm)</option>
                </select>
              </label>
              <label className="text-sm font-medium" htmlFor="run-v2-acquisition">
                วิธีเก็บข้อมูล
                <select
                  id="run-v2-acquisition"
                  className="mt-2 block w-full rounded-lg border border-input bg-background px-3 py-2 font-normal"
                  value={draft.acquisition}
                  disabled={busy}
                  onChange={(event) => updateDraft('acquisition', event.currentTarget.value as 'tls' | 'unknown')}
                >
                  <option value="unknown">ไม่ทราบ / ไม่ยืนยัน</option>
                  <option value="tls">Terrestrial laser scanning (TLS)</option>
                </select>
              </label>
              <label className="text-sm font-medium" htmlFor="run-v2-leaf-state">
                สภาพใบขณะเก็บข้อมูล
                <select
                  id="run-v2-leaf-state"
                  className="mt-2 block w-full rounded-lg border border-input bg-background px-3 py-2 font-normal"
                  value={draft.leafState}
                  disabled={busy}
                  onChange={(event) => updateDraft('leafState', event.currentTarget.value as RunRequestDraft['leafState'])}
                >
                  <option value="unknown">ไม่ทราบ / ไม่ยืนยัน</option>
                  <option value="leaf_on">มีใบ</option>
                  <option value="leaf_off">ไม่มีใบ</option>
                </select>
              </label>
            </div>
            <label className="mt-4 flex items-start gap-3 rounded-lg bg-muted/60 p-3 text-sm leading-6">
              <input
                className="mt-1 size-4 accent-primary"
                type="checkbox"
                checked={draft.axesDeclared}
                disabled={busy}
                onChange={(event) => updateDraft('axesDeclared', event.currentTarget.checked)}
              />
              <span>ยืนยันว่าแกนในไฟล์เป็น X/Y/Z และ Z ชี้ขึ้น ตาม metadata ของต้นทาง</span>
            </label>
            <label className="mt-5 flex items-start gap-3 rounded-lg bg-muted/60 p-3 text-sm leading-6">
              <input
                className="mt-1 size-4 accent-primary"
                type="checkbox"
                checked={draft.isolatedTreeDeclared}
                disabled={busy}
                onChange={(event) => updateDraft('isolatedTreeDeclared', event.currentTarget.checked)}
              />
              <span>ขอยืนยันว่าไฟล์นี้เป็น point cloud ของต้นไม้เดี่ยว ไม่ใช่แปลงหรือหลายต้น</span>
            </label>

            <fieldset className="mt-5">
              <legend className="text-sm font-semibold">Datum สำหรับอ้างอิงระดับ Z</legend>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                Explicit datum เป็นค่าที่ผู้ใช้ประกาศและระบบยังตรวจแหล่งสำรวจอิสระไม่ได้; estimator เป็นการเลือกคำนวณโดยสมัครใจ
              </p>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                <label className="flex items-start gap-2 rounded-lg border border-border p-3 text-sm">
                  <input
                    className="mt-1 size-4 accent-primary"
                    type="radio"
                    name="datum-strategy"
                    checked={draft.datumStrategy === 'explicit'}
                    disabled={busy}
                    onChange={() => updateDraft('datumStrategy', 'explicit')}
                  />
                  <span>ระบุ datum จาก metadata หรือ field reference</span>
                </label>
                <label className="flex items-start gap-2 rounded-lg border border-border p-3 text-sm">
                  <input
                    className="mt-1 size-4 accent-primary"
                    type="radio"
                    name="datum-strategy"
                    checked={draft.datumStrategy === 'estimate'}
                    disabled={busy}
                    onChange={() => updateDraft('datumStrategy', 'estimate')}
                  />
                  <span>ยินยอมให้ estimate ด้วย lower-percentile.v1</span>
                </label>
              </div>
              {draft.datumStrategy === 'explicit' && (
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <label className="text-sm font-medium" htmlFor="run-v2-datum-z">
                    Datum Z ในหน่วยต้นฉบับ
                    <input
                      id="run-v2-datum-z"
                      className="mt-2 block w-full rounded-lg border border-input bg-background px-3 py-2 font-normal"
                      type="number"
                      step="any"
                      value={draft.sourceZ}
                      disabled={busy}
                      onChange={(event) => updateDraft('sourceZ', event.currentTarget.value)}
                    />
                  </label>
                  <label className="text-sm font-medium" htmlFor="run-v2-datum-reference">
                    แหล่งอ้างอิง
                    <input
                      id="run-v2-datum-reference"
                      className="mt-2 block w-full rounded-lg border border-input bg-background px-3 py-2 font-normal"
                      type="text"
                      maxLength={500}
                      value={draft.sourceReference}
                      disabled={busy}
                      onChange={(event) => updateDraft('sourceReference', event.currentTarget.value)}
                      placeholder="เช่น metadata field / จุดอ้างอิงที่ระบุ"
                    />
                  </label>
                </div>
              )}
              {draft.datumStrategy === 'estimate' && (
                <p className="mt-3 rounded-lg bg-muted/60 p-3 text-xs leading-5 text-muted-foreground">
                  ระบบจะบันทึกว่าใช้ percentile 1 ของจุดที่วิเคราะห์ได้เป็น datum estimate; ผลนี้ไม่ยืนยันว่าฐานต้นไม้ครบหรือเป็นระดับพื้นจริง
                </p>
              )}
            </fieldset>
          </section>

          <section aria-labelledby="run-quantities-heading" className="border-t border-border pt-6">
            <h2 id="run-quantities-heading" className="text-lg font-semibold">3. เลือกค่าที่ต้องการขอ</h2>
            <p className="mt-1 text-sm leading-6 text-muted-foreground">
              การเลือกขอไม่ได้รับประกันว่าจะมีตัวเลข ระบบอาจตอบ provisional, refused หรือ unsupported
            </p>
            <div className="mt-3 divide-y divide-border rounded-lg border border-border">
              {RUN_QUANTITIES.map((quantity) => (
                <label key={quantity.id} className="flex cursor-pointer gap-3 p-3">
                  <input
                    className="mt-1 size-4 shrink-0 accent-primary"
                    type="checkbox"
                    checked={draft.requestedQuantities.includes(quantity.id)}
                    disabled={busy}
                    onChange={(event) => toggleQuantity(quantity.id, event.currentTarget.checked)}
                  />
                  <span>
                    <span className="block text-sm font-medium">{quantity.label}</span>
                    <span className="mt-0.5 block text-xs leading-5 text-muted-foreground">{quantity.note}</span>
                  </span>
                </label>
              ))}
            </div>
          </section>

          {error && <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm leading-6 text-destructive">{error}</p>}
          {!apiReady && (
            <p role="status" className="rounded-lg border border-border bg-muted/50 p-3 text-sm leading-6 text-muted-foreground">
              ยังไม่พบ API runtime handoff หรือ NEXT_PUBLIC_API_URL; การมี URL เพียงอย่างเดียวไม่ได้ยืนยันว่า Run v2 เปิดใช้งาน
            </p>
          )}
          <button
            className="inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-primary px-5 py-3 text-sm font-semibold text-primary-foreground transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50"
            type="submit"
            disabled={busy || !apiReady}
          >
            {busy ? 'กำลังส่งและตรวจ bundle…' : 'ส่งคำขอวิเคราะห์ต้นไม้เดี่ยว'}
          </button>
          <p className="text-center text-xs leading-5 text-muted-foreground">
            คำตอบจะถูกตรวจ hash และ provenance ใน browser ก่อนใช้; request นี้ไม่มีประวัติถาวรให้กู้คืนภายหลัง
          </p>
        </form>

        <section aria-labelledby="run-result-heading" className="min-w-0">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Validated response</p>
              <h2 id="run-result-heading" className="mt-2 font-display text-2xl font-semibold">รายงานการประมวลผล</h2>
            </div>
            {bundle && (
              <button
                className="rounded-lg border border-border bg-card px-3 py-2 text-sm font-medium transition-colors hover:bg-muted"
                type="button"
                onClick={() => downloadRunBundle(bundle)}
              >
                ดาวน์โหลด RunBundle JSON
              </button>
            )}
          </div>

          {!bundle && !busy && !error && (
            <div className="mt-5 rounded-2xl border border-dashed border-border p-6 text-sm leading-6 text-muted-foreground">
              ผลจะปรากฏที่นี่หลัง API ส่ง RunBundle ที่ผ่านการตรวจ request, ไฟล์ต้นฉบับ, snapshot และ runtime provenance
            </div>
          )}
          {busy && <div role="status" className="mt-5 rounded-2xl border border-border bg-card p-6 text-sm">กำลังรอคำตอบและตรวจความเชื่อมโยงของข้อมูล…</div>}
          {bundle && <RunResult bundle={bundle} />}
        </section>
      </div>
    </main>
  );
}

function RunResult({ bundle }: { bundle: RunBundle }) {
  const { report } = bundle;
  const lineage = report.input_lineage;
  return (
    <div className="mt-5 space-y-4">
      <div className="rounded-2xl border border-border bg-card p-5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-muted px-3 py-1 text-xs font-semibold">{EXECUTION_LABELS[report.execution]}</span>
          {report.completeness && <span className="rounded-full bg-muted px-3 py-1 text-xs">{COMPLETENESS_LABELS[report.completeness]}</span>}
        </div>
        <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
          <ProvenanceField label="Run ID" value={report.run_id} />
          <ProvenanceField label="Request ID" value={report.request.request_id} />
          <ProvenanceField label="ไฟล์ต้นฉบับ SHA-256" value={report.original_file_sha256} mono />
          <ProvenanceField label="Request digest" value={report.request_digest} mono />
          {lineage && <ProvenanceField label="จุดที่วิเคราะห์" value={`${lineage.analysed_points.toLocaleString()} / ${lineage.source_points.toLocaleString()} จุดต้นทาง`} />}
          <ProvenanceField label="Protocol digest" value={report.protocol_digest} mono />
        </dl>
        {report.execution_reason && (
          <p className="mt-4 rounded-lg bg-muted/60 p-3 text-sm">Execution reason: <code>{report.execution_reason}</code></p>
        )}
      </div>

      <div className="space-y-3">
        {report.quantities.map((quantity) => (
          <article key={quantity.quantity_id} className="rounded-2xl border border-border bg-card p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="font-semibold">{RUN_QUANTITIES.find((item) => item.id === quantity.name)?.label ?? quantity.name}</h3>
                <p className="mt-1 text-xs text-muted-foreground">{quantity.method.method_id} · {quantity.method.version}</p>
              </div>
              <span className="rounded-full bg-muted px-3 py-1 text-xs font-medium">{STATUS_LABELS[quantity.status]}</span>
            </div>
            <p className="mt-4 font-display text-xl font-semibold tabular-nums">{displayValue(quantity.value, quantity.unit)}</p>
            <p className="mt-1 text-xs text-muted-foreground">สถานะ <code>{quantity.status}</code> · หน่วย <code>{quantity.unit}</code> · pool <code>{quantity.pool}</code></p>
            {quantity.reasons.length > 0 && (
              <div className="mt-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Machine reasons</p>
                <ul className="mt-2 space-y-1 text-xs">
                  {quantity.reasons.map((reason, index) => (
                    <li key={`${reason.code}-${index}`}><code>{reason.code}</code>{reason.upstream_ids.length > 0 && <> · upstream: {reason.upstream_ids.map((id) => <code key={id} className="ml-1">{id}</code>)}</>}</li>
                  ))}
                </ul>
              </div>
            )}
            {(quantity.assumptions.length > 0 || quantity.diagnostics.length > 0 || quantity.source_refs.length > 0) && (
              <details className="mt-4 border-t border-border pt-3 text-xs">
                <summary className="cursor-pointer font-medium">สมมติฐาน, diagnostics และ source refs</summary>
                {quantity.assumptions.length > 0 && <p className="mt-3 leading-5">Assumptions: {quantity.assumptions.join(' · ')}</p>}
                {quantity.diagnostics.length > 0 && <pre className="mt-3 overflow-x-auto rounded-lg bg-muted/60 p-3 leading-5">{JSON.stringify(quantity.diagnostics, null, 2)}</pre>}
                {quantity.source_refs.length > 0 && <pre className="mt-3 overflow-x-auto whitespace-pre-wrap break-all rounded-lg bg-muted/60 p-3 leading-5">{JSON.stringify(quantity.source_refs, null, 2)}</pre>}
              </details>
            )}
          </article>
        ))}
      </div>

      <details className="rounded-2xl border border-border bg-card p-5 text-sm">
        <summary className="cursor-pointer font-semibold">รายละเอียด input lineage และ runtime</summary>
        <p className="mt-3 text-xs leading-5 text-muted-foreground">
          ค่า identity ที่ขาดจะแสดงเหตุผลตาม bundle; ข้อมูลนี้อธิบายที่มาของ run ไม่ได้ยืนยันความแม่นยำทางชีววิทยา
        </p>
        <pre className="mt-3 max-h-96 overflow-auto rounded-lg bg-muted/60 p-3 text-xs leading-5">{JSON.stringify({ input_lineage: report.input_lineage, runtime: report.runtime, runtime_manifest: bundle.runtime_manifest, registries: report.registries }, null, 2)}</pre>
      </details>
      <p className="text-xs leading-5 text-muted-foreground">
        ผลนี้เป็น response ที่ผ่าน contract และ identity checks เท่านั้น ไม่ใช่การรับรองความแม่นยำรายต้นหรือหลักฐานเพื่อออกคาร์บอนเครดิต
        JSON ที่ดาวน์โหลดคือ bundle ของคำขอนี้; API ยังไม่มีการเก็บถาวรหรือ endpoint สำหรับกู้รายงาน
      </p>
    </div>
  );
}

function ProvenanceField({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className={`mt-1 break-all font-medium ${mono ? 'font-mono text-[11px]' : ''}`}>{value}</dd>
    </div>
  );
}
