---
name: skill-health-check
description: 스킬 생태계 헬스/중복 점검 + 대화형 정리 / Diagnose the ~/.claude/skills ecosystem and interactively fix it — detects broken skills (missing SKILL.md, broken refs, frontmatter errors, duplicate names), auto-applies safe fixes, and asks per-case how to resolve duplicates (merge / delete / keep). 트리거 — "스킬 점검", "스킬 헬스체크", "스킬 중복 확인", "스킬 정리", "skill health", "깨진 스킬 찾아", "스킬 진단".
version: 1.1.0
tags: 스킬, skill, health, 점검, 진단, 중복, dedup, 정리, cleanup, maintenance, meta
category: maintenance
user-invocable: true
---

# Skill Health Check — 스킬 생태계 점검 + 대화형 정리

스킬이 수십 개로 쌓이면 생기는 **깨진 스킬·역할 중복·일관성 깨짐**을 진단하고,
사용자에게 **물어본 뒤** 안전한 것은 자동 수정, 판단이 필요한 것(통합/삭제)은 케이스별로 처리한다.

기계적 점검·안전수정은 Python 엔진이, 의미적 중복 판단과 통합/삭제 실행은 이 스킬(LLM)이 담당한다.

---

## 워크플로우 (3단계)

### 1단계 — 진단 (읽기 전용)

```bash
python3 ~/.claude/scripts/skill-health-check.py --json
```

JSON을 파싱해 ERROR / WARNING / duplicate_candidates 를 사용자에게 **등급별로 그룹핑**해 보여준다.

| 등급 | 코드 | 의미 |
|------|------|------|
| 🔴 ERROR | `NO_SKILL_MD` | SKILL.md 누락 — 로드 불가 |
| 🔴 ERROR | `NO_NAME`/`NO_DESC` | frontmatter 필수 필드 누락 |
| 🔴 ERROR | `DUP_NAME` | 둘 이상 디렉토리가 동일 name |
| 🔴 ERROR | `BROKEN_REF` | 링크/@include로 참조한 번들 파일 없음 |
| 🟡 WARN | `NAME_MISMATCH` | 디렉토리명 ≠ name (← 안전수정 대상) |
| 🟡 WARN | `DESC_SHORT`/`DESC_MONOLINGUAL` | 설명 너무 짧음 / 한·영 병기 안 됨 |
| 🔵 INFO | `duplicate_candidates` | 키워드 유사 쌍 — LLM이 실제 중복 판정 |

### 2단계 — 안전 수정 (일괄, 1회 확인)

`NAME_MISMATCH`처럼 **무손실·되돌리기 쉬운 기계적 수정**은 묶어서 한 번만 확인받고 적용한다.

```bash
# 미리보기 → 사용자 "진행" → 실제 적용
python3 ~/.claude/scripts/skill-health-check.py --apply-safe --dry-run
python3 ~/.claude/scripts/skill-health-check.py --apply-safe
```

사용자가 거부하면 건너뛴다. (안전수정에 frontmatter name 변경이 포함되므로, 다른 곳에서 옛 name으로 참조하는지 1줄 경고를 덧붙인다.)

### 3단계 — 판단 케이스: 케이스별로 물어보고 결정 (CRITICAL)

중복 후보와 깨진 스킬은 **자동 처리하지 않는다.** LLM이 각 항목의 SKILL.md 본문을 읽고
**권장안 + 근거**를 제시한 뒤, 사용자에게 **케이스마다** 선택지를 묻는다.

각 케이스 선택지:
- **MERGE(통합)** — 한 스킬을 다른 스킬에 흡수. 흡수되는 쪽은 얇은 별칭으로 남기거나 삭제(삭제는 아래 규칙)
- **DELETE(삭제)** — 미사용·중복이라 제거. **삭제는 항상 명시적 개별 확인** (전역 규칙: 파일 삭제 전 확인 필수)
- **KEEP(유지)** — 의도적 분리이므로 그대로 둠
- **SKIP(보류)** — 지금은 판단 안 함

판정 가이드:
- **진짜 중복(MERGE/DELETE 권장)**: 역할이 사실상 같음. 예) `tdd`/`tdd-workflow`, `prd-to-jira`/`prd-workflow`, `jira-create-ticket`/`l3-jira-ticket`(파라미터 차이뿐)
- **의도적 분리(KEEP 권장)**: 같은 도메인·다른 목적. 예) `claude-review`/`gemini-review`(모델별), `mss-adr`/`mss-hld`/`mss-lld`(문서 계층), `confluence-get-page`/`confluence-search`(조회 vs 검색)
- **깨진 스킬**: `NO_SKILL_MD`는 (a) 진입점 SKILL.md 작성 또는 (b) 미사용이면 삭제 — 둘 중 무엇을 원하는지 묻는다.

> 키워드로 못 잡는 어휘-다른 중복(`tdd`/`tdd-workflow` 등)은 엔진의 `duplicate_candidates`에 안 떠도, LLM이 전체 name+description을 직접 훑어 추가로 제시한다.

선택을 받으면:
- **MERGE**: 흡수 대상의 핵심 내용/트리거를 받는 쪽 SKILL.md에 반영 → 흡수되는 디렉토리는 사용자 확인 후 삭제 또는 별칭화
- **DELETE**: `rm -rf <skill-dir>` 전에 한 번 더 확인하고 실행
- **KEEP/SKIP**: 변경 없음

---

## 출력 형식 예시

```
## 🔴 즉시 수정 (ERROR)
- project-insight: SKILL.md 누락(steps/ 11개 문서는 있음). → 진입점 작성? 아니면 삭제?

## 🟡 안전 수정 (1회 확인 후 일괄)
- task-coordination: name 정정 'task-coordination-strategies' → 'task-coordination'
  진행할까요? (옛 name으로 참조하는 곳이 있으면 함께 수정 필요)

## 🔵 중복 검토 — 케이스별 결정
1) tdd ⟷ tdd-workflow  [권장: MERGE]  근거: 둘 다 TDD 강제+커버리지 80%
   → MERGE / DELETE / KEEP / SKIP ?
2) claude-review ⟷ gemini-review  [권장: KEEP]  근거: 모델별 의도적 분리
   → MERGE / DELETE / KEEP / SKIP ?
```

---

## 원칙 (CRITICAL)

- **진단은 읽기 전용.** 자동으로 통합·삭제하지 않는다.
- **안전수정**(NAME_MISMATCH)만 1회 확인 후 일괄 적용. 그 외는 케이스별 확인.
- **삭제·통합은 케이스마다 개별 확인.** 사용자가 고른 대로만 실행한다.
- 중복 후보를 무조건 통합하지 않는다 — 의도적 분리를 존중하고 KEEP을 기본 권장으로 둘 수 있다.
- ERROR="고쳐야 함", WARNING="정리 권장", 중복="판단 필요"로 톤을 구분한다.

## 트리거

"스킬 점검", "스킬 헬스체크", "스킬 중복 확인/정리", "깨진 스킬 찾아", "skill health" 발언 시 즉시 실행.
스킬 5개 이상 추가한 뒤 주기적 실행을 권장.
