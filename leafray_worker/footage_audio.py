"""Native-level first-stream audio evidence from sandboxed FFmpeg astats metadata."""

from dataclasses import dataclass, field
from math import isfinite, log10
import re
from statistics import mean, median

from .errors import WorkerError, WorkerFailure
from .footage import AudioEvidence, AudioRegion, ShotAudio, TimeRange

BIN_US = 50_000
SILENCE_DBFS = -50
FLOOR_DBFS = -160.0
METRICS = ("Number_of_samples", "Peak_level", "RMS_level", "RMS_difference")
HEADER = re.compile(rb"^frame:(\d+)\s+pts:(-?\d+)\s+pts_time:")
METRIC = re.compile(rb"^lavfi\.astats\.Overall\.([A-Za-z_]+)=([-+.\w]+)$")
AUDIO_FILTER = (
    "aformat=sample_fmts=fltp,ametadata=mode=delete,"
    "astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=" + "+".join(METRICS)
    + r",ametadata=print:file='pipe\:1'"
)


def _db(power):
    return max(FLOOR_DBFS, 10 * log10(max(1e-16, power)))


@dataclass
class AudioBin:
    used_us: int = 0
    energy: float = 0
    difference: float = 0
    peak: float = FLOOR_DBFS
    spans: list[tuple[int, int]] = field(default_factory=list)

    @property
    def start_us(self):
        return self.spans[0][0]

    @property
    def end_us(self):
        return self.spans[-1][1]

    def merge_spans(self):
        merged = []
        for start, end in sorted(self.spans):
            if not merged or start > merged[-1][1] + 2:
                merged.append((start, end))
            else:
                a, b = merged[-1]
                merged[-1] = a, max(b, end)
        self.spans = merged

    @property
    def rms(self):
        return _db(self.energy / self.used_us)


