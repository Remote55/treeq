import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import fixtures from '../../../../../contracts/fixtures/legacy-assessment-v1.json';
import { parseAnalyzeResponse } from '../../lib/analysis-contract';
import { toResultViewModel } from '../../lib/result-view-model';
import { LegacyAssessmentNotice } from './legacy-assessment-notice';
import { ResultRail } from './result-rail';
import { TreeResultTable } from './tree-result-table';

describe('legacy evidence reaches the rendered result', () => {
  it('separates completed execution from unavailable primary results', () => {
    const result = parseAnalyzeResponse(fixtures.base_response);
    const view = toResultViewModel(result);
    const markup = renderToStaticMarkup(<ResultRail view={view} modeLabel="test" integrity="live-run" />);
    expect(markup).toContain('การคำนวณเสร็จแล้ว');
    expect(markup).toContain('ยังรายงานไม่ได้');
    expect(markup).toContain('CO₂e ที่รายงานไว้ (ชั่วคราว)');
    expect(view.assessment?.primary_carbon_kg).toBeNull();
    expect(markup).not.toContain('วิเคราะห์ล้มเหลว');
  });

  it('does not claim execution completed when status was not recorded', () => {
    const markup = renderToStaticMarkup(<LegacyAssessmentNotice />);
    expect(markup).not.toContain('การคำนวณเสร็จแล้ว');
    expect(markup).toContain('ยังรายงานไม่ได้');
  });

  it('distinguishes refused zero geometry, reported carbon zero and missing CO2e', () => {
    const input = structuredClone(fixtures.base_response);
    input.trees[0].dbh_cm = 0;
    input.trees[0].carbon_kg = 0;
    const result = parseAnalyzeResponse({
      ...input, trees: [{ ...input.trees[0], co2eq_kg: null }],
    });
    const markup = renderToStaticMarkup(<TreeResultTable view={toResultViewModel(result)} />);
    const cells = [...markup.matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)]
      .map(([, content]) => content.replace(/<[^>]*>/g, ' ').trim());
    expect(cells[0]).toContain('ไม่มีผล');
    expect(cells[0]).toContain('ยังรายงานไม่ได้');
    expect(cells[1]).toContain('18.00');
    expect(cells[1]).toContain('ชั่วคราว');
    expect(cells[2]).toContain('0.00');
    expect(cells[2]).toContain('ชั่วคราว');
    expect(cells[3]).toContain('ไม่มีผล');
    expect(cells[3]).toContain('ยังรายงานไม่ได้');
  });

  it('keeps an empty result from asserting a primary zero', () => {
    const empty = parseAnalyzeResponse({
      ...fixtures.base_response,
      summary: { total_trees: 0, total_carbon_kg: 0, total_co2eq_kg: 0 },
      trees: [], diagnostics: { excluded_segments: [] },
    });
    const view = toResultViewModel(empty);
    expect(view.assessment?.completeness).toBe('refused');
    expect(view.assessment?.primary_co2eq_kg).toBeNull();
    const markup = renderToStaticMarkup(<ResultRail view={view} modeLabel="test" integrity="live-run" />);
    expect(markup).toContain('ยังรายงานไม่ได้');
    expect(markup).toContain('CO₂e ที่รายงานไว้ (ชั่วคราว)');
  });
});
