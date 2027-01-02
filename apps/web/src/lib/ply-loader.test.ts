import { afterEach, describe, expect, it, vi } from "vitest";
import { readFile } from "node:fs/promises";

import { decimate, parsePly } from "./ply-loader";
import { MAX_UPLOAD_BYTES, MAX_UPLOAD_POINTS } from "./upload-limits";

const enc = new TextEncoder();

function asciiPly(count: string, body = "1 2 3\n", properties = "property float x\nproperty float y\nproperty float z\n"): ArrayBuffer {
  return enc.encode(`ply\nformat ascii 1.0\nelement vertex ${count}\n${properties}end_header\n${body}`).buffer;
}

/** Record attempted output allocations, refusing unsafe ones before they happen. */
function guardPositionAllocations(maxLength = 30): number[] {
  const lengths: number[] = [];
  vi.stubGlobal("Float32Array", new Proxy(Float32Array, {
    construct(target, args) {
      const length = args[0] as number;
      lengths.push(length);
      if (length > maxLength) throw new Error("TEST GUARD: excessive output allocation");
      return Reflect.construct(target, args);
    },
  }));
  return lengths;
}

afterEach(() => { vi.unstubAllGlobals(); });

describe('parsePly semantic label integrity', () => {
  it.each(['leaf', 'NaN', '-1', '256', '1.5', '1garbage'])(
    'does not convert invalid ASCII class %s into a wood or leaf label',
    (label) => {
      const input = asciiPly('1', `1 2 3 ${label}\n`,
        'property float x\nproperty float y\nproperty float z\nproperty float class\n');
      expect(() => parsePly(input)).toThrow(/class/i);
    },
  );

  it('does not convert a nonfinite binary class into wood', () => {
    const header = enc.encode('ply\nformat binary_little_endian 1.0\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nproperty float class\nend_header\n');
    const data = new Uint8Array(header.length + 16);
    data.set(header);
    const view = new DataView(data.buffer, header.length);
    [1, 2, 3, NaN].forEach((value, index) => view.setFloat32(index * 4, value, true));
    expect(() => parsePly(data.buffer)).toThrow(/class/i);
  });
});

