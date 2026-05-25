#!/bin/bash
# Premiere Claude XML Round-Trip — macOS/Linux Installer

set -e
echo ""
echo "=================================================="
echo "  Premiere Claude XML Round-Trip — Installer"
echo "=================================================="
echo ""

# Check Python
if ! command -v python3 &>/dev/null; then
  echo "❌ Python 3 not found. Install from https://python.org"
  exit 1
fi

PY_VER=$(python3 -c "import sys; print(sys.version_info.minor)")
if [ "$PY_VER" -lt 10 ]; then
  echo "❌ Python 3.10+ required. Found: $(python3 --version)"
  exit 1
fi

echo "✅ $(python3 --version) found"
echo ""
echo "📦 Installing dependencies..."
pip3 install -r requirements.txt
echo "✅ Dependencies installed"
echo ""

echo "=================================================="
echo "  Installation complete!"
echo "=================================================="
echo ""
echo "NEXT STEPS:"
echo "  1. Set your API key:"
echo "     export ANTHROPIC_API_KEY='sk-ant-...'"
echo ""
echo "  2. In Premiere: File > Export > Final Cut Pro XML"
echo ""
echo "  3. Run:"
echo "     python3 main.py --input my_sequence.xml --skill documentary"
echo ""
echo "  4. Import the output XML back into Premiere"
echo ""
