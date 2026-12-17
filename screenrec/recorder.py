"""녹화 엔진.

핵심 원칙 (끊김/겹침 없는 분할 저장)
- 영상은 '프레임 개수', 소리는 '샘플 개수'로 구간을 나눈다.
  구간 길이 = 분할초 * fps 프레임 / 분할초 * 샘플레이트 샘플.
  → 시각이 아닌 개수로 자르므로 구간 사이에 빠지는 프레임/샘플도, 겹치는 것도 없다.
- 캡처는 하나의 흐름으로 계속 돌고, 파일만 바꿔 끼운다 (캡처를 멈췄다 다시 켜지 않는다).
- 일시정지 중에는 프레임/샘플을 아예 만들지 않으므로 결과 영상에는 정지 구간이 없다.
- 음성 끄기(mute)는 같은 길이의 무음을 넣어 소리/영상 싱크를 유지한다.
화면에는 아무것도 그리지 않는다.
"""
import os
import queue
import threading
import time
from fractions import Fraction

import av
import numpy as np


class _Segment:
    """파일 하나. 영상/소리가 각각 목표 개수만큼 채워지면 닫힌다."""

    def __init__(self, path, w, h, fps, sr, has_audio, crf, preset, vtarget, atarget):
        self.path = path
        self.fps, self.sr = fps, sr
        self.vtarget, self.atarget = vtarget, atarget  # None 이면 끝없음(분할 안 함)
        self.vcount = 0
        self.acount = 0
        self.has_audio = has_audio
        # 중간에 꺼져도 그때까지의 영상이 남도록 조각(fragment) MP4 로 쓴다.
        self.c = av.open(path, "w", options={"movflags": "frag_keyframe+empty_moov+default_base_moof"})
        self.v = self.c.add_stream("libx264", rate=fps)
        self.v.width, self.v.height = w, h
        self.v.pix_fmt = "yuv420p"
        self.v.gop_size = fps * 2
        self.v.options = {"crf": str(crf), "preset": preset, "tune": "zerolatency"}
        self.a = None
        self.resampler = None
        if has_audio:
            self.a = self.c.add_stream("aac", rate=sr, layout="mono")
            self.resampler = av.AudioResampler(format="fltp", layout="mono", rate=sr, frame_size=1024)

    def v_full(self):
        return self.vtarget is not None and self.vcount >= self.vtarget

    def a_full(self):
        return (not self.has_audio) or (self.atarget is not None and self.acount >= self.atarget)

    def done(self):
        return self.vtarget is not None and self.v_full() and self.a_full()

    def add_video(self, bgr):
        f = av.VideoFrame.from_ndarray(bgr, format="bgr24")
        f = f.reformat(width=self.v.width, height=self.v.height, format="yuv420p")
        f.pts = self.vcount
        f.time_base = Fraction(1, self.fps)
        self.c.mux(self.v.encode(f))
        self.vcount += 1

    def add_audio(self, samples):
        f = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        f.sample_rate = self.sr
        f.pts = self.acount
        f.time_base = Fraction(1, self.sr)
        for out in self.resampler.resample(f):
            self.c.mux(self.a.encode(out))
        self.acount += len(samples)

    def close(self):
        self.c.mux(self.v.encode(None))
        if self.a is not None:
            for out in self.resampler.resample(None):
                self.c.mux(self.a.encode(out))
            self.c.mux(self.a.encode(None))
        self.c.close()


