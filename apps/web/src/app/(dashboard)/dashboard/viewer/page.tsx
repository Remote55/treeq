'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import {
  analyzePointCloud,
  fetchSpecies,
  type SpeciesOption,
  ApiError,
  fetchSegmentedCloud,
  isApiConfigured,
  type AnalyzeResponse,
  type InputMode,
} from '@/lib/api';
import { AnalysisContractError } from '@/lib/analysis-contract';
import { consumeRuntimeHandoff } from '@/lib/demo-runtime';
import {
  headerMismatchNote,
  rejectCloudAfterParsing,
  rejectFileBeforeReading,
} from '@/lib/upload-limits';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { ResultRail } from '@/components/demo/result-rail';
import { ViewerAnalysisBadge } from '@/components/demo/mode-badge';
import { TreeResultTable } from '@/components/demo/tree-result-table';
import { CompactWorkspaceHeader } from '@/components/layout/compact-workspace-header';
import { ScrollToTop } from '@/components/layout/scroll-to-top';
import { ViewerStage } from '@/components/viewer/viewer-stage';
import { CORE_DEMO_EVIDENCE } from '@/generated/core-demo-evidence';
import { generateDemoTree, type PointCloud } from '@/lib/demo-pointcloud';
import { formatBackendLabel, formatEvidenceStatus } from '@/lib/evidence';
import { decimate, parsePly } from '@/lib/ply-loader';
import { toResultViewModel } from '@/lib/result-view-model';

const MAX_POINTS = 200_000;

// Each hint says what the wrong answer does, because neither mistake raises an
// error: one finds no trees, the other reports a whole plot as one tree.
const INPUT_MODES: ReadonlyArray<{ value: InputMode; label: string; hint: string }> = [
  {
    value: 'single_tree',
    label: 'ต้นไม้ต้นเดียว',
    hint: 'ตัดมาเฉพาะต้นเดียวแล้ว ถ้ายังมีต้นอื่นติดมา ระบบจะนับรวมเป็นต้นเดียวและตัวเลขจะผิด',
  },
  {
    value: 'plot',
    label: 'ทั้งแปลง',
    hint: 'มีหลายต้นและมีพื้นดินติดมาด้วย ถ้าในไฟล์มีแค่ต้นเดียว ระบบจะหาต้นไม้ไม่เจอ',
  },
];

