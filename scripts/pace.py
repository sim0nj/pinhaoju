#!/usr/bin/env python3
"""Review dialogue pacing and compare action cuts with a music cue sheet."""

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
    muted: bool = False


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
        muted = shot.get("sourceAudio") is False or any(
            item.get("silent") or item.get("mute") for item in (shot, edit)
        )
        dialogue = audible and not muted and (
            has_text(edit.get("text") or edit.get("caption") or shot.get("text"))
            or any(min(end, b) - max(start, a) > half_frame for a, b in cues)
        )
        yield Shot(start, end, dialogue, shot.get("id", ""), muted)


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
        muted = bool(shot.get("mute"))
        yield Shot(start, end, not muted and has_text(shot.get("text")), muted=muted)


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


def load_shots(path):
    if path.is_dir():
        path /= "timeline.json"
    data = read(path)
    if not isinstance(data, dict) or not isinstance(data.get("shots"), list) or not data["shots"]:
        raise ValueError("需要含非空 shots 数组的剪辑单或 timeline.json")
    output = data.get("output", data)
    if not isinstance(output, dict):
        raise ValueError("工程 output 须为对象")
    fps = Fraction(str(output.get("fps", 25)))
    if fps <= 0 or any(not isinstance(shot, dict) for shot in data["shots"]):
        raise ValueError("需要正帧率和有效的镜头对象")
    return fps, list(project_shots(path, data, fps) if "output" in data else plan_shots(data, fps))


def frame(time, fps):
    return floor(time * fps + Fraction(1, 2))


def dance_map(data, fps, bpm):
    """Rescale absolute cue times. A cut list includes its exclusive end."""
    if not isinstance(data, dict) or not isinstance(data.get("dances"), list) or not data["dances"]:
        raise ValueError("节奏表需要非空 dances 数组")
    base = Fraction(str(data["bpm"]))
    bpm = base if bpm is None else bpm
    if base <= 0 or bpm <= 0 or fps <= 0:
        raise ValueError("帧率和 BPM 必须为正")
    ratio = base / bpm
    entries = []
    last = last_time = 0
    for part in data["dances"]:
        if not isinstance(part, dict) or not isinstance(part.get("cuts"), list) or len(part["cuts"]) < 2:
            raise ValueError("舞段 cuts 至少要有一个入点和一个出点")
        times = [Fraction(str(t)) * ratio for t in part["cuts"]]
        boundaries = [frame(t, fps) for t in times]
        if times[0] < last_time or boundaries[0] < last or any(a >= b for a, b in zip(boundaries, boundaries[1:])):
            raise ValueError("舞段不可重叠，同一段内切点须递增且至少相隔一帧")
        last, last_time = boundaries[-1], times[-1]
        stop = None
        if "break" in part:
            if not isinstance(part["break"], list) or len(part["break"]) != 2:
                raise ValueError("break 须为一对收声、恢复秒数")
            a, b = (Fraction(str(t)) * ratio for t in part["break"])
            if not times[0] <= a < times[-1] or b <= a:
                raise ValueError("收声应从舞段内开始，结束时间要晚于开始时间")
            stop = (a, b)
        entries.append((times, boundaries, stop))
    return entries


def show_map(data, fps, bpm, shots):
    entries = dance_map(data, fps, bpm)
    tempo = float(bpm or Fraction(str(data["bpm"])))
    print(f"舞段切点表 · {tempo:g} BPM · {float(fps):g} fps")
    if shots is None:
        def pair(a, b):
            return f"{float(a):.9g}:{float(b):.9g}"
        chorus = ",".join(pair(ts[0], br[0] if br and ts[0] < br[0] and br[1] >= ts[-1] else ts[-1])
                          for ts, _, br in entries)
        breaks = ",".join(pair(*br) for _, _, br in entries if br)
        print(f"  配乐参数  --bpm {tempo:g} --chorus {chorus}" + (f" --breaks {breaks}" if breaks else ""))
    used = set()
    for i, (_, cuts, stop) in enumerate(entries, 1):
        print(f"第 {i} 段  {stamp(cuts[0]/fps)}–{stamp(cuts[-1]/fps)}  "
              f"{len(cuts)-1} 镜 / {cuts[-1]-cuts[0]} 帧")
        print("  每镜帧数  " + " ".join(str(b-a) for a, b in zip(cuts, cuts[1:])))
        if stop:
            print(f"  伴奏收声  {float(stop[0]):.3f}–{float(stop[1]):.3f} 秒")
        if shots is None:
            continue
        # Match each muted shot at most once. Do not count a cut right after
        # a long silent hold as evidence for all the missing cuts inside it.
        actual = {n: (frame(s.start, fps), frame(s.end, fps)) for n, s in enumerate(shots, 1)
                  if s.muted and n not in used and cuts[0]-1 <= frame(s.start, fps) < cuts[-1]}
        remaining = actual.copy()
        missing = []
        for target in cuts[:-1]:
            near = next((n for n, (start, _) in remaining.items() if abs(start-target) <= 1), None)
            if near is None:
                missing.append(target)
            else:
                used.add(near)
                del remaining[near]
        print(f"  关闭原声的镜头起点在目标 ±1 帧内  {len(cuts)-1-len(missing)}/{len(cuts)-1}")
        if missing:
            print("  缺少匹配  " + "、".join(stamp(t/fps) for t in missing))
        if remaining:
            print("  额外切点  " + "、".join(f"第 {n} 镜 {stamp(a/fps)}" for n, (a, _) in remaining.items()))
            if len(remaining) == len(missing) == 1:
                diff = next(iter(remaining.values()))[0] - missing[0]
                print(f"  这两处相差 {diff:+d} 帧（实际减目标）")
        if actual:
            delta = next(reversed(actual.values()))[1] - cuts[-1]
            if abs(delta) > 1:
                print(f"  末镜结束与目标相差 {delta:+d} 帧")
    if shots is not None:
        print("只核对时间线和关闭原声的标记。请实听音乐进出，查看动作落点。")


def dialogue_report(shots, fps):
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


def main():
    parser = argparse.ArgumentParser(description="检查对白时长，按需生成或核对舞段切点表")
    parser.add_argument("path", nargs="?", type=Path, metavar="剪辑单或工程目录")
    parser.add_argument("--map", type=Path, help="节奏表 JSON。省略剪辑单时只列目标")
    parser.add_argument("--bpm", type=Fraction, help="按相同拍数换算节奏表，不修改现有工程")
    parser.add_argument("--fps", type=int, help="单独生成切点表时的目标帧率")
    args = parser.parse_args()
    if not args.path and not args.map:
        parser.error("请传入剪辑单、工程或 --map 节奏表")
    if args.fps is not None and args.path:
        parser.error("核对时使用工程帧率，省略 --fps")
    if args.bpm is not None and not args.map:
        parser.error("--bpm 需要配合 --map")
    try:
        shots = None
        if args.path:
            fps, shots = load_shots(args.path)
            dialogue_report(shots, fps)
        if args.map:
            data = read(args.map)
            if not args.path:
                fps = Fraction(str(args.fps if args.fps is not None else data["fps"]))
            show_map(data, fps, args.bpm, shots)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
