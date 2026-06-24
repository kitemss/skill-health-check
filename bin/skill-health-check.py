#!/usr/bin/env python3
"""
skill-health-check — Claude Code 스킬 생태계(~/.claude/skills) 정적 진단 + 안전 수정기.

기계적으로 잡을 수 있는 문제를 검사하고(의미적 중복 판단은 호출하는 스킬/LLM이 담당),
안전한 수정(frontmatter name 불일치)은 --apply-safe 로 일괄 적용한다.

USAGE
  진단(읽기 전용):   python3 skill-health-check.py
  JSON 출력:         python3 skill-health-check.py --json
  안전수정 미리보기:  python3 skill-health-check.py --apply-safe --dry-run
  안전수정 적용:      python3 skill-health-check.py --apply-safe
  다른 경로:         python3 skill-health-check.py --dir /path/to/skills

검사 항목
  E (error)  — 로드 불가/충돌 수준
    NO_SKILL_MD   SKILL.md 누락
    NO_NAME       frontmatter name 누락
    NO_DESC       frontmatter description 누락
    DUP_NAME      둘 이상 디렉토리가 같은 frontmatter name
    BROKEN_REF    마크다운 링크/@include로 참조한 번들 파일이 없음
  W (warning) — 동작하지만 일관성/정리 필요
    NAME_MISMATCH 디렉토리명 != frontmatter name        (← --apply-safe 대상)
    DESC_SHORT    description 20자 미만
    DESC_MONOLINGUAL 한·영 병기 안 됨(트리거 누락 위험)
  duplicate_candidates — 설명 키워드 유사도 높은 쌍(LLM 재검토 대상)
"""
from __future__ import annotations
import sys, os, re, json, argparse
from pathlib import Path

DEFAULT_SKILLS_DIR = os.environ.get(
    "CLAUDE_SKILLS_DIR", os.path.expanduser("~/.claude/skills")
)
STOPWORDS = {
    "the","a","an","and","or","to","of","for","in","on","with","by","is","be",
    "create","creates","auto","automatic","automatically","use","using","used",
    "skill","support","supports","direct","api","것","및","자동","생성","스킬",
    "통해","기반","합니다","한다","위한","대한","수","및","또는","이","그",
}