describe("parsePly resource and header boundaries", () => {
  it.each(["1000000000", String(MAX_UPLOAD_POINTS + 1), "-1", "NaN", "Infinity", "1.5", "1e3", "2garbage", "9007199254740993"])(
    "rejects invalid or excessive vertex count %s before output allocation",
    (count) => {
      const buffer = asciiPly(count);
      const allocations = guardPositionAllocations();
      expect(() => parsePly(buffer)).toThrow(/PLY.*vertex count/i);
      expect(allocations).toEqual([]);
    },
  );

  it("rejects an oversized buffer before reading or allocating output", () => {
    const buffer = asciiPly("1");
    // Exercise the byte-length guard without allocating a 100 MB fixture.
    Object.defineProperty(buffer, "byteLength", { value: MAX_UPLOAD_BYTES + 1 });
    const allocations = guardPositionAllocations();
    expect(() => parsePly(buffer)).toThrow(/PLY.*byte.*limit/i);
    expect(allocations).toEqual([]);
  });

  it("rejects a header over 64 KiB before allocating output", () => {
    const buffer = enc.encode(new TextDecoder().decode(asciiPly("1")).replace("format ascii", `comment ${"x".repeat(65_536)}\nformat ascii`)).buffer;
    const allocations = guardPositionAllocations();
    expect(() => parsePly(buffer)).toThrow(/PLY.*header.*limit/i);
    expect(allocations).toEqual([]);
  });

  it.each([
    ["missing magic", "not_ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nend_header\n1 2 3\n"],
    ["duplicate format", "ply\nformat ascii 1.0\nformat ascii 1.0\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nend_header\n1 2 3\n"],
    ["wrong version", "ply\nformat ascii 2.0\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nend_header\n1 2 3\n"],
    ["missing vertex", "ply\nformat ascii 1.0\nend_header\n"],
    ["duplicate vertex", "ply\nformat ascii 1.0\nelement vertex 1\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nend_header\n1 2 3\n"],
    ["body element before vertex", "ply\nformat ascii 1.0\nelement face 1\nproperty list uchar int vertex_indices\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nend_header\n3 0 1 2\n1 2 3\n"],
    ["unterminated end_header", "ply\nformat ascii 1.0\nelement vertex 0\nproperty float x\nproperty float y\nproperty float z\nend_header"],
  ])("rejects %s with a descriptive error", (_name, header) => {
    const allocations = guardPositionAllocations();
    expect(() => parsePly(enc.encode(header).buffer)).toThrow(/PLY/i);
    expect(allocations).toEqual([]);
  });

  it.each([
    "property float x\nproperty float x\nproperty float y\nproperty float z\n",
    "property float x\nproperty float y\nproperty float z\nproperty float\n",
    "property float x\nproperty float y\nproperty float z\nproperty constructor extra\n",
    "property float x extra\nproperty float y\nproperty float z\n",
  ])("rejects malformed vertex properties before output allocation", (properties) => {
    const buffer = asciiPly("1", "1 2 3 4\n", properties);
    const allocations = guardPositionAllocations();
    expect(() => parsePly(buffer)).toThrow(/PLY.*propert/i);
    expect(allocations).toEqual([]);
  });

  it("does not treat end_header inside a comment as the header terminator", () => {
    const text = new TextDecoder().decode(asciiPly("1")).replace("element vertex", "comment end_header is just a comment\nelement vertex");
    expect(Array.from(parsePly(enc.encode(text).buffer).positions)).toEqual([1, 2, 3]);
  });

  it("accepts a header exactly at the 64 KiB limit", () => {
    const header = new TextDecoder().decode(asciiPly("1", ""));
    const padding = `comment ${"x".repeat(65_536 - header.length - 9)}\n`;
    const text = header.replace("element vertex", `${padding}element vertex`) + "1 2 3\n";
    expect(Array.from(parsePly(enc.encode(text).buffer).positions)).toEqual([1, 2, 3]);
  });

  it("allocates only for actual ascii rows even at the allowed vertex ceiling", () => {
    const buffer = asciiPly(String(MAX_UPLOAD_POINTS), "1 2 3\n4 5 6\n");
    const allocations = guardPositionAllocations(6);
    const cloud = parsePly(buffer);
    expect(allocations).toEqual([6]);
    expect(Array.from(cloud.positions)).toEqual([1, 2, 3, 4, 5, 6]);
    expect(cloud.declaredCount).toBe(MAX_UPLOAD_POINTS);
  });
});

/** Build a binary_little_endian PLY (float x,y,z + uchar class) buffer. */
function buildBinaryPly(points: number[][], classes: number[], options: { count?: number; double?: boolean } = {}): ArrayBuffer {
  const type = options.double ? "double" : "float";
  const size = options.double ? 8 : 4;
  const stride = 3 * size + 1;
  const header =
    "ply\n" +
    "format binary_little_endian 1.0\n" +
    `element vertex ${options.count ?? points.length}\n` +
    `property ${type} x\nproperty ${type} y\nproperty ${type} z\nproperty uchar class\n` +
    "end_header\n";
  const head = enc.encode(header);
  const body = new ArrayBuffer(points.length * stride);
  const dv = new DataView(body);
  for (let i = 0; i < points.length; i++) {
    const o = i * stride;
    for (let axis = 0; axis < 3; axis++) {
      if (options.double) dv.setFloat64(o + axis * size, points[i][axis], true);
      else dv.setFloat32(o + axis * size, points[i][axis], true);
    }
    dv.setUint8(o + 3 * size, classes[i]);
  }
  const out = new Uint8Array(head.length + body.byteLength);
  out.set(head, 0);
  out.set(new Uint8Array(body), head.length);
  return out.buffer;
}

