/** Legacy transport validation. This does not promote results to accepted QC. */
import type { InputMode } from './api';
import { AnalyzeResponseSchema, type AnalyzeResponse } from './generated/legacy-analysis-v1';
import { buildLegacyAssessment, sameAssessment } from './legacy-assessment';

export class AnalysisContractError extends Error {
  constructor() {
    // Never include response data, tokens or operator paths in a public error.
    super('Analysis response was invalid.');
    this.name = 'AnalysisContractError';
  }
}

function requireContract(condition: boolean): void {
  if (!condition) throw new AnalysisContractError();
}

function orderedBounds(low?: number | null, high?: number | null): void {
  requireContract(low == null || high == null || low <= high);
}

export function parseAnalyzeResponse(payload: unknown): AnalyzeResponse {
  const parsed = AnalyzeResponseSchema.safeParse(payload);
  if (!parsed.success) throw new AnalysisContractError();
  const result = parsed.data;
  const { metadata, summary, trees, diagnostics } = result;
  const source = metadata.n_source_points;
  if (source != null) {
    requireContract(source >= metadata.n_input_points);
    const fraction = metadata.analysed_point_fraction;
    if (fraction != null) {
      requireContract(
        Math.abs(fraction - metadata.n_input_points / Math.max(source, 1)) <= 0.000050000001,
      );
    }
  }
  requireContract(summary.total_trees === trees.length);
  requireContract(summary.measured_trees == null || summary.measured_trees === trees.length);
  const measuredIds = new Set(trees.map((tree) => tree.tree_id));
  requireContract(measuredIds.size === trees.length);
  requireContract(trees.reduce((sum, tree) => sum + (tree.point_count ?? 0), 0) <= metadata.n_input_points);
  let excludedCount = summary.excluded_trees;
  if (diagnostics?.excluded_segments != null) {
    const segments = diagnostics.excluded_segments;
    const excludedIds = new Set(segments.map((segment) => segment.tree_id));
    requireContract(excludedIds.size === segments.length);
    requireContract(segments.every((segment) => !measuredIds.has(segment.tree_id)));
    requireContract(segments.every((segment) =>
      segment.stage === (segment.reason_code === 'WOOD_EMPTY' ? 'wood_leaf' : 'qsm'),
    ));
    requireContract(excludedCount == null || excludedCount === segments.length);
    excludedCount = segments.length;
  }
  if (summary.detected_trees != null) {
    requireContract(summary.detected_trees >= trees.length);
    requireContract(excludedCount == null || summary.detected_trees === trees.length + excludedCount);
  }
  orderedBounds(summary.total_co2eq_low_kg, summary.total_co2eq_high_kg);
  for (const tree of trees) orderedBounds(tree.co2eq_low_kg, tree.co2eq_high_kg);
  const assessment = buildLegacyAssessment(result);
  requireContract(result.assessment == null || sameAssessment(result.assessment, assessment));
  return { ...result, assessment };
}

/**
 * The same check, for a request that said what its file holds.
 *
 * An API older than that field ignores it, measures the file as a plot and says
 * nothing, so a missing mode means "plot" and not "as requested".
 */
export function parseAnalyzeResponseFor(inputMode: InputMode, payload: unknown): AnalyzeResponse {
  const result = parseAnalyzeResponse(payload);
  requireContract((result.metadata.input_mode ?? 'plot') === inputMode);
  return result;
}
