"""
timeline_model.py
─────────────────
Data models representing a Premiere Pro / FCP XML timeline.

These are plain Python dataclasses — no XML logic here.
The parser fills these in. The writer reads from them.
Claude works with the dictionary representation of these objects.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Clip:
    """
    Represents a single clip on a track.

    Times are in seconds (float) for easy math.
    The XML parser converts ticks/frames to seconds on load.
    The XML writer converts back to ticks/frames on save.
    """
    # Identity
    clip_id: str                        # Unique ID within the XML
    name: str                           # Clip display name
    track_index: int                    # Which track this clip is on (0-based)
    track_type: str                     # "video" or "audio"

    # Timeline position
    start_time: float                   # Where this clip starts on the timeline (seconds)
    end_time: float                     # Where this clip ends on the timeline (seconds)

    # Source media in/out
    in_point: float                     # In point within source media (seconds)
    out_point: float                    # Out point within source media (seconds)

    # Source media
    media_path: Optional[str] = None    # Absolute path to source file
    media_name: Optional[str] = None    # Source file name only
    media_duration: Optional[float] = None  # Total source clip duration

    # Type flags
    is_video: bool = True
    is_audio: bool = False
    is_image: bool = False              # Still photo / graphic

    # Optional metadata
    reel_name: Optional[str] = None
    scene: Optional[str] = None
    take: Optional[str] = None
    comment: Optional[str] = None
    color_label: Optional[str] = None

    @property
    def duration(self) -> float:
        """Duration of this clip on the timeline in seconds."""
        return self.end_time - self.start_time

    @property
    def source_duration(self) -> float:
        """Duration of the selected portion of source media."""
        return self.out_point - self.in_point

    def to_dict(self) -> dict:
        """Convert to a clean dictionary for Claude to reason about."""
        return {
            "clip_id": self.clip_id,
            "name": self.name,
            "track_index": self.track_index,
            "track_type": self.track_type,
            "timeline_start": round(self.start_time, 3),
            "timeline_end": round(self.end_time, 3),
            "duration": round(self.duration, 3),
            "in_point": round(self.in_point, 3),
            "out_point": round(self.out_point, 3),
            "media_name": self.media_name,
            "media_path": self.media_path,
            "is_video": self.is_video,
            "is_audio": self.is_audio,
            "is_image": self.is_image,
            "scene": self.scene,
            "take": self.take,
            "comment": self.comment,
            "color_label": self.color_label,
        }


@dataclass
class Marker:
    """A sequence or clip marker."""
    marker_id: str
    name: str
    time: float                         # Time in seconds
    duration: float = 0.0
    comment: str = ""
    color: str = "Blue"
    marker_type: str = "Comment"        # Comment, Chapter, Segmentation, etc.

    def to_dict(self) -> dict:
        return {
            "marker_id": self.marker_id,
            "name": self.name,
            "time": round(self.time, 3),
            "duration": round(self.duration, 3),
            "comment": self.comment,
            "color": self.color,
            "type": self.marker_type,
        }


@dataclass
class Track:
    """A single video or audio track in the sequence."""
    track_index: int
    track_type: str                     # "video" or "audio"
    name: str = ""
    is_locked: bool = False
    is_muted: bool = False
    clips: list = field(default_factory=list)   # List[Clip]

    @property
    def clip_count(self) -> int:
        return len(self.clips)

    @property
    def total_duration(self) -> float:
        if not self.clips:
            return 0.0
        return max(c.end_time for c in self.clips)

    def to_dict(self) -> dict:
        return {
            "track_index": self.track_index,
            "track_type": self.track_type,
            "name": self.name or f"{'V' if self.track_type == 'video' else 'A'}{self.track_index + 1}",
            "is_locked": self.is_locked,
            "is_muted": self.is_muted,
            "clip_count": self.clip_count,
            "total_duration": round(self.total_duration, 3),
            "clips": [c.to_dict() for c in self.clips],
        }


@dataclass
class Sequence:
    """
    The full timeline — all tracks, all clips, all markers.
    This is the object Claude reasons about and modifies.
    """
    sequence_id: str
    name: str
    duration: float                     # Total sequence duration in seconds
    framerate: float                    # Frames per second (23.976, 24, 25, 29.97, 30, etc.)
    width: int = 1920
    height: int = 1080
    video_tracks: list = field(default_factory=list)    # List[Track]
    audio_tracks: list = field(default_factory=list)    # List[Track]
    markers: list = field(default_factory=list)         # List[Marker]

    # Raw XML preserved for writing back
    _raw_xml: Optional[object] = field(default=None, repr=False)
    _xml_format: str = "fcpxml"         # "fcpxml" or "premiere"

    @property
    def all_video_clips(self) -> list:
        """Flat list of all video clips across all tracks."""
        clips = []
        for track in self.video_tracks:
            clips.extend(track.clips)
        return sorted(clips, key=lambda c: c.start_time)

    @property
    def all_audio_clips(self) -> list:
        """Flat list of all audio clips across all tracks."""
        clips = []
        for track in self.audio_tracks:
            clips.extend(track.clips)
        return sorted(clips, key=lambda c: c.start_time)

    @property
    def total_clips(self) -> int:
        return len(self.all_video_clips) + len(self.all_audio_clips)

    def to_dict(self) -> dict:
        """Full sequence as a dictionary — this is what Claude receives."""
        return {
            "sequence_id": self.sequence_id,
            "name": self.name,
            "duration": round(self.duration, 3),
            "framerate": self.framerate,
            "resolution": f"{self.width}x{self.height}",
            "total_clips": self.total_clips,
            "video_track_count": len(self.video_tracks),
            "audio_track_count": len(self.audio_tracks),
            "video_tracks": [t.to_dict() for t in self.video_tracks],
            "audio_tracks": [t.to_dict() for t in self.audio_tracks],
            "markers": [m.to_dict() for m in self.markers],
        }

    def summary(self) -> str:
        """Human-readable summary for logging."""
        lines = [
            f"Sequence: {self.name}",
            f"Duration: {self.duration:.1f}s ({self.duration/60:.1f} min)",
            f"Framerate: {self.framerate} fps",
            f"Resolution: {self.width}x{self.height}",
            f"Video tracks: {len(self.video_tracks)}",
            f"Audio tracks: {len(self.audio_tracks)}",
            f"Total clips: {self.total_clips}",
            f"Markers: {len(self.markers)}",
        ]
        return "\n".join(lines)
