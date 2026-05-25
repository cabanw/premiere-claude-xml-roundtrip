# 🎬 Premiere Claude XML Round-Trip — AI Assembly Engine

> **Approach 2 of 2** · Export your Premiere sequence as XML → Claude restructures it intelligently → Re-import the edited XML back into Premiere.

---

## How It Works

```
Premiere Pro
    ↓ File > Export > Final Cut Pro XML
  sequence.xml
    ↓ python main.py --input sequence.xml --skill documentary
  Claude AI reads all clips, durations, names, structure
    ↓ Makes editorial decisions (reorder, trim, assemble, cut)
  sequence_edited.xml
    ↓ File > Import back into Premiere
Premiere Pro (with your new assembly)
```

No socket. No real-time connection. No extensions needed.  
Just XML in → Claude thinks → XML out → Import.

---

## Why Use This (vs. the MCP Bridge)

| | MCP Bridge (Approach 1) | XML Round-Trip (Approach 2) |
|---|---|---|
| **Real-time** | ✅ Live commands | ❌ Export/import cycle |
| **Visual assembly of many clips** | Limited | ✅ Handles 100+ clips |
| **Works without Premiere open** | ❌ | ✅ |
| **Structural reorganization** | Hard | ✅ Easy |
| **Photo slideshow assembly** | ❌ | ✅ |
| **Requires extension** | ✅ Yes | ❌ No |
| **Best for** | Quick edits, live trimming | Full assemblies, batch work |

**Use both together** — MCP Bridge for live tweaks, XML Round-Trip for full assemblies.

---

## 🗂️ Repository Structure

```
premiere-claude-xml-roundtrip/
│
├── main.py                     ← CLI entry point — run this
├── requirements.txt            ← Python dependencies
│
├── core/
│   ├── xml_parser.py           ← Parses Premiere & FCP XML into Python objects
│   ├── xml_writer.py           ← Writes modified timeline back to XML
│   ├── claude_editor.py        ← Claude AI integration & editorial logic
│   └── timeline_model.py       ← Data models: Sequence, Track, Clip, Marker
│
├── skills/
│   ├── README.md               ← How to customize skills
│   ├── documentary.json        ← Documentary / interview style
│   ├── wedding.json            ← Wedding / event style
│   ├── music-video.json        ← Music video / beat-sync style
│   ├── social-media.json       ← Reels / TikTok / Shorts style
│   ├── narrative.json          ← Narrative / cinematic style
│   ├── photo-slideshow.json    ← Photo slideshow / gallery style
│   └── custom-template.json    ← Blank — build your own
│
├── prompts/
│   ├── README.md
│   ├── assembly.md             ← Build a rough assembly from scratch
│   ├── reorder.md              ← Reorder existing clips by story logic
│   └── trim.md                 ← Tighten handles and remove dead space
│
├── examples/
│   ├── sample_input.xml        ← Example Premiere XML input
│   └── sample_output.xml       ← What Claude produces
│
├── scripts/
│   ├── install.sh              ← Mac/Linux installer
│   └── install.bat             ← Windows installer
│
└── docs/
    ├── setup.md                ← Full installation guide
    ├── how-it-works.md         ← Deep dive on the XML workflow
    ├── skill-customization.md  ← How to build your own skills
    └── troubleshooting.md      ← Common issues and fixes
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10 or later — [Download](https://python.org)
- An Anthropic API key — [Get one](https://console.anthropic.com)
- Adobe Premiere Pro (to export and re-import XML)

### Install

**Mac / Linux:**
```bash
git clone https://github.com/YOUR_USERNAME/premiere-claude-xml-roundtrip.git
cd premiere-claude-xml-roundtrip
chmod +x scripts/install.sh
./scripts/install.sh
```

**Windows:**
```bat
git clone https://github.com/YOUR_USERNAME/premiere-claude-xml-roundtrip.git
cd premiere-claude-xml-roundtrip
scripts\install.bat
```

### Set Your API Key

**Mac / Linux:**
```bash
export ANTHROPIC_API_KEY="sk-ant-your-key-here"
```

**Windows:**
```bat
set ANTHROPIC_API_KEY=sk-ant-your-key-here
```

### Export XML from Premiere

1. Open your sequence in Premiere Pro
2. **File > Export > Final Cut Pro XML...**
3. Save it anywhere — e.g. `my_sequence.xml`

### Run Claude on Your XML

```bash
# Basic assembly
python main.py --input my_sequence.xml --skill documentary

# Specify task explicitly
python main.py --input my_sequence.xml --skill wedding --task "Build a 3-minute highlight reel. Prioritize emotional moments."

# Photo slideshow
python main.py --input photos.xml --skill photo-slideshow --task "Build a 90-second slideshow with 4 seconds per photo"

# Save output to specific path
python main.py --input my_sequence.xml --skill narrative --output my_assembly_v1.xml
```

### Import Back Into Premiere

1. In Premiere: **File > Import**
2. Select the output XML file (e.g. `my_sequence_edited.xml`)
3. The new sequence appears in your Project panel
4. Double-click to open it in the Timeline

---

## 🧠 Skill Templates

Skills tell Claude **how to think** when editing your footage.  
See [`skills/README.md`](skills/README.md) for full documentation.

Built-in skills:
- `documentary` — Interview-driven, contemplative pacing
- `wedding` — Emotionally driven, music-synced
- `music-video` — Beat-synced, high-energy, fast cuts
- `social-media` — Hook-first, platform-native, short-form
- `narrative` — Story-structure driven, character-first
- `photo-slideshow` — Timed slides, transition-aware, gallery logic

---

## 📄 License

MIT — free for personal and commercial use.