class SegmentWriter:
    """프레임/샘플을 받아 분할 파일에 나눠 쓴다. 한 스레드에서만 호출."""

    def __init__(self, out_dir, base, w, h, fps, sr, has_audio, seg_seconds, crf=23, preset="veryfast"):
        self.out_dir, self.base = out_dir, base
        self.w, self.h, self.fps, self.sr = w, h, fps, sr
        self.has_audio = has_audio
        self.crf, self.preset = crf, preset
        self.seg_seconds = seg_seconds
        self.vper = seg_seconds * fps if seg_seconds else None
        self.aper = seg_seconds * sr if seg_seconds else None
        self.segs = {}     # 열려 있는 구간 index -> _Segment
        self.vi = 0        # 지금 영상이 들어갈 구간
        self.ai = 0        # 지금 소리가 들어갈 구간
        self.files = []

    def _get(self, idx):
        if idx not in self.segs:
            name = f"{self.base}_part{idx + 1:03d}.mp4" if self.seg_seconds else f"{self.base}.mp4"
            path = os.path.join(self.out_dir, name)
            self.segs[idx] = _Segment(path, self.w, self.h, self.fps, self.sr, self.has_audio,
                                      self.crf, self.preset, self.vper, self.aper)
            self.files.append(path)
        return self.segs[idx]

    def _reap(self):
        for idx in [i for i, s in self.segs.items() if s.done()]:
            self.segs.pop(idx).close()

    def video(self, bgr):
        seg = self._get(self.vi)
        seg.add_video(bgr)
        if seg.v_full():
            self.vi += 1
        self._reap()

    def audio(self, samples):
        if not self.has_audio:
            return
        pos = 0
        n = len(samples)
        while pos < n:
            seg = self._get(self.ai)
            if self.aper is None:
                take = n - pos
            else:
                take = min(n - pos, self.aper - seg.acount)
            seg.add_audio(samples[pos:pos + take])
            pos += take
            if self.aper is not None and seg.acount >= self.aper:
                self.ai += 1
        self._reap()

    def close(self):
        for idx in sorted(self.segs):
            self.segs[idx].close()
        self.segs.clear()
        return self.files


