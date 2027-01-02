import { describe, expect, it } from 'vitest';
import { buildRunRequest, RunRequestInputError, type RunRequestDraft } from './run-v2-request';

const draft: RunRequestDraft = {
  requestId: 'run-unit-test',
  units: 'cm',
  axesDeclared: true,
  isolatedTreeDeclared: true,
  acquisition: 'unknown',
  leafState: 'unknown',
  datumStrategy: 'explicit',
  sourceZ: '130',
  sourceReference: 'Operator-supplied source datum',
  requestedQuantities: ['dbh', 'observed_vertical_extent'],
};
const invalidDrafts: Array<[RunRequestDraft, string]> = [
  [{ ...draft, units: '' }, 'ระบุหน่วย'],
  [{ ...draft, axesDeclared: false }, 'ยืนยันว่าแกนพิกัดเป็น XYZ'],
  [{ ...draft, isolatedTreeDeclared: false }, 'ยืนยันว่าไฟล์นี้เป็นต้นไม้เดี่ยว'],
  [{ ...draft, datumStrategy: '' }, 'เลือกวิธีระบุ datum'],
  [{ ...draft, requestedQuantities: [] }, 'เลือกปริมาณ'],
  [{ ...draft, sourceZ: ' ' }, 'datum Z'],
  [{ ...draft, sourceReference: ' ' }, 'แหล่งอ้างอิง'],
];

describe('Run v2 request construction', () => {
  it('preserves explicitly declared source units and datum without guessing', () => {
    const request = buildRunRequest(draft);
    expect(request.input.units).toBe('cm');
    expect(request.input.axes).toBe('xyz_z_up');
    expect(request.input.datum).toEqual({
      strategy: 'explicit', source_z: 130,
      source_reference: 'Operator-supplied source datum', estimator: null,
    });
    expect(request.input.acquisition).toBe('unknown');
  });

  it('records the selected datum estimator as an explicit opt-in', () => {
    const request = buildRunRequest({ ...draft, datumStrategy: 'estimate' });
    expect(request.input.datum).toEqual({
      strategy: 'estimate', source_z: null, source_reference: null,
      estimator: 'lowest-populated-bin.v1',
    });
  });

  it.each(invalidDrafts)('rejects missing or invalid declarations before transport', (value: RunRequestDraft, message: string) => {
    expect(() => buildRunRequest(value)).toThrow(RunRequestInputError);
    expect(() => buildRunRequest(value)).toThrow(message);
  });
});
