from __future__ import annotations

import math
import random
from dataclasses import dataclass
from enum import StrEnum


class MotionMode(StrEnum):
    IDLE = "idle"
    WALK_LEFT = "walk_left"
    WALK_RIGHT = "walk_right"
    RUN_LEFT = "run_left"
    RUN_RIGHT = "run_right"
    ROLL_LEFT = "roll_left"
    ROLL_RIGHT = "roll_right"
    SLEEP = "sleep"
    DRAGGED = "dragged"
    FALLING = "falling"
    ROAM = "roam"


def selectable_motion_modes() -> tuple[MotionMode, ...]:
    return (
        MotionMode.IDLE,
        MotionMode.IDLE,
        MotionMode.SLEEP,
        MotionMode.WALK_LEFT,
        MotionMode.WALK_RIGHT,
        MotionMode.RUN_LEFT,
        MotionMode.RUN_RIGHT,
    )


@dataclass(frozen=True)
class DesktopBounds:
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


@dataclass(frozen=True)
class MotionFrame:
    mode: MotionMode
    x: int
    y: int
    frame_index: int
    facing: int
    rotation_degrees: int = 0


@dataclass
class Excursion:
    start_x: float
    start_y: float
    target_x: float
    target_y: float
    duration: float
    ledge: tuple[int, int, int] | None
    walk: float
    elapsed: float = 0.0


