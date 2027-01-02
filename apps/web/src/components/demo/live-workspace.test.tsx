import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import type { RuntimeCredentials } from '../../lib/demo-runtime';
import type { ResultForView } from '../../lib/result-view-model';
import { DemoShell, uploadErrorMessageTh } from './demo-shell';
import { DemoApiError } from '../../lib/demo-api';

const credentials: RuntimeCredentials = {
  endpoint: 'http://127.0.0.1:8000',
  token: 'a'.repeat(64),
};

const liveMode = {
  kind: 'local-live' as const,
  credentials,
  pipelineVersion: '0.4.0',
};

const file = { name: 'plot.ply', sizeBytes: 4096 };

const liveResult: ResultForView = {
  summary: {
    total_trees: 3,
    total_carbon_kg: 1289.74,
    total_co2eq_kg: 4729.06,
    detected_trees: 5,
    measured_trees: 3,
    excluded_trees: 2,
  },
  diagnostics: {
    excluded_segments: [
      { tree_id: 4, stage: 'wood_leaf', reason_code: 'WOOD_EMPTY' },
      { tree_id: 5, stage: 'qsm', reason_code: 'QSM_INVALID' },
    ],
  },
  trees: [
    { tree_id: 1, dbh_cm: 30.1, height_m: 18.2, carbon_kg: 500, co2eq_kg: 1834 },
    { tree_id: 2, dbh_cm: 25.4, height_m: 15.8, carbon_kg: 400, co2eq_kg: 1467 },
    { tree_id: 3, dbh_cm: 22.0, height_m: 14.1, carbon_kg: 389.74, co2eq_kg: 1428.06 },
  ],
};

function renderLive(upload: Parameters<typeof DemoShell>[0]['upload']) {
  return renderToStaticMarkup(
    <DemoShell
      mode={liveMode}
      frozenLoad={{ kind: 'loading' }}
      upload={upload}
      onUseFrozen={() => undefined}
    />,
  );
}

describe('DemoShell live mode', () => {
  it('offers a live run instead of promising one in a later stage', () => {
    const markup = renderLive({ kind: 'idle' });
    expect(markup).toContain('วิเคราะห์ไฟล์ของคุณเอง');
    expect(markup).toContain('0.4.0');
    expect(markup).not.toContain('next demo stage');
  });

  it('states the demo accepts only PLY, matching what the API enforces', () => {
    const markup = renderLive({ kind: 'idle' });
    expect(markup).toContain('.ply · 100 MB · 2,000,000 จุด');
    expect(markup).not.toContain('.las');
    expect(markup).not.toContain('.laz');
  });

  it('names the file being processed so a slow run is not mistaken for a hang', () => {
    const markup = renderLive({ kind: 'processing', file, inputMode: 'plot' });
    expect(markup).toContain('กำลังประมวลผล');
    expect(markup).toContain('plot.ply');
    expect(markup).toContain('aria-live="polite"');
    expect(markup).toContain('disabled=""');
  });

  // The whole point of the frozen route is that its bytes were checked against a
  // manifest. A live run has no manifest, so if this panel ever appeared beside
  // live numbers it would lend them an authority they do not have.
  it('never shows the provenance panel beside a live result', () => {
    const markup = renderLive({ kind: 'complete', file, inputMode: 'plot', result: liveResult });
    expect(markup).toContain('1,289.74');
    expect(markup).not.toContain('ที่มาของผลลัพธ์');
    expect(markup).not.toContain('Commit ที่ใช้วิเคราะห์');
    expect(markup).toContain('ไม่มี manifest ให้ตรวจแฮช');
  });

  it('explains excluded trees on a live run, exactly as the frozen route does', () => {
    const markup = renderLive({ kind: 'complete', file, inputMode: 'plot', result: liveResult });
    expect(markup).toContain('ต้นไม้ที่ตรวจพบ');
    expect(markup).toContain('ไม่พบจุดลำต้นหลังแยกลำต้น–ใบ จึงวัดขนาดไม่ได้');
  });
});