class AudioCollector:
    """Consume bounded ASCII stats in chunks and retain only 50 ms energy bins."""

    def __init__(self, span: TimeRange, rate: int, channels: int):
        self.span = span
        self.rate = rate
        self.channels = channels
        self.index = 0
        self.sample_count = 0
        self.peak = FLOOR_DBFS
        self.energy = 0.0
        self.next_pts = None
        self.buffer = b""
        self.pts = None
        self.metrics = {}
        self.bins = {}
        self.discontinuities = []

    def write(self, chunk):
        lines = (self.buffer + chunk).split(b"\n")
        self.buffer = lines.pop()
        if len(self.buffer) > 4096:
            raise WorkerError(WorkerFailure.TASK_FAILED)
        for line in lines:
            self._line(line.rstrip(b"\r"))

    def _line(self, line):
        header = HEADER.match(line)
        if header:
            self._accumulate()
            index, self.pts = map(int, header.groups())
            if index != self.index:
                raise WorkerError(WorkerFailure.TASK_FAILED)
            self.index += 1
            self.metrics = {}
            return
        metric = METRIC.fullmatch(line)
        if metric:
            try:
                key = metric[1].decode("ascii")
                self.metrics[key] = float(metric[2])
            except ValueError:
                raise WorkerError(WorkerFailure.TASK_FAILED) from None

    def _discontinuity(self, kind, a, b):
        start = max(self.span.start_us, a)
        end = min(self.span.end_us, b)
        if start < end:
            if len(self.discontinuities) >= 12_000:
                raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
            self.discontinuities.append(AudioRegion(kind=kind, start_us=start, end_us=end))

    def _accumulate(self):
        if self.pts is None:
            return
        if not set(METRICS).issubset(self.metrics):
            raise WorkerError(WorkerFailure.TASK_FAILED)
        count = self.metrics["Number_of_samples"]
        rms, peak = (self.metrics[name] for name in ("RMS_level", "Peak_level"))
        diff = self.metrics["RMS_difference"]
        if not isfinite(count) or not 0 < count <= self.rate * 2 or any(
            v != float("-inf") and (not isfinite(v) or v > 60) for v in (rms, peak)
        ):
            raise WorkerError(WorkerFailure.TASK_FAILED)
        duration = round(count * 1_000_000 / self.rate)
        end = self.pts + duration
        if self.next_pts is not None:
            if self.pts - self.next_pts > 3_000:
                self._discontinuity("timestamp_gap", self.next_pts, self.pts)
            elif self.next_pts - self.pts > 3_000:
                self._discontinuity("timestamp_overlap", self.pts, self.next_pts)
        self.next_pts = end
        start = max(self.span.start_us, self.pts)
        end = min(end, self.span.end_us)
        if start >= end:
            return
        sample_count = min(int(count), round((end - start) * self.rate / 1_000_000))
        power = 10 ** (rms / 10)
        self.energy += power * sample_count
        self.sample_count += sample_count
        self.peak = max(self.peak, peak)
        diff = diff if isfinite(diff) and 0 <= diff <= 16 else 0
        while start < end:
            index = (start - self.span.start_us) // BIN_US
            stop = min(end, self.span.start_us + (index + 1) * BIN_US)
            current = self.bins.setdefault(index, AudioBin())
            current.used_us += stop - start
            current.energy += power * (stop - start)
            current.difference += diff * (stop - start)
            current.peak = max(current.peak, peak)
            current.spans.append((start, stop))
            start = stop

    def finish(self, shots):
        if self.buffer:
            self._line(self.buffer.rstrip(b"\r"))
        self._accumulate()
        for b in self.bins.values():
            b.merge_spans()
        regions = []
        for kind, confidence, predicate, minimum in (
            ("silence", 0.93, lambda b: b.rms < SILENCE_DBFS, 100_000),
            ("activity", 0.90, lambda b: b.rms >= SILENCE_DBFS, 1),
            ("near_full_scale", 0.73, lambda b: b.peak >= -0.1, 1),
            ("possible_noise_bed", 0.48, self._noise_like, 400_000),
        ):
            for start, end in self._runs(predicate):
                if end - start >= minimum:
                    regions.append(AudioRegion(kind=kind, start_us=start, end_us=end, confidence=confidence))
        regions.extend(self.discontinuities)
        adjacent = [(self.bins[i - 1], self.bins[i]) for i in sorted(self.bins) if i - 1 in self.bins]
        onsets = []
        for a, b in adjacent:
            delta = b.rms - a.rms
            if abs(delta) >= 22 and b.start_us - a.end_us < 3_000:
                regions.append(AudioRegion(kind="level_jump", start_us=b.start_us, end_us=b.end_us, confidence=0.54))
            if delta >= 9 and b.rms >= -38 and (not onsets or b.start_us - onsets[-1] >= 180_000):
                onsets.append(b.start_us)
        bpm, confidence = self._rhythm(onsets)
        return AudioEvidence(
            stream_present=True, sample_rate=self.rate, channels=self.channels,
            analyzed_samples_per_channel=self.sample_count,
            rms_dbfs=_db(self.energy / self.sample_count) if self.sample_count else None,
            peak_dbfs=self.peak if self.sample_count else None,
            regions=sorted(regions, key=lambda r: (r.start_us, r.kind)),
            rhythm_onsets_us=onsets, estimated_bpm=bpm, rhythm_confidence=confidence,
            shot_alignment=[self._align(shot) for shot in shots],
        )

    @staticmethod
    def _noise_like(b):
        # A low-level bed with relatively strong adjacent-sample variation.
        amplitude = 10 ** (b.rms / 20)
        return -67 < b.rms < -32 and b.difference / b.used_us > amplitude * 0.80

    def _runs(self, predicate):
        start = end = None
        for index in sorted(self.bins):
            b = self.bins[index]
            if not predicate(b):
                continue
            for left, right in b.spans:
                if end is None or left > end + 2:
                    if start is not None:
                        yield start, end
                    start = left
                end = max(right, end or 0)
        if start is not None:
            yield start, end

    @staticmethod
    def _rhythm(onsets):
        intervals = [b - a for a, b in zip(onsets, onsets[1:])]
        if len(intervals) < 3:
            return None, None
        typical = median(intervals)
        agreement = mean(abs(i - typical) <= max(50_000, typical * 0.13) for i in intervals)
        if not 250_000 <= typical <= 1_500_000 or agreement < 0.66:
            return None, None
        return round(60_000_000 / typical, 1), min(0.78, agreement)

    def _align(self, shot):
        active = silence = 0
        first = (shot.start_us - self.span.start_us) // BIN_US
        last = (shot.end_us - 1 - self.span.start_us) // BIN_US
        for index in range(first, last + 1):
            b = self.bins.get(index)
            if b is None:
                continue
            overlap = sum(max(0, min(shot.end_us, end) - max(shot.start_us, start)) for start, end in b.spans)
            if b.rms >= SILENCE_DBFS:
                active += overlap
            else:
                silence += overlap
        return ShotAudio(shot=shot.index, overlap_us=active + silence, active_fraction=active / shot.duration_us,
                         silence_fraction=silence / shot.duration_us)