describe("parsePly body safety", () => {
  it.each(["input", "segmented"])("preserves all points from the published frozen %s fixture", async (name) => {
    const bytes = await readFile(new URL(`../../public/demo/${name}.ply`, import.meta.url));
    const cloud = parsePly(Uint8Array.from(bytes).buffer);
    expect(cloud.classes.length).toBe(145_123);
    expect(cloud.positions.length).toBe(435_369);
    expect(cloud.declaredCount).toBe(145_123);
    expect(cloud.positions.every(Number.isFinite)).toBe(true);
    expect(cloud.labelled).toBe(name === "segmented");
  });

  it("handles CRLF, blank lines and the last ascii row without a newline", () => {
    const text = new TextDecoder().decode(asciiPly("2", "\n\t\n1 2 3\n4 5 6")).replace(/\n/g, "\r\n");
    expect(Array.from(parsePly(enc.encode(text).buffer).positions)).toEqual([1, 2, 3, 4, 5, 6]);
  });

  it("keeps a valid empty vertex element empty", () => {
    const cloud = parsePly(asciiPly("0", ""));
    expect(cloud.positions.length).toBe(0);
    expect(cloud.declaredCount).toBe(0);
  });

  it("allocates only for complete binary records, not the declared count", () => {
    const buffer = buildBinaryPly([[1, 2, 3]], [1], { count: MAX_UPLOAD_POINTS });
    const allocations = guardPositionAllocations(3);
    const cloud = parsePly(buffer);
    expect(allocations).toEqual([3]);
    expect(Array.from(cloud.positions)).toEqual([1, 2, 3]);
    expect(cloud.declaredCount).toBe(MAX_UPLOAD_POINTS);
  });

  it.each([NaN, Infinity, -Infinity, 1e40, -1e40])("discards binary coordinates that cannot be finite Float32 values: %s", (invalid) => {
    const buffer = buildBinaryPly([[invalid, 2, 3], [4, 5, 6]], [0, 1], { double: true });
    const cloud = parsePly(buffer);
    expect(Array.from(cloud.positions)).toEqual([4, 5, 6]);
    expect(Array.from(cloud.classes)).toEqual([1]);
    expect(cloud.positions.every(Number.isFinite)).toBe(true);
    expect(cloud.declaredCount).toBe(2);
  });

  it("discards nonfinite float32 binary coordinates without inventing origin points", () => {
    const cloud = parsePly(buildBinaryPly([[1, NaN, 3], [4, 5, Infinity]], [0, 1]));
    expect(cloud.positions.length).toBe(0);
    expect(cloud.classes.length).toBe(0);
    expect(cloud.declaredCount).toBe(2);
  });

  it("discards overflowing ascii coordinates and malformed numeric tokens", () => {
    const cloud = parsePly(asciiPly("3", "1e40 2 3\n1garbage 2 3\n4 5 6\n"));
    expect(Array.from(cloud.positions)).toEqual([4, 5, 6]);
    expect(cloud.positions.every(Number.isFinite)).toBe(true);
    expect(cloud.declaredCount).toBe(3);
  });

  it("does not read trailing element rows as replacement vertices", () => {
    const text = new TextDecoder().decode(asciiPly("1", "NaN 2 3\n3 0 1\n")).replace("end_header", "element face 1\nproperty list uchar int vertex_indices\nend_header");
    expect(parsePly(enc.encode(text).buffer).positions.length).toBe(0);
  });
});

