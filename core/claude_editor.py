"""
claude_editor.py
────────────────
The AI brain of the XML Round-Trip workflow.

This module:
  1. Takes a parsed Sequence object and a skill/task
  2. Sends it to Claude claude-sonnet-4-6 with full context
  3. Claude returns a structured list of edit operations
  4. This module applies those operations to produce a new Sequence

Claude never touches XML directly — it reasons about the timeline
as a clean Python dictionary, then returns operations as JSON.
This makes the output predictable and safe.

Edit Operations Claude can return:
  - reorder_clips       : Change the order of clips on a track
  - set_clip_times      : Move/trim a clip to new timeline positions
  - remove_clip         : Remove a clip from the timeline
  - add_marker          : Add a named marker at a time
  - set_sequence_name   : Rename the sequence
  - set_clip_label      : Change a clip's color label
  - add_gap             : Insert a gap (silence/black) between clips
"""

import json
import os
import copy
from anthropic import Anthropic
from core.timeline_model import Sequence, Clip, Track, Marker


# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 8096


# ─────────────────────────────────────────────
# PUBLIC ENTRY POINT
# ─────────────────────────────────────────────

def edit_sequence(
    sequence: Sequence,
    task: str,
    skill: dict | None = None,
    verbose: bool = True,
) -> Sequence:
    """
    Send a sequence to Claude for editorial analysis and return a modified sequence.

    Args:
        sequence: The parsed Sequence from the XML parser
        task: What you want Claude to do — e.g. "Build a 3-minute rough assembly"
        skill: Optional skill dict loaded from a skills/*.json file
        verbose: Print progress to console

    Returns:
        A new modified Sequence object with Claude's edits applied
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "ANTHROPIC_API_KEY environment variable is not set.\n"
            "Mac/Linux: export ANTHROPIC_API_KEY='sk-ant-...'\n"
            "Windows:   set ANTHROPIC_API_KEY=sk-ant-..."
        )

    client = Anthropic(api_key=api_key)

    if verbose:
        print(f"\n{'='*60}")
        print(f"  Sending sequence to Claude: {sequence.name}")
        print(f"  Task: {task}")
        if skill:
            print(f"  Skill: {skill.get('name', 'custom')}")
        print(f"{'='*60}\n")

    # Build the prompt
    system_prompt = _build_system_prompt(skill)
    user_message = _build_user_message(sequence, task, skill)

    if verbose:
        print("  Waiting for Claude's editorial analysis...")

    # Call Claude
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
    )

    response_text = response.content[0].text

    if verbose:
        print("\n  Claude's response received.")
        print(f"\n{'─'*60}")
        print(response_text[:2000])  # Print first 2000 chars for review
        if len(response_text) > 2000:
            print(f"  ... [{len(response_text) - 2000} more characters]")
        print(f"{'─'*60}\n")

    # Parse Claude's edit operations
    operations = _extract_operations(response_text)

    if verbose:
        print(f"  Extracted {len(operations)} edit operations.")

    # Apply operations to produce a new sequence
    modified = _apply_operations(sequence, operations, verbose)

    if verbose:
        print(f"\n  ✅ Edit complete.")
        print(f"     Original: {sequence.total_clips} clips, {sequence.duration:.1f}s")
        print(f"     Modified: {modified.total_clips} clips, {modified.duration:.1f}s")
        print(f"     Markers added: {len(modified.markers) - len(sequence.markers)}")

    return modified


# ─────────────────────────────────────────────
# PROMPT BUILDERS
# ─────────────────────────────────────────────

def _build_system_prompt(skill: dict | None) -> str:
    """Build the system prompt, incorporating skill rules if provided."""

    base = """You are an expert video editor AI assistant working with Adobe Premiere Pro timelines.

You receive a full timeline as a JSON object and a task from the editor.
Your job is to analyze the timeline and return a precise list of edit operations.

