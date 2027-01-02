"""Canonical legacy v1 transport, not the future scientific RunReport.

Generate JSON Schema and Zod/TypeScript with scripts/export_analysis_contract.py.
Semantic rules also live in the web parser and share cross-language fixtures.
Passing this boundary does not establish scientific validity or certification.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.legacy_assessment import LegacyAssessment
from app.schemas.primitives import JsonInteger as Count

LEGACY_CONTRACT_VERSION = "treeq.legacy-analysis.v1"

# What the caller said the file holds. Mirrors pipeline.main.InputMode, which
# runs in another virtualenv; test_analyze_schema_tracks_pipeline compares them.
InputMode = Literal["plot", "single_tree"]

NonNegative = Annotated[float, Field(ge=0)]
Fraction = Annotated[float, Field(ge=0, le=1)]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-fA-F]{64}$", min_length=64, max_length=64)]


class LegacyModel(BaseModel):
    # Historical v1 permits additional producer fields. This is compatibility,
    # not the future versioned, extra-forbidden v2 policy.
    model_config = ConfigDict(strict=True, allow_inf_nan=False, extra="ignore")


def _ordered_bounds(low: float | None, high: float | None) -> None:
    if low is not None and high is not None and low > high:
        raise ValueError("Density sensitivity lower bound exceeds upper bound")


class AnalyzeTree(LegacyModel):
    """Reported tree quantities; missing evidence stays unknown."""

    tree_id: Count
    species_sci: str | None = None
    species_confidence: Fraction | None = None
    dbh_cm: NonNegative
    height_m: NonNegative
    crown_radius_m: NonNegative | None = None
    volume_m3: NonNegative | None = None
    # Legacy total biomass includes AGB + BGB; do not relabel it as AGB.
    biomass_kg: NonNegative | None = None
    carbon_kg: NonNegative | None = None
    co2eq_kg: NonNegative | None = None
    # Density sensitivity, not a full uncertainty interval or confidence level.
    co2eq_low_kg: NonNegative | None = None
    co2eq_high_kg: NonNegative | None = None
    uncertainty_basis: str | None = None
    # Model disagreement is not independent validation: inputs are shared.
    co2eq_volume_route_kg: NonNegative | None = None
    method_disagreement: NonNegative | None = None
    # Fit diagnostics are not known measurement accuracy for this tree.
    dbh_fit_quality: Fraction | None = None
    crown_resolved_fraction: Fraction | None = None
    location: dict[str, float] = Field(default_factory=dict)
    point_count: Count | None = None
    wood_leaf_iou: Fraction | None = None

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        _ordered_bounds(self.co2eq_low_kg, self.co2eq_high_kg)
        return self


class AnalyzeExcludedSegment(LegacyModel):
    """A tree the pipeline saw but did not measure, not separate DBH/H quality gates."""

    tree_id: Count
    stage: Literal["wood_leaf", "qsm"]
    reason_code: Literal["WOOD_EMPTY", "QSM_INVALID", "QSM_LOW_FIT_QUALITY"]

    @model_validator(mode="after")
    def check_stage(self) -> Self:
        expected = "wood_leaf" if self.reason_code == "WOOD_EMPTY" else "qsm"
        if self.stage != expected:
            raise ValueError("Exclusion stage contradicts reason code")
        return self


class AnalyzeDiagnostics(LegacyModel):
    excluded_segments: list[AnalyzeExcludedSegment] | None = None


class AnalyzeSummary(LegacyModel):
    """Legacy reported totals; no implied primary pool or complete coverage."""

    total_trees: Count
    total_carbon_kg: NonNegative
    total_co2eq_kg: NonNegative
    detected_trees: Count | None = None
    measured_trees: Count | None = None
    excluded_trees: Count | None = None
    total_co2eq_low_kg: NonNegative | None = None
    total_co2eq_high_kg: NonNegative | None = None

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        _ordered_bounds(self.total_co2eq_low_kg, self.total_co2eq_high_kg)
        return self


class AnalyzeMetadata(LegacyModel):
    """Producer identity; no fabricated protocol, datum or original-byte hash."""

    pipeline_version: str
    git_commit: str
    git_dirty: bool
    wood_leaf_backend: str
    # Absent from results stored before the choice existed. Unknown, not "plot".
    input_mode: InputMode | None = None
    # Sampled XYZ before height normalization, contiguous little-endian float64.
    # This is NOT a hash of the original upload file.
    input_sha256: Sha256
    checkpoint_sha256: Sha256 | None = None
    algorithms: dict[str, str]
    evidence_status: str
    candidate_status: str
    n_input_points: Count
    n_source_points: Count | None = None
    analysed_point_fraction: Fraction | None = None
    status: Literal["ok"]
    input_file: str | None = None

    @model_validator(mode="after")
    def check_sampling(self) -> Self:
        source = self.n_source_points
        if source is not None:
            if source < self.n_input_points:
                raise ValueError("Source point count is below analysed count")
            fraction = self.analysed_point_fraction
            # The producer rounds to four decimals, including empty-input 0.
            if fraction is not None and abs(
                fraction - self.n_input_points / max(source, 1)
            ) > 0.000050000001:
                raise ValueError("Analysed fraction contradicts recorded point counts")
        return self


class AnalyzeResponse(LegacyModel):
    """POST /v1/upload/analyze response with legacy compatibility semantics."""

    metadata: AnalyzeMetadata
    summary: AnalyzeSummary
    trees: list[AnalyzeTree]
    diagnostics: AnalyzeDiagnostics | None = None
    # Temporary handle, not proof of successful visualisation or download.
    segmented_cloud_id: str | None = None
    assessment: LegacyAssessment | None = None

    @model_validator(mode="after")
    def check_counts_and_ids(self) -> Self:
        summary = self.summary
        if summary.total_trees != len(self.trees):
            raise ValueError("Total tree count differs from reported rows")
        if summary.measured_trees is not None and summary.measured_trees != len(self.trees):
            raise ValueError("Measured tree count differs from reported rows")
        measured_ids = [tree.tree_id for tree in self.trees]
        if len(set(measured_ids)) != len(measured_ids):
            raise ValueError("Duplicate measured tree IDs")
        if sum(tree.point_count or 0 for tree in self.trees) > self.metadata.n_input_points:
            raise ValueError("Reported tree points exceed analysed input points")
        excluded_count = summary.excluded_trees
        if self.diagnostics is not None and self.diagnostics.excluded_segments is not None:
            excluded_ids = [item.tree_id for item in self.diagnostics.excluded_segments]
            if len(set(excluded_ids)) != len(excluded_ids):
                raise ValueError("Duplicate excluded tree IDs")
            if set(measured_ids) & set(excluded_ids):
                raise ValueError("Measured and excluded IDs overlap")
            if excluded_count is not None and excluded_count != len(excluded_ids):
                raise ValueError("Excluded count differs from diagnostics")
            excluded_count = len(excluded_ids)
        if summary.detected_trees is not None:
            if summary.detected_trees < len(self.trees):
                raise ValueError("Detected count is below measured count")
            if excluded_count is not None and summary.detected_trees != len(self.trees) + excluded_count:
                raise ValueError("Detected count differs from measured plus excluded")
        if self.assessment is not None:
            # Pure policy function; deferred import avoids schema/adapter cycles.
            from app.services.legacy_assessment import build_legacy_assessment

            if self.assessment != build_legacy_assessment(self):
                raise ValueError("Attached assessment contradicts the legacy result")
        return self
