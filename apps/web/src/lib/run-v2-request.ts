import { parseRunRequest, type RunRequest } from './run-contract';

export const RUN_QUANTITIES = [
  { id: 'dbh', label: 'DBH candidate', note: 'ผล geometry เป็น provisional เมื่อ protocol ให้ค่าได้' },
  { id: 'total_height', label: 'Total tree height', note: 'ปัจจุบันปฏิเสธเมื่อยืนยันยอดและฐานไม่ได้' },
  { id: 'observed_vertical_extent', label: 'Observed vertical extent', note: 'ระยะ Z ของจุดที่วิเคราะห์ ไม่ใช่ความสูงทั้งต้น' },
  { id: 'wood_density', label: 'Wood density', note: 'ยังไม่มีค่าความหนาแน่นรายต้นใน Run v2' },
  { id: 'agb', label: 'Aboveground biomass', note: 'ยังไม่รองรับการคำนวณใน Run v2' },
  { id: 'bgb', label: 'Belowground biomass', note: 'ยังไม่รองรับการคำนวณใน Run v2' },
  { id: 'aboveground_carbon', label: 'Aboveground carbon', note: 'ยังไม่รองรับการคำนวณใน Run v2' },
  { id: 'total_biomass_carbon', label: 'Total biomass carbon', note: 'ยังไม่รองรับการคำนวณใน Run v2' },
  { id: 'co2eq_stock', label: 'CO₂e stock', note: 'ยังไม่รองรับการคำนวณใน Run v2' },
] as const satisfies ReadonlyArray<{
  id: RunRequest['requested_quantities'][number];
  label: string;
  note: string;
}>;

export type RunQuantity = RunRequest['requested_quantities'][number];
export type SourceUnits = '' | 'm' | 'cm';
export type DatumStrategy = '' | 'explicit' | 'estimate';

export interface RunRequestDraft {
  requestId: string;
  units: SourceUnits;
  axesDeclared: boolean;
  isolatedTreeDeclared: boolean;
  acquisition: 'tls' | 'unknown';
  leafState: 'leaf_on' | 'leaf_off' | 'unknown';
  datumStrategy: DatumStrategy;
  sourceZ: string;
  sourceReference: string;
  requestedQuantities: RunQuantity[];
}

export class RunRequestInputError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'RunRequestInputError';
  }
}

/** Build only from operator declarations; never infer units, axes, or datum. */
export function buildRunRequest(draft: RunRequestDraft): RunRequest {
  if (!draft.units) throw new RunRequestInputError('โปรดระบุหน่วยพิกัดต้นฉบับจากข้อมูลของไฟล์');
  if (!draft.axesDeclared) throw new RunRequestInputError('โปรดยืนยันว่าแกนพิกัดเป็น XYZ และแกน Z ชี้ขึ้น');
  if (!draft.isolatedTreeDeclared) throw new RunRequestInputError('โปรดยืนยันว่าไฟล์นี้เป็นต้นไม้เดี่ยว');
  if (!draft.datumStrategy) throw new RunRequestInputError('โปรดเลือกวิธีระบุ datum');
  if (draft.requestedQuantities.length === 0) throw new RunRequestInputError('โปรดเลือกปริมาณอย่างน้อยหนึ่งรายการ');

  let datum: RunRequest['input']['datum'];
  if (draft.datumStrategy === 'explicit') {
    const sourceZ = draft.sourceZ.trim();
    const sourceReference = draft.sourceReference.trim();
    if (!sourceZ || !Number.isFinite(Number(sourceZ))) {
      throw new RunRequestInputError('ค่า datum Z ต้องเป็นตัวเลขในหน่วยพิกัดต้นฉบับ');
    }
    if (!sourceReference) throw new RunRequestInputError('โปรดระบุแหล่งอ้างอิงของ datum');
    datum = {
      strategy: 'explicit',
      source_z: Number(sourceZ),
      source_reference: sourceReference,
      estimator: null,
    };
  } else {
    datum = {
      strategy: 'estimate',
      source_z: null,
      source_reference: null,
      estimator: 'lowest-populated-bin.v1',
    };
  }

  return parseRunRequest({
    schema_version: 'treeq.run-request.v2',
    protocol_version: 'treeq.isolated-tree.v1',
    request_id: draft.requestId,
    input: {
      mode: 'isolated_tree',
      format: 'ply',
      units: draft.units,
      axes: 'xyz_z_up',
      isolated_tree_declared: draft.isolatedTreeDeclared,
      acquisition: draft.acquisition,
      leaf_state: draft.leafState,
      datum,
    },
    requested_quantities: draft.requestedQuantities,
  });
}