CRITICAL RULES:
1. Always analyze the full timeline before deciding anything
2. Return your edit operations as a JSON array inside a ```json code block
3. Every operation must reference exact clip_ids from the provided timeline
4. Never invent clip_ids — only use ones from the timeline data
5. Explain your editorial reasoning BEFORE the JSON operations block
6. After the JSON block, summarize what you did and why

AVAILABLE OPERATIONS:
You may return any combination of these operations:

reorder_clips — Change clip order on a track:
  {"op": "reorder_clips", "track_type": "video", "track_index": 0, "clip_ids": ["id1","id2","id3"]}

set_clip_times — Move/trim a clip:
  {"op": "set_clip_times", "clip_id": "clip_0_0", "start_time": 0.0, "end_time": 5.5, "in_point": 2.0, "out_point": 7.5}

remove_clip — Remove a clip from the timeline:
  {"op": "remove_clip", "clip_id": "clip_0_2"}

add_marker — Add a named marker:
  {"op": "add_marker", "name": "ACT 1", "time": 0.0, "color": "Blue", "comment": "Opening sequence"}

set_sequence_name — Rename the output sequence:
  {"op": "set_sequence_name", "name": "Documentary_Assembly_v1"}

set_clip_label — Change a clip's color label:
  {"op": "set_clip_label", "clip_id": "clip_0_0", "color": "Red"}

add_gap — Add a black/silent gap between two positions:
  {"op": "add_gap", "track_type": "video", "track_index": 0, "start_time": 10.0, "duration": 2.0}

MARKER COLORS: Red, Orange, Yellow, Green, Cyan, Blue, Purple, Pink

FORMAT YOUR RESPONSE AS:
1. Editorial analysis (what you see, what you plan)
2. ```json [array of operations] ```
3. Summary of what was done"""

    if skill:
        style_section = f"""

EDITING SKILL LOADED: {skill.get('name', 'Custom')}
Description: {skill.get('description', '')}
Philosophy: {skill.get('style', {}).get('philosophy', '')}

PACING RULES:
{json.dumps(skill.get('pacing', {}), indent=2)}

TRANSITION RULES:
{json.dumps(skill.get('transitions', {}), indent=2)}

AVOID THESE:
{json.dumps(skill.get('avoid', []), indent=2)}

WORKFLOW:
{json.dumps(skill.get('workflow', {}).get('steps', []), indent=2)}

SKILL INSTRUCTIONS:
{skill.get('prompts', {}).get('systemInstructions', '')}

Apply these rules to every editorial decision you make."""
        return base + style_section

    return base


def _build_user_message(sequence: Sequence, task: str, skill: dict | None) -> str:
    """Build the user message with full timeline data."""
    seq_dict = sequence.to_dict()

    # Build a clean summary of available clips for easier reading
    all_clips = sequence.all_video_clips
    clip_summary = []
    for c in all_clips:
        clip_summary.append({
            "clip_id": c.clip_id,
            "name": c.name,
            "duration": f"{c.duration:.2f}s",
            "timeline_position": f"{c.start_time:.2f}s → {c.end_time:.2f}s",
            "source_in_out": f"{c.in_point:.2f}s → {c.out_point:.2f}s",
            "track": f"V{c.track_index + 1}",
            "is_image": c.is_image,
            "color_label": c.color_label,
            "scene": c.scene,
            "take": c.take,
            "comment": c.comment,
        })

    message = f"""TASK: {task}

SEQUENCE OVERVIEW:
- Name: {sequence.name}
- Duration: {sequence.duration:.1f} seconds ({sequence.duration/60:.1f} minutes)
- Framerate: {sequence.framerate} fps
- Resolution: {sequence.width}x{sequence.height}
- Video tracks: {len(sequence.video_tracks)}
- Audio tracks: {len(sequence.audio_tracks)}
- Total clips: {sequence.total_clips}
- Existing markers: {len(sequence.markers)}

VIDEO CLIP INVENTORY (all clips on video tracks):
{json.dumps(clip_summary, indent=2)}

AUDIO TRACK SUMMARY:
{json.dumps([t.to_dict() for t in sequence.audio_tracks], indent=2)}

EXISTING MARKERS:
{json.dumps([m.to_dict() for m in sequence.markers], indent=2)}

FULL TIMELINE DATA (complete detail):
{json.dumps(seq_dict, indent=2)}

Please analyze this timeline and perform the requested task.
Return your edit operations as a JSON array in a ```json code block.
Only use clip_ids that appear in the data above."""

    return message


# ─────────────────────────────────────────────
# OPERATION EXTRACTOR
# ─────────────────────────────────────────────

def _extract_operations(response_text: str) -> list[dict]:
    """
    Extract the JSON operations array from Claude's response text.
    Looks for a ```json ... ``` code block.
    """
    import re

    # Find JSON code block
    pattern = r"```json\s*([\s\S]*?)\s*```"
    matches = re.findall(pattern, response_text, re.IGNORECASE)

    if not matches:
        print("  ⚠️  No JSON operations block found in Claude's response.")
        print("     Claude may have returned analysis only — no edits applied.")
        return []

    json_str = matches[0].strip()

    try:
        ops = json.loads(json_str)
        if not isinstance(ops, list):
            print(f"  ⚠️  Expected a JSON array, got: {type(ops)}")
            return []
        return ops
    except json.JSONDecodeError as e:
        print(f"  ⚠️  Failed to parse JSON operations: {e}")
        print(f"     Raw JSON: {json_str[:500]}")
        return []


# ─────────────────────────────────────────────
# OPERATION APPLIER
# ─────────────────────────────────────────────

def _apply_operations(sequence: Sequence, operations: list[dict], verbose: bool) -> Sequence:
    """
    Apply a list of edit operations to a deep copy of the sequence.
    Returns the modified sequence without mutating the original.
    """
    modified = copy.deepcopy(sequence)

    # Build a lookup map: clip_id → (track_type, track_index, clip_index)
    clip_map = _build_clip_map(modified)

    for i, op in enumerate(operations):
        op_type = op.get("op")
        if verbose:
            print(f"  [{i+1}/{len(operations)}] Applying: {op_type}")

        try:
            if op_type == "reorder_clips":
                _apply_reorder(modified, op)
            elif op_type == "set_clip_times":
                _apply_set_times(modified, op, clip_map)
            elif op_type == "remove_clip":
                _apply_remove_clip(modified, op, clip_map)
            elif op_type == "add_marker":
                _apply_add_marker(modified, op)
            elif op_type == "set_sequence_name":
                modified.name = op.get("name", modified.name)
            elif op_type == "set_clip_label":
                _apply_set_label(modified, op, clip_map)
            elif op_type == "add_gap":
                _apply_add_gap(modified, op)
            else:
                if verbose:
                    print(f"     ⚠️  Unknown operation type: {op_type}")
        except Exception as e:
            if verbose:
                print(f"     ❌ Error applying {op_type}: {e}")

    # Recalculate sequence duration
    all_ends = [c.end_time for c in modified.all_video_clips + modified.all_audio_clips]
    if all_ends:
        modified.duration = max(all_ends)

    return modified


def _build_clip_map(sequence: Sequence) -> dict:
    """Build a lookup: clip_id → (track_list, track_index, clip_index)"""
    clip_map = {}
    for t_idx, track in enumerate(sequence.video_tracks):
        for c_idx, clip in enumerate(track.clips):
            clip_map[clip.clip_id] = ("video", t_idx, c_idx)
    for t_idx, track in enumerate(sequence.audio_tracks):
        for c_idx, clip in enumerate(track.clips):
            clip_map[clip.clip_id] = ("audio", t_idx, c_idx)
    return clip_map


def _apply_reorder(sequence: Sequence, op: dict):
    """Reorder clips on a track by clip_id list. Recalculates start times."""
    track_type = op.get("track_type", "video")
    track_index = op.get("track_index", 0)
    clip_ids = op.get("clip_ids", [])

    tracks = sequence.video_tracks if track_type == "video" else sequence.audio_tracks
    if track_index >= len(tracks):
        return

    track = tracks[track_index]
    clip_by_id = {c.clip_id: c for c in track.clips}

    new_clips = []
    cursor = 0.0
    for cid in clip_ids:
        if cid in clip_by_id:
            clip = copy.deepcopy(clip_by_id[cid])
            dur = clip.duration
            clip.start_time = cursor
            clip.end_time = cursor + dur
            new_clips.append(clip)
            cursor += dur

    track.clips = new_clips


def _apply_set_times(sequence: Sequence, op: dict, clip_map: dict):
    """Set a clip's start/end and in/out points."""
    clip_id = op.get("clip_id")
    if clip_id not in clip_map:
        return

    track_type, t_idx, c_idx = clip_map[clip_id]
    tracks = sequence.video_tracks if track_type == "video" else sequence.audio_tracks
    clip = tracks[t_idx].clips[c_idx]

    if "start_time" in op:
        clip.start_time = float(op["start_time"])
    if "end_time" in op:
        clip.end_time = float(op["end_time"])
    if "in_point" in op:
        clip.in_point = float(op["in_point"])
    if "out_point" in op:
        clip.out_point = float(op["out_point"])


