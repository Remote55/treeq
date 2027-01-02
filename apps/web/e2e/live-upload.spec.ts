import { createHmac } from 'node:crypto';
import { readFileSync } from 'node:fs';
import path from 'node:path';

import { expect, test, type Page } from '@playwright/test';

/**
 * A live analysis, in a browser, against a stand-in API.
 *
 * Both pages take the handoff the launcher puts in the link, so these tests
 * reach the real upload code without a backend. Nothing here says anything about
 * the numbers: the answers come from the shared contract fixture.
 */

const API = 'http://127.0.0.1:8000';
const TOKEN = 'ab'.repeat(32);
const HANDOFF = `#api=${encodeURIComponent(API)}&token=${TOKEN}`;
const SCAN = path.resolve(__dirname, '../public/demo/scholar-tree-viewer.ply');

const fixture = JSON.parse(
  readFileSync(path.resolve(__dirname, '../../../contracts/fixtures/legacy-analysis-v1.json'), 'utf8'),
).base;

const CORS = {
  'access-control-allow-origin': '*',
  'access-control-allow-headers': '*',
  'access-control-allow-methods': '*',
};

/** Answers as the API would, and keeps the mode each upload asked for. */
async function standInForTheApi(page: Page): Promise<string[]> {
  const asked: string[] = [];
  await page.route(`${API}/**`, async (route) => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: CORS });

    if (pathname.endsWith('/health/demo-ready')) {
      const challenge = request.headers()['x-treeq-demo-challenge'];
      const proof = createHmac('sha256', Buffer.from(TOKEN, 'hex')).update(challenge).digest('hex');
      return route.fulfill({
        headers: CORS,
        json: { pipeline_version: '0.4.0', challenge_hmac: proof },
      });
    }

    if (pathname.endsWith('/upload/analyze')) {
      const body = request.postDataBuffer()?.toString('latin1') ?? '';
      const mode = body.match(/name="input_mode"\r\n\r\n(\w+)/)?.[1] ?? 'not sent';
      asked.push(mode);
      // What the pipeline does with one tree sent as a plot: 200, and no trees.
      const answer =
        mode === 'single_tree'
          ? fixture
          : {
              ...fixture,
              summary: { total_trees: 0, total_carbon_kg: 0, total_co2eq_kg: 0 },
              trees: [],
              diagnostics: null,
              assessment: null,
            };
      return route.fulfill({
        headers: CORS,
        json: { ...answer, metadata: { ...answer.metadata, input_mode: mode } },
      });
    }
    return route.fulfill({ status: 404, headers: CORS, json: {} });
  });
  return asked;
}

test('/demo asks what the file holds before it sends anything', async ({ page }) => {
  const asked = await standInForTheApi(page);
  await page.goto(`/demo${HANDOFF}`);

  const start = page.getByRole('button', { name: 'เริ่มวิเคราะห์' });
  await page.locator('input[type="file"]').setInputFiles(SCAN);
  await expect(start).toBeDisabled();

  // The wrong answer first: no trees, and the page says where to go next.
  await page.getByRole('radio', { name: /^ทั้งแปลง/ }).check();
  await start.click();
  await expect(page.getByText('วัดต้นไม้ในไฟล์นี้ไม่ได้เลย')).toBeVisible();

  // Changing the answer drops that result and keeps the file.
  await page.getByRole('radio', { name: /^ต้นไม้ต้นเดียว/ }).check();
  await expect(page.getByText('วัดต้นไม้ในไฟล์นี้ไม่ได้เลย')).toHaveCount(0);
  await expect(page.getByText('scholar-tree-viewer.ply')).toBeVisible();
  await start.click();
  await expect(page.getByRole('heading', { name: /^ผลจากไฟล์/ })).toBeVisible();
  // Measured and excluded trees share the table.
  await expect(page.locator('table tbody tr')).toHaveCount(
    fixture.trees.length + fixture.diagnostics.excluded_segments.length,
  );

  expect(asked).toEqual(['plot', 'single_tree']);
});

/**
 * The 3D canvas carries its width in pixels. Below the two-column layout the
 * grid had one implicit `auto` column, which will not go narrower than its
 * content, so the canvas held the page open at whatever width it last had.
 * Loading the page narrow hides this; only shrinking an open window shows it.
 */
test('the viewer shrinks with its window while a result is open', async ({ page }) => {
  await standInForTheApi(page);
  await page.goto(`/dashboard/viewer${HANDOFF}`);
  await page.locator('input[type="file"]').setInputFiles(SCAN);
  await page.getByRole('radio', { name: /^ต้นไม้ต้นเดียว/ }).check();
  await page.getByRole('button', { name: 'วิเคราะห์คาร์บอน' }).click();
  await expect(page.locator('table')).toBeVisible();

  // One step, looked up afresh: the viewer replaces its canvas when its shape
  // changes, so a handle from a moment ago can already be off the page.
  const measure = () =>
    page.evaluate(() => {
      const canvas = document.querySelector('canvas');
      const stage = canvas?.closest('section');
      return {
        canvas: canvas?.getBoundingClientRect().width ?? 0,
        stage: stage?.clientWidth ?? Infinity,
        overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      };
    });

  for (const width of [1280, 1000, 900, 768, 640, 390]) {
    await page.setViewportSize({ width, height: 900 });
    // Let the canvas fill its stage before judging the width. Resizing again
    // sooner leaves it at the old, smaller size and the page looks fine.
    await expect
      .poll(
        async () => {
          const { canvas, stage } = await measure();
          return Math.abs(stage - canvas);
        },
        { message: `canvas settles at ${width}px` },
      )
      .toBeLessThanOrEqual(1);

    const { canvas, overflow } = await measure();
    expect(overflow, `sideways overflow at ${width}px`).toBeLessThanOrEqual(0);
    // Not merely clipped: the picture itself has to follow the window.
    expect(canvas, `canvas at ${width}px`).toBeLessThanOrEqual(width);
  }
});
