/**
 * Client-side PLY loader for the 3D viewer (ply-viewer spec §3.2).
 *
 * Parses ascii + binary_little_endian PLY into the same {positions, classes}
 * shape the demo generator uses, then decimates large clouds so the browser
 * stays responsive. Properties are located by name (x, y, z float + class
 * uchar); a file without a `class` property is reported as unlabelled rather
 * than assigned a class it never carried.
 *
 * Out of scope: binary_big_endian, per-tree clouds, streaming/octree.
 */

import { type PointCloud } from "./demo-pointcloud";
import { MAX_UPLOAD_BYTES, MAX_UPLOAD_POINTS } from "./upload-limits";

interface PlyProperty {
  name: string;
  type: string;
  size: number;
}

const TYPE_SIZE: Record<string, number> = {
  char: 1, uchar: 1, int8: 1, uint8: 1,
  short: 2, ushort: 2, int16: 2, uint16: 2,
  int: 4, uint: 4, int32: 4, uint32: 4,
  float: 4, float32: 4, double: 8, float64: 8,
};

const asciiDecoder = new TextDecoder("latin1");
// Scalar vertex headers are small; bound scanning/metadata independently of body size.
const MAX_HEADER_BYTES = 64 * 1024;

/** Tiny seedable PRNG (mulberry32) — keeps decimation deterministic. */
function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

interface ParsedHeader {
  format: "ascii" | "binary_little_endian";
  count: number;
  properties: PlyProperty[];
  bodyStart: number;
}

function parseHeader(bytes: Uint8Array): ParsedHeader {
  const lines: string[] = [];
  let lineStart = 0;
  let bodyStart = -1;
  for (let i = 0; i < Math.min(bytes.length, MAX_HEADER_BYTES); i++) {
    if (bytes[i] !== 0x0a) continue;
    const line = asciiDecoder.decode(bytes.subarray(lineStart, i)).trim();
    lineStart = i + 1;
    if (line === "end_header") {
      bodyStart = i + 1;
      break;
    }
    lines.push(line);
  }
  if (bodyStart < 0) {
    if (bytes.length >= MAX_HEADER_BYTES) {
      throw new Error(`Invalid PLY: header exceeds ${MAX_HEADER_BYTES} byte limit or is unterminated`);
    }
    throw new Error("Invalid PLY: missing newline-terminated end_header");
  }
  if (lines.shift() !== "ply") throw new Error("Invalid PLY: missing ply magic");

  let format: ParsedHeader["format"] | null = null;
  let count: number | null = null;
  const properties: PlyProperty[] = [];
  const propertyNames = new Set<string>();
  let element: string | null = null;

  for (const line of lines) {
    const parts = line.split(/\s+/);
    const directive = parts[0];
    if (!line || directive === "comment" || directive === "obj_info") continue;
    if (directive === "format") {
      if (format || element || parts.length !== 3 || parts[2] !== "1.0") {
        throw new Error("Invalid PLY: expected one format line with version 1.0 before elements");
      }
      const f = parts[1];
      if (f === "ascii") format = "ascii";
      else if (f === "binary_little_endian") format = "binary_little_endian";
      else throw new Error(`Unsupported PLY format: ${f}`);
    } else if (directive === "element") {
      const [, name, token] = parts;
      const n = Number(token);
      if (!format) throw new Error("Invalid PLY: missing format before element");
      if (parts.length !== 3 || !/^\d+$/.test(token) || !Number.isSafeInteger(n)) {
        throw new Error(`Invalid PLY: ${name ?? "element"} count must be a non-negative safe integer`);
      }
      element = name;
      if (name === "vertex") {
        if (count !== null) throw new Error("Invalid PLY: duplicate vertex element");
        if (n > MAX_UPLOAD_POINTS) {
          throw new Error(`Invalid PLY: vertex count exceeds ${MAX_UPLOAD_POINTS} point limit`);
        }
        count = n;
      } else if (count === null && n > 0) {
        throw new Error("Unsupported PLY: nonempty element before vertex");
      }
    } else if (directive === "property") {
      if (!element) throw new Error("Invalid PLY: property without an element");
      if (element !== "vertex") continue;
      if (parts[1] === "list") throw new Error("PLY list properties are unsupported");
      const type = parts[1];
      const name = parts[2];
      if (parts.length !== 3 || propertyNames.has(name)) {
        throw new Error("Invalid PLY: malformed or duplicate vertex property");
      }
      if (!Object.prototype.hasOwnProperty.call(TYPE_SIZE, type)) {
        throw new Error(`Unsupported PLY property type: ${type}`);
      }
      const size = TYPE_SIZE[type];
      propertyNames.add(name);
      properties.push({ name, type, size });
    } else {
      throw new Error(`Invalid PLY: unknown header directive ${directive}`);
    }
  }

  if (!format) throw new Error("Invalid PLY: missing format line");
  if (count === null) throw new Error("Invalid PLY: missing vertex element");
  return { format, count, properties, bodyStart };
}