describe("parsePly — ascii", () => {
  it("parses positions and classes from a small ascii sample", () => {
    const ply =
      "ply\nformat ascii 1.0\nelement vertex 3\n" +
      "property float x\nproperty float y\nproperty float z\nproperty uchar class\n" +
      "end_header\n0 0 0 0\n1 2 3 1\n4 5 6 2\n";
    const { positions, classes } = parsePly(enc.encode(ply).buffer);
    expect(Array.from(positions)).toEqual([0, 0, 0, 1, 2, 3, 4, 5, 6]);
    expect(Array.from(classes)).toEqual([0, 1, 2]);
  });

  // This used to answer "ground" for every point of a file that says nothing
  // about classes, which is how five of the six judge test files - real laser
  // scans, coordinates only - came to render as a forest made entirely of
  // floor, under a legend advertising three classes. A raw scan is unlabelled,
  // and the loader has to say so rather than pick the least alarming answer.
  it("reports a file with no class property as unlabelled, and invents nothing", () => {
    const ply =
      "ply\nformat ascii 1.0\nelement vertex 2\n" +
      "property float x\nproperty float y\nproperty float z\n" +
      "end_header\n1 1 1\n2 2 2\n";
    const cloud = parsePly(enc.encode(ply).buffer);
    expect(Array.from(cloud.positions)).toEqual([1, 1, 1, 2, 2, 2]);
    expect(cloud.labelled).toBe(false);
  });

  it("reports a file that does carry classes as labelled", () => {
    const ply =
      "ply\nformat ascii 1.0\nelement vertex 2\n" +
      "property float x\nproperty float y\nproperty float z\nproperty uchar class\n" +
      "end_header\n1 1 1 0\n2 2 2 1\n";
    expect(parsePly(enc.encode(ply).buffer).labelled).toBe(true);
  });
});

describe("parsePly — binary_little_endian", () => {
  it("round-trips a hand-built binary buffer", () => {
    const buf = buildBinaryPly(
      [
        [1, 2, 3],
        [4, 5, 6],
      ],
      [0, 1],
    );
    const { positions, classes } = parsePly(buf);
    expect(Array.from(positions)).toEqual([1, 2, 3, 4, 5, 6]);
    expect(Array.from(classes)).toEqual([0, 1]);
  });

  it("handles a property order with class before xyz is still matched by name", () => {
    // class first, then x/y/z — parser must locate by property name, not order
    const header =
      "ply\nformat binary_little_endian 1.0\nelement vertex 1\n" +
      "property uchar class\nproperty float x\nproperty float y\nproperty float z\n" +
      "end_header\n";
    const head = enc.encode(header);
    const body = new ArrayBuffer(13);
    const dv = new DataView(body);
    dv.setUint8(0, 1);
    dv.setFloat32(1, 7, true);
    dv.setFloat32(5, 8, true);
    dv.setFloat32(9, 9, true);
    const out = new Uint8Array(head.length + 13);
    out.set(head, 0);
    out.set(new Uint8Array(body), head.length);
    const { positions, classes } = parsePly(out.buffer);
    expect(Array.from(positions)).toEqual([7, 8, 9]);
    expect(Array.from(classes)).toEqual([1]);
  });
});

describe("decimate", () => {
  it("carries the labelled flag through, so a big raw scan stays honest", () => {
    const n = 500;
    const cloud = {
      positions: new Float32Array(n * 3),
      classes: new Uint8Array(n),
      labelled: false,
    };
    expect(decimate(cloud, 100).labelled).toBe(false);
    expect(decimate({ ...cloud, labelled: true }, 100).labelled).toBe(true);
  });


  it("reduces point count to <= maxPoints", () => {
    const n = 1000;
    const positions = new Float32Array(n * 3);
    const classes = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      positions[i * 3] = i; // x encodes the original index
      classes[i] = i % 3;
    }
    const out = decimate({ positions, classes, labelled: true }, 100);
    expect(out.classes.length).toBeLessThanOrEqual(100);
    expect(out.positions.length).toBe(out.classes.length * 3);
  });

  it("keeps positions and classes paired", () => {
    const n = 1000;
    const positions = new Float32Array(n * 3);
    const classes = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      positions[i * 3] = i;
      classes[i] = i % 3;
    }
    const out = decimate({ positions, classes, labelled: true }, 100);
    for (let j = 0; j < out.classes.length; j++) {
      // original invariant: class === x % 3; must survive decimation
      expect(out.classes[j]).toBe(out.positions[j * 3] % 3);
    }
  });

  it("is a no-op when under the limit", () => {
    const positions = new Float32Array([0, 0, 0, 1, 1, 1]);
    const classes = new Uint8Array([0, 1]);
    const out = decimate({ positions, classes, labelled: true }, 100);
    expect(out.classes.length).toBe(2);
    expect(Array.from(out.positions)).toEqual([0, 0, 0, 1, 1, 1]);
  });

  it("is deterministic (seeded)", () => {
    const n = 500;
    const positions = new Float32Array(n * 3);
    const classes = new Uint8Array(n);
    for (let i = 0; i < n; i++) positions[i * 3] = i;
    const a = decimate({ positions, classes, labelled: true }, 50);
    const b = decimate({ positions, classes, labelled: true }, 50);
    expect(Array.from(a.positions)).toEqual(Array.from(b.positions));
  });
});

