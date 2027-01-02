/** Explicit v2 transport validation. Scientific QC belongs to the producer. */
import { RunRequestSchema, type RunRequest } from './generated/run-request-v2';
import { RunReportSchema, type RunReport, type Quantity } from './generated/run-report-v2';

export type { RunRequest, RunReport, Quantity };

export interface RunBundle {
  readonly schema_version: 'treeq.run-bundle.v1';
  readonly report: RunReport;
  readonly snapshot: Readonly<Record<string, unknown>>;
  readonly runtime_manifest: Readonly<Record<string, unknown>>;
}

export class RunContractError extends Error {
  constructor() {
    super('Run data was invalid.');
    this.name = 'RunContractError';
  }
}

function requireContract(condition: boolean): asserts condition {
  if (!condition) throw new RunContractError();
}

/** Tagged JSON encoded as UTF-8, with all numbers encoded as big-endian F64. */
export function canonicalBytes(value: unknown): Uint8Array {
  function tag(item: unknown): unknown {
    if (item === null) return ['null'];
    if (typeof item === 'boolean') return ['boolean', item];
    if (typeof item === 'number') {
      requireContract(Number.isFinite(item) && (!Number.isInteger(item) || Number.isSafeInteger(item)));
      const view = new DataView(new ArrayBuffer(8));
      view.setFloat64(0, item === 0 ? 0 : item, false);
      const hex = Array.from(new Uint8Array(view.buffer), (n) => n.toString(16).padStart(2, '0')).join('');
      return ['number', hex];
    }
    if (typeof item === 'string') {
      for (let i = 0; i < item.length; i++) {
        const code = item.charCodeAt(i);
        if (code >= 0xd800 && code <= 0xdbff) {
          const next = item.charCodeAt(++i);
          requireContract(next >= 0xdc00 && next <= 0xdfff);
        } else requireContract(code < 0xdc00 || code > 0xdfff);
      }
      return ['string', item];
    }
    if (Array.isArray(item)) return ['array', item.map(tag)];
    if (typeof item === 'object' && item !== null) {
      requireContract(Object.getPrototypeOf(item) === Object.prototype);
      const object = item as Record<string, unknown>;
      const keys = Object.keys(object).sort();
      requireContract(keys.every((key) => /^[\x00-\x7f]*$/.test(key)));
      return ['object', keys.map((key) => [key, tag(object[key])])];
    }
    throw new RunContractError();
  }
  return new TextEncoder().encode(JSON.stringify(tag(value)));
}

export async function digest(value: unknown): Promise<string> {
  const bytes = canonicalBytes(value);
  const hash = await globalThis.crypto.subtle.digest('SHA-256', new Uint8Array(bytes).buffer);
  return Array.from(new Uint8Array(hash), (n) => n.toString(16).padStart(2, '0')).join('');
}

/** SHA-256 of original bytes, distinct from the canonical JSON digest above. */
export async function digestBytes(value: ArrayBuffer | Uint8Array): Promise<string> {
  const bytes = value instanceof ArrayBuffer
    ? new Uint8Array(value)
    : new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
  const hash = await globalThis.crypto.subtle.digest('SHA-256', new Uint8Array(bytes).buffer);
  return Array.from(new Uint8Array(hash), (n) => n.toString(16).padStart(2, '0')).join('');
}

export function parseRunRequest(payload: unknown): RunRequest {
  const parsed = RunRequestSchema.safeParse(payload);
  if (!parsed.success) throw new RunContractError();
  const request = parsed.data;
  const datum = request.input.datum;
  requireContract(request.input.isolated_tree_declared);
  requireContract(new Set(request.requested_quantities).size === request.requested_quantities.length);
  if (datum.strategy === 'explicit') {
    requireContract(datum.source_z !== null && datum.source_reference !== null && datum.estimator === null);
  } else {
    requireContract(datum.source_z === null && datum.source_reference === null && datum.estimator !== null);
  }
  canonicalBytes(request);
  return request;
}