/** Visit physical vertex rows without splitting the entire (up to 100 MB) body. */
function* asciiRows(bytes: Uint8Array, bodyStart: number, count: number): Generator<[number, number]> {
  let start = bodyStart;
  let nonempty = false;
  let rows = 0;
  for (let i = bodyStart; i <= bytes.length && rows < count; i++) {
    if (i === bytes.length || bytes[i] === 0x0a) {
      if (nonempty) {
        yield [start, i];
        rows++;
      }
      start = i + 1;
      nonempty = false;
    } else if (bytes[i] !== 0x20 && bytes[i] !== 0x09 && bytes[i] !== 0x0d) {
      nonempty = true;
    }
  }
}

function readNumber(view: DataView, offset: number, type: string): number {
  switch (type) {
    case "float":
    case "float32":
      return view.getFloat32(offset, true);
    case "double":
    case "float64":
      return view.getFloat64(offset, true);
    case "uchar":
    case "uint8":
      return view.getUint8(offset);
    case "char":
    case "int8":
      return view.getInt8(offset);
    case "short":
    case "int16":
      return view.getInt16(offset, true);
    case "ushort":
    case "uint16":
      return view.getUint16(offset, true);
    case "int":
    case "int32":
      return view.getInt32(offset, true);
    case "uint":
    case "uint32":
      return view.getUint32(offset, true);
    default:
      throw new Error(`Unsupported PLY property type: ${type}`);
  }
}

function readClass(value: number): number {
  // Bitwise coercion would turn NaN into wood (0) or wrap 256 back to wood.
  // Keep valid byte labels intact and refuse malformed semantic data.
  if (!Number.isInteger(value) || value < 0 || value > 255) {
    throw new Error("Invalid PLY: class must be an integer from 0 to 255");
  }
  return value;
}

