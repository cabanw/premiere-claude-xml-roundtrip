"""
xml_writer.py
─────────────
Writes a modified Sequence object back to Final Cut Pro XML format
that Premiere Pro can import.

The writer works from the Sequence data model — not from the original XML.
This means Claude's modifications (reordered clips, new in/out points,
added markers) are fully reflected in the output.

Usage:
    from core.xml_writer import write_xml
    write_xml(sequence, "output_sequence.xml")
"""

import xml.etree.ElementTree as ET
from xml.dom import minidom
from pathlib import Path
from core.timeline_model import Sequence, Track, Clip, Marker


# ─────────────────────────────────────────────
# PUBLIC ENTRY POINT
# ─────────────────────────────────────────────

def write_xml(sequence: Sequence, output_path: str) -> str:
    """
    Write a Sequence object to an FCP XML file that Premiere Pro can import.

    Args:
        sequence: The modified Sequence object from Claude's edits
        output_path: Where to save the output XML file

    Returns:
        The output path (confirmed written)
    """
    root = ET.Element("xmeml", version="5")
    seq_el = _build_sequence_element(sequence)
    root.append(seq_el)

    # Pretty print XML
    xml_str = ET.tostring(root, encoding="unicode")
    pretty = _pretty_print(xml_str)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        f.write("<!DOCTYPE xmeml>\n")
        f.write(pretty)

    return output_path


# ─────────────────────────────────────────────
# SEQUENCE BUILDER
# ─────────────────────────────────────────────

def _build_sequence_element(sequence: Sequence) -> ET.Element:
    """Build the full <sequence> XML element from a Sequence object."""
    seq = ET.Element("sequence", id=sequence.sequence_id)

    _sub(seq, "uuid", sequence.sequence_id)
    _sub(seq, "duration", str(_seconds_to_ticks(sequence.duration, sequence.framerate)))
    _sub(seq, "name", sequence.name)

    # Rate
    rate = ET.SubElement(seq, "rate")
    _sub(rate, "timebase", str(int(sequence.framerate)))
    _sub(rate, "ntsc", "TRUE" if _is_ntsc(sequence.framerate) else "FALSE")

    # In/Out points
    _sub(seq, "in", "-1")
    _sub(seq, "out", "-1")

    # Media
    media = ET.SubElement(seq, "media")
    video = ET.SubElement(media, "video")

    # Format
    fmt = ET.SubElement(video, "format")
    sample = ET.SubElement(fmt, "samplecharacteristics")
    rate2 = ET.SubElement(sample, "rate")
    _sub(rate2, "timebase", str(int(sequence.framerate)))
    _sub(rate2, "ntsc", "TRUE" if _is_ntsc(sequence.framerate) else "FALSE")
    _sub(sample, "width", str(sequence.width))
    _sub(sample, "height", str(sequence.height))
    _sub(sample, "anamorphic", "FALSE")
    _sub(sample, "pixelaspectratio", "square")
    _sub(sample, "fielddominance", "none")

    # Video tracks
    for track in sequence.video_tracks:
        track_el = _build_track_element(track, sequence.framerate)
        video.append(track_el)

    # Audio
    audio = ET.SubElement(media, "audio")
    audio_fmt = ET.SubElement(audio, "format")
    audio_sample = ET.SubElement(audio_fmt, "samplecharacteristics")
    _sub(audio_sample, "depth", "16")
    _sub(audio_sample, "samplerate", "48000")

    for track in sequence.audio_tracks:
        track_el = _build_track_element(track, sequence.framerate)
        audio.append(track_el)

    # Markers
    if sequence.markers:
        for marker in sequence.markers:
            marker_el = _build_marker_element(marker, sequence.framerate)
            seq.append(marker_el)

    # Timecode
    tc = ET.SubElement(seq, "timecode")
    tc_rate = ET.SubElement(tc, "rate")
    _sub(tc_rate, "timebase", str(int(sequence.framerate)))
    _sub(tc_rate, "ntsc", "TRUE" if _is_ntsc(sequence.framerate) else "FALSE")
    _sub(tc, "string", "00:00:00:00")
    _sub(tc, "frame", "0")
    _sub(tc, "displayformat", "NDF")

    return seq


