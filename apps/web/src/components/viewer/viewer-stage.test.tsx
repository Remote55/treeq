import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { ViewerStage } from './viewer-stage';

/**
 * What the stage says about a cloud it cannot colour.
 *
 * The canvas itself does not render here - it waits for a measured aspect that
 * only a real layout provides - which is exactly why these notes are worth a
 * unit test: they are the part of the stage that makes a claim.
 */

function render(props: { labelled: boolean; analysed?: boolean }) {
  return renderToStaticMarkup(
    <ViewerStage
      title="แปลงทดสอบ"
      evidenceLabel="ทดสอบ"
      positions={new Float32Array([0, 0, 0])}
      classes={new Uint8Array([0])}
      {...props}
    />,
  );
}

describe('ViewerStage — what it says about an unclassified cloud', () => {
  it('describes missing labels without promising an available backend', () => {
    const markup = render({ labelled: false });

    expect(markup).toContain('ไฟล์นี้ไม่มีป้ายกำกับ');
    expect(markup).toContain('backend ที่พร้อมใช้งาน');
    expect(markup).not.toContain('ระบายสีให้');
  });

  it('still tells the truth when analysis ran but no cloud came back', () => {
    // A completed request can have no usable segments or no downloadable cloud.
    const markup = render({ labelled: false, analysed: true });

    expect(markup).toContain('มีผลวิเคราะห์แล้ว');
    expect(markup).not.toContain('ระบบแยกลำต้นกับใบไปแล้ว');
    expect(markup).toContain('ยังเป็นสีเดียว');
  });

  it('shows the class legend only for a cloud that carries classes', () => {
    expect(render({ labelled: true })).toContain('(Wood)');
    expect(render({ labelled: false })).not.toContain('(Wood)');
    expect(render({ labelled: false, analysed: true })).not.toContain('(Wood)');
  });
});