export default function ViewerPage() {
  const demoTree = useMemo(() => generateDemoTree({ seed: 42 }), []);

  const [loaded, setLoaded] = useState<PointCloud | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [headerNote, setHeaderNote] = useState<string | null>(null);
  // A species selects a catalogue density estimate; it does not measure this
  // tree's density or guarantee a particular improvement in carbon accuracy.
  const [species, setSpecies] = useState<string | null>(null);
  // Null until the visitor answers. A wrong guess would not look like an error.
  const [inputMode, setInputMode] = useState<InputMode | null>(null);
  const [speciesOptions, setSpeciesOptions] = useState<SpeciesOption[]>([]);
  const [fileName, setFileName] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);

  // The classified cloud the pipeline returned. Separate from `loaded` on
  // purpose: `loaded` is what the browser parsed from the user's file, this is
  // what the backend measured. Null means we never got one, and the page has to
  // keep saying the picture is the upload rather than the result.
  const [analysedCloud, setAnalysedCloud] = useState<PointCloud | null>(null);

  const inputRef = useRef<HTMLInputElement>(null);
  const generationRef = useRef(0);
  const analysisControllerRef = useRef<AbortController | null>(null);

  // Abort saves work when the transport supports it. The generation check is
  // still required: a response or file read may finish after cancellation.
  const invalidatePending = useCallback(() => {
    generationRef.current += 1;
    analysisControllerRef.current?.abort();
    analysisControllerRef.current = null;
    return generationRef.current;
  }, []);

  useEffect(() => () => { invalidatePending(); }, [invalidatePending]);

  // For a change to what was asked about the same file. The numbers and the
  // coloured picture on screen answered the previous question.
  const discardAnalysis = useCallback(() => {
    invalidatePending();
    setAnalyzing(false);
    setAnalysis(null);
    setAnalyzeError(null);
    setAnalysedCloud(null);
  }, [invalidatePending]);

  // Whether a backend is reachable is a browser fact, not a build fact, so it
  // cannot be read during render without the server and the client disagreeing
  // on the first paint. Start from what the build knows and correct it here.
  const [apiReady, setApiReady] = useState(false);
  useEffect(() => {
    // Accept a handoff addressed to this page as well as one already stored by
    // /demo, so the launcher link works wherever the visitor lands first.
    consumeRuntimeHandoff({
      location: window.location,
      history: window.history,
      storage: window.sessionStorage,
    });
    setApiReady(isApiConfigured());
  }, []);

  // Precedence is deliberate: the pipeline's own output beats the browser's
  // parse of the same file, which beats the sample tree.
  const cloud = analysedCloud ?? loaded ?? demoTree;
  const nPoints = cloud.classes.length;
  const resultView = useMemo(
    () => (analysis === null ? null : toResultViewModel(analysis)),
    [analysis],
  );

  const loadFile = useCallback(async (f: File) => {
    const generation = invalidatePending();
    setAnalyzing(false);
    setIsLoading(false);
    setAnalysis(null);
    setAnalyzeError(null);
    setAnalysedCloud(null);
    // Checked before the file is read. The size is known from the picker, so
    // an over-limit scan never has to be pulled into memory to be refused —
    // which is what used to happen, followed by an upload and a 413.
    const refusal = rejectFileBeforeReading(f);
    if (refusal) {
      setError(refusal.reason);
      return;
    }
    setIsLoading(true);
    setError(null);
    // Keep the previous preview visible while reading, but it cannot be sent
    // for analysis as if it were the newly selected file.
    setFile(null);
    setHeaderNote(null);
    // The answer described the previous file. Carried over, it could measure
    // the next plot as one tree without anyone having said so.
    setInputMode(null);
    try {
      const buffer = await f.arrayBuffer();
      if (generationRef.current !== generation) return;
      const cloud = parsePly(buffer);
      const trueCount = cloud.classes.length;
      const tooMany = rejectCloudAfterParsing(trueCount, cloud.declaredCount);
      if (tooMany) {
        setError(tooMany.reason);
        return;
      }
      const parsed = decimate(cloud, MAX_POINTS);
      setLoaded(parsed);
      setHeaderNote(headerMismatchNote(trueCount, cloud.declaredCount));
      setFile(f);
      setFileName(f.name);
    } catch (err) {
      if (generationRef.current !== generation) return;
      setError(`อ่านไฟล์ไม่สำเร็จ: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      if (generationRef.current === generation) setIsLoading(false);
    }
  }, [invalidatePending]);

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setIsDragging(false);
      const f = e.dataTransfer.files?.[0];
      if (f) void loadFile(f);
    },
    [loadFile],
  );

  const resetToDemo = useCallback(() => {
    invalidatePending();
    setAnalyzing(false);
    setIsLoading(false);
    setLoaded(null);
    setFile(null);
    setFileName(null);
    setError(null);
    setAnalysis(null);
    setAnalyzeError(null);
    setAnalysedCloud(null);
    setHeaderNote(null);
    setInputMode(null);
    if (inputRef.current) inputRef.current.value = '';
  }, [invalidatePending]);

  useEffect(() => {
    // Best effort. A backend that cannot list species still measures trees, and
    // the picker simply does not appear.
    let cancelled = false;
    void fetchSpecies()
      .then((data) => {
        if (!cancelled) setSpeciesOptions(data.species);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  const runAnalysis = useCallback(async () => {
    if (!file || !inputMode || isLoading) return;
    const generation = invalidatePending();
    const controller = new AbortController();
    analysisControllerRef.current = controller;
    const stillCurrent = () => generationRef.current === generation && !controller.signal.aborted;
    setAnalyzing(true);
    setAnalyzeError(null);
    setAnalysis(null);
    setAnalysedCloud(null);
    try {
      const result = await analyzePointCloud(file, inputMode, species, controller.signal);
      if (!stillCurrent()) return;
      setAnalysis(result);

      // Swap the picture for the pipeline's own classification. Failing to get
      // it is not a failed analysis - the numbers are already in hand - so this
      // never overwrites the result or raises. The viewer notices the missing
      // cloud and keeps describing what it is actually showing.
      if (result.segmented_cloud_id) {
        try {
          const buffer = await fetchSegmentedCloud(result.segmented_cloud_id, controller.signal);
          if (!stillCurrent()) return;
          const parsed = decimate(parsePly(buffer), MAX_POINTS);
          if (parsed.classes.length > 0) setAnalysedCloud(parsed);
        } catch {
          if (stillCurrent()) setAnalysedCloud(null);
        }
      }
    } catch (err) {
      if (!stillCurrent()) return;
      if (err instanceof AnalysisContractError) {
        setAnalyzeError('ข้อมูลผลวิเคราะห์ไม่ผ่านการตรวจสอบ จึงไม่แสดงผลลัพธ์ — โปรดลองอีกครั้งหรือแจ้งผู้ดูแลระบบ');
      } else if (err instanceof ApiError) {
        const detail = `(${err.status}) ${(err.body as { detail?: string })?.detail ?? err.statusText}`;
        setAnalyzeError(`วิเคราะห์ไม่สำเร็จ: ${detail}`);
      } else {
        // Network error — backend unreachable (no API deployed / URL down).
        // Show a friendly note instead of a raw "Failed to fetch".
        setAnalyzeError(
          // The old wording said this works "during the live presentation".
          // That competition is over, and a visitor reading it has no idea what
          // presentation is meant. Say what is true instead: the server that
          // does the computing is not running right now.
          'ยังเชื่อมต่อเซิร์ฟเวอร์ประมวลผลไม่ได้ในตอนนี้ — การแสดงผล 3 มิติยังใช้งานได้ตามปกติ ส่วนการคำนวณคาร์บอนต้องรอให้เซิร์ฟเวอร์กลับมา',
        );
      }
    } finally {
      if (stillCurrent()) {
        setAnalyzing(false);
        analysisControllerRef.current = null;
      }
    }
  }, [file, inputMode, species, isLoading, invalidatePending]);

  return (
    <>
      <CompactWorkspaceHeader
        title="ตรวจสอบแบบจำลอง 3 มิติ"
        mode={
          loaded === null
            ? 'ตัวอย่างจำลอง'
            : analysis === null
              ? 'ไฟล์ที่คุณเปิด ยังไม่ได้วิเคราะห์'
              : 'วิเคราะห์สดแล้ว'
        }
        backHref="/dashboard"
      />

      <main className="bg-gallery-ivory px-4 py-8 sm:px-8">
        <div className="mx-auto max-w-7xl">
          <Card>
            <CardHeader>
              <CardTitle>
                {loaded ? `ไฟล์: ${fileName}` : 'เลือก point cloud สำหรับตรวจสอบ'}
              </CardTitle>
              <CardDescription>
                รองรับไฟล์ <code>.ply</code> และแสดงผลได้สูงสุด {MAX_POINTS.toLocaleString()} จุด
                {/* Without this link the page is a dead end for anyone who does
                    not already own a laser scanner, which is nearly everyone.
                    The file was already deployed and reachable - it just had no
                    link from anywhere on the site. */}
                <br />
                ยังไม่มีไฟล์?{' '}
                <a
                  href="/demo/input.ply"
                  download="ตัวอย่างแปลงป่า.ply"
                  className="focus-ring rounded font-medium text-primary underline underline-offset-2"
                >
                  ดาวน์โหลดแปลงตัวอย่าง (1.7 MB)
                </a>{' '}
                แล้วลากกลับเข้ามาที่นี่
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={onDrop}
                className={`flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed p-5 text-center transition-colors ${
                  isDragging ? 'bg-lichen/40 border-moss' : 'border-hairline bg-paper'
                }`}
              >
                <p className="text-sm text-canopy">
                  {isLoading ? 'กำลังอ่านไฟล์…' : 'ลากไฟล์ .ply มาวางที่นี่ หรือ'}
                </p>
                <p className="max-w-md text-xs leading-relaxed text-canopy/80">
                  ใช้ได้ทั้งไฟล์ที่มี
                  <strong className="font-semibold text-forest-ink">ต้นไม้ต้นเดียว</strong>{' '}
                  และไฟล์<strong className="font-semibold text-forest-ink">ทั้งแปลง</strong>{' '}
                  เปิดไฟล์แล้วเลือกว่าเป็นแบบไหน
                </p>
                <div className="flex flex-wrap items-center justify-center gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => inputRef.current?.click()}
                    disabled={isLoading}
                  >
                    เลือกไฟล์ .ply
                  </Button>
                  {loaded ? (
                    <Button type="button" variant="outline" onClick={resetToDemo}>
                      กลับไปตัวอย่างจำลอง
                    </Button>
                  ) : null}
                </div>
                <input
                  ref={inputRef}
                  type="file"
                  accept=".ply"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void loadFile(f);
                  }}
                />
              </div>

              {error ? (
                <p className="mt-3 text-sm text-destructive" role="alert">
                  {error}
                </p>
              ) : null}

              {/* Not an error — the file is usable. But a point total is a
                  number somebody may write down, and when the header and the
                  body disagree they deserve to know which one they are
                  looking at. */}
              {headerNote ? (
                <p className="mt-3 text-sm text-forest-ink/70" role="status">
                  {headerNote}
                </p>
              ) : null}
            </CardContent>
          </Card>

          <div className={`mt-6 grid gap-6 ${resultView ? 'lg:grid-cols-12' : ''}`}>
            <div className={resultView ? 'lg:col-span-8' : ''}>
              <ViewerStage
                title={loaded === null ? 'ต้นไม้ตัวอย่างจำลอง' : (fileName ?? 'ไฟล์ที่อัปโหลด')}
                /* The designer asked for this line in Thai and shorter, and for
                   the SYNTHETIC pill beside it to go. What it may not lose is
                   what it is for: a judge must never take the sample tree for
                   pipeline output. So the disclosure moves into the Thai line
                   and the pill, which only repeated it, is now the point
                   count. */
                evidenceLabel={
                  loaded === null
                    ? 'ตัวอย่างการจำลอง · ไม่ใช่ผลจาก pipeline'
                    : analysedCloud !== null
                      ? 'ผลการแยกจาก pipeline · ชุดเดียวกับที่ใช้คำนวณ'
                      : analysis === null
                        ? cloud.labelled
                          ? 'ไฟล์จากเครื่องคุณ · ยังไม่ได้วิเคราะห์'
                          : 'ไฟล์จากเครื่องคุณ · ยังไม่ได้แยกลำต้น/ใบ'
                        : 'วิเคราะห์แล้ว · ภาพนี้คือไฟล์ต้นฉบับ ไม่ใช่ผลที่ระบายสี'
                }
                positions={cloud.positions}
                classes={cloud.classes}
                labelled={cloud.labelled}
                analysed={analysis !== null}
              >
                <ViewerAnalysisBadge
                  analysis={analysis}
                  fallback={
                    <span className="editorial-eyebrow-th rounded-full border border-moss px-3 py-1.5 text-lichen">
                      {nPoints.toLocaleString()} จุด
                    </span>
                  }
                />
              </ViewerStage>
            </div>

            {resultView ? (
              <div className="lg:col-span-4">
                <ResultRail view={resultView} modeLabel="Live analysis" integrity="live-run" />
              </div>
            ) : null}
          </div>

          {loaded ? (
            <Card className="mt-6">
              <CardHeader>
                <CardTitle>ผลประมาณการคาร์บอน (ML pipeline)</CardTitle>
                {/* Two states, two descriptions. Describing the upload flow when
                    no backend is configured tells the visitor the page can do
                    something it cannot, which is the same defect the evidence
                    gates exist to catch — just in copy instead of a number. */}
                <CardDescription>
                  {apiReady
                    ? 'ส่งไฟล์นี้ไปวิเคราะห์ แล้วคืนค่าประมาณการคาร์บอนพร้อมที่มาของตัวเลข'
                    : 'หน้านี้แสดง point cloud และป้ายกำกับลำต้น / ใบ / พื้นดินที่มีอยู่ในไฟล์ การแยกกลุ่มจุดใหม่และคำนวณคาร์บอนต้องเชื่อมต่อ backend'}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-5">
                {apiReady ? (
                  <>
                    <fieldset disabled={analyzing || isLoading}>
                      <legend className="text-sm font-medium">
                        ไฟล์นี้เป็นต้นไม้ต้นเดียวหรือทั้งแปลง
                      </legend>
                      <div className="mt-1.5 grid max-w-2xl gap-2 sm:grid-cols-2">
                        {INPUT_MODES.map((option) => (
                          <label
                            key={option.value}
                            className="flex cursor-pointer items-start gap-2 rounded-lg border border-hairline bg-paper p-3 text-sm has-[:checked]:border-moss"
                          >
                            <input
                              type="radio"
                              name="input-mode"
                              value={option.value}
                              checked={inputMode === option.value}
                              onChange={() => {
                                discardAnalysis();
                                setInputMode(option.value);
                              }}
                              className="focus-ring mt-0.5 size-4 shrink-0 accent-primary"
                            />
                            <span>
                              <span className="block font-medium">{option.label}</span>
                              <span className="mt-0.5 block text-xs text-forest-ink/70">
                                {option.hint}
                              </span>
                            </span>
                          </label>
                        ))}
                      </div>
                    </fieldset>

                    {/* Keep unknown species available; a catalogue density is
                        an estimate, not a measurement of the uploaded tree. */}
                    {speciesOptions.length > 0 ? (
                      <div className="space-y-1.5">
                        <label
                          htmlFor="species-select"
                          className="block text-sm font-medium"
                        >
                          ชนิดไม้ (ถ้าทราบ)
                        </label>
                        <select
                          id="species-select"
                          value={species ?? ''}
                          onChange={(e) => {
                            discardAnalysis();
                            setSpecies(e.target.value || null);
                          }}
                          disabled={analyzing || isLoading}
                          className="w-full max-w-sm rounded-lg border border-hairline bg-paper px-3 py-2 text-sm"
                        >
                          <option value="">ไม่ทราบ — ใช้ค่าสมมติความหนาแน่นไม้</option>
                          {speciesOptions.map((option) => (
                            <option key={option.name_sci} value={option.name_sci}>
                              {option.name_th} ({option.name_sci}) ·{' '}
                              {option.wood_density_kg_m3} kg/m³
                            </option>
                          ))}
                        </select>
                        <p className="text-xs text-forest-ink/70">
                          ใช้ชนิดไม้เพื่อเลือกค่าความหนาแน่นจากข้อมูลอ้างอิง
                          ค่านี้เป็นค่าประมาณ ไม่ใช่การวัดความหนาแน่นของต้นที่อัปโหลด
                        </p>
                      </div>
                    ) : null}

                    <Button
                      type="button"
                      onClick={runAnalysis}
                      disabled={analyzing || isLoading || !file || !inputMode}
                      aria-describedby={inputMode ? undefined : 'input-mode-needed'}
                    >
                      {analyzing ? 'กำลังวิเคราะห์… (อาจใช้เวลาสักครู่)' : 'วิเคราะห์คาร์บอน'}
                    </Button>
                    {inputMode ? null : (
                      <p id="input-mode-needed" className="text-sm text-forest-ink/70">
                        เลือกก่อนว่าไฟล์นี้เป็นต้นไม้ต้นเดียวหรือทั้งแปลง แล้วจึงวิเคราะห์ได้
                      </p>
                    )}

                    {analyzeError ? (
                      <p className="text-sm text-destructive" role="alert">
                        {analyzeError}
                      </p>
                    ) : null}

                    {inputMode === 'plot' && analysis?.trees.length === 0 ? (
                      <p
                        className="rounded-xl border border-evidence-amber bg-gallery-ivory p-3.5 text-sm text-deep-forest"
                        role="status"
                      >
                        วัดต้นไม้ในไฟล์นี้ไม่ได้เลยเมื่อวิเคราะห์แบบทั้งแปลง
                        ถ้าในไฟล์มีต้นไม้ต้นเดียว ให้เลือก “ต้นไม้ต้นเดียว” ด้านบนแล้ววิเคราะห์อีกครั้ง
                      </p>
                    ) : null}
                  </>
                ) : (
                  <div className="rounded-lg border border-dashed border-hairline bg-paper p-4">
                    <p className="text-sm font-medium text-forest-ink">
                      ยังไม่มี backend เชื่อมต่ออยู่ — วิเคราะห์คาร์บอนจากไฟล์นี้ไม่ได้
                    </p>
                    <p className="mt-1 text-sm text-canopy">
                      สีลำต้น / ใบ / พื้นดินด้านบนแสดงตามป้ายกำกับที่มีอยู่ในไฟล์
                      หากไฟล์ไม่มีป้ายกำกับ ระบบจะแสดงเป็นข้อมูลที่ยังไม่จำแนก
                      การแยกกลุ่มจุดใหม่และคำนวณคาร์บอนต้องรัน pipeline บน backend
                    </p>
                    <p className="mt-3 text-sm text-canopy">
                      ผลที่ตรวจสอบแล้วดูได้ที่{' '}
                      <a href="/demo" className="underline underline-offset-2">
                        หน้าสาธิต
                      </a>{' '}
                      ซึ่งเสิร์ฟ artefact ที่ตรวจ checksum ทุกครั้ง
                    </p>
                    <p className="mt-3 text-xs text-canopy">
                      อ้างอิงคนละชุด: core demo เป็น fixture สังเคราะห์ seed คงที่
                      ที่ใช้พิสูจน์ว่า pipeline รันซ้ำได้ผลเดิม —{' '}
                      {CORE_DEMO_EVIDENCE.coreDemo.totalTrees} ต้น · คาร์บอน{' '}
                      {CORE_DEMO_EVIDENCE.coreDemo.totalCarbonKg} กก. · CO₂e{' '}
                      {CORE_DEMO_EVIDENCE.coreDemo.totalCo2eqKg} กก.
                      <strong className="font-medium"> ไม่ใช่</strong> การวัดความแม่นยำ
                      และไม่ใช่คาร์บอนเครดิตที่ผ่านการรับรอง
                    </p>
                  </div>
                )}

                {analysis && resultView ? (
                  <div className="space-y-5">
                    <div className="rounded-xl border border-hairline bg-paper p-5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-deep-forest px-2.5 py-1 text-xs font-semibold text-paper">
                          {formatBackendLabel(analysis.metadata)}
                        </span>
                        <span className="text-sm text-canopy">
                          {formatEvidenceStatus(analysis.metadata)}
                        </span>
                      </div>
                      <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
                        <div>
                          <dt className="text-canopy">{resultView.countsLabel.measured}</dt>
                          <dd className="font-medium">
                            {resultView.counts.measured.toLocaleString()} ต้น
                          </dd>
                        </div>
                        <div>
                          <dt className="text-canopy">Pipeline / Git</dt>
                          <dd className="font-mono text-xs">
                            v{analysis.metadata.pipeline_version} ·{' '}
                            {analysis.metadata.git_commit.slice(0, 12)}
                            {analysis.metadata.git_dirty ? ' · dirty' : ' · clean'}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-canopy">Analysed XYZ SHA-256 (ก่อนปรับความสูง)</dt>
                          <dd className="font-mono text-xs">
                            {analysis.metadata.input_sha256.slice(0, 12)}…
                          </dd>
                        </div>
                        <div>
                          <dt className="text-canopy">จุดที่ใช้วิเคราะห์ / จุดต้นทาง</dt>
                          <dd className="font-mono text-xs">
                            {analysis.metadata.n_input_points.toLocaleString()} /{' '}
                            {analysis.metadata.n_source_points?.toLocaleString() ?? 'ไม่ได้บันทึก'}
                            {analysis.metadata.analysed_point_fraction != null
                              ? ` (${(analysis.metadata.analysed_point_fraction * 100).toFixed(2)}%)`
                              : ''}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-canopy">Checkpoint</dt>
                          <dd className="font-mono text-xs">
                            {analysis.metadata.checkpoint_sha256
                              ? `${analysis.metadata.checkpoint_sha256.slice(0, 12)}…`
                              : 'ไม่มี checkpoint (tlsep baseline)'}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-canopy">Species algorithm</dt>
                          <dd className="font-medium">
                            {analysis.metadata.algorithms.species === 'stub'
                              ? 'Stub — ยังไม่มีโมเดลจำแนกชนิดไม้'
                              : analysis.metadata.algorithms.species}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-canopy">QSM artifact</dt>
                          <dd className="font-mono text-xs">QSM artifact unavailable</dd>
                        </div>
                      </dl>
                      <p className="mt-4 text-xs leading-relaxed text-canopy">
                        แฮชนี้ระบุ array XYZ ที่ใช้วิเคราะห์ก่อนปรับความสูง ด้วยรูปแบบ float64
                        little-endian ไม่ใช่แฮชไฟล์ต้นฉบับ และยังไม่ได้เทียบแฮชกับข้อมูลภาพ 3D
                        ที่เบราว์เซอร์อ่าน
                      </p>
                    </div>

                    <section className="rounded-xl border border-hairline bg-paper p-5">
                      <h2 className="font-display text-xl font-semibold text-forest-ink">
                        ผลการวัดรายต้น
                      </h2>
                      <div className="mt-3">
                        <TreeResultTable view={resultView} />
                      </div>
                    </section>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}
        </div>
      </main>
      <ScrollToTop />
    </>
  );
}
