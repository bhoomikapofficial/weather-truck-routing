"""HERE Flexible Polyline encode/decode (https://github.com/heremaps/flexible-polyline)."""
from __future__ import annotations

_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
_INDEX = {c: i for i, c in enumerate(_ALPHABET)}


def _decode_unsigned(encoded: str) -> list[int]:
    values, result, shift = [], 0, 0
    for ch in encoded:
        try:
            v = _INDEX[ch]
        except KeyError:
            raise ValueError(f"Invalid flexible polyline character: {ch!r}")
        result |= (v & 0x1F) << shift
        if v & 0x20:
            shift += 5
        else:
            values.append(result)
            result, shift = 0, 0
    if shift:
        raise ValueError("Truncated flexible polyline")
    return values


def _to_signed(v: int) -> int:
    return ~(v >> 1) if v & 1 else v >> 1


def decode(encoded: str) -> list[tuple[float, float]]:
    """Return a list of (lat, lng). A third dimension, if present, is ignored."""
    values = _decode_unsigned(encoded)
    if len(values) < 2:
        raise ValueError("Flexible polyline header is missing")
    if values[0] != 1:
        raise ValueError(f"Unsupported flexible polyline version {values[0]}")
    header = values[1]
    precision = header & 15
    third_dim = (header >> 4) & 7
    stride = 3 if third_dim else 2
    factor = 10 ** precision
    body = values[2:]
    points, lat, lng = [], 0, 0
    for i in range(0, len(body) - stride + 1, stride):
        lat += _to_signed(body[i])
        lng += _to_signed(body[i + 1])
        points.append((lat / factor, lng / factor))
    return points


def _encode_unsigned(n: int) -> str:
    out = []
    while n > 0x1F:
        out.append(_ALPHABET[(n & 0x1F) | 0x20])
        n >>= 5
    out.append(_ALPHABET[n])
    return "".join(out)


def _encode_signed(v: int) -> int:
    v <<= 1
    return ~v if v < 0 else v


def encode(points, precision: int = 5) -> str:
    """Encode (lat, lng) pairs. Used by tests and tooling."""
    out = [_encode_unsigned(1), _encode_unsigned(precision)]
    factor = 10 ** precision
    last_lat = last_lng = 0
    for lat, lng in points:
        la, ln = round(lat * factor), round(lng * factor)
        out.append(_encode_unsigned(_encode_signed(la - last_lat)))
        out.append(_encode_unsigned(_encode_signed(ln - last_lng)))
        last_lat, last_lng = la, ln
    return "".join(out)
