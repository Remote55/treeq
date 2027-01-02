"""treeq.canonical.tagged-f64.v1; see contracts/RUN_V2.md for byte semantics."""

import hashlib
import json
import math
import struct

MAX_SAFE_INTEGER = 9_007_199_254_740_991


def canonical_bytes(value: object) -> bytes:
    def tag(item: object) -> object:
        if item is None:
            return ["null"]
        if isinstance(item, bool):
            return ["boolean", item]
        if isinstance(item, (int, float)):
            if isinstance(item, int) and abs(item) > MAX_SAFE_INTEGER:
                raise ValueError("Nonportable integer")
            number = float(item)
            if not math.isfinite(number) or (
                number.is_integer() and abs(number) > MAX_SAFE_INTEGER
            ):
                raise ValueError("Nonportable number")
            return ["number", struct.pack(">d", number if number else 0.0).hex()]
        if isinstance(item, str):
            if any(0xD800 <= ord(char) <= 0xDFFF for char in item):
                raise ValueError("Unpaired surrogate")
            return ["string", item]
        if isinstance(item, list):
            return ["array", [tag(child) for child in item]]
        if isinstance(item, dict):
            if any(not isinstance(key, str) or not key.isascii() for key in item):
                raise ValueError("Canonical object keys must be ASCII strings")
            return ["object", [[key, tag(item[key])] for key in sorted(item)]]
        raise ValueError("Only JSON values are portable")

    return json.dumps(tag(value), ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )


def digest(value: object) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()
