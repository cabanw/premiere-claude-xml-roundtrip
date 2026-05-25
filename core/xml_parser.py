"""
xml_parser.py
─────────────
Parses Adobe Premiere Pro XML and Final Cut Pro XML (FCPXML)
into our internal Sequence / Track / Clip data models.

Supports:
  - Final Cut Pro XML (exported from Premiere via File > Export > Final Cut Pro XML)
  - Premiere Pro XML (legacy format)

Usage:
    from core.xml_parser import parse_xml
    sequence = parse_xml("my_sequence.xml")
    print(sequence.summary())
"""

import xml.etree.ElementTree as ET
import os
import re
from pathlib import Path
from core.timeline_model import Sequence, Track, Clip, Marker


# ─────────────────────────────────────────────
# PUBLIC ENTRY POINT
# ─────────────────────────────────────────────

def parse_xml(xml_path: str) -> Sequence:
    """
    Parse a Premiere Pro or FCP XML file into a Sequence object.

    Args:
        xml_path: Path to the .xml file exported from Premiere Pro

    Returns:
        Sequence object with all tracks, clips, and markers populated

    Raises:
        ValueError: If the XML format is not recognized
        FileNotFoundError: If the file does not exist
    """
    path = Path(xml_path)
    if not path.exists():
        raise FileNotFoundError(f"XML file not found: {xml_path}")

    tree = ET.parse(xml_path)
    root = tree.getroot()

    # Detect format
    if root.tag == "fcpxml" or root.tag.startswith("{"):
        return _parse_fcpxml(root, tree, xml_path)
    elif root.tag == "xmeml":
        return _parse_premiere_xml(root, tree, xml_path)
    else:
        raise ValueError(
            f"Unrecognized XML format (root tag: '{root.tag}'). "
            f"Export using File > Export > Final Cut Pro XML in Premiere Pro."
        )


# ─────────────────────────────────────────────
# FCP XML PARSER
# This is the format Premiere exports via File > Export > Final Cut Pro XML
# ─────────────────────────────────────────────

def _parse_fcpxml(root: ET.Element, tree: ET.ElementTree, source_path: str) -> Sequence:
    """Parse Final Cut Pro XML format (exported from Premiere Pro)."""

    # Find the sequence element
    sequence_el = root.find(".//sequence")
    if sequence_el is None:
        # Try xmeml wrapper
        sequence_el = root.find(".//xmeml/sequence")
    if sequence_el is None:
        raise ValueError("No <sequence> element found in XML. Make sure you exported a sequence, not just bins.")

    # Sequence metadata
    seq_name = _get_text(sequence_el, "name") or Path(source_path).stem
    seq_id = sequence_el.get("id") or seq_name

    # Duration and framerate
    duration_ticks = int(_get_text(sequence_el, "duration") or 0)
    timebase_el = sequence_el.find(".//timebase")
    timebase = int(timebase_el.text) if timebase_el is not None else 30
    ntsc_el = sequence_el.find(".//ntsc")
    is_ntsc = ntsc_el is not None and ntsc_el.text == "TRUE"

    framerate = _calculate_framerate(timebase, is_ntsc)
    duration_seconds = _ticks_to_seconds(duration_ticks, timebase, is_ntsc)

    # Resolution
    width = int(_get_text(sequence_el, ".//samplecharacteristics/width") or 1920)
    height = int(_get_text(sequence_el, ".//samplecharacteristics/height") or 1080)

    sequence = Sequence(
        sequence_id=seq_id,
        name=seq_name,
        duration=duration_seconds,
        framerate=framerate,
        width=width,
        height=height,
        _raw_xml=tree,
        _xml_format="fcpxml",
    )

    # Parse tracks
    media_el = sequence_el.find("media")
    if media_el is not None:
        # Video tracks
        video_el = media_el.find("video")
        if video_el is not None:
            for v_idx, track_el in enumerate(video_el.findall("track")):
                track = _parse_track(track_el, v_idx, "video", timebase, is_ntsc)
                sequence.video_tracks.append(track)

        # Audio tracks
        audio_el = media_el.find("audio")
        if audio_el is not None:
            for a_idx, track_el in enumerate(audio_el.findall("track")):
                track = _parse_track(track_el, a_idx, "audio", timebase, is_ntsc)
                sequence.audio_tracks.append(track)

    # Parse markers
    for marker_el in sequence_el.findall(".//marker"):
        marker = _parse_marker(marker_el, timebase, is_ntsc)
        if marker:
            sequence.markers.append(marker)

    return sequence


def _parse_track(track_el: ET.Element, track_idx: int, track_type: str,
                 timebase: int, is_ntsc: bool) -> Track:
    """Parse a single track element into a Track object."""
    track = Track(
        track_index=track_idx,
        track_type=track_type,
        name=_get_text(track_el, "name") or f"{'V' if track_type == 'video' else 'A'}{track_idx + 1}",
        is_locked=_get_text(track_el, "locked") == "TRUE",
        is_muted=_get_text(track_el, "enabled") == "FALSE",
    )

    clip_idx = 0
    for clip_el in track_el.findall("clipitem"):
        clip = _parse_clipitem(clip_el, track_idx, track_type, timebase, is_ntsc, clip_idx)
        if clip:
            track.clips.append(clip)
            clip_idx += 1

    return track


