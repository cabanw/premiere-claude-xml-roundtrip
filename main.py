"""
main.py
───────
Premiere Claude XML Round-Trip — Main Entry Point

Usage:
    python main.py --input my_sequence.xml --skill documentary
    python main.py --input my_sequence.xml --skill wedding --task "Build a 3-minute highlight"
    python main.py --input photos.xml --skill photo-slideshow --output my_slideshow.xml
    python main.py --input my_sequence.xml --list-skills
    python main.py --input my_sequence.xml --inspect

Run python main.py --help for full options.
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from core.xml_parser import parse_xml
from core.xml_writer import write_xml
from core.claude_editor import edit_sequence


# ─────────────────────────────────────────────
# CLI ARGUMENT PARSER
# ─────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="premiere-claude-xml",
        description="AI-powered video assembly via Premiere Pro XML round-trip",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
EXAMPLES:
  python main.py --input my_sequence.xml --skill documentary
  python main.py --input my_sequence.xml --skill wedding --task "Build a 3-min highlight reel"
  python main.py --input photos.xml --skill photo-slideshow
  python main.py --input my_sequence.xml --inspect
  python main.py --list-skills

WORKFLOW:
  1. In Premiere Pro: File > Export > Final Cut Pro XML
  2. Run this tool on the exported XML
  3. In Premiere Pro: File > Import the output XML
  4. The new sequence appears in your project panel
        """,
    )

    parser.add_argument(
        "--input", "-i",
        help="Path to the XML file exported from Premiere Pro",
    )
    parser.add_argument(
        "--output", "-o",
        help="Path for the output XML file (default: input_edited.xml)",
    )
    parser.add_argument(
        "--skill", "-s",
        help="Editing skill to use (documentary, wedding, music-video, social-media, narrative, photo-slideshow)",
        default=None,
    )
    parser.add_argument(
        "--task", "-t",
        help='Editorial task for Claude (e.g. "Build a 3-minute rough assembly")',
        default=None,
    )
    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Parse and display the timeline contents without editing",
    )
    parser.add_argument(
        "--list-skills",
        action="store_true",
        help="List all available editing skills",
    )
    parser.add_argument(
        "--skills-dir",
        default=str(Path(__file__).parent / "skills"),
        help="Path to the skills directory (default: ./skills/)",
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Suppress verbose output",
    )

    return parser


# ─────────────────────────────────────────────
# SKILL LOADER
# ─────────────────────────────────────────────

def load_skill(skill_name: str, skills_dir: str) -> dict | None:
    """Load a skill JSON file by name."""
    skill_path = Path(skills_dir) / f"{skill_name}.json"
    if not skill_path.exists():
        print(f"❌ Skill not found: {skill_name}")
        print(f"   Expected at: {skill_path}")
        print(f"   Run --list-skills to see available skills.")
        sys.exit(1)

    with open(skill_path, "r", encoding="utf-8") as f:
        return json.load(f)


