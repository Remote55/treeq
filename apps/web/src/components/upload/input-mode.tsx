import type { InputMode } from '../../lib/api';

/**
 * The question every upload has to answer, shared by the viewer and /demo.
 *
 * It has no default. Each hint says what the wrong answer does, because neither
 * mistake raises an error: one reads the diameter less accurately or refuses it,
 * the other reports a whole plot as one tree.
 */
const INPUT_MODES: ReadonlyArray<{ value: InputMode; label: string; hint: string }> = [
  {
    value: 'single_tree',
    label: 'ต้นไม้ต้นเดียว',
    hint: 'ตัดมาเฉพาะต้นเดียวแล้ว ถ้ายังมีต้นอื่นติดมา ระบบจะนับรวมเป็นต้นเดียวและตัวเลขจะผิด',
  },
  {
    value: 'plot',
    label: 'ทั้งแปลง',
    hint: 'มีหลายต้นและมีพื้นดินติดมาด้วย ถ้าในไฟล์มีแค่ต้นเดียว ขนาดที่วัดได้จะคลาดเคลื่อนมากกว่า หรือวัดไม่ได้เลย',
  },
];

export function InputModeChoice({
  value,
  onChange,
  disabled,
}: {
  value: InputMode | null;
  onChange: (mode: InputMode) => void;
  disabled: boolean;
}) {
  return (
    <fieldset disabled={disabled}>
      <legend className="text-sm font-medium">ไฟล์นี้เป็นต้นไม้ต้นเดียวหรือทั้งแปลง</legend>
      <div className="mt-1.5 grid max-w-2xl gap-2 sm:grid-cols-2">
        {INPUT_MODES.map((option) => (
          <label
            key={option.value}
            className="flex cursor-pointer items-start gap-2 rounded-lg border border-hairline bg-paper p-3 text-sm has-[:checked]:border-moss"
          >
            <input
              type="radio"
              name="input-mode"
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
              className="focus-ring mt-0.5 size-4 shrink-0 accent-primary"
            />
            <span>
              <span className="block font-medium">{option.label}</span>
              <span className="mt-0.5 block text-xs text-forest-ink/70">{option.hint}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** Points the disabled analyse button at the reason it is disabled. */
export const INPUT_MODE_NEEDED_ID = 'input-mode-needed';

export function InputModeNeeded() {
  return (
    <p id={INPUT_MODE_NEEDED_ID} className="text-sm text-forest-ink/70">
      เลือกก่อนว่าไฟล์นี้เป็นต้นไม้ต้นเดียวหรือทั้งแปลง แล้วจึงวิเคราะห์ได้
    </p>
  );
}

/** For a plot run that measured nothing. One tree on its own is a common cause. */
export function NoTreesInPlotNote() {
  return (
    <p
      className="rounded-xl border border-evidence-amber bg-gallery-ivory p-3.5 text-sm text-deep-forest"
      role="status"
    >
      วัดต้นไม้ในไฟล์นี้ไม่ได้เลยเมื่อวิเคราะห์แบบทั้งแปลง ถ้าในไฟล์มีต้นไม้ต้นเดียว ให้เลือก
      “ต้นไม้ต้นเดียว” ด้านบนแล้ววิเคราะห์อีกครั้ง
    </p>
  );
}
