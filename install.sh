#!/usr/bin/env bash
set -euo pipefail

SKILL_NAME="personal-finance-analysis"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="${SCRIPT_DIR}/skills/${SKILL_NAME}"
TARGET="${1:-all}"

if [ ! -f "${SRC_DIR}/SKILL.md" ]; then
  echo "Error: SKILL.md not found in ${SRC_DIR}" >&2
  exit 1
fi

install_one() {
  local label="$1"
  local dst="$2"
  rm -rf "${dst}"
  mkdir -p "$(dirname "${dst}")"
  cp -R "${SRC_DIR}" "${dst}"
  echo "[OK] Installed to ${label} -> ${dst}"
}

case "${TARGET}" in
  all)
    install_one "antigravity" "${HOME}/.gemini/config/skills/${SKILL_NAME}"
    install_one "claude"      "${HOME}/.claude/skills/${SKILL_NAME}"
    install_one "codex"       "${HOME}/.codex/skills/${SKILL_NAME}"
    install_one "agents"      "${HOME}/.agents/skills/${SKILL_NAME}"
    ;;
  antigravity) install_one "antigravity" "${HOME}/.gemini/config/skills/${SKILL_NAME}" ;;
  claude)      install_one "claude"      "${HOME}/.claude/skills/${SKILL_NAME}" ;;
  codex)       install_one "codex"       "${HOME}/.codex/skills/${SKILL_NAME}" ;;
  agents)      install_one "agents"      "${HOME}/.agents/skills/${SKILL_NAME}" ;;
  *)
    echo "Usage: bash install.sh [all|antigravity|claude|codex|agents]" >&2
    exit 1
    ;;
esac

echo ""
echo "Done! Install Python dependencies if needed: pip install -r requirements.txt"