describe('DemoShell live upload asks what the file holds', () => {
  const startButton = (markup: string) =>
    markup.match(/<button[^>]*>เริ่มวิเคราะห์<\/button>/)?.[0];
  const radios = (markup: string) => markup.match(/<input[^>]*type="radio"[^>]*>/g) ?? [];

  it('asks once there is a file, and not before', () => {
    expect(radios(renderLive({ kind: 'idle' }))).toHaveLength(0);
    const markup = renderLive({ kind: 'ready', file, inputMode: null });
    expect(markup).toContain('ไฟล์นี้เป็นต้นไม้ต้นเดียวหรือทั้งแปลง');
    expect(radios(markup)).toHaveLength(2);
    expect(radios(markup).join()).not.toContain('checked');
  });

  it('holds the start button back until it is answered, and says why', () => {
    const waiting = renderLive({ kind: 'ready', file, inputMode: null });
    expect(startButton(waiting)).toMatch(/\sdisabled(=""|\s|>)/);
    const reasonId = startButton(waiting)!.match(/aria-describedby="([^"]+)"/)![1];
    expect(waiting).toContain(`id="${reasonId}"`);

    const answered = renderLive({ kind: 'ready', file, inputMode: 'single_tree' });
    expect(startButton(answered)).not.toMatch(/\sdisabled(=""|\s|>)/);
    expect(radios(answered).filter((input) => input.includes('checked'))).toHaveLength(1);
  });

  it('locks the answer while the run is in flight', () => {
    const fieldset = renderLive({ kind: 'uploading', file, inputMode: 'plot' })
      .match(/<fieldset[^>]*>/)?.[0];
    expect(fieldset).toContain('disabled');
  });

  it('points to the other choice when a plot run finds no trees', () => {
    const empty: ResultForView = {
      summary: { total_trees: 0, total_carbon_kg: 0, total_co2eq_kg: 0 },
      trees: [],
    };
    const hint = 'วัดต้นไม้ในไฟล์นี้ไม่ได้เลยเมื่อวิเคราะห์แบบทั้งแปลง';
    expect(renderLive({ kind: 'complete', file, inputMode: 'plot', result: empty })).toContain(hint);
    expect(
      renderLive({ kind: 'complete', file, inputMode: 'single_tree', result: empty }),
    ).not.toContain(hint);
    expect(
      renderLive({ kind: 'complete', file, inputMode: 'plot', result: liveResult }),
    ).not.toContain(hint);
  });
});

describe('uploadErrorMessageTh', () => {
  it.each([200, 201, 204, 299])('identifies invalid results after HTTP %s without exposing response detail', (status) => {
    const message = uploadErrorMessageTh(new DemoApiError(status, 'PRIVATE_OPERATOR_PATH'));
    expect(message).toContain('ข้อมูลผลวิเคราะห์ไม่ผ่านการตรวจสอบ');
    expect(message).toContain('ไม่แสดงผลลัพธ์');
    expect(message).not.toContain('ติดต่อบริการวิเคราะห์ไม่ได้');
    expect(message).not.toContain('PRIVATE_OPERATOR_PATH');
  });

  it('tells the judge what to do about each failure the API can return', () => {
    expect(uploadErrorMessageTh(new DemoApiError(413, 'x'))).toContain('ใหญ่');
    expect(uploadErrorMessageTh(new DemoApiError(400, 'x'))).toContain('.ply');
    expect(uploadErrorMessageTh(new DemoApiError(401, 'x'))).toContain('launcher');
    expect(uploadErrorMessageTh(new DemoApiError(429, 'x'))).toContain('ถี่');
    expect(uploadErrorMessageTh(new DemoApiError(502, 'x'))).toContain('เซิร์ฟเวอร์');
    expect(uploadErrorMessageTh(new Error('offline'))).toContain('ติดต่อบริการวิเคราะห์ไม่ได้');
  });
});
