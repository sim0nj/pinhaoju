#!/usr/bin/env python3
"""Locate repeated dialogue shot lengths in a cut plan or Qiaomu project."""

import argparse
import json
import re
from fractions import Fraction
from math import floor
from pathlib import Path
from typing import NamedTuple


class Shot(NamedTuple):
    start: Fraction
    end: Fraction
    dialogue: bool
    id: str = ""


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def has_text(text):
    lines = [text] if isinstance(text, str) else (line for _, line in text or [])
    return any(isinstance(line, str) and line.strip() for line in lines)


def ass_cues(path):
    def seconds(stamp):
        hours, minutes, sec = stamp.split(":")
        return 3600 * int(hours) + 60 * int(minutes) + Fraction(sec)

    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("Dialogue:"):
            fields = line.split(",", 9)
            text = fields[9] if len(fields) == 10 else ""
            if not re.search(r"\\p[1-9]", text) and re.sub(r"\{[^}]*\}|\\[Nnh]", "", text).strip():
                yield seconds(fields[1]), seconds(fields[2])


def project_shots(path, timeline, fps):
    sidecar = path.with_name("edit.json")
    records = read(sidecar) if sidecar.is_file() else []
    edits = {item.get("path") or item.get("id"): item for item in records if item.get("path") or item.get("id")}
    captions = timeline.get("captions")
    subtitle = path.parent / captions if captions else None
    cues = list(ass_cues(subtitle)) if subtitle and subtitle.is_file() else []
    half_frame = 1 / (2 * fps)
    end = Fraction(0)
    for shot in timeline["shots"]:
        transition = shot.get("transition") or {}
        if isinstance(transition, str):
            transition = {"type": transition}
        start = end
        if transition.get("type", "cut").lower() != "cut":
            start -= Fraction(str(transition.get("duration", 0.25)))
        end = start + Fraction(str(shot["duration"]))
        if end <= start:
            raise ValueError("镜头时长须大于零")
        edit = edits.get(shot.get("path"), edits.get(shot.get("id"), {}))
        audible = shot.get("sourceAudio") is True and shot.get("kind") != "image"
        muted = any(item.get("silent") or item.get("mute") for item in (shot, edit))
        dialogue = audible and not muted and (
            has_text(edit.get("text") or edit.get("caption") or shot.get("text"))
            or any(min(end, b) - max(start, a) > half_frame for a, b in cues)
        )
        yield Shot(start, end, dialogue, shot.get("id", ""))


def plan_shots(plan, fps):
    elapsed = end = Fraction(0)
    for shot in plan["shots"]:
        start = end
        length = Fraction(str(shot["end"])) - Fraction(str(shot["start"]))
        speed = Fraction(str(shot.get("speed", 1)))
        tail = Fraction(str(shot.get("tail", 0)))
        if length <= 0 or speed <= 0 or tail < 0:
            raise ValueError("镜头需要 end > start、speed > 0 且 tail ≥ 0")
        elapsed += length / speed + tail
        end = floor(elapsed * fps + Fraction(1, 2)) / fps
        if end <= start:
            raise ValueError("镜头不足一帧")
        yield Shot(start, end, not shot.get("mute") and has_text(shot.get("text")))


def repetitions(durations, tolerance):
    found = []
    for first in range(len(durations)):
        for period, minimum in ((1, 3), (2, 4)):
            lows = durations[first:first + period]
            if len(lows) < period or None in lows:
                continue
            highs = lows.copy()
            last = first + period
            while last < len(durations) and durations[last] is not None:
                value = durations[last]
                phase = (last - first) % period
                lows[phase] = min(lows[phase], value)
                highs[phase] = max(highs[phase], value)
                if highs[phase] - lows[phase] > tolerance:
                    break
                if period == 2 and max(lows) - min(highs) <= tolerance:
                    break
                last += 1
            if last - first >= minimum:
                found.append((first, last, period))
    selected = []
    for first, last, period in sorted(found, key=lambda run: (run[0] - run[1], run[0])):
        if all(last <= a or first >= b for a, b, _ in selected):
            selected.append((first, last, period))
        if len(selected) == 3:
            break
    return selected


def stamp(seconds):
    minutes, hundredths = divmod(round(seconds * 100), 6000)
    return f"{minutes:02d}:{hundredths // 100:02d}.{hundredths % 100:02d}"


def main():
    parser = argparse.ArgumentParser(description="从剪辑单或工程中找值得回听的对白节奏")
    parser.add_argument("path", type=Path, metavar="剪辑单或工程目录")
    path = parser.parse_args().path
    if path.is_dir():
        path /= "timeline.json"
    try:
        data = read(path)
        if not isinstance(data, dict) or not isinstance(data.get("shots"), list):
            raise ValueError("需要含 shots 数组的剪辑单或 timeline.json")
        fps = Fraction(str(data.get("output", data).get("fps", 25)))
        if fps <= 0 or any(not isinstance(shot, dict) for shot in data["shots"]):
            raise ValueError("需要正帧率和有效的镜头对象")
        shots = list(project_shots(path, data, fps) if "output" in data else plan_shots(data, fps))
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as err:
        parser.error(str(err))

    durations = [float(shot.end - shot.start) if shot.dialogue else None for shot in shots]
    tolerance = max(0.12, float(2 / fps))
    hints = repetitions(durations, tolerance + 1e-9)
    print(f"对白镜头 {sum(shot.dialogue for shot in shots)}/{len(shots)}，回听提示 {len(hints)} 处。")
    for first, last, period in hints:
        a, b = shots[first], shots[last - 1]
        labels = f"（{a.id} 至 {b.id}）" if a.id and b.id else ""
        pattern = "近等长" if period == 1 else "固定长短交替"
        rhythm = "、".join(f"{seconds:.2f}" for seconds in durations[first:min(first + 8, last)])
        if last - first > 8:
            rhythm += "…"
        print(f"{stamp(a.start)}–{stamp(b.end)}  第 {first + 1}–{last} 镜{labels}  {pattern}  {rhythm} 秒")
    print(f"按镜头时长标出连续三镜近等长或两轮长短交替（相近容差 {tolerance:.2f} 秒）。请结合原声回听。")


if __name__ == "__main__":
    main()
