"""Local pitch, dynamics and timbre estimates for the karaoke player."""

import numpy as np


def pitch(frame, rate=16000):
    x = frame - frame.mean()
    if np.mean(x * x) < 2e-5:
        return 0
    spectrum = np.fft.rfft(x, n=2 * len(x))
    corr = np.fft.irfft(abs(spectrum) ** 2)
    low, high = rate // 900, min(int(np.ceil(rate / 70)), len(x) - 2)
    peaks = np.arange(low, high + 1)
    peaks = peaks[(corr[peaks] > corr[peaks - 1]) & (corr[peaks] >= corr[peaks + 1])]
    if not peaks.size:
        return 0
    cutoff = max(0.42 * corr[0], 0.9 * corr[peaks].max())
    good = peaks[corr[peaks] >= cutoff]
    if not good.size:
        return 0
    lag = good[0]
    left, mid, right = corr[lag - 1 : lag + 2]
    return round(rate / (lag + 0.5 * (left - right) / (left - 2 * mid + right)), 1)


def profiles(vocals, backing):
    # One feature vector per second. Aggregate spectra over voiced frames only.
    notes, vectors, levels = [], [], []
    window = np.hanning(1024)
    edges = np.geomspace(6, 416, 17).astype(int)
    for second in range(0, len(vocals), 16000):
        group = []
        for i in range(second, min(second + 16000, len(vocals)), 1600):
            sample = vocals[i : i + 1024]
            hz = pitch(sample) if len(sample) == 1024 else 0
            notes.append(hz)
            if hz:
                mag = abs(np.fft.rfft(sample * window))
                bands = np.log(0.001 + np.add.reduceat(mag, edges)[:-1])
                group.append(np.r_[bands - bands.mean(), 2 * np.log(hz / 220)])
        vectors.append(np.median(group, axis=0).round(2).tolist() if group else None)
    for i in range(0, len(backing), 800):
        levels.append(np.sqrt(np.mean(backing[i : i + 800] ** 2)))
    scale = max(0.001, np.percentile(levels, 95)) if levels else 1
    return {
        "notes": notes,
        "voices": vectors,
        "levels": np.clip(np.array(levels) * 100 / scale, 0, 100).astype(int).tolist(),
    }