/** Parse a PLY (ascii or binary_little_endian) into {positions, classes}. */
export function parsePly(buffer: ArrayBuffer): PointCloud {
  if (buffer.byteLength > MAX_UPLOAD_BYTES) {
    throw new Error(`Invalid PLY: byte length exceeds ${MAX_UPLOAD_BYTES} byte limit`);
  }
  const bytes = new Uint8Array(buffer);
  const { format, count, properties, bodyStart } = parseHeader(bytes);

  const ix = properties.findIndex((p) => p.name === "x");
  const iy = properties.findIndex((p) => p.name === "y");
  const iz = properties.findIndex((p) => p.name === "z");
  if (ix < 0 || iy < 0 || iz < 0) throw new Error("PLY missing x/y/z properties");
  const ic = properties.findIndex((p) => p.name === "class");
  // A raw scan has coordinates and nothing else. Leaving classes zero-filled
  // and saying so beats filling them in: the renderer keys off `labelled`, and
  // an invented class is a claim the pipeline never made.
  const labelled = ic >= 0;

  const stride = properties.reduce((s, p) => s + p.size, 0);
  // The header is only a claim: allocate for rows/complete records the body
  // supports, bounded by the upload point cap (26 MB final output maximum;
  // trimming and decoding can require additional temporary memory).
  let capacity = 0;
  if (format === "ascii") {
    for (const _row of asciiRows(bytes, bodyStart, count)) capacity++;
  } else {
    capacity = Math.min(count, Math.floor((bytes.length - bodyStart) / stride));
  }
  const positions = new Float32Array(capacity * 3);
  const classes = new Uint8Array(capacity);
  let written = 0;

  if (format === "ascii") {
    for (const [start, end] of asciiRows(bytes, bodyStart, count)) {
      const row = asciiDecoder.decode(bytes.subarray(start, end)).trim();
      const tok = row.split(/\s+/, properties.length + 1);
      if (tok.length !== properties.length) continue;
      const x = Math.fround(Number(tok[ix]));
      const y = Math.fround(Number(tok[iy]));
      const z = Math.fround(Number(tok[iz]));
      // Check the actual Float32 representation, including finite double overflow.
      if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) continue;
      positions[written * 3] = x;
      positions[written * 3 + 1] = y;
      positions[written * 3 + 2] = z;
      if (labelled) classes[written] = readClass(Number(tok[ic]));
      written++;
    }
  } else {
    const offsets: number[] = [];
    let acc = 0;
    for (const p of properties) {
      offsets.push(acc);
      acc += p.size;
    }
    // Reading past the body throws a RangeError on a DataView, so a truncated
    // or over-declared file used to take the whole viewer down rather than
    // showing the points it does have.
    const view = new DataView(buffer, bodyStart);
    for (let i = 0; i < capacity; i++) {
      const base = i * stride;
      const x = Math.fround(readNumber(view, base + offsets[ix], properties[ix].type));
      const y = Math.fround(readNumber(view, base + offsets[iy], properties[iy].type));
      const z = Math.fround(readNumber(view, base + offsets[iz], properties[iz].type));
      if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) continue;
      positions[written * 3] = x;
      positions[written * 3 + 1] = y;
      positions[written * 3 + 2] = z;
      if (labelled) {
        classes[written] = readClass(readNumber(view, base + offsets[ic], properties[ic].type));
      }
      written++;
    }
  }

  return {
    positions: written === capacity ? positions : positions.slice(0, written * 3),
    classes: written === capacity ? classes : classes.slice(0, written),
    labelled,
    declaredCount: count,
  };
}

/**
 * Downsample to at most `maxPoints` points (seeded, deterministic) keeping
 * positions/classes index-paired. Returns the cloud unchanged when small.
 */
export function decimate(cloud: PointCloud, maxPoints = 200_000): PointCloud {
  const n = cloud.classes.length;
  if (n <= maxPoints) return cloud;

  // Partial Fisher-Yates: pick maxPoints distinct indices with a fixed seed,
  // then sort them so spatial ordering (and output) stays deterministic.
  const idx = new Uint32Array(n);
  for (let i = 0; i < n; i++) idx[i] = i;
  const rng = mulberry32(0x9e3779b9);
  for (let i = 0; i < maxPoints; i++) {
    const j = i + Math.floor(rng() * (n - i));
    const tmp = idx[i];
    idx[i] = idx[j];
    idx[j] = tmp;
  }
  const chosen = Array.from(idx.subarray(0, maxPoints)).sort((a, b) => a - b);

  const positions = new Float32Array(maxPoints * 3);
  const classes = new Uint8Array(maxPoints);
  for (let k = 0; k < maxPoints; k++) {
    const s = chosen[k];
    positions[k * 3] = cloud.positions[s * 3];
    positions[k * 3 + 1] = cloud.positions[s * 3 + 1];
    positions[k * 3 + 2] = cloud.positions[s * 3 + 2];
    classes[k] = cloud.classes[s];
  }
  return { positions, classes, labelled: cloud.labelled };
}
