#!/usr/bin/env bash
# skill-health-check 제거 — 설치한 엔진/스킬을 삭제한다(.bak 백업은 남긴다).
set -euo pipefail

CLAUDE_DIR="${CLAUDE_DIR:-$HOME/.claude}"
ENGINE="$CLAUDE_DIR/scripts/skill-health-check.py"
SKILL_DIR="$CLAUDE_DIR/skills/skill-health-check"

echo "▶ skill-health-check 제거"
[ -f "$ENGINE" ] && rm -f "$ENGINE" && echo "  삭제: $ENGINE" || echo "  없음: $ENGINE"
[ -d "$SKILL_DIR" ] && rm -rf "$SKILL_DIR" && echo "  삭제: $SKILL_DIR" || echo "  없음: $SKILL_DIR"
echo "✅ 완료. (.bak 백업 파일이 있으면 수동 정리하세요.)"
