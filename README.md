# skill-health-check

> Claude Code 스킬 생태계(`~/.claude/skills`) **진단 + 대화형 정리** 도구
> Diagnose and interactively clean up your Claude Code skills directory.

스킬이 수십 개로 늘어나면 **깨진 스킬**(SKILL.md 누락, frontmatter 오류), **역할 중복**, **이름 불일치**가 조용히 쌓입니다. 이 도구는 그걸 **정적 진단**으로 찾아내고, 안전한 것은 자동으로, 판단이 필요한 것(통합·삭제)은 **케이스별로 물어보고** 정리합니다.

- 🔍 **정적 진단** — 외부 의존성 없는 단일 Python 스크립트
- 🔧 **안전 자동수정** — 이름 불일치 등 무손실 수정은 1회 확인 후 일괄
- 🤝 **대화형 정리** — 중복/깨진 스킬은 권장안과 함께 케이스별로 결정(통합/삭제/유지)
- 🧩 **Claude Code 스킬 내장** — `"스킬 점검"` 한마디로 실행

무신사 내부 공용 도구로 설계되었습니다 (Musinsa internal).

---

## 설치

```bash
git clone <REPO_URL> skill-health-check
cd skill-health-check
./install.sh
```

`install.sh`는 다음을 배치합니다 (멱등, 기존 파일은 `.bak` 백업):

| 파일 | 위치 |
|------|------|
| 진단 엔진 | `~/.claude/scripts/skill-health-check.py` |
| Claude Code 스킬 | `~/.claude/skills/skill-health-check/SKILL.md` |

제거: `./uninstall.sh`

> 설치 경로를 바꾸려면 `CLAUDE_DIR=/custom/path ./install.sh`.

---

## 사용법

### A. Claude Code 안에서 (권장)

```
스킬 점검
```

진단 → 안전수정 일괄 확인 → 중복/깨진 스킬 케이스별 결정까지 대화형으로 진행됩니다.

### B. CLI로 직접

```bash
# 진단(읽기 전용)
python3 ~/.claude/scripts/skill-health-check.py

# JSON 출력(자동화/파싱용)
python3 ~/.claude/scripts/skill-health-check.py --json

# 안전 수정 미리보기 → 적용
python3 ~/.claude/scripts/skill-health-check.py --apply-safe --dry-run
python3 ~/.claude/scripts/skill-health-check.py --apply-safe

# 다른 스킬 디렉토리 점검
python3 ~/.claude/scripts/skill-health-check.py --dir /path/to/skills
# 또는 CLAUDE_SKILLS_DIR 환경변수
```

---

## 검사 항목

| 등급 | 코드 | 의미 | 처리 |
|------|------|------|------|
| 🔴 ERROR | `NO_SKILL_MD` | SKILL.md 누락 — 로드 불가 | 케이스별 (작성/삭제) |
| 🔴 ERROR | `NO_NAME` / `NO_DESC` | frontmatter 필수 필드 누락 | 수정 권장 |
| 🔴 ERROR | `DUP_NAME` | 둘 이상 디렉토리가 동일 frontmatter name | 케이스별 |
| 🔴 ERROR | `BROKEN_REF` | 링크/`@include`로 참조한 번들 파일 없음 | 케이스별 |
| 🟡 WARN | `NAME_MISMATCH` | 디렉토리명 ≠ frontmatter name | **안전 자동수정** |
| 🟡 WARN | `DESC_SHORT` | description 20자 미만 | 정리 권장 |
| 🟡 WARN | `DESC_MONOLINGUAL` | 한·영 병기 안 됨(트리거 누락 위험) | 정리 권장 |
| 🔵 INFO | `duplicate_candidates` | 설명 키워드 유사 쌍 | LLM이 실제 중복 판정 |

### 오탐을 피하는 설계

- **frontmatter 파서**는 멀티라인 YAML(`description: >`, `|` 등 block scalar)을 올바르게 합쳐 읽습니다.
- **BROKEN_REF**는 마크다운 링크 `[x](./steps/y.md)`와 `@include`만 검사합니다. 코드블록 안의 예시 경로(`bash scripts/init.sh`, `lib/foo.ts # 주석`)는 의도적으로 무시합니다.
- **중복 후보**는 키워드 자카드 유사도 기반의 **1차 필터**일 뿐입니다. 최종 "진짜 중복" 판정은 LLM(스킬)이 name+description을 읽고 내립니다 — 어휘가 다른 중복(`tdd` vs `tdd-workflow`)도 잡기 위함입니다.

---

## 정리 원칙 (안전)

- **진단은 읽기 전용** — 자동으로 통합·삭제하지 않습니다.
- **안전수정**(이름 불일치)만 1회 확인 후 일괄 적용.
- **통합(merge)·삭제(delete)는 항상 케이스별 개별 확인** — 사용자가 고른 대로만 실행합니다.
- 의도적 분리(예: 모델별 `claude-review`/`gemini-review`, 문서 계층 `mss-adr`/`hld`/`lld`)는 **유지(KEEP)** 를 기본 권장합니다.

---

## 동작 원리

```
skill-health-check.py  (기계적 진단 + 안전수정)   ← 싼 1차 필터
        │  --json
        ▼
SKILL.md  (LLM 오케스트레이션)                    ← 의미 판정 + 케이스별 결정
        ├─ 안전수정: --apply-safe (1회 확인 후 일괄)
        └─ 중복/깨짐: 권장안 제시 → MERGE / DELETE / KEEP / SKIP
```

스크립트는 "기계가 확실히 아는 것"만, LLM은 "판단이 필요한 것"만 — 책임을 분리했습니다.

---

## 기여

- 새 검사 항목은 `bin/skill-health-check.py`의 `diagnose()`에 코드 추가.
- 오탐(false positive)이 잡히면 이슈로 케이스를 공유해 주세요 — 보수적 탐지가 우선입니다.

## 라이선스

무신사 내부 사용 (Musinsa internal use).