const unitsPools: Partial<Record<Quantity['name'], readonly [Quantity['unit'], Quantity['pool']]>> = {
  dbh: ['cm', 'none'], total_height: ['m', 'none'], observed_vertical_extent: ['m', 'none'],
  wood_density: ['kg/m3', 'none'], agb: ['kg', 'aboveground_biomass'], bgb: ['kg', 'belowground_biomass'],
  aboveground_carbon: ['kg C', 'aboveground_carbon'], total_biomass_carbon: ['kg C', 'total_biomass_carbon'],
};
const mandatory: Partial<Record<Quantity['name'], Quantity['name'][]>> = {
  agb: ['dbh', 'total_height', 'wood_density'], bgb: ['agb'],
  aboveground_carbon: ['agb'], total_biomass_carbon: ['agb', 'bgb'],
};

export interface ExpectedRunBinding {
  requestId: string;
  requestDigest: string;
  originalFileSha256: string;
}

/** Async because browser-native SHA-256 must complete before data can render. */
export async function parseRunReport(payload: unknown, expected?: ExpectedRunBinding): Promise<RunReport> {
  const parsed = RunReportSchema.safeParse(payload);
  if (!parsed.success) throw new RunContractError();
  const report = parsed.data;
  parseRunRequest(report.request);
  canonicalBytes(report);
  requireContract(report.request_digest === await digest(report.request));
  requireContract(report.parent_run_id !== report.run_id);
  requireContract(report.finished_at_unix_ms >= report.started_at_unix_ms);
  requireContract((report.execution === 'completed') === (report.execution_reason === null));
  requireContract((report.runtime.code_revision === null) === (report.runtime.code_reason !== null));
  requireContract((report.runtime.code_dirty === null) === (report.runtime.dirty_reason !== null));
  requireContract((report.runtime.source_digest === null) === (report.runtime.source_reason !== null));
  requireContract((report.runtime.environment_digest === null) === (report.runtime.environment_reason !== null));
  requireContract(new Set(report.registries.map((r) => r.registry_id)).size === report.registries.length);
  for (const registry of report.registries) requireContract((registry.digest === null) === (registry.missing_reason !== null));
  requireContract((report.input_lineage === null) === (report.input_reason !== null));
  if (expected) {
    requireContract(report.request.request_id === expected.requestId && report.request_digest === expected.requestDigest);
    requireContract(report.original_file_sha256 === expected.originalFileSha256);
  }
  const lineage = report.input_lineage;
  if (lineage !== null) {
    requireContract(lineage.original_file_sha256 === report.original_file_sha256);
    requireContract(lineage.source_points === lineage.parsed_points + lineage.rejected_points);
    requireContract(lineage.analysed_points <= lineage.parsed_points);
    requireContract(lineage.source_points <= lineage.effective_limits.max_source_points);
    requireContract(lineage.analysed_points <= lineage.effective_limits.max_analysed_points);
    requireContract(lineage.transform.source_units === report.request.input.units && lineage.transform.axes === report.request.input.axes);
    requireContract(lineage.transform_digest === await digest(lineage.transform));
    if (lineage.sampling.method === 'all') {
      requireContract(lineage.sampling.seed === null && lineage.sampling.source_indices_sha256 === null);
      requireContract(lineage.parsed_points === lineage.analysed_points && lineage.normalized_xyz_sha256 === lineage.analysed_xyz_sha256);
    } else {
      requireContract(lineage.sampling.seed !== null && lineage.sampling.source_indices_sha256 !== null);
      requireContract(lineage.analysed_points < lineage.parsed_points);
    }
  }
  const byId = new Map(report.quantities.map((q) => [q.quantity_id, q]));
  const byName = new Map(report.quantities.map((q) => [q.name, q]));
  requireContract(byId.size === report.quantities.length && byName.size === report.quantities.length);
  const visiting = new Set<string>();
  const visited = new Set<string>();
  function visit(id: string): void {
    requireContract(!visiting.has(id));
    if (visited.has(id)) return;
    visiting.add(id);
    const q = byId.get(id);
    requireContract(q !== undefined && new Set(q.dependencies).size === q.dependencies.length);
    for (const dep of q.dependencies) {
      requireContract(byId.has(dep));
      visit(dep);
    }
    visiting.delete(id);
    visited.add(id);
  }
  for (const name of report.request.requested_quantities) {
    const requested = byName.get(name);
    if (requested) visit(requested.quantity_id);
  }
  requireContract(visited.size === byId.size);
  for (const q of report.quantities) {
    const expectedUnits = unitsPools[q.name];
    if (expectedUnits) requireContract(q.unit === expectedUnits[0] && q.pool === expectedUnits[1]);
    else requireContract(q.unit === 'kg CO2e' && ['aboveground_carbon', 'total_biomass_carbon'].includes(q.pool));
    const hasValue = q.status === 'accepted' || q.status === 'provisional';
    requireContract(hasValue === (q.value !== null));
    requireContract(q.status === 'accepted' || q.reasons.length > 0);
    if (hasValue && ['dbh', 'total_height', 'wood_density'].includes(q.name)) requireContract(q.value !== null && q.value > 0);
    for (const d of q.diagnostics) requireContract((d.value === null) === (d.missing_reason !== null));
    for (const reason of q.reasons) requireContract(reason.upstream_ids.every((id) => q.dependencies.includes(id)));
    const deps = q.dependencies.map((id) => byId.get(id)!);
    const unavailable = deps.filter((d) => ['refused', 'unsupported'].includes(d.status)).map((d) => d.quantity_id);
    const provisional = deps.filter((d) => d.status === 'provisional').map((d) => d.quantity_id);
    if (unavailable.length) {
      requireContract(!hasValue);
      requireContract(q.reasons.some((r) => r.code === 'DEPENDENCY_UNAVAILABLE' && unavailable.every((id) => r.upstream_ids.includes(id))));
    } else if (provisional.length) {
      requireContract(q.status !== 'accepted');
      if (hasValue) requireContract(q.reasons.some((r) => r.code === 'DEPENDENCY_PROVISIONAL' && provisional.every((id) => r.upstream_ids.includes(id))));
    }
    const required = q.name === 'co2eq_stock' ? [q.pool === 'aboveground_carbon' ? 'aboveground_carbon' : 'total_biomass_carbon'] : mandatory[q.name] ?? [];
    if (hasValue) {
      requireContract(required.every((name) => deps.some((d) => d.name === name)));
      if (q.status === 'accepted') {
        requireContract(report.runtime.code_revision !== null && report.runtime.environment_digest !== null && report.runtime.code_dirty !== null);
        requireContract(!report.runtime.code_dirty || report.runtime.source_digest !== null);
        if (mandatory[q.name] || q.name === 'co2eq_stock') requireContract(report.registries.length > 0 && report.registries.every((r) => r.digest !== null));
      }
    }
  }
  if (report.execution === 'completed') {
    requireContract(lineage !== null && lineage.analysed_points > 0);
    requireContract(report.request.requested_quantities.every((name) => byName.has(name)));
    const statuses = report.request.requested_quantities.map((name) => byName.get(name)!.status);
    const count = statuses.filter((s) => s === 'accepted').length;
    const completeness = count === statuses.length ? 'complete' : count > 0 ? 'partial' : 'refused';
    requireContract(report.completeness === completeness);
  } else {
    requireContract(report.completeness === null && report.aggregates.length === 0);
    requireContract(report.quantities.every((q) => q.value === null));
  }
  const aggregateIds = new Set(report.aggregates.map((a) => a.aggregate_id));
  requireContract(aggregateIds.size === report.aggregates.length && [...aggregateIds].every((id) => !byId.has(id)));
  for (const aggregate of report.aggregates) {
    requireContract(new Set(aggregate.member_ids).size === aggregate.member_ids.length);
    requireContract(aggregate.member_ids.every((id) => byId.has(id)) && aggregate.pool !== 'none');
    const members = aggregate.member_ids.map((id) => byId.get(id)!);
    requireContract(members.every((q) => q.status === 'accepted' && q.unit === aggregate.unit && q.pool === aggregate.pool && q.method.method_id === aggregate.method.method_id && q.method.version === aggregate.method.version));
    const total = members.reduce((sum, q) => sum + (q.value ?? 0), 0);
    requireContract(Math.abs(aggregate.value - total) <= 1e-10 * Math.max(1, Math.abs(total)));
  }
  return report;
}

