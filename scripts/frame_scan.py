#!/usr/bin/env python3
"""Inspect a local reference at native presentation times. No network, no resampling of video."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import subprocess as sp
from statistics import median

import numpy as np

FF = os.environ.get("QIAOMU_FFMPEG") or "ffmpeg"
FP = os.environ.get("QIAOMU_FFPROBE") or "ffprobe"
RATE = 16000


def probe(path, *args):
    raw = sp.check_output([FP, "-v", "error", *args, "-of", "json", str(path)])
    return json.loads(raw)


def clock(path):
    streams = probe(path, "-show_streams")["streams"]
    vs = next(s for s in streams if s["codec_type"] == "video" and
              not s.get("disposition", {}).get("attached_pic"))
    frames = probe(path, "-select_streams", str(vs["index"]), "-show_frames", "-show_entries",
                   "frame=best_effort_timestamp_time,duration_time,pkt_duration_time")["frames"]
    pts = [float(f["best_effort_timestamp_time"]) for f in frames]
    if not pts or not all(map(math.isfinite, pts)) or any(b <= a for a,b in zip(pts,pts[1:])):
        raise ValueError("Expected a nonempty sequence of strictly increasing video PTS.")
    tail = frames[-1]
    length = float(tail.get("duration_time") or tail.get("pkt_duration_time") or 0)
    if length <= 0:
        length = float(vs.get("duration",0)) - (pts[-1]-pts[0])
    if length <= 0 and len(pts)>1:
        length = median(np.diff(pts))
    if not math.isfinite(length) or length <= 0:
        raise ValueError("Last frame has no usable duration.")
    t = np.array(pts+[pts[-1]+length])-pts[0]
    return vs, pts[0], t, any(s["codec_type"] == "audio" for s in streams)


def audio_samples(path, origin, t):
    # Align by stream timestamps, preserving an audio lead or a delayed start.
    args = [FF,"-nostdin","-v","error","-xerror","-copyts","-i",str(path),"-map","0:a:0",
            "-ac","1","-af",f"asetpts=PTS-({origin:.9f})/TB,aresample={RATE}:async=1:first_pts=0:min_hard_comp=0.003,asetpts=N/SR/TB",
            "-ar",str(RATE),"-t",f"{t[-1]:.9f}","-f","f32le","-"]
    return np.frombuffer(sp.check_output(args),"<f4").astype(float)


def levels(samples,t):
    energy = np.r_[0,np.cumsum(samples*samples)]
    ix = np.clip(np.rint(t*RATE).astype(int),0,len(samples))
    widths = np.diff(ix)
    db = 10*np.log10(np.maximum(1e-10,np.diff(energy[ix])/np.maximum(widths,1)))
    return [round(float(x),2) if w else "" for x,w in zip(db,widths)]


def match_phrase(samples, spec):
    """Search for one non-overlapping repeat, allowing for local level changes."""
    from scipy.signal import correlate, resample_poly
    a,b = map(float, spec.split(":"))
    if not (0 <= a < b <= len(samples)/RATE and b-a>=.25):
        raise ValueError("Use START:END within available audio, with at least 0.25 s.")
    rate = 4000
    x = resample_poly(samples, 1, RATE//rate)
    first,last = round(a*rate),round(b*rate)
    ref = x[first:last].copy()
    ref -= ref.mean()
    n = len(ref)
    norm = np.linalg.norm(ref)
    if norm < 1e-5:
        return [a,b,"","","","quiet"]
    def window_sum(z):
        v = np.r_[0.,np.cumsum(z)]
        return v[n:]-v[:-n]
    power = window_sum(x*x) - window_sum(x)**2/n
    eligible = power > 1e-8
    eligible[max(0,first-n+1):last] = False
    if not eligible.any():
        return [a,b,"","","","no other window"]
    score = correlate(x,ref,mode="valid",method="fft")/(norm*np.sqrt(np.maximum(power,1e-8)))
    score[~eligible] = -np.inf
    i = int(np.argmax(score))
    return [a,b,i/rate,(i-first)/rate,round(float(score[i]),4),"review"]


def strip(path, index, frame, count, out):
    # Select by decoded frame number, including the full pre-roll on VFR material.
    lo,hi = max(0,frame-3),min(count,frame+4)
    # Keep the display aspect ratio when converting anamorphic sources to square pixels.
    vf = (f"select='between(n,{lo},{hi-1})',"
          "scale=224:'max(2,2*round(112/dar))':flags=area,"
          f"setsar=1,tile={hi-lo}x1:padding=2:color=black")
    sp.run([FF,"-nostdin","-v","error","-xerror","-n","-i",str(path),"-map",f"0:{index}",
            "-vf",vf,"-frames:v","1","-q:v","2",str(out/f"F{frame}_{lo}-{hi-1}.jpg")],check=True)


def visual(path, index, count):
    # Coarse RGB deltas and changed area. A subtitle on a static shot has small area.
    width, height = 128,72
    args = [FF,"-nostdin","-v","error","-xerror","-i",str(path),"-map",f"0:{index}",
            "-vf",f"scale={width}:{height}:flags=area","-fps_mode","passthrough",
            "-pix_fmt","rgb24","-f","rawvideo","-"]
    out = []
    prev = None
    with sp.Popen(args,stdout=sp.PIPE) as p:
        while raw := p.stdout.read(width*height*3):
            frame = np.frombuffer(raw,np.uint8).reshape(height,width,3).astype(np.int16)
            if prev is None:
                out.append((0.,0.))
            else:
                diff = np.abs(frame-prev).mean(axis=2)
                out.append((float(diff.mean()),float((diff>=24).mean())))
            prev = frame
        if p.wait() or len(out)!=count:
            raise ValueError(f"Decoded {len(out)} of {count} timestamped frames. Check source.")
    return np.asarray(out)


def candidates(values, threshold):
    # Lower the score for sustained rapid motion. Keep near-neighbours for flash review.
    score = np.zeros(len(values))
    for i,(delta,area) in enumerate(values):
        near = values[max(0,i-5):i+6,0]
        floor = float(np.median(near)) if len(near)>=4 else 0.
        score[i] = max(0.,delta-floor)*min(1.,area/.32)
    return score, set(np.flatnonzero(score>=threshold).tolist())


def save_csv(path, fields, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        w.writerows(rows)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video",type=Path)
    ap.add_argument("--out",type=Path,required=True,help="New or empty directory")
    ap.add_argument("--threshold",type=float,default=12.,help="Candidate score, not confidence")
    ap.add_argument("--review",type=Path,help="JSON with add / remove arrays of zero-based frame numbers")
    ap.add_argument("--phrase",action="append",default=[],metavar="START:END",
                    help="Look for a repeat of this audio window in seconds (optional SciPy)")
    ap.add_argument("--strip",action="append",type=int,default=[],metavar="FRAME",
                    help="Write a contact strip spanning the three frames on either side")
    args=ap.parse_args()
    if not args.video.is_file() or not math.isfinite(args.threshold) or args.threshold<=0:
        ap.error("Supply a local file and a finite positive threshold.")
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        ap.error("Choose a new or empty output directory.")
    path=args.video.resolve()
    vs,origin,t,has_audio=clock(path)
    n=len(t)-1
    values=visual(path,vs["index"],n)
    if args.phrase and not has_audio:
        ap.error("Phrase matching needs an audio track.")
    if any(not 0<=i<n for i in args.strip):
        ap.error("Strip frame out of range.")
    samples=audio_samples(path,origin,t) if has_audio else None
    db=levels(samples,t) if has_audio else [""]*n
    try:
        repeats=[match_phrase(samples,q) for q in args.phrase]
    except (ImportError,ValueError) as e:
        ap.error(str(e))
    score,auto=candidates(values,args.threshold)
    changes=json.loads(args.review.read_text(encoding="utf-8-sig")) if args.review else {}
    if (not isinstance(changes,dict) or changes.keys()-{"add","remove"} or
        any(not isinstance(v,list) or any(type(i)!=int or not 0<i<n for i in v)
            for v in changes.values())):
        ap.error("Review expects add/remove lists of in-range integer frame numbers, excluding frame 0.")
    added,removed=set(changes.get("add",[])),set(changes.get("remove",[]))
    if (added & removed) or removed-auto:
        ap.error("Review conflicts or removes frames outside the current candidates.")
    cuts=(auto-removed)|added
    bounds=[0,*sorted(cuts),n]
    args.out.mkdir(parents=True,exist_ok=True)
    save_csv(args.out/"frames.csv",
             ["frame","start_s","end_s","rgb_delta","change_frac","audio_dbfs","score","auto","cut"],
             ([i,f"{t[i]:.6f}",f"{t[i+1]:.6f}",round(delta,3),round(area,5),db[i],
               round(score[i],3),int(i in auto),int(i in cuts)] for i,(delta,area) in enumerate(values)))
    lengths=np.diff(t[bounds])
    save_csv(args.out/"shots.csv",
             ["shot","start_frame","end_exclusive","start_s","end_s","duration_s"],
             ([j,a,b,f"{t[a]:.6f}",f"{t[b]:.6f}",f"{t[b]-t[a]:.6f}"]
              for j,(a,b) in enumerate(zip(bounds,bounds[1:]),1)))
    if repeats:
        save_csv(args.out/"phrases.csv",
                 ["start_s","end_s","match_s","offset_s","correlation","status"],repeats)
    for i in sorted(set(args.strip)):
        strip(path,vs["index"],i,n,args.out)
    summary=dict(frames=n,first_video_pts=origin,video_seconds=round(float(t[-1]),6),
                 review_supplied=args.review is not None,
                 nominal_rate=vs["r_frame_rate"],has_audio=has_audio,threshold=args.threshold,
                 auto_candidates=len(auto),adjustments=changes,selected_boundaries=len(cuts),
                 segments=len(lengths),median_segment_s=round(float(median(lengths)),6),
                 note="Zero-based frames, end exclusive. Cuts are candidates until reviewed. Check lighting, motion and dissolves visually, and listen for audio cues.")
    msg=json.dumps(summary,ensure_ascii=False,indent=2)
    (args.out/"summary.json").write_text(msg+"\n",encoding="utf-8")
    print(msg)


if __name__=="__main__":
    main()