class MotionEngine:
    # Screen coordinates are logical pixels, with positive y pointing down.
    GRAVITY = 2200.0
    WALL_BOUNCE = 0.74
    FLOOR_BOUNCE = 0.42
    GROUND_FRICTION = 5.5

    def __init__(
        self,
        bounds: DesktopBounds,
        size: tuple[int, int],
        x: int | None = None,
        y: int | None = None,
        speed_scale: float = 1.0,
    ):
        self.bounds = bounds
        self.width, self.height = size
        self.speed_scale = max(0.4, min(2.2, speed_scale))
        self.x = self._clamp_x(bounds.right - self.width - 80 if x is None else x)
        self.floor_y = max(bounds.top, bounds.bottom - self.height)
        self.y = self._clamp_y(self.floor_y if y is None else y)
        self.mode = MotionMode.IDLE
        self.facing = -1
        self.frame_index = 0
        self.ticks_left = 80
        self.velocity_x = self.velocity_y = 0.0
        self.excursion: Excursion | None = None

    def start(self, mode: MotionMode, duration_ticks: int | None = None) -> None:
        if mode != MotionMode.ROAM:
            self.excursion = None
        self.mode = mode
        self.ticks_left = duration_ticks if duration_ticks is not None else self._default_duration(mode)
        if mode in (MotionMode.WALK_LEFT, MotionMode.RUN_LEFT, MotionMode.ROLL_LEFT):
            self.facing = -1
        elif mode in (MotionMode.WALK_RIGHT, MotionMode.RUN_RIGHT, MotionMode.ROLL_RIGHT):
            self.facing = 1
        if mode != MotionMode.FALLING:
            self.velocity_x = self.velocity_y = 0.0

    def start_drag(self) -> None:
        self.start(MotionMode.DRAGGED, duration_ticks=0)

    def explore(self, ledge: tuple[int, int, int] | None = None) -> None:
        """Hop across the work area, or land and take a few steps on a window."""
        left = self.bounds.left
        right = max(left, self.bounds.right - self.width)
        target_y = self.floor_y
        if ledge:
            x1, top, x2 = ledge
            low = max(left, x1)
            high = min(right, x2 - self.width)
            if high - low >= 60 and self.bounds.top <= top - self.height < self.floor_y:
                left, right = low, high
                target_y = top - self.height
            else:
                ledge = None

        direction = 1 if self.x < (left + right) / 2 else -1
        if ledge:
            target_x = left if direction > 0 else right
        else:
            fraction = random.uniform(0.58, 0.92)
            target_x = self.x + ((right if direction > 0 else left) - self.x) * fraction
        self.facing = 1 if target_x >= self.x else -1
        distance = math.hypot(target_x - self.x, target_y - self.y)
        duration = max(0.75, min(2.2, distance / 650)) / self.speed_scale
        self.start(MotionMode.ROAM, 0)
        walk = direction * min(260, right - left) if ledge else 0
        self.excursion = Excursion(self.x, self.y, target_x, target_y, duration, ledge, walk)

    def _explore_step(self, elapsed: float) -> None:
        trip = self.excursion
        if trip is None:
            self.release_drag()
            return
        trip.elapsed += elapsed
        t = min(1.0, trip.elapsed / trip.duration)
        self.x = trip.start_x + (trip.target_x - trip.start_x) * t
        if trip.ledge:
            # Ease into the landing, then stroll along the visible part of the sill.
            self.y = trip.target_y + (trip.start_y - trip.target_y) * (1 - t) ** 2
            if t < 1:
                return
            self.facing = 1 if trip.walk > 0 else -1
            distance = (trip.elapsed - trip.duration) * 85 * self.speed_scale
            self.x += self.facing * min(abs(trip.walk), distance)
            if distance >= abs(trip.walk):
                self.release_drag(self.facing * 155, -160)
        else:
            height = min(self.floor_y - self.bounds.top, self.bounds.height * 0.44)
            self.y = trip.start_y + (trip.target_y - trip.start_y) * t - 4 * height * t * (1 - t)
            self.y = self._clamp_y(self.y)
            if t >= 1:
                self.release_drag(self.facing * 110, min(1500, 4 * height / trip.duration))

    def drag_to(self, x: int, y: int) -> MotionFrame:
        self.x = self._clamp_x(x)
        self.y = self._clamp_y(y)
        return self._frame()

    def release_drag(self, vx: float = 0.0, vy: float = 0.0) -> None:
        if self.y < self.floor_y or vx or vy:
            self.velocity_x, self.velocity_y = vx, vy
            self.start(MotionMode.FALLING, duration_ticks=0)
        else:
            self.start(MotionMode.IDLE)

    def tick(self, elapsed: float = 0.055) -> MotionFrame:
        self.frame_index += 1

        if self.mode == MotionMode.DRAGGED:
            return self._frame()
        if self.mode == MotionMode.ROAM:
            self._explore_step(min(0.1, max(0.0, elapsed)))
            return self._frame()
        if self.mode == MotionMode.FALLING:
            # Keep collision steps small even after a delayed timer event.
            elapsed = min(0.1, max(0.0, elapsed))
            steps = max(1, math.ceil(elapsed * 120))
            for _ in range(steps):
                self._fall(elapsed / steps)
                if self.mode != MotionMode.FALLING:
                    break
            return self._frame()

        self._move_horizontal(self._speed_for(self.mode))
        self.ticks_left -= 1
        if self.ticks_left <= 0:
            self._choose_next_mode()
        return self._frame()

    def _move_horizontal(self, speed: int) -> None:
        if speed == 0:
            return
        self.x += speed * self.facing
        if self.x <= self.bounds.left:
            self.x = self.bounds.left
            self.start(self._opposite_mode(), self.ticks_left)
        elif self.x + self.width >= self.bounds.right:
            self.x = self.bounds.right - self.width
            self.start(self._opposite_mode(), self.ticks_left)

    def _fall(self, dt: float) -> None:
        self.x += self.velocity_x * dt
        right = max(self.bounds.left, self.bounds.right - self.width)
        if self.x < self.bounds.left or self.x > right:
            self.x = self._clamp_x(self.x)
            self.velocity_x *= -self.WALL_BOUNCE

        self.velocity_y += self.GRAVITY * dt
        self.y += self.velocity_y * dt
        if self.y < self.bounds.top:
            self.y = self.bounds.top
            self.velocity_y *= -self.WALL_BOUNCE
        if self.y < self.floor_y:
            return

        self.y = self.floor_y
        if self.velocity_y > 190 and self.floor_y > self.bounds.top:
            self.velocity_y *= -self.FLOOR_BOUNCE
            self.velocity_x *= 0.82
            return

        self.velocity_y = 0.0
        self.velocity_x *= math.exp(-self.GROUND_FRICTION * dt)
        if abs(self.velocity_x) < 24:
            self.x = round(self.x)
            self.start(MotionMode.IDLE)

    def _choose_next_mode(self) -> None:
        self.start(random.choice(selectable_motion_modes()))

    def _opposite_mode(self) -> MotionMode:
        opposites = {
            MotionMode.WALK_LEFT: MotionMode.WALK_RIGHT,
            MotionMode.WALK_RIGHT: MotionMode.WALK_LEFT,
            MotionMode.RUN_LEFT: MotionMode.RUN_RIGHT,
            MotionMode.RUN_RIGHT: MotionMode.RUN_LEFT,
            MotionMode.ROLL_LEFT: MotionMode.ROLL_RIGHT,
            MotionMode.ROLL_RIGHT: MotionMode.ROLL_LEFT,
        }
        return opposites.get(self.mode, MotionMode.IDLE)

    def _frame(self) -> MotionFrame:
        rotation = 0
        if self.mode in (MotionMode.ROLL_LEFT, MotionMode.ROLL_RIGHT):
            rotation = (self.frame_index * 28 * self.facing) % 360
        return MotionFrame(self.mode, round(self.x), round(self.y), self.frame_index, self.facing, rotation)

    def _speed_for(self, mode: MotionMode) -> int:
        if mode in (MotionMode.WALK_LEFT, MotionMode.WALK_RIGHT):
            return max(1, round(3 * self.speed_scale))
        if mode in (MotionMode.RUN_LEFT, MotionMode.RUN_RIGHT):
            return max(1, round(8 * self.speed_scale))
        if mode in (MotionMode.ROLL_LEFT, MotionMode.ROLL_RIGHT):
            return max(1, round(6 * self.speed_scale))
        return 0

    def _default_duration(self, mode: MotionMode) -> int:
        if mode == MotionMode.IDLE:
            return random.randint(70, 140)
        if mode == MotionMode.SLEEP:
            return random.randint(120, 220)
        if mode in (MotionMode.RUN_LEFT, MotionMode.RUN_RIGHT):
            return random.randint(28, 60)
        if mode in (MotionMode.ROLL_LEFT, MotionMode.ROLL_RIGHT):
            return random.randint(45, 90)
        return random.randint(55, 120)

    def _clamp_x(self, value: float) -> float:
        return max(self.bounds.left, min(value, self.bounds.right - self.width))

    def _clamp_y(self, value: float) -> float:
        return max(self.bounds.top, min(value, self.floor_y))
