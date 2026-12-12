"""ACE Studio UFData Pitch Importer Plugin (Official Bridge CLI).

Imports a `.ufdata` project into the running ACE Studio instance via the official
`acestudio-cli.exe` bridge (`import file`), then parses each track's UFData v1
pitch curve (`isAbsolute: true` with `null` or legacy `0` breaks, or
`isAbsolute: false` relative semitone offsets) and writes it onto the imported
Sing clip's native `user` pitch layer via `vocalpitch write`.

Zero binary modification to ACE Studio; every edit lands as a standard native
Undo entry inside ACE Studio.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any


DEFAULT_ACE_CLI_CANDIDATES = (
    Path(r"C:\Program Files\ACE Studio\acestudio-cli.exe"),
    Path(r"C:\Program Files (x86)\ACE Studio\acestudio-cli.exe"),
)


def find_ace_cli(explicit: str | None = None) -> Path:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if p.is_file():
            return p
        raise FileNotFoundError(f"找不到指定的 acestudio-cli.exe：{p}")
    env_cli = os.environ.get("ACE_STUDIO_CLI", "").strip()
    if env_cli:
        p = Path(env_cli).expanduser().resolve()
        if p.is_file():
            return p
    for cand in DEFAULT_ACE_CLI_CANDIDATES:
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        "未找到 ACE Studio 官方命令行工具 acestudio-cli.exe，"
        "请确认已安装最新版 ACE Studio，或通过 --cli 参数指定路径。"
    )


def _extract_json_from_cli_output(stdout: str) -> dict[str, Any]:
    text = (stdout or "").strip()
    if not text:
        return {}
    # acestudio-cli may print a human-readable line followed by a JSON object
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch == "{":
            try:
                obj, _ = decoder.raw_decode(text[idx:])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                continue
    return {}


def run_ace_cli(cli_path: Path, args: list[str], *, timeout: float = 120.0) -> dict[str, Any]:
    cmd = [str(cli_path), *args]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"ACE Studio CLI 执行失败 ({' '.join(args[:2])})：{detail or f'退出码 {proc.returncode}'}")
    return _extract_json_from_cli_output(proc.stdout)


def ensure_ace_running(cli_path: Path, *, launch_timeout: int = 90) -> None:
    status = run_ace_cli(cli_path, ["app", "status", "--json"], timeout=30.0)
    if status.get("state") == "bridge-ready":
        return
    print("ACE Studio 尚未就绪，正在自动启动并等待桥接服务连接…", flush=True)
    res = run_ace_cli(
        cli_path,
        ["app", "launch", "--wait", "--timeout-seconds", str(launch_timeout), "--json"],
        timeout=float(launch_timeout + 15),
    )
    if res.get("state") != "bridge-ready":
        raise RuntimeError(f"等待 ACE Studio 启动超时或未就绪：{res}")


def _note_key_lookup(notes: list[dict[str, Any]]):
    ordered = sorted(
        (
            (int(n["tickOn"]), int(n["tickOff"]), float(n["key"]))
            for n in notes
            if isinstance(n, dict)
            and isinstance(n.get("tickOn"), (int, float))
            and isinstance(n.get("tickOff"), (int, float))
            and isinstance(n.get("key"), (int, float))
        ),
        key=lambda item: item[0],
    )
    if not ordered:
        return lambda _t: 60.0
    starts = [row[0] for row in ordered]

    def key_at(tick: int) -> float:
        idx = bisect_right(starts, tick) - 1
        if idx < 0:
            return ordered[0][2]
        return ordered[idx][2]

    return key_at


def _simplify_run_dp(run: list[tuple[int, float]], tolerance: float = 0.02) -> list[tuple[int, float]]:
    """Iterative Douglas-Peucker simplification preserving exact endpoints within `tolerance` semitones."""
    n = len(run)
    if n <= 2 or tolerance <= 0.0:
        return [(t, round(v, 3)) for t, v in run]
    keep = [False] * n
    keep[0] = True
    keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi <= lo + 1:
            continue
        x0, y0 = run[lo]
        x1, y1 = run[hi]
        dx = float(x1 - x0)
        dy = y1 - y0
        max_err = -1.0
        split_idx = -1
        for i in range(lo + 1, hi):
            xi, yi = run[i]
            if dx > 0.0:
                interp = y0 + dy * ((xi - x0) / dx)
            else:
                interp = y0
            err = abs(yi - interp)
            if err > max_err:
                max_err = err
                split_idx = i
        if max_err > tolerance and split_idx != -1:
            keep[split_idx] = True
            stack.append((lo, split_idx))
            stack.append((split_idx, hi))
    return [(run[i][0], round(run[i][1], 3)) for i in range(n) if keep[i]]


def _chunk_ace_points(points: list[list[Any]], *, max_points: int = 500) -> list[list[list[Any]]]:
    """Split ACE Studio vocalpitch points into bridge-safe chunks (<= max_points per RPC call)."""
    if not points:
        return []
    # Split into runs ending at [tick, None]
    segments: list[list[list[Any]]] = []
    cur: list[list[Any]] = []
    for pt in points:
        cur.append(pt)
        if pt[1] is None:
            segments.append(cur)
            cur = []
    if cur:
        segments.append(cur)

    chunks: list[list[list[Any]]] = []
    batch: list[list[Any]] = []
    for seg in segments:
        if len(seg) > max_points:
            if batch:
                chunks.append(batch)
                batch = []
            # Split long continuous segment with 1-point overlap; keep trailing gap marker on last slice
            has_gap = (seg[-1][1] is None)
            core = seg[:-1] if has_gap else seg
            step = max(2, max_points - 2)
            pos = 0
            while pos < len(core):
                end = min(len(core), pos + step)
                sub = list(core[pos:end])
                if end == len(core) and has_gap:
                    sub.append(seg[-1])
                chunks.append(sub)
                if end == len(core):
                    break
                pos = end - 1
            continue
        if batch and len(batch) + len(seg) > max_points:
            chunks.append(batch)
            batch = []
        batch.extend(seg)
    if batch:
        chunks.append(batch)
    return chunks


def ufdata_track_pitch_to_ace_points(
    track: dict[str, Any],
    *,
    tick_shift: int = 0,
    min_tick: int = 0,
    max_tick: int | None = None,
    simplify_tolerance: float = 0.02,
) -> list[list[Any]]:
    """Convert a UFData v1 track's `pitch` object into ACE Studio `vocalpitch write` points.

    Output format: `[[tick, semitones], ..., [tick, null]]`, strictly ascending by tick,
    with `[tick, null]` gap markers ending each disjoint pitch run.
    """
    pitch = track.get("pitch")
    if not isinstance(pitch, dict):
        return []
    raw_ticks = pitch.get("ticks")
    raw_values = pitch.get("values")
    is_absolute = pitch.get("isAbsolute")
    if (
        not isinstance(raw_ticks, list)
        or not isinstance(raw_values, list)
        or len(raw_ticks) != len(raw_values)
        or not raw_ticks
        or type(is_absolute) is not bool
    ):
        return []

    has_duplicate_ticks = any(a == b for a, b in zip(raw_ticks, raw_ticks[1:]))
    key_at = _note_key_lookup(track.get("notes") or [])

    runs: list[list[tuple[int, float]]] = []
    current: list[tuple[int, float]] = []

    for raw_t, raw_v in zip(raw_ticks, raw_values):
        if type(raw_t) not in (int, float) or not math.isfinite(raw_t):
            continue
        t = int(round(raw_t)) + int(tick_shift)
        if is_absolute:
            is_break = raw_v is None or (
                type(raw_v) in (int, float)
                and (not math.isfinite(raw_v) or raw_v < 0.0 or (raw_v == 0.0 and has_duplicate_ticks) or raw_v == 0.0)
            )
            if is_break:
                if current:
                    runs.append(current)
                    current = []
                continue
            if type(raw_v) not in (int, float) or raw_v > 127.0:
                continue
            semi = round(float(raw_v), 6)
        else:
            if raw_v is None or type(raw_v) not in (int, float) or not math.isfinite(raw_v):
                if current:
                    runs.append(current)
                    current = []
                continue
            if abs(float(raw_v)) < 1e-6 and not current:
                continue
            semi = round(key_at(int(round(raw_t))) + float(raw_v), 6)
            if not (0.0 < semi <= 127.0):
                continue

        if t < min_tick or (max_tick is not None and t >= max_tick):
            continue
        if current and t < current[-1][0]:
            runs.append(current)
            current = [(t, semi)]
        elif current and t == current[-1][0]:
            current[-1] = (t, semi)
        else:
            current.append((t, semi))
    if current:
        runs.append(current)

    if not runs:
        return []
    runs.sort(key=lambda r: r[0][0])

    # Serialize to ACE Studio's strictly ascending [[tick, value], ...] with [tick, null] gap markers
    points: list[list[Any]] = []
    for run in runs:
        simplified = _simplify_run_dp(run, tolerance=simplify_tolerance)
        started = False
        for t, semi in simplified:
            if points:
                last_t = int(points[-1][0])
                if t < last_t:
                    continue
                if t == last_t:
                    points[-1][1] = semi
                    started = True
                    continue
                if not started and t > last_t + 1 and points[-1][1] is not None:
                    if max_tick is None or last_t + 1 < max_tick:
                        points.append([last_t + 1, None])
            points.append([t, semi])
            started = True

    if points and points[-1][1] is not None:
        end_gap = int(points[-1][0]) + 1
        if max_tick is None or end_gap < max_tick:
            points.append([end_gap, None])
    if not any(pt[1] is not None for pt in points):
        return []
    return points


def _compute_clip_tick_shift(
    cli_path: Path,
    clip_uuid: str,
    uf_track: dict[str, Any],
    clip_meta: dict[str, Any],
) -> int:
    """Compute exact tick shift from UFData track ticks to ACE Studio clip-local ticks."""
    uf_notes = sorted(
        (
            n for n in (uf_track.get("notes") or [])
            if isinstance(n, dict) and isinstance(n.get("tickOn"), (int, float))
        ),
        key=lambda n: (int(round(n["tickOn"])), int(round(n.get("key", 0)))),
    )
    if uf_notes:
        try:
            content = run_ace_cli(cli_path, ["clip", "note-content", "--clip-uuid", clip_uuid, "--json"], timeout=30.0)
            clip_notes = content.get("notes") or []
            if isinstance(clip_notes, list) and clip_notes:
                first_clip_note = min(
                    (n for n in clip_notes if isinstance(n, dict) and isinstance(n.get("pos"), (int, float))),
                    key=lambda n: (int(round(n["pos"])), int(round(n.get("pitch", 0)))),
                )
                return int(round(first_clip_note["pos"])) - int(round(uf_notes[0]["tickOn"]))
        except (RuntimeError, ValueError, KeyError):
            pass

    geom = clip_meta.get("geometry") if isinstance(clip_meta.get("geometry"), dict) else {}
    clip_pos = geom.get("pos", clip_meta.get("pos", 0))
    return -int(round(clip_pos)) if isinstance(clip_pos, (int, float)) else 0


def import_ufdata_with_pitch(
    ufdata_path: str | Path,
    *,
    cli_path: str | Path | None = None,
    pos: str | None = None,
    with_tempo: bool = True,
    with_time_signatures: bool = True,
    auto_launch: bool = True,
) -> dict[str, Any]:
    uf_file = Path(ufdata_path).expanduser().resolve()
    if not uf_file.is_file():
        raise FileNotFoundError(f"找不到 UFData 文件：{uf_file}")

    doc = json.loads(uf_file.read_text(encoding="utf-8-sig"))
    proj = doc.get("project") if isinstance(doc, dict) else None
    uf_tracks = proj.get("tracks") if isinstance(proj, dict) else None
    if not isinstance(uf_tracks, list) or not uf_tracks:
        raise ValueError("UFData 文件缺少有效轨道数据。")

    cli = find_ace_cli(str(cli_path) if cli_path else None)
    if auto_launch:
        ensure_ace_running(cli)

    # Create a dedicated Sing track as the conversion template so `import file`
    # yields Sing clips (which carry vocal pitch) rather than genericMidi clips.
    non_empty_uf_tracks = [
        tr for tr in uf_tracks
        if isinstance(tr, dict) and isinstance(tr.get("notes"), list) and len(tr["notes"]) > 0
    ]
    template_name = str(
        (non_empty_uf_tracks[0].get("name") if non_empty_uf_tracks else uf_tracks[0].get("name"))
        or uf_file.stem
    )
    created_track = run_ace_cli(
        cli,
        ["track", "create", "--type", "sing", "--name", template_name, "--json"],
        timeout=30.0,
    )
    target_track_index = created_track.get("trackIndex")

    import_args = ["import", "file", "--path", str(uf_file), "--json"]
    if isinstance(target_track_index, int):
        import_args.extend(["--track-index", str(target_track_index)])
    if pos:
        import_args.extend(["--pos", str(pos)])
    if with_tempo:
        import_args.extend(["--with-tempo", "true"])
    if with_time_signatures:
        import_args.extend(["--with-time-signatures", "true"])

    print(f"正在通过 ACE Studio 官方桥接导入：{uf_file.name}", flush=True)
    import_res = run_ace_cli(cli, import_args, timeout=120.0)
    placed_clips = import_res.get("clips") or []
    if not isinstance(placed_clips, list):
        placed_clips = []
    if not placed_clips and isinstance(import_res.get("clipUuid"), str):
        placed_clips = [import_res]
    if not placed_clips and isinstance(target_track_index, int):
        # Fallback: query the newly created Sing track(s) directly via `clip list`
        expected_tracks = max(1, len(non_empty_uf_tracks) or len(uf_tracks))
        for offset in range(expected_tracks):
            try:
                listing = run_ace_cli(
                    cli,
                    ["clip", "list", "--track-index", str(target_track_index + offset), "--json"],
                    timeout=30.0,
                )
                found = [
                    c for c in (listing.get("clips") or [])
                    if isinstance(c, dict) and c.get("clipType") == "sing" and c.get("clipUuid")
                ]
                if found:
                    placed_clips.append(found[-1])
            except RuntimeError:
                break

    pair_tracks = non_empty_uf_tracks if len(non_empty_uf_tracks) == len(placed_clips) else uf_tracks

    written_clips: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="ace-ufdata-pitch-", ignore_cleanup_errors=True) as tmp:
        tmp_dir = Path(tmp)
        for idx, clip_meta in enumerate(placed_clips):
            if idx >= len(pair_tracks) or not isinstance(clip_meta, dict):
                continue
            clip_uuid = clip_meta.get("clipUuid") or clip_meta.get("uuid")
            if not isinstance(clip_uuid, str) or not clip_uuid:
                continue
            uf_track = pair_tracks[idx]
            tick_shift = _compute_clip_tick_shift(cli, clip_uuid, uf_track, clip_meta)
            geom = clip_meta.get("geometry") if isinstance(clip_meta.get("geometry"), dict) else {}
            clip_dur = geom.get("dur")
            if not isinstance(clip_dur, (int, float)):
                cb, ce = clip_meta.get("clipBegin"), clip_meta.get("clipEnd")
                if isinstance(cb, (int, float)) and isinstance(ce, (int, float)) and ce > cb:
                    clip_dur = int(round(ce - cb))
            max_tick = int(round(clip_dur)) if isinstance(clip_dur, (int, float)) and clip_dur > 0 else None
            ace_points = ufdata_track_pitch_to_ace_points(
                uf_track,
                tick_shift=tick_shift,
                min_tick=0,
                max_tick=max_tick,
            )
            valid_count = sum(1 for pt in ace_points if pt[1] is not None)
            if not valid_count:
                written_clips.append({
                    "trackIndex": idx,
                    "trackName": str(uf_track.get("name") or f"Track {idx + 1}"),
                    "clipUuid": clip_uuid,
                    "pitchPointsWritten": 0,
                    "status": "no_pitch_in_ufdata",
                })
                continue

            chunks = _chunk_ace_points(ace_points, max_points=500)
            for c_idx, chunk in enumerate(chunks, 1):
                pts_file = tmp_dir / f"track_{idx}_chunk_{c_idx}.json"
                pts_file.write_text(json.dumps(chunk, separators=(",", ":")), encoding="utf-8")
                run_ace_cli(
                    cli,
                    ["vocalpitch", "write", "--clip-uuid", clip_uuid, "--points", f"@{pts_file}", "--json"],
                    timeout=120.0,
                )
                if len(chunks) > 1 and (c_idx == 1 or c_idx == len(chunks) or c_idx % 5 == 0):
                    print(
                        f"  轨道「{uf_track.get('name') or idx + 1}」写入进度：{c_idx}/{len(chunks)} 段…",
                        flush=True,
                    )
            print(
                f"  已写入音高线：轨道「{uf_track.get('name') or idx + 1}」"
                f"-> {valid_count} 个音高锚点（共 {len(chunks)} 批，tick 偏移 {tick_shift:+d}）",
                flush=True,
            )
            written_clips.append({
                "trackIndex": idx,
                "trackName": str(uf_track.get("name") or f"Track {idx + 1}"),
                "clipUuid": clip_uuid,
                "tickShift": tick_shift,
                "pitchPointsWritten": valid_count,
                "status": "written",
            })

    return {
        "ok": True,
        "ufdataPath": str(uf_file),
        "clipCount": len(placed_clips),
        "tracksWithPitchWritten": sum(1 for row in written_clips if row["pitchPointsWritten"] > 0),
        "totalPitchPointsWritten": sum(row["pitchPointsWritten"] for row in written_clips),
        "clips": written_clips,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="将 .ufdata 文件（含音符、歌词与音高线）直接导入当前 ACE Studio 工程。",
    )
    parser.add_argument("ufdata", help="要导入的 .ufdata 文件路径")
    parser.add_argument("--cli", default=None, help="可选：自定义 acestudio-cli.exe 路径")
    parser.add_argument("--pos", default=None, help="可选：导入到时间轴的起始位置（如 0t 或 1.1.0）")
    parser.add_argument("--no-tempo", action="store_true", help="不导入速度表")
    parser.add_argument("--no-time-signatures", action="store_true", help="不导入拍号")
    parser.add_argument("--no-auto-launch", action="store_true", help="不自动启动 ACE Studio")
    parser.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 格式输出结果")
    args = parser.parse_args(argv)

    try:
        result = import_ufdata_with_pitch(
            args.ufdata,
            cli_path=args.cli,
            pos=args.pos,
            with_tempo=not args.no_tempo,
            with_time_signatures=not args.no_time_signatures,
            auto_launch=not args.no_auto_launch,
        )
        if args.as_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(
                f"导入完成：共导入 {result['clipCount']} 个片段，"
                f"成功写入 {result['tracksWithPitchWritten']} 条轨道共 "
                f"{result['totalPitchPointsWritten']} 个音高点。"
            )
        return 0
    except Exception as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"导入失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