def _parse_clipitem(clip_el: ET.Element, track_idx: int, track_type: str,
                    timebase: int, is_ntsc: bool, clip_idx: int) -> Clip | None:
    """Parse a <clipitem> element into a Clip object."""
    clip_id = clip_el.get("id") or f"clip_{track_idx}_{clip_idx}"
    name = _get_text(clip_el, "name") or "Untitled Clip"

    # Timeline in/out (position on the sequence)
    start_ticks = int(_get_text(clip_el, "start") or 0)
    end_ticks = int(_get_text(clip_el, "end") or 0)

    # Skip gap clips (start == end, or -1 markers)
    if start_ticks < 0 or end_ticks <= start_ticks:
        return None

    start_time = _ticks_to_seconds(start_ticks, timebase, is_ntsc)
    end_time = _ticks_to_seconds(end_ticks, timebase, is_ntsc)

    # Source in/out (position within the source file)
    in_ticks = int(_get_text(clip_el, "in") or start_ticks)
    out_ticks = int(_get_text(clip_el, "out") or end_ticks)
    in_point = _ticks_to_seconds(in_ticks, timebase, is_ntsc)
    out_point = _ticks_to_seconds(out_ticks, timebase, is_ntsc)

    # Source media path
    file_el = clip_el.find(".//file")
    media_path = None
    media_name = None
    media_duration = None

    if file_el is not None:
        path_url = _get_text(file_el, ".//pathurl") or _get_text(file_el, "name")
        if path_url:
            # Clean up file:// URLs
            media_path = path_url.replace("file://localhost", "").replace("file://", "")
            media_name = os.path.basename(media_path)
        dur_ticks = int(_get_text(file_el, "duration") or 0)
        if dur_ticks > 0:
            media_duration = _ticks_to_seconds(dur_ticks, timebase, is_ntsc)

    # Detect if it's a still image
    is_image = False
    if media_name:
        img_exts = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".psd", ".bmp", ".gif", ".heic", ".webp", ".raw", ".cr2", ".nef", ".arw"}
        is_image = Path(media_name).suffix.lower() in img_exts

    # Optional metadata
    comment = _get_text(clip_el, "comments/mastercomment1") or _get_text(clip_el, "comment")
    scene = _get_text(clip_el, "scene")
    take = _get_text(clip_el, "take")
    color = _get_text(clip_el, "labels/label2") or _get_text(clip_el, "labels/label")

    return Clip(
        clip_id=clip_id,
        name=name,
        track_index=track_idx,
        track_type=track_type,
        start_time=start_time,
        end_time=end_time,
        in_point=in_point,
        out_point=out_point,
        media_path=media_path,
        media_name=media_name,
        media_duration=media_duration,
        is_video=(track_type == "video"),
        is_audio=(track_type == "audio"),
        is_image=is_image,
        comment=comment,
        scene=scene,
        take=take,
        color_label=color,
    )


def _parse_marker(marker_el: ET.Element, timebase: int, is_ntsc: bool) -> Marker | None:
    """Parse a <marker> element into a Marker object."""
    try:
        name = _get_text(marker_el, "name") or "Marker"
        comment = _get_text(marker_el, "comment") or ""
        in_ticks = int(_get_text(marker_el, "in") or 0)
        out_ticks = int(_get_text(marker_el, "out") or in_ticks)
        time = _ticks_to_seconds(in_ticks, timebase, is_ntsc)
        duration = _ticks_to_seconds(out_ticks - in_ticks, timebase, is_ntsc)
        color = _get_text(marker_el, "color") or "Blue"

        return Marker(
            marker_id=f"marker_{in_ticks}",
            name=name,
            time=time,
            duration=duration,
            comment=comment,
            color=color,
        )
    except Exception:
        return None


# ─────────────────────────────────────────────
# PREMIERE XML PARSER (legacy xmeml format)
# ─────────────────────────────────────────────

def _parse_premiere_xml(root: ET.Element, tree: ET.ElementTree, source_path: str) -> Sequence:
    """Parse legacy Premiere xmeml XML format. Delegates to FCP parser since formats are similar."""
    # xmeml is the outer wrapper — the inner structure is the same as FCP XML
    # Just find the sequence element and use the FCP parser logic
    return _parse_fcpxml(root, tree, source_path)


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def _get_text(element: ET.Element, path: str) -> str | None:
    """Safely get text from an XML path."""
    found = element.find(path)
    if found is not None and found.text:
        return found.text.strip()
    return None


def _ticks_to_seconds(ticks: int, timebase: int, is_ntsc: bool) -> float:
    """Convert XML ticks to seconds. Handles NTSC drop-frame correction."""
    if timebase == 0:
        return 0.0
    if is_ntsc:
        # NTSC: timebase * 1000/1001 correction
        return ticks / (timebase * 1000 / 1001)
    return ticks / timebase


def _calculate_framerate(timebase: int, is_ntsc: bool) -> float:
    """Calculate actual framerate from timebase and NTSC flag."""
    if is_ntsc:
        return round(timebase * 1000 / 1001, 3)
    return float(timebase)