def parse_frontmatter(text: str) -> dict:
    """SKILL.md 상단 --- ... --- YAML 프론트매터를 얕게 파싱(외부 의존성 없이).
    block scalar(>, |, >-, |-)와 들여쓰기 연속 줄을 하나의 값으로 합친다."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not m:
        return {}
    fm: dict[str, str] = {}
    lines = m.group(1).splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        mm = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not mm:
            i += 1
            continue
        key, val = mm.group(1).strip(), mm.group(2).strip()
        if val in (">", "|", ">-", "|-", ">+", "|+", ""):
            collected = []
            j = i + 1
            while j < len(lines) and (lines[j].strip() == "" or lines[j].startswith((" ", "\t"))):
                if re.match(r"^[A-Za-z0-9_-]+:\s", lines[j]):
                    break
                collected.append(lines[j].strip())
                j += 1
            joined = " ".join(c for c in collected if c).strip()
            fm[key] = joined if joined else val
            i = j
            continue
        fm[key] = val
        i += 1
    return fm

def tokenize(s: str) -> set[str]:
    toks = re.findall(r"[A-Za-z]{3,}|[가-힣]{2,}", (s or "").lower())
    return {t for t in toks if t not in STOPWORDS}

def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)

def referenced_local_files(skill_dir: Path, text: str) -> list[str]:
    """SKILL.md가 *실제로 번들 파일을 참조*하는데 없는 경우만 탐지(보수적).
    오탐을 피하려고 다음 두 형태만 인정한다:
      1) 마크다운 링크:  [라벨](./steps/x.md) / [라벨](assets/y.png)
      2) 명시적 include:  @./scripts/foo.sh
    코드블록 안의 예시 경로는 잡지 않는다."""
    missing = []
    seen = set()
    asset_dir = r"(?:scripts|steps|assets|templates|lib|data|references)"
    patterns = [
        rf"\]\(\s*(\.?/?{asset_dir}/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+)\s*\)",
        rf"(?:^|\s)@(\.?/?{asset_dir}/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+)",
    ]
    for pat in patterns:
        for ref in re.findall(pat, text, re.MULTILINE):
            ref_clean = ref.lstrip("./") if ref.startswith("./") else ref.lstrip("/")
            if ref_clean in seen:
                continue
            seen.add(ref_clean)
            if not (skill_dir / ref_clean).exists():
                missing.append(ref_clean)
    return missing

def diagnose(root: Path, dup_threshold: float) -> dict:
    skills = []
    errors = []
    warnings = []
    name_to_dirs: dict[str, list[str]] = {}
    all_dirs = [p for p in sorted(root.iterdir()) if p.is_dir()]

    for d in all_dirs:
        dirname = d.name
        skill_md = d / "SKILL.md"
        if not skill_md.exists():
            errors.append({"skill": dirname, "code": "NO_SKILL_MD",
                           "msg": "SKILL.md 누락 — 스킬 로드 불가"})
            continue
        text = skill_md.read_text(encoding="utf-8", errors="replace")
        fm = parse_frontmatter(text)
        name = fm.get("name", "")
        desc = fm.get("description", "")

        if not name:
            errors.append({"skill": dirname, "code": "NO_NAME", "msg": "frontmatter name 누락"})
        if not desc:
            errors.append({"skill": dirname, "code": "NO_DESC", "msg": "frontmatter description 누락"})

        if name:
            name_to_dirs.setdefault(name, []).append(dirname)
            if name != dirname:
                warnings.append({"skill": dirname, "code": "NAME_MISMATCH",
                                 "msg": f"디렉토리명 != name(frontmatter='{name}')",
                                 "from": name, "to": dirname})
        if desc:
            if len(desc) < 20:
                warnings.append({"skill": dirname, "code": "DESC_SHORT",
                                 "msg": f"description 과도하게 짧음({len(desc)}자)"})
            has_ko = bool(re.search(r"[가-힣]", desc))
            has_en = bool(re.search(r"[A-Za-z]{3,}", desc))
            if not (has_ko and has_en):
                warnings.append({"skill": dirname, "code": "DESC_MONOLINGUAL",
                                 "msg": "한·영 병기 권장(트리거 누락 위험)"})

        for miss in referenced_local_files(d, text):
            errors.append({"skill": dirname, "code": "BROKEN_REF",
                           "msg": f"참조한 파일 없음: {miss}"})

        skills.append({"dir": dirname, "name": name, "desc": desc,
                       "tokens": tokenize(desc + " " + fm.get("tags", ""))})

    for nm, dirs in name_to_dirs.items():
        if len(dirs) > 1:
            errors.append({"skill": ", ".join(dirs), "code": "DUP_NAME",
                           "msg": f"동일 frontmatter name '{nm}' 가 {len(dirs)}개 디렉토리에 존재"})

    dup_candidates = []
    for i in range(len(skills)):
        for j in range(i + 1, len(skills)):
            sim = jaccard(skills[i]["tokens"], skills[j]["tokens"])
            if sim >= dup_threshold:
                dup_candidates.append({
                    "a": skills[i]["dir"], "b": skills[j]["dir"],
                    "similarity": round(sim, 2),
                    "a_desc": skills[i]["desc"][:90],
                    "b_desc": skills[j]["desc"][:90],
                })
    dup_candidates.sort(key=lambda x: -x["similarity"])

    return {
        "total_skills": len(all_dirs),
        "parsed": len(skills),
        "errors": errors,
        "warnings": warnings,
        "duplicate_candidates": dup_candidates,
    }

def apply_safe_fixes(root: Path, result: dict, dry_run: bool) -> list[dict]:
    """안전한 기계적 수정만 적용: NAME_MISMATCH → frontmatter name 을 디렉토리명으로 정정.
    프론트매터 블록 안의 name: 줄만 치환한다(본문 미변경). 되돌리기 쉬운 무손실 수정."""
    changes = []
    for w in result["warnings"]:
        if w["code"] != "NAME_MISMATCH":
            continue
        d = root / w["skill"]
        skill_md = d / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8", errors="replace")
        m = re.match(r"^(---\s*\n)(.*?)(\n---\s*\n)", text, re.DOTALL)
        if not m:
            changes.append({"skill": w["skill"], "status": "skip", "reason": "frontmatter 없음"})
            continue
        head, body, tail = m.group(1), m.group(2), m.group(3)
        new_body, n = re.subn(r"^(name:\s*).*$", rf"\g<1>{w['to']}", body, count=1, flags=re.MULTILINE)
        if n == 0:
            changes.append({"skill": w["skill"], "status": "skip", "reason": "name: 줄 없음"})
            continue
        changes.append({"skill": w["skill"], "status": "would-fix" if dry_run else "fixed",
                        "from": w["from"], "to": w["to"]})
        if not dry_run:
            skill_md.write_text(head + new_body + tail + text[m.end():], encoding="utf-8")
    return changes

def print_report(result: dict) -> None:
    errors, warnings, dup = result["errors"], result["warnings"], result["duplicate_candidates"]
    print(f"\n📋 스킬 생태계 진단 — 총 {result['total_skills']}개 디렉토리, {result['parsed']}개 파싱 성공\n")
    print(f"🔴 ERROR {len(errors)}건 / 🟡 WARNING {len(warnings)}건 / 🔵 중복 후보 {len(dup)}건\n")
    if errors:
        print("🔴 ERROR (로드 불가/충돌)")
        for e in errors:
            print(f"  [{e['code']}] {e['skill']}: {e['msg']}")
        print()
    if warnings:
        print("🟡 WARNING (일관성/정리)")
        for w in warnings:
            print(f"  [{w['code']}] {w['skill']}: {w['msg']}")
        print()
    if dup:
        print("🔵 중복 후보 (LLM 재검토 필요 — 실제 역할 겹침 여부는 사람/LLM이 판단)")
        for c in dup:
            print(f"  {c['similarity']}  {c['a']}  ⟷  {c['b']}")
            print(f"        A: {c['a_desc']}")
            print(f"        B: {c['b_desc']}")
        print()
    if not errors and not warnings and not dup:
        print("✅ 발견된 문제 없음.\n")

def main() -> int:
    ap = argparse.ArgumentParser(description="Claude Code 스킬 생태계 진단 + 안전 수정기")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    ap.add_argument("--dir", default=DEFAULT_SKILLS_DIR, help="스킬 루트 경로(기본 ~/.claude/skills 또는 $CLAUDE_SKILLS_DIR)")
    ap.add_argument("--dup-threshold", type=float, default=0.32, help="중복 후보 자카드 임계값")
    ap.add_argument("--apply-safe", action="store_true", help="안전한 기계적 수정(NAME_MISMATCH) 적용")
    ap.add_argument("--dry-run", action="store_true", help="--apply-safe 와 함께: 변경 없이 미리보기")
    args = ap.parse_args()

    root = Path(os.path.expanduser(args.dir))
    if not root.is_dir():
        print(f"스킬 디렉토리를 찾을 수 없습니다: {root}", file=sys.stderr)
        return 2

    result = diagnose(root, args.dup_threshold)

    if args.apply_safe:
        changes = apply_safe_fixes(root, result, args.dry_run)
        if args.json:
            print(json.dumps({"applied_safe_fixes": changes}, ensure_ascii=False, indent=2))
        else:
            verb = "적용 예정" if args.dry_run else "적용 완료"
            applied = [c for c in changes if c["status"] in ("fixed", "would-fix")]
            print(f"\n🔧 안전 수정 {verb} — {len(applied)}건 (NAME_MISMATCH)")
            for c in changes:
                if c["status"] in ("fixed", "would-fix"):
                    print(f"  {c['skill']}: name '{c['from']}' → '{c['to']}'")
                else:
                    print(f"  {c['skill']}: 건너뜀 ({c.get('reason','')})")
            if args.dry_run:
                print("\n실제 적용하려면 --dry-run 없이 다시 실행하세요.")
            print()
        return 0

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_report(result)
    return 0

if __name__ == "__main__":
    sys.exit(main())
