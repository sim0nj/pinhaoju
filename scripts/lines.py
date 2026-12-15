#!/usr/bin/env python3
"""Search local SRT, WebVTT, and Whisper segment files. Requires Python 3.10+."""

import argparse
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path


TIMESTAMP = re.compile(r"(?:([0-9]{2,}):)?([0-5][0-9]):([0-5][0-9])[.,]([0-9]{3})")
TIMING = re.compile(r"(\S+)[ \t]*-->[ \t]*(\S+)(?:[ \t]+.*)?")


@dataclass(frozen=True)
class Cue:
    id: str
    start: float
    end: float
    text: str


def timestamp_seconds(timestamp: str) -> float:
    match = TIMESTAMP.fullmatch(timestamp)
    if match is None:
        raise ValueError(f"invalid timestamp {timestamp!r}")
    hours, minutes, seconds, milliseconds = match.groups(default="0")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(milliseconds) / 1000


def subtitle_cues(contents: str, webvtt: bool) -> list[Cue]:
    contents = contents.strip()
    blocks = re.split(r"\n(?:[ \t]*\n)+", contents) if contents else []
    if webvtt:
        if not blocks or not re.fullmatch(r"WEBVTT(?:[ \t].*)?", blocks[0].split("\n", 1)[0]):
            raise ValueError("missing WEBVTT header")
        if "-->" in blocks[0]:
            raise ValueError("expected a blank line after the WEBVTT header")
        blocks = blocks[1:]

    cues = []
    for block_number, block in enumerate(blocks, start=1):
        lines = block.split("\n")
        first_line = lines[0].strip()
        if webvtt and (first_line in {"STYLE", "REGION"} or re.match(r"NOTE(?:[ \t]|$)", first_line)):
            continue

        timing_index = 0 if "-->" in first_line else 1
        cue_id = " ".join(first_line.split()) if timing_index else str(len(cues) + 1)
        try:
            if timing_index >= len(lines):
                raise ValueError("missing cue timing")
            match = TIMING.fullmatch(lines[timing_index].strip())
            if match is None:
                raise ValueError(f"invalid cue timing {lines[timing_index].strip()!r}")
            start, end = (timestamp_seconds(time) for time in match.groups())
            if end < start:
                raise ValueError("end precedes start")
        except (OverflowError, ValueError) as error:
            raise ValueError(f"subtitle block {block_number}: {error}") from error

        text = " ".join("\n".join(lines[timing_index + 1:]).split())
        cues.append(Cue(cue_id, start, end, text))
    return cues


def whisper_cues(contents: str) -> list[Cue]:
    segments = json.loads(contents)
    if isinstance(segments, dict):
        segments = segments.get("segments")
    if not isinstance(segments, list):
        raise ValueError("expected a Whisper segments array")

    cues = []
    for index, segment in enumerate(segments, start=1):
        label = f"segment {index}"
        if not isinstance(segment, dict):
            raise ValueError(f"{label}: expected an object")
        start = segment.get("start")
        end = segment.get("end")
        text = segment.get("text")
        cue_id = segment.get("id", index)
        if type(start) not in (int, float) or type(end) not in (int, float):
            raise ValueError(f"{label}: start and end must be numbers in seconds")
        try:
            start, end = float(start), float(end)
        except OverflowError as error:
            raise ValueError(f"{label}: start and end must be finite") from error
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start <= end):
            raise ValueError(f"{label}: expected finite times with 0 <= start <= end")
        if type(cue_id) not in (str, int) or not isinstance(text, str):
            raise ValueError(f"{label}: expected a string text and a string or integer id")
        cues.append(Cue(" ".join(str(cue_id).split()), start, end, " ".join(text.split())))
    return cues


def load_cues(path: Path) -> list[Cue]:
    extension = path.suffix.lower()
    if extension not in {".srt", ".vtt", ".json"}:
        raise ValueError("expected a .srt, .vtt, or .json file")
    try:
        contents = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("input must be UTF-8, optionally with a BOM") from error
    if extension == ".json":
        return whisper_cues(contents)
    return subtitle_cues(contents, webvtt=extension == ".vtt")


def select_cues(cues: list[Cue], pattern: re.Pattern[str] | None, context: int) -> list[Cue]:
    if pattern is None:
        return cues

    selected = []
    previous_end = 0
    for index, cue in enumerate(cues):
        if pattern.search(cue.text):
            start = max(previous_end, index - context)
            end = min(len(cues), index + context + 1)
            selected.extend(cues[start:end])
            previous_end = end
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--find", metavar="REGEX", help="include cues matching a Python regular expression")
    parser.add_argument(
        "--context", type=int, default=0, metavar="N", help="include N cues on each side of a match"
    )
    parser.add_argument("--out", type=Path, metavar="PATH", help="write a new UTF-8 TSV file instead of stdout")
    parser.add_argument("inputs", nargs="+", metavar="TAG=PATH", help="give each subtitle or transcript a unique tag")
    args = parser.parse_intermixed_args()

    if args.context < 0:
        parser.error("--context must be non-negative")
    try:
        pattern = re.compile(args.find) if args.find is not None else None
    except re.error as error:
        parser.error(f"invalid --find pattern: {error}")

    tags = set()
    table = [b"source\tid\tstart\tend\ttext\n"]
    for spec in args.inputs:
        tag, separator, filename = spec.partition("=")
        if not separator or not tag.strip() or not filename or any(char in tag for char in "\t\r\n"):
            parser.error(f"expected TAG=PATH, received {spec!r}")
        if tag in tags:
            parser.error(f"duplicate source tag {tag!r}")
        tags.add(tag)

        try:
            selected = select_cues(load_cues(Path(filename)), pattern, args.context)
            rows = "".join(
                f"{tag}\t{cue.id}\t{cue.start:.3f}\t{cue.end:.3f}\t{cue.text}\n"
                for cue in selected
            )
            table.append(rows.encode("utf-8"))
        except (OSError, ValueError) as error:
            parser.error(f"{filename} ({tag}): {error}")

    try:
        if args.out is None:
            sys.stdout.buffer.writelines(table)
            sys.stdout.buffer.flush()
        else:
            with args.out.open("xb") as output:
                output.writelines(table)
    except BrokenPipeError:
        # A consumer such as head may finish before the table is fully read.
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
    except FileExistsError:
        parser.error(f"output already exists: {args.out}")
    except OSError as error:
        parser.error(f"could not write output: {error}")


if __name__ == "__main__":
    main()