def _apply_remove_clip(sequence: Sequence, op: dict, clip_map: dict):
    """Remove a clip from its track."""
    clip_id = op.get("clip_id")
    if clip_id not in clip_map:
        return

    track_type, t_idx, c_idx = clip_map[clip_id]
    tracks = sequence.video_tracks if track_type == "video" else sequence.audio_tracks
    tracks[t_idx].clips = [c for c in tracks[t_idx].clips if c.clip_id != clip_id]


def _apply_add_marker(sequence: Sequence, op: dict):
    """Add a new marker to the sequence."""
    import uuid
    marker = Marker(
        marker_id=f"marker_{uuid.uuid4().hex[:8]}",
        name=op.get("name", "Marker"),
        time=float(op.get("time", 0)),
        duration=float(op.get("duration", 0)),
        comment=op.get("comment", ""),
        color=op.get("color", "Blue"),
    )
    sequence.markers.append(marker)


def _apply_set_label(sequence: Sequence, op: dict, clip_map: dict):
    """Change a clip's color label."""
    clip_id = op.get("clip_id")
    if clip_id not in clip_map:
        return

    track_type, t_idx, c_idx = clip_map[clip_id]
    tracks = sequence.video_tracks if track_type == "video" else sequence.audio_tracks
    tracks[t_idx].clips[c_idx].color_label = op.get("color", "Blue")


def _apply_add_gap(sequence: Sequence, op: dict):
    """
    Shift all clips after a point to create a gap.
    This simulates inserting black/silence at a timeline position.
    """
    track_type = op.get("track_type", "video")
    track_index = op.get("track_index", 0)
    insert_at = float(op.get("start_time", 0))
    gap_duration = float(op.get("duration", 1.0))

    tracks = sequence.video_tracks if track_type == "video" else sequence.audio_tracks
    if track_index >= len(tracks):
        return

    track = tracks[track_index]
    for clip in track.clips:
        if clip.start_time >= insert_at:
            clip.start_time += gap_duration
            clip.end_time += gap_duration
