#!/usr/bin/env bash
# skill-health-check 설치 — 엔진을 ~/.claude/scripts/, 스킬을 ~/.claude/skills/ 로 배치한다.
# 멱등(여러 번 실행해도 안전). 기존 파일은 .bak 로 백업.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_DIR="${CLAUDE_DIR:-$HOME/.claude}"
SCRIPTS_DIR="$CLAUDE_DIR/scripts"
SKILLS_DIR="$CLAUDE_DIR/skills"

echo "▶ skill-health-check 설치"
echo "  대상: $CLAUDE_DIR"

mkdir -p "$SCRIPTS_DIR" "$SKILLS_DIR/skill-health-check"

backup_if_exists() {
  [ -f "$1" ] && cp "$1" "$1.bak" && echo "  백업: $1 → $1.bak" || true
}

# 1) 엔진
backup_if_exists "$SCRIPTS_DIR/skill-health-check.py"
cp "$REPO_DIR/bin/skill-health-check.py" "$SCRIPTS_DIR/skill-health-check.py"
chmod +x "$SCRIPTS_DIR/skill-health-check.py"
echo "  설치: $SCRIPTS_DIR/skill-health-check.py"

# 2) 스킬
backup_if_exists "$SKILLS_DIR/skill-health-check/SKILL.md"
cp "$REPO_DIR/skills/skill-health-check/SKILL.md" "$SKILLS_DIR/skill-health-check/SKILL.md"
echo "  설치: $SKILLS_DIR/skill-health-check/SKILL.md"

echo "✅ 완료. 사용법:"
echo "   진단:        python3 ~/.claude/scripts/skill-health-check.py"
echo "   Claude Code: \"스킬 점검\" 또는 /skill-health-check"
