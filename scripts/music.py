#!/usr/bin/env python3
"""Rank documented music choices, audition local excerpts and estimate a loop."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from edit import read, run, tools, local, require, write

SR = 48000
WEIGHTS = dict(story=30, motion=25, heat=20, variation=15, voice=10)


def number(v):
    require(type(v) in (int, float) and math.isfinite(v) and v >= 0, f"无效非负数 {v!r}")
    return v


def rank(rows):
    require(isinstance(rows, list) and rows, "需要候选曲数组")
    seen, scored, pending = set(), [], []
    for row in rows:
        name = row["track"].strip()
        key = "".join(name.casefold().split())
        require(key and key not in seen, f"曲目名为空或重复 {name}")
        seen.add(key)
        scores = row["scores"]
        require(set(scores) == set(WEIGHTS), f"{name} 需要五项分数 {list(WEIGHTS)}")
        total = 0
        for k, weight in WEIGHTS.items():
            if k == "heat" and scores[k] is None:
                continue
            v = number(scores[k])
            require(v <= 10, f"{name} 的 {k} 超过 10 分")
            total += v * weight / 10
        evidence = row.get("evidence") or {}
        if scores["heat"] is None or not all(isinstance(evidence.get(k), str) and evidence[k].strip()
                                             for k in ("source", "date", "checked", "metric")):
            pending.append(name)
        else:
            scored.append({"track": name, "score": round(total, 3)})
    scored.sort(key=lambda x: -x["score"])
    return {"ranked": scored, "pending_heat": pending, "short_of_10": max(0, 10-len(scored))}


def audio(exe, source, start, length):
    import numpy as np
    # Raw AAC can seek to the wrong packet, even with an .mp3 file name.
    first = round(start * SR)
    trim = f"aresample={SR},atrim=start_sample={first}:end_sample={first+length},asetpts=PTS-STARTPTS"
    cmd = [exe, "-nostdin", "-v", "error", "-i", str(source),
           "-map", "0:a:0", "-af", trim, "-ac", "2", "-f", "f32le", "-"]
    result = sp.run(cmd, capture_output=True)
    require(result.returncode == 0, result.stderr.decode(errors="replace")[-500:])
    x = np.frombuffer(result.stdout, np.float32).reshape(-1, 2)
    require(len(x) >= length, f"{source.name} 从 {start:.4f}s 起只够 {len(x)/SR:.4f}s，需要 {length/SR:.4f}s")
    x = x[:length]
    require(np.isfinite(x).all() and float(np.max(abs(x))) > 1e-6, f"{source.name} 全静音或采样异常")
    return x


def pair(values, end):
    a, b = map(number, values)
    require(a < b <= end, f"时间点应递增且在片内 {values}")
    return a, b


def comparison_reel(exe, probe, video, wav, rows, length, destination):
    """Repeat the dry picture under a track label. Encode joined PCM once to avoid AAC padding."""
    width, height = map(int, run([probe, "-v", "error", "-select_streams", "v:0",
                                  "-show_entries", "stream=width,height", "-of", "csv=p=0", video]).split(","))
    size = max(12, min(width//27, height//20))
    labels = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Tag,Source Han Sans CN Heavy,{size},&H00FFFFFF,&H00FFFFFF,&H50000000,&H50000000,0,0,0,0,100,100,0,0,3,4,0,7,{size},{size},{size},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def stamp(i):
        minutes, cs = divmod(round(i*length*100/SR), 6000)
        return f"0:{minutes:02}:{cs//100:02}.{cs%100:02}"

    inputs, streams = [], []
    for i, row in enumerate(rows):
        title = " ".join(row["track"].split()).translate(str.maketrans("\\{}", "＼｛｝"))
        labels += f"Dialogue: 0,{stamp(i)},{stamp(i+1)},Tag,,0,0,0,,{row['clip'][0]}   {title}\n"
        inputs.extend(["-i", str(video.resolve())])
        streams.append(f"[{i}:v:0]setpts=PTS-STARTPTS[v{i}];")
    tmp = wav.parent
    (tmp/"labels.ass").write_text(labels, encoding="utf-8")
    font = Path(__file__).resolve().parents[1]/"assets"/"fonts"/"SourceHanSansCN-Heavy.otf"
    shutil.copyfile(font, tmp/font.name)
    join = "".join(streams) + "".join(f"[v{i}]" for i in range(len(rows)))
    join += f"concat=n={len(rows)}:v=1:a=0,ass=labels.ass:fontsdir=.[v]"
    result = sp.run([exe, "-nostdin", "-v", "error", *inputs, "-i", wav.name,
                     "-filter_complex", join, "-map", "[v]", "-map", f"{len(rows)}:a:0",
                     "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac",
                     "-b:a", "192k", "-movflags", "+faststart", str(destination.resolve())],
                    cwd=tmp, capture_output=True, text=True)
    require(result.returncode == 0, result.stderr[-1200:])


def trial(path, out, reel=False):
    import numpy as np
    import soundfile as sf
    exe, probe = tools()
    spec = read(path)
    video = local(path.parent, spec["dry"])
    length = round(float(run([probe, "-v", "error", "-select_streams", "v:0",
                              "-show_entries", "stream=duration", "-of", "csv=p=0", video])) * SR)
    require(0 < length <= SR*60, "请提供一分钟内的对白试剪段")
    a, b = pair(spec["actions"], length/SR)
    dry = audio(exe, video, 0, length)
    candidates = spec["songs"]
    require(1 <= len(candidates) <= 3, "每次比较 1–3 条音轨")
    t = np.arange(length) / SR
    duck = np.ones(length)
    require(spec["speech"], "标出对白起止区间")
    for start, stop in spec["speech"]:
        start, stop = pair((start, stop), length/SR)
        ramp = np.clip(np.maximum((start-t)/.08, (t-stop)/.15), 0, 1)
        duck = np.minimum(duck, 10**(-5/20) + (1-10**(-5/20))*ramp)
    mixes, log, seen = [], [], set()
    for label, song in zip("ABC", candidates):
        source = local(path.parent, song["file"])
        require(source not in seen, "重复的音频文件")
        seen.add(source)
        x, y = pair(song["hits"], math.inf)
        start = x-a
        require(start >= 0 and y-start < length/SR, f"{label} 前奏不够或第二个重音超出试剪段")
        bed = audio(exe, source, start, length)
        bed = bed * (10**(-22/20) / np.sqrt(np.mean(bed.astype(float)**2)))
        mix = dry + bed * duck[:, None]
        mixes.append(mix)
        require(isinstance(song["track"], str) and song["track"].strip(), "请标明曲名和版本")
        log.append(dict(clip=label+".mp4", track=song["track"], start_s=round(start, 6),
                        actions_s=[a, b], hits_s=[x, y],
                        second_hit_minus_action_ms=round(((y-x)-(b-a))*1000, 3)))
    scale = .90 / max(1., *(float(np.max(abs(m))) for m in mixes))
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp)/"mix.wav"
        for row, mix in zip(log, mixes):
            sf.write(wav, mix*scale, SR, subtype="PCM_24")
            run([exe, "-nostdin", "-v", "error", "-i", video, "-i", wav,
                 "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                 "-b:a", "192k", "-movflags", "+faststart", out/row["clip"]])
        write(out/"comparison.json", log)
        if reel:
            with sf.SoundFile(wav, "w", SR, 2, subtype="PCM_24") as joined:
                for mix in mixes:
                    joined.write(mix*scale)
            comparison_reel(exe, probe, video, wav, log, length, out/"comparison.mp4")
    return log


def loop(args):
    import numpy as np
    import soundfile as sf
    from scipy import signal
    exe, _ = tools()
    require(not args.out.exists() and args.out.suffix.lower() == ".wav", "请指定新的 WAV 路径")
    require(args.beats > 0 and number(args.bpm) > 0 and 3 <= args.repeats <= 32, "拍数和速度须为正，重复 3–32 轮")
    period = SR*60*args.beats/args.bpm
    n = round(period)
    require(n >= 4096 and period*args.repeats <= SR*120, "每轮至少 4096 个采样，总长最多 120 秒")
    offsets = [round(i*period) for i in range(args.repeats)]
    raw = audio(exe, args.source.resolve(strict=True), number(args.start), offsets[-1]+n)
    channels = []
    for channel in raw.T:
        bars = np.stack([channel[i:i+n] for i in offsets])
        z = signal.stft(np.pad(bars, ((0, 0), (2048, 2048)), mode="wrap"),
                        fs=SR, nperseg=1536, noverlap=1344)[2]
        mid = np.median(z.real, axis=0) + 1j*np.median(z.imag, axis=0)
        quality = np.clip(abs(mid)/(np.median(abs(z), axis=0)+1e-6), 0, 1)
        y = signal.istft(mid*(.36+.64*quality), fs=SR, nperseg=1536, noverlap=1344)[1]
        channels.append(y[2048:2048+n])
        del z
    bed = np.column_stack(channels)
    rms = float(np.sqrt(np.mean(bed**2)))
    require(rms > 1e-6, "未找到稳定重复声部，请换片段")
    sf.write(args.out, bed*min(.175/rms, .95/np.max(abs(bed))), SR, subtype="PCM_24")
    return {"seconds": n/SR, "samples": n, "check": "回听残留人声、接缝和重拍漂移"}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("rank", help="按录入的五项分数排序").add_argument("list", type=Path)
    trial_cli = sub.add_parser("trial", help="同一段对白画面配不同歌曲")
    trial_cli.add_argument("spec", type=Path)
    trial_cli.add_argument("out", type=Path)
    trial_cli.add_argument("--reel", action="store_true", help="另存带曲名的连续对照视频 comparison.mp4")
    bed = sub.add_parser("loop", help="从重复乐句估计伴奏底层")
    bed.add_argument("source", type=Path)
    bed.add_argument("out", type=Path)
    for key, kind in [("start", float), ("bpm", float), ("beats", int), ("repeats", int)]:
        bed.add_argument("--"+key, type=kind, required=True)
    args = cli.parse_args()
    try:
        if args.command == "rank":
            result = rank(read(args.list))
        elif args.command == "trial":
            result = trial(args.spec, args.out, args.reel)
        else:
            result = loop(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, ImportError, OverflowError) as e:
        cli.error(str(e))


if __name__ == "__main__":
    main()