class Recorder:
    def __init__(self, grab, size, out_dir, fps=30, seg_seconds=0, mic_device=None, use_mic=True,
                 scale=1.0, crf=23, preset="veryfast", sr=48000, mic_source=None, app_audio=None):
        """grab(): BGR(h,w,3) uint8 배열 반환. size=(w,h) 원본 크기.
        mic_source: 테스트용 가짜 마이크. 없으면 sounddevice 사용."""
        self.grab = grab
        w, h = size
        self.w = max(2, int(w * scale) // 2 * 2)
        self.h = max(2, int(h * scale) // 2 * 2)
        self.out_dir, self.fps, self.seg_seconds = out_dir, fps, seg_seconds
        self.use_mic, self.mic_device, self.sr = use_mic, mic_device, sr
        self.crf, self.preset = crf, preset
        self.mic_source = mic_source
        self.app_audio = app_audio  # 앱 소리(AppAudio). 마이크와 섞여 같은 소리 트랙에 들어감
        self.paused = False
        self.muted = False
        self.error = None
        self.files = []
        self._stop = threading.Event()
        self._q = queue.Queue(maxsize=90)
        self._threads = []
        self._stream = None
        self._lock = threading.Lock()

    # ---- 조작 ----
    def start(self):
        os.makedirs(self.out_dir, exist_ok=True)
        base = "rec_" + time.strftime("%Y%m%d_%H%M%S")
        self.base = base
        has_audio = self.use_mic or (self.app_audio is not None and self.app_audio.enabled)
        self._src = self.mic_source
        if not self.use_mic and has_audio and self._src is None:
            # 마이크 없이 앱 소리만: 시계 역할만 하는 무음 마이크를 쓴다
            self._src = lambda k: np.zeros(k, np.int16)
        if self.app_audio is not None:
            self.app_audio.start()
        if has_audio and self.use_mic and self._src is None:
            try:
                import sounddevice as sd
                self._stream = sd.InputStream(samplerate=self.sr, channels=1, dtype="int16",
                                              device=self.mic_device, callback=self._on_audio,
                                              blocksize=1024)
            except Exception as e:  # 마이크 없음/열기 실패
                if self.app_audio is not None and self.app_audio.enabled:
                    self.error = f"마이크를 열 수 없어 앱 소리만 녹음합니다: {e}"
                    self._src = lambda k: np.zeros(k, np.int16)
                else:
                    self.error = f"마이크를 열 수 없어 영상만 녹화합니다: {e}"
                    has_audio = False
        self.writer = SegmentWriter(self.out_dir, base, self.w, self.h, self.fps, self.sr,
                                    has_audio, self.seg_seconds, self.crf, self.preset)
        self._has_audio = has_audio
        self._t = threading.Thread(target=self._write_loop, daemon=True)
        self._t.start()
        self._v = threading.Thread(target=self._video_loop, daemon=True)
        self._v.start()
        if self._src is not None and has_audio:
            self._m = threading.Thread(target=self._fake_mic_loop, daemon=True)
            self._m.start()
        if self._stream is not None:
            self._stream.start()

    def toggle_pause(self):
        with self._lock:
            self.paused = not self.paused
        if self.app_audio is not None:
            self.app_audio.clear()  # 정지 중 쌓인 소리가 재시작 때 섞이지 않게
        return self.paused

    def toggle_mute(self):
        self.muted = not self.muted  # 마이크만 끈다 (앱 소리는 별도 단축키)
        return self.muted

    def stop(self):
        self._stop.set()
        if self._stream is not None:
            try:
                self._stream.stop(); self._stream.close()
            except Exception:
                pass
        self._v.join()
        if self._src is not None and self._has_audio:
            self._m.join()
        if self.app_audio is not None:
            self.app_audio.stop()
        self._q.put(None)
        self._t.join()
        return self.files

    # ---- 내부 ----
    def _mix(self, mic):
        """마이크 + 앱 소리를 더한다 (넘치면 잘라냄)."""
        if self.app_audio is None:
            return mic
        app = self.app_audio.read(len(mic))
        return np.clip(mic.astype(np.int32) + app, -32768, 32767).astype(np.int16)

    def _on_audio(self, indata, frames, t, status):
        if self.paused or self._stop.is_set():
            return
        mic = np.zeros(frames, np.int16) if self.muted else indata[:, 0].copy()
        self._q.put(("a", self._mix(mic)))

    def _fake_mic_loop(self):
        # 테스트용: 실시간 속도로 소리 블록 생성
        t0 = time.monotonic(); sent = 0; pause_total = 0.0; pstart = None
        while not self._stop.is_set():
            if self.paused:
                if pstart is None: pstart = time.monotonic()
                time.sleep(0.01); continue
            if pstart is not None:
                pause_total += time.monotonic() - pstart; pstart = None
            active = time.monotonic() - t0 - pause_total
            while sent < int(active * self.sr) and not self._stop.is_set():
                blk = self._src(1024)
                if self.muted: blk = np.zeros_like(blk)
                self._q.put(("a", self._mix(blk))); sent += 1024
            time.sleep(0.005)

    def _video_loop(self):
        try:
            period = 1.0 / self.fps
            t0 = time.monotonic()
            pause_total, pstart = 0.0, None
            emitted = 0
            last = None
            while not self._stop.is_set():
                now = time.monotonic()
                if self.paused:
                    if pstart is None:
                        pstart = now
                    time.sleep(0.01)
                    continue
                if pstart is not None:
                    pause_total += now - pstart
                    pstart = None
                active = now - t0 - pause_total
                expected = int(active * self.fps) + 1
                if emitted < expected:
                    if emitted == expected - 1 or last is None:  # 정시 프레임만 새로 캡처
                        last = self.grab()
                    self._q.put(("v", last))  # 늦으면 직전 프레임을 복제 → 프레임 수는 항상 시간에 맞음
                    emitted += 1
                else:
                    time.sleep(max(0.0, min(period / 4, (emitted / self.fps) - active)))
        except Exception as e:
            self.error = f"화면 캡처 오류: {e}"
            self._stop.set()

    def _write_loop(self):
        try:
            while True:
                item = self._q.get()
                if item is None:
                    break
                kind, data = item
                if kind == "v":
                    self.writer.video(data)
                else:
                    self.writer.audio(data)
        except Exception as e:
            self.error = f"저장 오류: {e}"
            self._stop.set()
            while self._q.get() is not None:  # 큐를 비워 캡처 스레드가 막히지 않게
                pass
        finally:
            self.files = self.writer.close()
