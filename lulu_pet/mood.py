from __future__ import annotations

import random
import time
from enum import StrEnum


class Mood(StrEnum):
    CALM = "平静"
    HAPPY = "开心"
    HURT = "委屈"
    ANGRY = "生气"
    SLEEPY = "困倦"


LINES = {
    Mood.HAPPY: ("今天的橘子分你一半！", "再摸一下，就一下嘛。", "和shouting一起，好开心呀！"),
    Mood.HURT: ("刚才飞得有点高……", "可以轻一点点吗？", "摸摸头就好啦。"),
    Mood.ANGRY: ("哼，噜噜要抱紧自己的橘子。", "先歇一会儿，不飞啦！"),
    Mood.SLEEPY: ("眼皮好重，借个角落打个盹。", "呼……梦里也有小橘子。"),
}


class MoodState:
    def __init__(self):
        self.last_touch = time.monotonic()
        self.last_throw = -float("inf")
        self.happy_until = -float("inf")
        self.throws = 0

    def touch(self, now: float, *, treat: bool = False) -> None:
        self.last_touch = now
        self.throws = 0
        self.happy_until = max(self.happy_until, now + (80 if treat else 35))

    def toss(self, now: float) -> None:
        self.throws = self.throws + 1 if now - self.last_throw < 12 else 1
        self.last_throw = self.last_touch = now
        self.happy_until = -float("inf")

    def current(self, now: float) -> Mood:
        age = now - self.last_touch
        if self.throws:
            if self.throws >= 3 and age < 15:
                return Mood.ANGRY
            if age < (30 if self.throws >= 3 else 15):
                return Mood.HURT
        elif now < self.happy_until:
            return Mood.HAPPY
        return Mood.SLEEPY if age >= 180 else Mood.CALM

    def line(self, mood: Mood) -> str:
        return random.choice(LINES[mood]) if mood in LINES else ""