describe("a header that lies about how many points there are", () => {
  /**
   * The count in a PLY header is a claim by whoever wrote the file, and this
   * loader is handed files by users. It used to allocate from that claim and
   * never trim, so an over-declared header produced a cloud padded with zeroes
   * at the origin — rendered, and counted anywhere the array length was read.
   */

  function asciiWithDeclaredCount(declared: number, rows: string[]): ArrayBuffer {
    const text =
      "ply\nformat ascii 1.0\n" +
      `element vertex ${declared}\n` +
      "property float x\nproperty float y\nproperty float z\nproperty uchar class\n" +
      "end_header\n" +
      rows.join("\n") +
      "\n";
    return enc.encode(text).buffer as ArrayBuffer;
  }

  it("keeps only the points the ascii body actually contains", () => {
    const cloud = parsePly(
      asciiWithDeclaredCount(1_000_000, ["0 0 0 0", "1 1 1 1", "2 2 2 0"]),
    );

    expect(cloud.classes.length).toBe(3);
    expect(cloud.positions.length).toBe(9);
    expect(cloud.declaredCount).toBe(1_000_000);
  });

  it("does not invent points at the origin", () => {
    const cloud = parsePly(asciiWithDeclaredCount(50, ["5 6 7 1"]));

    expect(Array.from(cloud.positions)).toEqual([5, 6, 7]);
  });

  it("skips a row that is not three numbers rather than reading it as 0,0,0", () => {
    const cloud = parsePly(
      asciiWithDeclaredCount(4, ["1 1 1 0", "garbage row here", "3 3 3 1"]),
    );

    expect(cloud.classes.length).toBe(2);
    expect(Array.from(cloud.positions)).toEqual([1, 1, 1, 3, 3, 3]);
  });

  it("survives a binary body shorter than the header claims", () => {
    // 2 real points, header rewritten to claim 10_000. Reading past the body
    // throws RangeError on a DataView, which took the viewer down entirely.
    const real = buildBinaryPly(
      [
        [1, 2, 3],
        [4, 5, 6],
      ],
      [0, 1],
    );
    const text = new TextDecoder().decode(new Uint8Array(real).subarray(0, 200));
    const headerEnd = text.indexOf("end_header\n") + "end_header\n".length;
    const patchedHeader = text
      .slice(0, headerEnd)
      .replace("element vertex 2", "element vertex 10000");
    const head = enc.encode(patchedHeader);
    const body = new Uint8Array(real).subarray(headerEnd);
    const out = new Uint8Array(head.length + body.length);
    out.set(head, 0);
    out.set(body, head.length);

    const cloud = parsePly(out.buffer);

    expect(cloud.classes.length).toBe(2);
    expect(Array.from(cloud.positions)).toEqual([1, 2, 3, 4, 5, 6]);
    expect(cloud.declaredCount).toBe(10000);
  });

  it("leaves an honest file untouched", () => {
    const cloud = parsePly(
      buildBinaryPly(
        [
          [1, 1, 1],
          [2, 2, 2],
        ],
        [0, 1],
      ),
    );

    expect(cloud.classes.length).toBe(2);
    expect(cloud.declaredCount).toBe(2);
  });
});
