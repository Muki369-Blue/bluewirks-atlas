from __future__ import annotations

import numpy as np


def pack_embedding(vector: list[float]) -> bytes:
    arr = np.asarray(vector, dtype=np.float32)
    return arr.tobytes()


def unpack_embedding(blob: bytes) -> list[float]:
    arr = np.frombuffer(blob, dtype=np.float32)
    return arr.tolist()