def _build_track_element(track: Track, framerate: float) -> ET.Element:
    """Build a <track> element from a Track object."""
    track_el = ET.Element("track")
    _sub(track_el, "enabled", "FALSE" if track.is_muted else "TRUE")
    _sub(track_el, "locked", "TRUE" if track.is_locked else "FALSE")

    for clip in track.clips:
        clip_el = _build_clipitem_element(clip, framerate)
        track_el.append(clip_el)

    return track_el


def _build_clipitem_element(clip: Clip, framerate: float) -> ET.Element:
    """Build a <clipitem> element from a Clip object."""
    item = ET.Element("clipitem", id=clip.clip_id)
    _sub(item, "name", clip.name)
    _sub(item, "enabled", "TRUE")
    _sub(item, "duration", str(_seconds_to_ticks(clip.source_duration, framerate)))
    _sub(item, "start", str(_seconds_to_ticks(clip.start_time, framerate)))
    _sub(item, "end", str(_seconds_to_ticks(clip.end_time, framerate)))
    _sub(item, "in", str(_seconds_to_ticks(clip.in_point, framerate)))
    _sub(item, "out", str(_seconds_to_ticks(clip.out_point, framerate)))

    # Rate
    rate = ET.SubElement(item, "rate")
    _sub(rate, "timebase", str(int(framerate)))
    _sub(rate, "ntsc", "TRUE" if _is_ntsc(framerate) else "FALSE")

    # Source file reference
    if clip.media_path:
        file_el = ET.SubElement(item, "file", id=f"file_{clip.clip_id}")
        _sub(file_el, "name", clip.media_name or Path(clip.media_path).name)
        _sub(file_el, "pathurl", f"file://localhost{clip.media_path}")

        file_rate = ET.SubElement(file_el, "rate")
        _sub(file_rate, "timebase", str(int(framerate)))
        _sub(file_rate, "ntsc", "TRUE" if _is_ntsc(framerate) else "FALSE")

        if clip.media_duration:
            _sub(file_el, "duration", str(_seconds_to_ticks(clip.media_duration, framerate)))

    # Labels / metadata
    if clip.color_label:
        labels = ET.SubElement(item, "labels")
        _sub(labels, "label2", clip.color_label)

    if clip.scene or clip.take or clip.comment:
        _sub(item, "scene", clip.scene or "")
        _sub(item, "take", clip.take or "")
        comments = ET.SubElement(item, "comments")
        _sub(comments, "mastercomment1", clip.comment or "")

    # Still image handling
    if clip.is_image:
        _sub(item, "stillframe", "TRUE")
        stillframe_dur = ET.SubElement(item, "stillframeduration")
        _sub(stillframe_dur, "frames", str(int(clip.duration * framerate)))

    return item


def _build_marker_element(marker: Marker, framerate: float) -> ET.Element:
    """Build a <marker> element from a Marker object."""
    m = ET.Element("marker")
    _sub(m, "comment", marker.comment)
    _sub(m, "name", marker.name)
    _sub(m, "in", str(_seconds_to_ticks(marker.time, framerate)))
    _sub(m, "out", str(_seconds_to_ticks(marker.time + marker.duration, framerate)))
    _sub(m, "color", marker.color)
    return m


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def _sub(parent: ET.Element, tag: str, text: str) -> ET.Element:
    """Add a child element with text content."""
    el = ET.SubElement(parent, tag)
    el.text = text
    return el


def _seconds_to_ticks(seconds: float, framerate: float) -> int:
    """Convert seconds to XML ticks (integer frames at the given framerate)."""
    return int(round(seconds * framerate))


def _is_ntsc(framerate: float) -> bool:
    """Detect NTSC framerates (23.976, 29.97, 59.94)."""
    ntsc_rates = {23.976, 29.97, 59.94}
    return any(abs(framerate - r) < 0.01 for r in ntsc_rates)


def _pretty_print(xml_str: str) -> str:
    """Format XML with indentation for readability."""
    try:
        parsed = minidom.parseString(xml_str)
        pretty = parsed.toprettyxml(indent="  ")
        # Remove the extra XML declaration minidom adds
        lines = pretty.split("\n")
        return "\n".join(lines[1:])  # Skip first line (<?xml ...?>)
    except Exception:
        return xml_str
