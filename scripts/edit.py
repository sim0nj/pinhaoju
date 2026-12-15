#!/usr/bin/env python3
"""Turn an editorial decision list into a self-contained, frame-aligned Qiaomu project."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
from fractions import Fraction

HERE = Path(__file__).resolve().parent
FONT = "Source Han Sans CN Heavy"


def run(args):
    result = sp.run(list(map(str, args)), capture_output=True, text=True)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).strip()[-2400:])
    return result.stdout


def tools():
    probe = shutil.which(os.getenv("QIAOMU_FFPROBE", "ffprobe"))
    if not probe:
        raise ValueError("找不到 ffprobe，请设置 QIAOMU_FFPROBE")
    candidates = [os.getenv("QIAOMU_FFMPEG"), "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg",
                  "/usr/local/opt/ffmpeg-full/bin/ffmpeg", "ffmpeg"]
    try:
        import imageio_ffmpeg
        candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
    except (ImportError, RuntimeError):
        pass
    for name in candidates:
        exe = shutil.which(name) if name else None
        if exe and re.search(r'\bass\s+V->V', run([exe, "-hide_banner", "-filters"])):
            if "libx264" in run([exe, "-hide_banner", "-encoders"]):
                return exe, probe
    raise ValueError("需要带 libass、libx264 的完整 FFmpeg。可设置 QIAOMU_FFMPEG 或在当前 Python 环境安装 imageio-ffmpeg。")


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sec(value):
    amount = Fraction(str(value))
    require(amount >= 0, "时间不能为负数")
    return amount


def near(x):
    return math.floor(x + Fraction(1, 2))


def check_keys(data, allowed):
    require(isinstance(data, dict), "此处需要 JSON 对象")
    extra = set(data) - set(allowed.split())
    require(not extra, f"无法识别字段 {sorted(extra)}")


def local(root, path):
    src = (root / path).resolve()
    require(src.is_file(), f"找不到本地素材 {src}")
    return src


def check_media(probe, path, kind, end):
    info = json.loads(run([probe, "-v", "error", "-select_streams", kind + ":0",
                           "-show_entries", "stream=codec_type,duration:format=duration", "-of", "json", path]))
    require(info.get("streams"), f"{path.name} 缺少{'音' if kind == 'a' else '视'}频流")
    limit = info["streams"][0].get("duration") or info["format"].get("duration")
    if limit and limit != "N/A":
        require(end <= float(limit) + .04, f"{path.name} 需要到 {float(end):.3f}s，素材只有 {limit}s")


def caption_events(text, first, last, fps):
    if not text:
        return []
    pairs = [[0, text]] if isinstance(text, str) else text
    result = []
    boundary = first - 1
    for offset, line in pairs:
        pos = first + near(sec(offset) * fps)
        require(boundary < pos < last, "字幕切换时间须递增并落在镜头内")
        require(isinstance(line, str), "字幕内容需要字符串")
        result.append([pos, last, line.strip()])
        if len(result) > 1:
            result[-2][1] = pos
        boundary = pos
    return [item for item in result if item[2]]


def captions(dst, cues, w, h, fps):
    def clock(frame, ass=False):
        unit = 100 if ass else 1000
        t, sub = divmod(near(Fraction(frame * unit, fps)), unit)
        hh, m = divmod(t, 3600)
        mm, ss = divmod(m, 60)
        return (f"{hh}:{mm:02}:{ss:02}.{sub:02}" if ass
                else f"{hh:02}:{mm:02}:{ss:02},{sub:03}")

    size = round(min(h * .109, w * .085))
    border = max(2, round(size * .039, 1))
    margin = round(h * (.05 if w >= h else .174))
    ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes
WrapStyle: 0
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Talk,{FONT},{size},&H00FFFFFF,&H00FFFFFF,&H000C0B0D,&H52020000,0,0,0,0,100,100,1,0,1,{border},{border*.65:.1f},2,{w//20},{w//20},{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    srt = ""
    for i, (a, b, line) in enumerate(cues, 1):
        srt += f"{i}\n{clock(a)} --> {clock(b)}\n{line}\n\n"
        safe = line.translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝", "\r": ""})).replace("\n", r"\N")
        ass += f"Dialogue: 0,{clock(a,True)},{clock(b,True)},Talk,,0,0,0,,{safe}\n"
    (dst / "chain.ass").write_text(ass, encoding="utf-8")
    (dst / "chain.srt").write_text(srt, encoding="utf-8")


def picture(shot, w, h, fps, count, speed, offset=0):
    crop = ""
    if "crop" in shot:
        x, y, cw, ch = shot["crop"]
        require(all(type(n) is int and n >= 0 for n in (x, y, cw, ch)) and min(cw, ch) > 0,
                "crop 为非负整数 [x,y,宽,高]，宽高必须大于零")
        crop = f"crop={cw}:{ch}:{x}:{y},"
    # fps sets one tick per frame. Converting N through seconds can round a
    # frame down, duplicating timestamps and extending the overlay by a frame.
    return (f"setpts=(PTS-STARTPTS)/{speed},fps={fps},{crop}"
            f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},"
            f"setsar=1,format=yuv420p,tpad=stop_mode=clone:stop={count},"
            f"trim=end_frame={count},setpts=N+{offset}")


def segment(ff, media, shot, path, count, w, h, fps, speed):
    length = float(sec(shot["end"]) - sec(shot["start"]))
    cmd = [ff, "-nostdin", "-loglevel", "error", "-n"]
    graph = []
    inputs = 0

    def add(src, start, duration):
        nonlocal inputs
        cmd.extend(["-threads", "3", "-ss", str(float(start)), "-t", str(duration), "-i", src])
        inputs += 1
        return inputs - 1

    vid, aud = media[shot["src"]]
    add(vid, shot["start"], length)
    graph.append("[0:v:0]" + picture(shot, w, h, fps, count, speed) + "[v0]")
    label = "v0"
    prev = 0
    for i, ins in enumerate(shot.get("inserts", []), 1):
        a, b = [near(sec(ins[k]) * fps) for k in ("at", "until")]
        require(prev <= a < b <= count, "插入画面须按时间排列且落在本镜头内")
        idx = add(media[ins["src"]][0], ins["start"], (b-a)/fps)
        part = picture(ins, w, h, fps, b-a, 1, offset=a)
        graph.append(f"[{idx}:v:0]{part}[ins{i}]")
        graph.append(f"[{label}][ins{i}]overlay=enable='between(n,{a},{b-1})':eof_action=repeat:repeatlast=1[v{i}]")
        prev, label = b, f"v{i}"

    ns = near(Fraction(count * 48000, fps))
    if shot.get("mute", False):
        graph.append(f"anullsrc=r=48000:cl=stereo,atrim=end_sample={ns}[a]")
    else:
        idx = 0 if vid == aud else add(aud, shot["start"], length)
        gain = float(shot.get("gain_db", 0))
        require(math.isfinite(gain) and -60 <= gain <= 24, "gain_db 应为 -60 至 24")
        tempo = "" if speed == 1 else f"atempo={speed},"
        end = max(0, min(count/fps, length/speed) - .016)
        graph.append(f"[{idx}:a:0]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                     f"{tempo}highpass=f=70,volume={gain}dB,afade=t=in:d=0.008,"
                     f"afade=t=out:st={end:.7f}:d=0.016,apad,atrim=end_sample={ns},asetpts=N/SR/TB[a]")
    cmd.extend(["-filter_complex", ";".join(graph), "-map", f"[{label}]", "-map", "[a]",
                "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-crf", "14", "-r", str(fps),
                "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-colorspace", "bt709",
                "-color_trc", "bt709", "-c:a", "pcm_s24le", path])
    run(cmd)


def build(plan_file, dst, ff, probe):
    plan = read(plan_file)
    check_keys(plan, "title size fps sources music shots")
    base = plan_file.parent
    require(not dst.exists(), f"请为新剪辑选择空闲的项目名，已存在 {dst}")
    w, h = plan.get("size", [1920, 1080])
    fps = plan.get("fps", 25)
    require(all(type(x) is int and x > 0 and x % 2 == 0 for x in (w, h)), "宽高须为偶数")
    require(type(fps) is int and 1 <= fps <= 60, "fps 需要 1 到 60 的整数")
    require(isinstance(plan["shots"], list) and plan["shots"], "请先编排镜头")
    media, needed, assets, compiled, cues = {}, {}, [], [], []
    for key, info in plan["sources"].items():
        check_keys(info, "file audio title page rights")
        video = local(base, info["file"])
        media[key] = video, local(base, info["audio"]) if info.get("audio") else video
        assets.append(dict(id=key, mediaType="video", title=info.get("title", key),
                           sourcePage=info.get("page", ""), licenseStatus=info.get("rights", "待核实")))

    def need(src, end, sound=False):
        require(src in media, f"未知片源 {src}")
        kind = "a" if sound else "v"
        k = media[src][int(sound)], kind
        needed[k] = max(needed.get(k, 0), end)

    elapsed = Fraction(0)
    for i, shot in enumerate(plan["shots"], 1):
        try:
            check_keys(shot, "src start end speed tail text mute gain_db crop inserts")
            require(type(shot.get("mute", False)) is bool, "mute 需用 true 或 false")
            speed = sec(shot.get("speed", 1))
            require(Fraction(1, 2) <= speed <= 2, "speed 可用范围为 0.5 至 2")
            start, end = sec(shot["start"]), sec(shot["end"])
            require(start < end, "end 必须大于 start")
            need(shot["src"], end)
            if not shot.get("mute"):
                need(shot["src"], end, True)
            first = near(elapsed * fps)
            elapsed += (end - start) / speed + sec(shot.get("tail", 0))
            last = near(elapsed * fps)
            require(last > first, "镜头不足一帧")
            for ins in shot.get("inserts", []):
                check_keys(ins, "src start at until crop")
                need(ins["src"], sec(ins["start"]) + sec(ins["until"]) - sec(ins["at"]))
            cues.extend(caption_events(shot.get("text"), first, last, fps))
            compiled.append((shot, first, last-first, float(speed)))
        except (ValueError, KeyError, TypeError, ZeroDivisionError) as err:
            raise ValueError(f"第 {i} 段有误，{err}") from err
    duration = last / fps
    music = plan.get("music")
    if music:
        check_keys(music, "file start gain_db title page rights")
        score = local(base, music["file"])
        offset = sec(music.get("start", 0))
        check_media(probe, score, "a", offset + Fraction(last, fps))
        assets.append(dict(id="score", mediaType="audio", title=music.get("title", "配乐"),
                           sourcePage=music.get("page", ""), licenseStatus=music.get("rights", "待核实")))
    for (path, kind), end in needed.items():
        check_media(probe, path, kind, end)
    dst.mkdir(parents=True)
    for d in ("assets", "captions", "renders", "reports"):
        (dst / d).mkdir()
    if cues:
        root = HERE.parent / "assets"
        shutil.copytree(root / "fonts", dst / "fonts")
        shutil.copyfile(root / "LICENSE-font.txt", dst / "LICENSE-font.txt")
        captions(dst / "captions", cues, w, h, fps)
    timeline = dict(schema="qiaocut.timeline.v1", title=plan.get("title", "拼好剧"),
                    output=dict(width=w, height=h, fps=fps, duration=duration, file="renders/final.mp4",
                                crf=16, intermediateCrf=14, preset="medium", loudnessLufs=-14,
                                truePeakDb=-1.9, audioBitrate="256k"),
                    look=dict(contrast=1.02, saturation=1.015, gamma=1.025, brightness=.003, grain=0, vignette=False),
                    audio=dict(duckThreshold=.12, duckRatio=2, duckAttackMs=16, duckReleaseMs=180),
                    music=dict(mode="none"), shots=[])
    if cues:
        timeline.update(captions="captions/chain.ass", font=FONT, fontsDir="fonts")
    if music:
        db = float(music.get("gain_db", -12))
        require(math.isfinite(db) and -60 <= db <= 12, "配乐 gain_db 应为 -60 至 12")
        run([ff, "-nostdin", "-v", "error", "-n", "-ss", float(offset), "-i", score, "-t", duration,
             "-vn", "-ar", "48000", "-ac", "2", "-af", f"afade=t=out:st={max(0,duration-.12)}:d=0.12",
             "-c:a", "pcm_s24le", dst / "assets/score.wav"])
        timeline.update(music=dict(mode="file", path="assets/score.wav"))
        timeline["audio"]["musicGain"] = 10 ** (db/20)
    decisions = []
    for n, (shot, first, count, speed) in enumerate(compiled, 1):
        path = f"assets/{n:03d}.mkv"
        print(f"[{n}/{len(compiled)}] {shot['src']}  {first/fps:.3f}s  {count}f", file=sys.stderr)
        segment(ff, media, shot, dst / path, count, w, h, fps, speed)
        actual = run([probe, "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                      "stream=nb_read_packets", "-of", "csv=p=0", dst / path]).strip()
        require(actual == str(count), f"第 {n} 段应有 {count} 帧，得到 {actual} 帧")
        decisions.append(dict(shot, startFrame=first, frames=count, path=path))
        timeline["shots"].append(dict(id=f"s{n:03d}", kind="video", path=path, duration=count/fps,
                                      sourceAudio=not shot.get("mute", False), fit="cover", **{"in": 0}))
    write(dst / "timeline.json", timeline)
    write(dst / "edit.json", decisions)
    write(dst / "assets-manifest.json", {"assets": assets})
    print(json.dumps(dict(shots=len(compiled), cues=len(cues), frames=last, fps=fps, seconds=duration)))


def render(dst, profile, ff, probe):
    timeline = read(dst / "timeline.json")
    fps = timeline["output"]["fps"]
    require(profile != "standard" or fps <= 30, "standard 最高 30 帧，请直接使用 final 保持帧率")
    require(shutil.which("node"), "渲染需要 Node.js")
    env = dict(os.environ, QIAOMU_FFMPEG=ff, QIAOMU_FFPROBE=probe)
    result = sp.run(["node", HERE / "renderer/render_project.js", dst, "--profile", profile, "--json"],
                    env=env, stdout=sp.PIPE, text=True)
    require(result.returncode == 0, result.stdout[-1500:] or "渲染失败，请查看上方提示")
    suffix = "" if profile == "final" else "." + profile
    report = read(dst / f"reports/render-report{suffix}.json")
    require(report["verification"]["ok"], "成片检查未通过")
    require(profile != "final" or report.get("releaseReady"), "终检未通过，请查看报告")
    video = dst / report["finalVideo"]
    run([ff, "-v", "error", "-xerror", "-i", video, "-f", "null", "-"])
    frames = int(run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                      "stream=nb_frames", "-of", "csv=p=0", video]))
    expected = round(timeline["output"]["duration"] * fps)
    require(frames == expected, f"累计帧数不符，期望 {expected}，实际 {frames}")
    poster = video.with_suffix(".jpg")
    if not poster.exists():
        run([ff, "-v", "error", "-n", "-i", video, "-frames:v", "1", "-q:v", "2", poster])
    print(json.dumps(dict(video=str(video), frames=frames, poster=str(poster), report=report["renderReport"],
                          warnings=report["verification"]["warnings"]), ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="检查音视频工具")
    b = sub.add_parser("build", help="将剪辑单编为新工程")
    b.add_argument("plan", type=Path)
    b.add_argument("project", type=Path)
    r = sub.add_parser("render", help="渲染现有工程")
    r.add_argument("project", type=Path)
    r.add_argument("--profile", choices=["standard", "final"], default="final")
    args = parser.parse_args()
    ff, probe = tools()
    if args.cmd == "doctor":
        print(json.dumps(dict(ffmpeg=ff, ffprobe=probe, node=shutil.which("node")), ensure_ascii=False))
        require(shutil.which("node"), "缺少 Node.js")
    elif args.cmd == "build":
        build(args.plan.resolve(), args.project.resolve(), ff, probe)
    else:
        render(args.project.resolve(), args.profile, ff, probe)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, ZeroDivisionError) as exc:
        sys.exit(f"拼好剧执行失败，{exc}")
