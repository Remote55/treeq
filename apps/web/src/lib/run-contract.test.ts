import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  canonicalBytes,
  digest,
  digestBytes,
  parseRunBundle,
  parseRunReport,
  parseRunRequest,
} from './run-contract';

const corpus = JSON.parse(readFileSync(resolve(process.cwd(), '../../contracts/fixtures/run-v2-cases.json'), 'utf8'));
const bundle = JSON.parse(readFileSync(resolve(process.cwd(), '../../contracts/fixtures/run-bundle-v1.json'), 'utf8')).base;
describe('versioned run boundary', () => {
  for (const testCase of corpus.cases) {
    it(testCase.id, async () => {
      const parse = testCase.kind === 'request' ? parseRunRequest : parseRunReport;
      if (testCase.valid) {
        const result = await parse(testCase.payload);
        expect(await parse(JSON.parse(JSON.stringify(result)))).toEqual(result);
      } else {
        await expect(async () => parse(testCase.payload)).rejects.toThrow();
      }
    });
  }
  it('canonical bytes preserve numeric identity across languages', async () => {
    expect(new TextDecoder().decode(canonicalBytes({ z: -0, a: 1 }))).toBe('["object",[["a",["number","3ff0000000000000"]],["z",["number","0000000000000000"]]]]');
    expect(await digest({ a: 1, z: -0 })).toEqual(await digest({ z: 0, a: 1.0 }));
    expect(await digest({ a: '1' })).not.toEqual(await digest({ a: 1 }));
  });
  it('hashes original file bytes separately from canonical JSON', async () => {
    expect(await digestBytes(new TextEncoder().encode('abc'))).toBe(
      'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
    );
  });
  for (const value of [NaN, Infinity, -Infinity, true, '30']) {
    it(`rejects quantity value ${String(value)}`, async () => {
      const payload = structuredClone(corpus.cases.find((c: { id: string }) => c.id === 'valid_partial_report').payload);
      payload.quantities[0].value = value;
      await expect(parseRunReport(payload)).rejects.toThrow();
    });
  }
  for (const value of [NaN, Infinity, 9007199254740992, '\ud800', { '\u03c1': 1 }]) {
    it(`rejects nonportable digest input ${String(value)}`, () => {
      expect(() => canonicalBytes(value)).toThrow();
    });
  }
  it('binds an execution failure to the uploaded bytes before any XYZ exists', async () => {
    const payload = corpus.cases.find((c: { id: string }) => c.id === 'valid_execution_failure').payload;
    expect(await parseRunReport(payload, {
      requestId: 'request-fixture-1', requestDigest: payload.request_digest,
      originalFileSha256: 'd'.repeat(64),
    })).toEqual(payload);
  });
  it('refuses a correctly structured report for a different active file', async () => {
    const payload = corpus.cases.find((c: { id: string }) => c.id === 'valid_partial_report').payload;
    await expect(parseRunReport(payload, {
      requestId: 'request-fixture-1', requestDigest: payload.request_digest,
      originalFileSha256: 'f'.repeat(64),
    })).rejects.toThrow('Run data was invalid.');
  });
  it('validates the report, snapshot, source mapping, and runtime manifest as one bundle', async () => {
    const expected = {
      requestId: bundle.report.request.request_id,
      requestDigest: bundle.report.request_digest,
      originalFileSha256: bundle.report.original_file_sha256,
    };
    const parsed = await parseRunBundle(bundle, expected);
    expect(parsed).toEqual(bundle);
    expect(Object.isFrozen(parsed.snapshot)).toBe(true);
    expect(Object.isFrozen(parsed.snapshot.segmentation)).toBe(true);
    expect(Object.isFrozen(bundle)).toBe(false);
  });
  it('rejects unexpected bundle envelope fields', async () => {
    const altered = { ...bundle, unbound_note: 'unexpected' };
    await expect(parseRunBundle(altered, {
      requestId: bundle.report.request.request_id,
      requestDigest: bundle.report.request_digest,
      originalFileSha256: bundle.report.original_file_sha256,
    })).rejects.toThrow('Run data was invalid.');
  });
  it('requires envelope keys to be own properties', async () => {
    const inherited = Object.create({ schema_version: bundle.schema_version }) as Record<string, unknown>;
    Object.assign(inherited, {
      report: bundle.report,
      snapshot: bundle.snapshot,
      runtime_manifest: bundle.runtime_manifest,
      unbound_note: 'unexpected',
    });
    await expect(parseRunBundle(inherited, {
      requestId: bundle.report.request.request_id,
      requestDigest: bundle.report.request_digest,
      originalFileSha256: bundle.report.original_file_sha256,
    })).rejects.toThrow('Run data was invalid.');
  });
  it('rejects a snapshot changed after the report was bound to it', async () => {
    const altered = structuredClone(bundle);
    altered.snapshot.segmentation.labels[0] = 1;
    await expect(parseRunBundle(altered, {
      requestId: bundle.report.request.request_id,
      requestDigest: bundle.report.request_digest,
      originalFileSha256: bundle.report.original_file_sha256,
    })).rejects.toThrow('Run data was invalid.');
  });
  it('rejects a forged runtime manifest and a bundle for another file', async () => {
    const altered = structuredClone(bundle);
    altered.runtime_manifest.environment.packages.numpy = '0.0.0-forged';
    const expected = {
      requestId: bundle.report.request.request_id,
      requestDigest: bundle.report.request_digest,
      originalFileSha256: bundle.report.original_file_sha256,
    };
    await expect(parseRunBundle(altered, expected)).rejects.toThrow('Run data was invalid.');
    await expect(parseRunBundle(bundle, {
      ...expected,
      originalFileSha256: 'f'.repeat(64),
    })).rejects.toThrow('Run data was invalid.');
  });
});
