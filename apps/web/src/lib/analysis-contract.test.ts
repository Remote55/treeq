import { describe, expect, it } from 'vitest';

import fixtures from '../../../../contracts/fixtures/legacy-analysis-v1.json';
import frozen from '../../public/demo/result.json';
import { AnalysisContractError, parseAnalyzeResponse } from './analysis-contract';

function payloadFor(testCase: { set: object; remove?: string[] }): unknown {
  const payload = structuredClone(fixtures.base);
  const change = (path: string, value: unknown, remove: boolean) => {
    const parts = path.split('.');
    let parent = payload as unknown as Record<string, unknown>;
    for (const key of parts.slice(0, -1)) parent = parent[key] as Record<string, unknown>;
    const last = parts[parts.length - 1];
    if (remove) delete parent[last];
    else parent[last] = value;
  };
  for (const [path, value] of Object.entries(testCase.set)) change(path, value, false);
  for (const path of testCase.remove ?? []) change(path, undefined, true);
  return payload;
}

describe('shared Python/TypeScript legacy transport cases', () => {
  it.each(fixtures.cases)('$name', (testCase) => {
    const parse = () => parseAnalyzeResponse(payloadFor(testCase));
    if (testCase.valid) expect(parse).not.toThrow();
    else expect(parse).toThrow(AnalysisContractError);
  });

  it.each([NaN, Infinity, -Infinity])('rejects nonfinite estimates: %s', (value) => {
    expect(() => parseAnalyzeResponse(payloadFor({ set: { 'trees.0.carbon_kg': value } })))
      .toThrow(AnalysisContractError);
  });

  it('keeps missing evidence unknown and ignores unknown legacy keys', () => {
    const parsed = parseAnalyzeResponse(payloadFor(fixtures.cases[1]));
    expect(parsed.trees[0].carbon_kg).toBeNull();
    expect(parsed.trees[0].point_count).toBeUndefined();
    expect(parsed.metadata.n_source_points).toBeUndefined();
    const extra = parseAnalyzeResponse(payloadFor(fixtures.cases[3]));
    expect(extra.metadata).not.toHaveProperty('source_tree_sha256');
    expect(extra.trees[0]).not.toHaveProperty('future_field');
  });

  it.each(['trees', 'excluded'])('rejects duplicate IDs: %s', (collection) => {
    const payload = structuredClone(fixtures.base);
    if (collection === 'trees') {
      payload.trees.push(payload.trees[0]);
      Object.assign(payload.summary, { total_trees: 2, measured_trees: 2, detected_trees: 3 });
    } else {
      payload.diagnostics.excluded_segments.push(payload.diagnostics.excluded_segments[0]);
      Object.assign(payload.summary, { excluded_trees: 2, detected_trees: 3 });
    }
    expect(() => parseAnalyzeResponse(payload)).toThrow(AnalysisContractError);
  });

  it('reads the existing frozen full response without rewriting it', () => {
    const before = JSON.stringify(frozen);
    expect(parseAnalyzeResponse(frozen).trees).toHaveLength(3);
    expect(JSON.stringify(frozen)).toBe(before);
  });
});