def list_skills(skills_dir: str):
    """Print all available skills."""
    skills_path = Path(skills_dir)
    print(f"\n📁 Available skills in {skills_path}:\n")
    for skill_file in sorted(skills_path.glob("*.json")):
        if skill_file.stem.startswith("_"):
            continue
        try:
            with open(skill_file) as f:
                skill = json.load(f)
            name = skill.get("name", skill_file.stem)
            desc = skill.get("description", "")
            print(f"  {name:<20} {desc[:70]}")
        except Exception:
            print(f"  {skill_file.stem:<20} (could not read)")
    print()


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    parser = build_parser()
    args = parser.parse_args()

    verbose = not args.quiet

    # ── List skills ──────────────────────────
    if args.list_skills:
        list_skills(args.skills_dir)
        return

    # ── Require input for all other commands ─
    if not args.input:
        parser.print_help()
        sys.exit(1)

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"❌ Input file not found: {input_path}")
        sys.exit(1)

    # ── Parse the XML ─────────────────────────
    if verbose:
        print(f"\n🎬 Premiere Claude XML Round-Trip")
        print(f"   Input: {input_path}")

    try:
        sequence = parse_xml(str(input_path))
    except Exception as e:
        print(f"\n❌ Failed to parse XML: {e}")
        print("   Make sure you exported using File > Export > Final Cut Pro XML in Premiere Pro.")
        sys.exit(1)

    if verbose:
        print(f"\n📋 Timeline parsed successfully:")
        print(f"   {sequence.summary()}")

    # ── Inspect mode ─────────────────────────
    if args.inspect:
        print(f"\n{'='*60}")
        print("  FULL TIMELINE CONTENTS")
        print(f"{'='*60}")

        for t_idx, track in enumerate(sequence.video_tracks):
            print(f"\n  Video Track {t_idx + 1} ({track.clip_count} clips):")
            for clip in track.clips:
                print(f"    [{clip.clip_id}] {clip.name}")
                print(f"      Timeline: {clip.start_time:.2f}s → {clip.end_time:.2f}s ({clip.duration:.2f}s)")
                print(f"      Source:   {clip.in_point:.2f}s → {clip.out_point:.2f}s")
                if clip.media_name:
                    print(f"      File:     {clip.media_name}")
                if clip.color_label:
                    print(f"      Label:    {clip.color_label}")

        for t_idx, track in enumerate(sequence.audio_tracks):
            print(f"\n  Audio Track {t_idx + 1} ({track.clip_count} clips):")
            for clip in track.clips:
                print(f"    [{clip.clip_id}] {clip.name} ({clip.duration:.2f}s)")

        if sequence.markers:
            print(f"\n  Markers ({len(sequence.markers)}):")
            for m in sequence.markers:
                print(f"    [{m.color}] {m.name} @ {m.time:.2f}s")

        print()
        return

    # ── Require API key for editing ───────────
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("\n❌ ANTHROPIC_API_KEY environment variable is not set.")
        print("   Mac/Linux: export ANTHROPIC_API_KEY='sk-ant-...'")
        print("   Windows:   set ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)

    # ── Load skill ────────────────────────────
    skill = None
    if args.skill:
        skill = load_skill(args.skill, args.skills_dir)
        if verbose:
            print(f"\n🧠 Skill loaded: {skill.get('name')}")
            print(f"   {skill.get('description', '')[:80]}")

    # ── Determine task ────────────────────────
    task = args.task
    if not task:
        if skill and skill.get("prompts", {}).get("assemblyPrompt"):
            task = skill["prompts"]["assemblyPrompt"]
            if verbose:
                print(f"\n📝 Using skill's default assembly prompt.")
        else:
            task = "Analyze this timeline and build a rough assembly. Add markers for major sections. Optimize pacing."

    if verbose:
        print(f"\n📝 Task: {task}")

    # ── Run Claude ───────────────────────────
    try:
        modified_sequence = edit_sequence(
            sequence=sequence,
            task=task,
            skill=skill,
            verbose=verbose,
        )
    except EnvironmentError as e:
        print(f"\n❌ {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Claude edit failed: {e}")
        raise

    # ── Determine output path ─────────────────
    if args.output:
        output_path = Path(args.output)
    else:
        output_path = input_path.parent / f"{input_path.stem}_edited.xml"

    # ── Write output XML ─────────────────────
    try:
        write_xml(modified_sequence, str(output_path))
        if verbose:
            print(f"\n✅ Output written to: {output_path}")
            print(f"\n📌 NEXT STEPS IN PREMIERE PRO:")
            print(f"   1. File > Import")
            print(f"   2. Select: {output_path.name}")
            print(f"   3. The new sequence appears in your Project panel")
            print(f"   4. Double-click to open it in the Timeline")
            print()
    except Exception as e:
        print(f"\n❌ Failed to write output XML: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
