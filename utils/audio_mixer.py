"""Small-window, saturating mixer for mono int16 PCM buffers."""
import numpy as np


def overlay_int16_mono(destination, source, start_sample):
    """Overlay source samples onto destination, clipping like pydub per call."""
    if destination.dtype != np.int16 or source.dtype != np.int16:
        raise TypeError("audio buffers must be int16")
    start_sample = int(start_sample)
    source_start = max(0, -start_sample)
    destination_start = max(0, start_sample)
    count = min(len(source) - source_start, len(destination) - destination_start)
    if count <= 0:
        return
    end = destination_start + count
    summed = destination[destination_start:end].astype(np.int32)
    summed += source[source_start:source_start + count].astype(np.int32)
    destination[destination_start:end] = np.clip(summed, -32768, 32767).astype(np.int16)
