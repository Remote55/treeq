import type { LegacyAssessment } from '../../lib/generated/legacy-analysis-v1';

/** Reporting readiness is separate from execution success and artifact integrity. */
export function LegacyAssessmentNotice({ assessment }: { assessment?: LegacyAssessment | null }) {
  return (
    <section aria-label="ความพร้อมของผลหลัก" className="rounded-xl border border-evidence-amber bg-gallery-ivory p-4 text-forest-ink">
      <p className="text-xs font-medium text-canopy">ผลหลักตามเกณฑ์รายงาน</p>
      <p className="mt-1 text-xl font-semibold">ยังรายงานไม่ได้</p>
      <p className="mt-2 text-xs leading-6 text-canopy">
        {assessment?.execution === 'completed' ? 'การคำนวณเสร็จแล้ว แต่' : ''}
        รายงานรุ่นเดิมไม่มีบริบทวิธีวัด จุดอ้างอิง และสมมติฐานรายค่าครบพอสำหรับเกณฑ์นี้
        ค่าที่รายงานได้ด้านล่างแสดงเป็นค่าชั่วคราว
        ส่วนค่าที่ไม่มีหรือไม่ผ่านเกณฑ์จะแสดงว่า “ยังรายงานไม่ได้”
      </p>
      <p className="mt-1 text-xs leading-6 text-canopy">
        สถานะนี้บอกความพร้อมของหลักฐาน ไม่ใช่ผลทดสอบความแม่นยำใหม่
        ยอดเดิมอาจรวมเฉพาะต้นที่คำนวณได้ และช่วงค่าประมาณไม่ใช่ช่วงความเชื่อมั่น 95%
      </p>
    </section>
  );
}
