#!/usr/bin/env python3
"""抽查 QiaoCut 硬切项目的素材原声与成片混音在计划时间线上的偏移。"""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import NamedTuple

try:
    import numpy as np
    from scipy.signal import correlate
except ImportError:
    np = correlate = None


SAMPLE_RATE = 16_000
MAX_SAMPLE_MS = 500
MIN_SAMPLE_MS = 120
SEARCH_MS = 250
PEAK_SEPARATION_MS = 20
MIN_CORRELATION = 0.5
MIN_PEAK_MARGIN = 0.07
SILENCE_RMS = 1e-5


class Shot(NamedTuple):
    id: str
    start: int
    end: int
    source: Path | None


def read_shots(project):
    timeline = json.loads((project / "timeline.json").read_text(encoding="utf-8"))
    entries = timeline.get("shots") if isinstance(timeline, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError("timeline.json 必须包含非空的 shots 数组。")

    shots = []
    elapsed = 0.0
    end = 0
    assets = (project / "assets").resolve()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
            raise ValueError(f"第 {index} 段缺少有效的 id。")
        shot_id = entry["id"]
        duration = entry.get("duration")
        if type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0:
            raise ValueError(f"{shot_id} 的 duration 必须为大于零的秒数。")
        transition = entry.get("transition")
        if isinstance(transition, dict):
            transition = transition.get("type", "cut")
        if entry.get("in", 0) != 0 or transition not in (None, "cut"):
            raise ValueError(f"{shot_id} 必须从素材开头播放并使用硬切。")

        source = None
        enabled = entry.get("sourceAudio", False)
        if not isinstance(enabled, bool):
            raise ValueError(f"{shot_id} 的 sourceAudio 必须是布尔值。")
        if enabled:
            path = entry.get("path")
            if isinstance(path, str) and not Path(path).is_absolute():
                source = (project / path).resolve()
            if source is None or source.suffix.lower() != ".mkv" or not source.is_relative_to(assets):
                raise ValueError(f"{shot_id} 的 path 必须指向 assets 内的 MKV。")

        start = end
        elapsed += duration
        end = round(elapsed * SAMPLE_RATE)
        if end <= start:
            raise ValueError(f"{shot_id} 的 duration 不足一个采样点。")
        shots.append(Shot(shot_id, start, end, source))
    return shots


def read_audio(ffmpeg, path, samples):
    if not path.is_file():
        raise FileNotFoundError(f"找不到音视频文件 {path}")
    decoded = subprocess.run(
        [
            ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror",
            "-i", str(path), "-map", "0:a:0",
            "-af", f"aresample={SAMPLE_RATE}:async=1:first_pts=0", "-ac", "1",
            "-t", f"{samples / SAMPLE_RATE:.6f}", "-c:a", "pcm_f32le", "-f", "f32le", "pipe:1",
        ],
        capture_output=True,
    )
    if decoded.returncode:
        error = decoded.stderr.decode("utf-8", errors="replace").strip()
        if "matches no streams" in error and "0:a:0" in error:
            return None
        raise ValueError(f"FFmpeg 无法解码 {path}\n{error}")
    audio = np.frombuffer(decoded.stdout, dtype="<f4")
    if not np.isfinite(audio).all():
        raise ValueError(f"{path} 的音轨含无效采样值。")
    return audio


def window_energy(audio, width):
    """计算每个滑动窗口去均值后的平方和。"""
    sums = np.concatenate(([0.0], np.cumsum(audio, dtype=np.float64)))
    squares = np.concatenate(([0.0], np.cumsum(np.square(audio, dtype=np.float64))))
    sums = sums[width:] - sums[:-width]
    squares = squares[width:] - squares[:-width]
    return np.maximum(0.0, squares - np.square(sums) / width)


def ms(samples):
    return round(samples * 1000 / SAMPLE_RATE, 4)


def measure(source, mix, start):
    if source is None:
        return {"status": "skipped", "reason": "素材没有音轨"}
    if not source.size:
        return {"status": "undetermined", "reason": "素材音轨没有可解码的采样"}

    width = min(source.size, SAMPLE_RATE * MAX_SAMPLE_MS // 1000)
    energy = window_energy(source, width)
    anchor = int(np.argmax(energy))
    floor = width * SILENCE_RMS**2
    if energy[anchor] < floor:
        return {"status": "skipped", "reason": "素材原声近于静音"}
    if width < SAMPLE_RATE * MIN_SAMPLE_MS // 1000:
        return {"status": "undetermined", "reason": "素材音频短于最小采样窗"}
    if mix is None or not mix.size:
        return {"status": "undetermined", "reason": "成片没有可测量的混音"}

    expected = start + anchor
    search = SAMPLE_RATE * SEARCH_MS // 1000
    left = max(0, expected - search)
    right = min(mix.size, expected + search + width)
    if right - left < width:
        return {"status": "undetermined", "reason": "混音在该计划时间附近不足一个采样窗"}

    template = source[anchor:anchor + width].astype(np.float64)
    template -= template.mean()
    candidates = mix[left:right].astype(np.float64)
    candidate_energy = window_energy(candidates, width)
    numerator = correlate(candidates, template, mode="valid", method="fft")
    denominator = np.sqrt(energy[anchor] * candidate_energy)
    scores = np.divide(numerator, denominator, out=np.zeros_like(numerator), where=candidate_energy >= floor)
    np.clip(scores, -1, 1, out=scores)
    peak = int(np.argmax(scores))
    score = float(scores[peak])
    separation = SAMPLE_RATE * PEAK_SEPARATION_MS // 1000
    competing = max(
        scores[:max(0, peak - separation)].max(initial=0),
        scores[peak + separation + 1:].max(initial=0),
    )
    margin = score - float(competing)
    offset = left + peak - expected
    report = {
        "sampleStartMs": ms(expected),
        "sampleDurationMs": ms(width),
        "correlation": round(score, 4),
        "peakMargin": round(margin, 4),
    }
    if score < MIN_CORRELATION:
        return {**report, "status": "undetermined", "reason": "归一化相关度不足"}
    if margin < MIN_PEAK_MARGIN:
        return {**report, "status": "undetermined", "reason": "有多个相近的相关峰"}
    if abs(offset) == search:
        return {**report, "status": "undetermined", "reason": "相关峰位于搜索范围边界"}
    return {**report, "status": "matched", "offsetMs": ms(offset)}


def check_sync(project, video, ffmpeg):
    shots = read_shots(project)
    mix = read_audio(ffmpeg, video, shots[-1].end + SAMPLE_RATE * SEARCH_MS // 1000)
    results = []
    for shot in shots:
        if shot.source is None:
            result = {"status": "skipped", "reason": "未启用素材原声"}
        else:
            source = read_audio(ffmpeg, shot.source, shot.end - shot.start)
            result = measure(source, mix, shot.start)
        results.append({"id": shot.id, "startMs": ms(shot.start), **result})

    matched = [result for result in results if result["status"] == "matched"]
    return {
        "video": video.relative_to(project).as_posix() if video.is_relative_to(project) else video.name,
        "method": "取每段原声中能量最高的不超过 500 毫秒的样本，在计划位置前后 250 毫秒内搜索归一化互相关峰。正偏移表示成片混音比计划更晚。",
        "sampleRateHz": SAMPLE_RATE,
        "searchMs": SEARCH_MS,
        "minCorrelation": MIN_CORRELATION,
        "minPeakMargin": MIN_PEAK_MARGIN,
        "shotCount": len(results),
        "matched": len(matched),
        "undetermined": sum(result["status"] == "undetermined" for result in results),
        "skipped": sum(result["status"] == "skipped" for result in results),
        "measuredMaxAbsOffsetMs": max((abs(result["offsetMs"]) for result in matched), default=None),
        "minimumCorrelation": min((result["correlation"] for result in matched), default=None),
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="退出码 0 表示可测片段均取得可信的偏移，1 表示有未判定片段或没有匹配，2 表示执行出错。",
    )
    parser.add_argument("project", type=Path, metavar="PROJECT", help="包含 timeline.json 和 assets 的项目目录")
    parser.add_argument("--video", type=Path, metavar="FILE", help="待测成片，默认为 PROJECT/renders/final.mp4")
    parser.add_argument("--out", type=Path, metavar="REPORT.json", help="新报告路径，默认输出到标准输出")
    args = parser.parse_args()
    if correlate is None:
        parser.error("需要 NumPy 和 SciPy，可用 python3 -m pip install numpy scipy 安装。")
    try:
        project = args.project.resolve()
        video = (args.video or project / "renders/final.mp4").resolve()
        report_path = None
        if args.out is not None:
            report_path = args.out.parent.resolve() / args.out.name
            if report_path.exists() or report_path.is_symlink():
                raise FileExistsError(f"报告已存在 {report_path}")

        ffmpeg = os.environ.get("QIAOMU_FFMPEG") or "ffmpeg"
        report = check_sync(project, video, ffmpeg)
        content = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if report_path is None:
            sys.stdout.write(content)
        else:
            with TemporaryDirectory(dir=report_path.parent, prefix=".sync-") as temporary:
                complete = Path(temporary) / "report.json"
                complete.write_text(content, encoding="utf-8")
                os.link(complete, report_path)
    except (OSError, ValueError, OverflowError) as error:
        parser.error(str(error))
    return int(report["undetermined"] > 0 or report["matched"] == 0)


if __name__ == "__main__":
    raise SystemExit(main())