function requireRecord(value: unknown): Record<string, unknown> {
  requireContract(typeof value === 'object' && value !== null && !Array.isArray(value));
  return value as Record<string, unknown>;
}

function requireExactKeys(record: Record<string, unknown>, keys: readonly string[]): void {
  requireContract(Object.keys(record).length === keys.length && keys.every((key) => Object.hasOwn(record, key)));
}

function cloneFrozenJson<T>(value: T): T {
  if (Array.isArray(value)) {
    return Object.freeze(value.map((item) => cloneFrozenJson(item))) as unknown as T;
  }
  if (typeof value === 'object' && value !== null) {
    const entries = Object.entries(value).map(([key, item]) => [key, cloneFrozenJson(item)]);
    return Object.freeze(Object.fromEntries(entries)) as T;
  }
  return value;
}

/** Validate the exact report/snapshot/runtime bundle before rendering or export. */
export async function parseRunBundle(
  payload: unknown,
  expected: ExpectedRunBinding,
): Promise<RunBundle> {
  const raw = requireRecord(payload);
  requireExactKeys(raw, ['schema_version', 'report', 'snapshot', 'runtime_manifest']);
  requireContract(raw.schema_version === 'treeq.run-bundle.v1');
  const report = await parseRunReport(raw.report, expected);
  const snapshot = requireRecord(raw.snapshot);
  const runtimeManifest = requireRecord(raw.runtime_manifest);
  const lineage = report.input_lineage;
  requireContract(lineage !== null);
  requireContract(snapshot.schema_version === 'treeq.isolated-snapshot.v1');
  requireContract(snapshot.request_digest === report.request_digest);
  requireContract(await digest(snapshot.input_lineage) === await digest(lineage));
  requireContract(await digest(snapshot.runtime) === await digest(report.runtime));
  requireContract(await digest(snapshot.protocol) === report.protocol_digest);

  const snapshotRef = `snapshot:sha256:${await digest(snapshot)}`;
  const xyzRef = `sha256:${lineage.analysed_xyz_sha256}`;
  requireContract(report.quantities.every((quantity) =>
    quantity.source_refs.includes(snapshotRef) && quantity.source_refs.includes(xyzRef)));

  const segmentation = requireRecord(snapshot.segmentation);
  const labels = segmentation.labels;
  const sourceIndices = snapshot.source_indices;
  requireContract(Array.isArray(labels) && labels.length === lineage.analysed_points);
  requireContract(labels.every((value) => value === 0 || value === 1));
  requireContract(Array.isArray(sourceIndices) && sourceIndices.length === labels.length);
  requireContract(sourceIndices.every((value) =>
    Number.isSafeInteger(value) && value >= 0 && value < lineage.source_points));
  requireContract(sourceIndices.every((value, index) => index === 0 || sourceIndices[index - 1] < value));

  const labelBytes = new Uint8Array(labels as number[]);
  requireContract(segmentation.labels_sha256 === await digestBytes(labelBytes));
  requireContract(segmentation.wood_points === labelBytes.filter((value) => value === 0).length);
  requireContract(segmentation.leaf_points === labelBytes.filter((value) => value === 1).length);

  const indexBytes = new Uint8Array(sourceIndices.length * 8);
  const indexView = new DataView(indexBytes.buffer);
  sourceIndices.forEach((value, index) => indexView.setBigUint64(index * 8, BigInt(value), true));
  const indexDigest = await digestBytes(indexBytes);
  const expectedIndexDigest = lineage.sampling.method === 'reservoir.v1'
    ? lineage.sampling.source_indices_sha256
    : snapshot.parsed_source_indices_sha256;
  requireContract(typeof expectedIndexDigest === 'string' && indexDigest === expectedIndexDigest);

  requireContract(await digest(runtimeManifest.identity) === await digest(report.runtime));
  requireContract(await digest(runtimeManifest.source) === report.runtime.source_digest);
  requireContract(await digest(runtimeManifest.environment) === report.runtime.environment_digest);

  return cloneFrozenJson({
    schema_version: 'treeq.run-bundle.v1',
    report,
    snapshot,
    runtime_manifest: runtimeManifest,
  });
}
