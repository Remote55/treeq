/** Reporting policy for legacy values. It does not create missing run evidence. */
import type {
  AnalyzeExcludedSegment,
  LegacyAssessment,
} from './generated/legacy-analysis-v1';

export interface LegacyAssessmentInput {
  metadata: { status: string };
  trees: Array<{
    tree_id: number;
    dbh_cm: number;
    height_m: number;
    carbon_kg?: number | null;
    co2eq_kg?: number | null;
  }>;
  diagnostics?: { excluded_segments?: AnalyzeExcludedSegment[] | null } | null;
}

const QUANTITIES = [
  ['dbh', 'cm', 'dbh_cm'],
  ['height', 'm', 'height_m'],
  ['carbon_stock', 'kg C', 'carbon_kg'],
  ['co2_stock_mass', 'kg CO2e', 'co2eq_kg'],
] as const;

/** Requires a completed legacy result; never infers completion from mere rows. */
export function buildLegacyAssessment(input: LegacyAssessmentInput): LegacyAssessment {
  if (input.metadata.status !== 'ok') throw new Error('Legacy execution status is not completed.');
  return {
    schema_version: 'treeq.legacy-assessment.v1',
    policy_version: 'legacy-reporting-policy.v1',
    status_origin: 'legacy_adapter',
    execution: 'completed',
    assessed_quantities: ['dbh', 'height', 'carbon_stock', 'co2_stock_mass'],
    completeness: 'refused',
    entities: input.trees.map((tree) => ({
      tree_id: tree.tree_id,
      quantities: QUANTITIES.map(([name, unit, source_field]) => {
        const value = tree[source_field] ?? null;
        const invalidGeometry = (name === 'dbh' || name === 'height') && value != null && value <= 0;
        return {
          name,
          unit,
          value: invalidGeometry ? null : value,
          status: value == null || invalidGeometry ? 'refused' : 'provisional',
          reason_codes: [invalidGeometry ? 'NON_POSITIVE_LEGACY_MEASUREMENT'
            : value == null ? 'NOT_REPORTED_IN_LEGACY' : 'LEGACY_PROTOCOL_CONTEXT_UNRECORDED'],
          source_field,
        };
      }),
    })),
    legacy_exclusions: input.diagnostics?.excluded_segments?.map((item) => ({ ...item })) ?? null,
    primary_carbon_kg: null,
    primary_co2eq_kg: null,
  };
}

/** Compare a supplied assessment with the deterministic local policy output. */
export function sameAssessment(left: unknown, right: unknown): boolean {
  if (left === right) return true;
  if (left === null || right === null || typeof left !== 'object' || typeof right !== 'object') {
    return false;
  }
  if (Array.isArray(left) || Array.isArray(right)) {
    return Array.isArray(left) && Array.isArray(right) && left.length === right.length &&
      left.every((value, index) => sameAssessment(value, right[index]));
  }
  const a = left as Record<string, unknown>;
  const b = right as Record<string, unknown>;
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((key) =>
    Object.prototype.hasOwnProperty.call(b, key) && sameAssessment(a[key], b[key]),
  );
}
