from __future__ import annotations

import math
import time
from collections import deque


class DragIntentTracker:
    def __init__(self, threshold: int = 8):
        self.threshold = threshold
        self._press: tuple[int, int] | None = None
        self._dragging = False
        self._samples: deque[tuple[float, int, int]] = deque()

    @property
    def dragging(self) -> bool:
        return self._dragging

    def press(self, x: int, y: int) -> None:
        self._press = (x, y)
        self._dragging = False
        self._samples.clear()
        self._record(x, y)

    def move(self, x: int, y: int) -> bool:
        if self._press is None:
            return False
        self._record(x, y)
        dx = x - self._press[0]
        dy = y - self._press[1]
        if (dx * dx + dy * dy) ** 0.5 >= self.threshold:
            self._dragging = True
        return self._dragging

    def _record(self, x: int, y: int) -> None:
        now = time.monotonic()
        # Only the final flick matters. Holding still before release cancels it.
        while self._samples and now - self._samples[0][0] > 0.09:
            self._samples.popleft()
        self._samples.append((now, x, y))

    def throw_velocity(self, x: int, y: int) -> tuple[float, float]:
        self._record(x, y)
        start, start_x, start_y = self._samples[0]
        elapsed = max(0.016, self._samples[-1][0] - start)
        vx, vy = (x - start_x) / elapsed, (y - start_y) / elapsed
        speed = math.hypot(vx, vy)
        if speed < 280:
            return 0.0, 0.0
        scale = min(0.85, 2400 / speed)
        return vx * scale, vy * scale

    def release(self) -> str:
        result = "drag" if self._dragging else "click"
        self._press = None
        self._samples.clear()
        self._dragging = False
        return result
