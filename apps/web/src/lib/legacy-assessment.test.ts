import { describe, expect, it } from 'vitest';

import fixtures from '../../../../contracts/fixtures/legacy-assessment-v1.json';
import frozen from '../../public/demo/result.json';
import { parseAnalyzeResponse } from './analysis-contract';
import { buildLegacyAssessment, sameAssessment } from './legacy-assessment';
import { AnalyzeResponseSchema } from './generated/legacy-analysis-v1';

function changed<T>(base: T, changes: object, remove: string[] = []): T {
  const result = structuredClone(base);
  const modify = (path: string, value: unknown, deleting: boolean) => {
    const parts = path.split('.');
    let parent = result as unknown as Record<string, unknown>;
    for (const key of parts.slice(0, -1)) parent = parent[key] as Record<string, unknown>;
    const key = parts[parts.length - 1];
    if (deleting) delete parent[key];
    else parent[key] = value;
  };
  for (const [path, value] of Object.entries(changes)) modify(path, value, false);
  for (const path of remove) modify(path, undefined, true);
  return result;
}

describe('legacy reporting policy, shared with the Python adapter', () => {
  it.each(fixtures.cases)('$name', (testCase) => {
    const input = changed(fixtures.base_response, testCase.set, testCase.remove);
    const expected = changed(fixtures.base_assessment, testCase.expected_set);
    const result = parseAnalyzeResponse(input);
    expect(buildLegacyAssessment(result)).toEqual(expected);
    expect(result.assessment).toEqual(expected);
  });

  it.each(fixtures.invalid_assessments)('rejects $name', (testCase) => {
    const assessment = changed(fixtures.base_assessment, testCase.set);
    expect(() => parseAnalyzeResponse({ ...fixtures.base_response, assessment })).toThrow();
  });

  it('rejects a structurally valid assessment that changes the legacy value', () => {
    const assessment = changed(fixtures.base_assessment, { 'entities.0.quantities.0.value': 99 });
    expect(() => parseAnalyzeResponse({ ...fixtures.base_response, assessment })).toThrow();
  });

  it('accepts a matching assessment regardless of JSON object key order', () => {
    const assessment = Object.fromEntries(Object.entries(fixtures.base_assessment).reverse());
    expect(parseAnalyzeResponse({ ...fixtures.base_response, assessment }).assessment)
      .toEqual(fixtures.base_assessment);
    expect(sameAssessment(assessment, fixtures.base_assessment)).toBe(true);
  });

  it('does not call unknown execution completed', () => {
    expect(() => buildLegacyAssessment({ metadata: { status: 'failed' }, trees: [] })).toThrow();
  });

  it('adapts frozen and live results with the same policy, preserving the frozen bytes', () => {
    const before = JSON.stringify(frozen);
    const live = parseAnalyzeResponse(frozen);
    expect(live.assessment).toEqual(buildLegacyAssessment(AnalyzeResponseSchema.parse(frozen)));
    expect(live.assessment?.completeness).toBe('refused');
    expect(live.assessment?.primary_carbon_kg).toBeNull();
    expect(JSON.stringify(frozen)).toBe(before);
  });
});
