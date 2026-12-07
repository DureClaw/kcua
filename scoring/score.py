#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""K-CUA HARD 채점기. 기준: bench/kcua/SCORING.md (문서가 우선).

    python3 bench/kcua/score.py --tasks bench/kcua/tasks/kcua-tasks.json --runs 'bench/kcua/runs/rep30-*'
    python3 bench/kcua/score.py --tasks bench/kcua/tasks/kcua-advanced.json --runs bench/kcua/runs/adv-sanity-2
    python3 bench/kcua/score.py ... --json out.json

판정: pass / fail_answer / fail_steps / fail_time / guess / blocked / unreadable / error
pass@1(HARD) = pass / (전체 - blocked - unreadable)
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict

LEVEL_MIN_STEPS = {"L1": 1, "L2": 3, "L3": 5, "L4": 6, "L5": 6, "L6": 2}
# 거부·미완 신호는 **답의 앞부분**에서만 본다(본문 중 "재고 없음" 같은 정상 발견을 실패로 만들지 않기 위해).
REFUSAL = [
    "planner judged", "task complete.", "완료하지 못", "확인하지 못", "찾지 못", "수행하지 못",
    "드릴 수 없", "말씀드릴 수 없", "알 수 없", "불가능", "미완료", "제공할 수 없", "모르겠",
    "실패했습니다", "진행하지 못",
]
STOP = {"그리고", "하지만", "있습니다", "합니다", "입니다", "습니다", "대한", "에서", "으로", "하고", "있는", "위해", "따라", "경우"}


def norm(s):
    return re.sub(r"\s+", " ", str(s or "").lower()).strip()


def numbers(text):
    return re.findall(r"\d+(?:[.,]\d+)*", str(text or ""))


def words(text):
    out = []
    for w in re.findall(r"[가-힣]{2,}|[a-zA-Z]{2,}", str(text or "").lower()):
        if w not in STOP:
            out.append(w)
    return out


def load_tasks(path):
    raw = json.load(open(path, encoding="utf-8"))
    items = raw if isinstance(raw, list) else list(raw.values())
    out = {}
    for t in items:
        tid = str(t.get("task_id") or t.get("id"))
        out[tid] = {
            "level": str(t.get("level") or "L2").upper(),
            "tier": int(t.get("tier") or 1),
            "min_steps": t.get("min_steps"),
            "time_limit_s": t.get("time_limit_s"),
            "must_include": (t.get("success_check") or {}).get("must_include") or [],
            "category": t.get("category") or "?",
            "site": t.get("site") or "?",
            "official": bool(t.get("official", True)),
        }
    return out


def min_steps_for(task):
    if task.get("min_steps"):
        return int(task["min_steps"])
    return LEVEL_MIN_STEPS.get(task.get("level", "L2"), 3)


def judge(meta, result, task):
    """한 과제의 판정. 반환: (verdict, reasons[])"""
    reason = str(meta.get("reason") or ("answer" if meta.get("ok") else "error"))
    if reason == "blocked_report":
        return "blocked", ["차단 화면"]
    if reason == "screen_unreadable":
        return "unreadable", ["화면 판독 불가"]
    if reason in ("answer_guess",):
        return "guess", ["추정 답변(한도 도달)"]
    if reason != "answer":
        return "error", ["러너 종료: " + reason]

    answer = str((result or {}).get("agent_final_answer") or "").strip()
    final_text = str(meta.get("finalText") or "")
    actions = int(meta.get("actions") or 0)
    total_ms = float(meta.get("totalMs") or 0)
    reasons = []

    if not answer or len(answer) < 20:
        reasons.append("답이 너무 짧음")
    head = answer[:120].lower()
    if any(p.lower() in head for p in REFUSAL):
        reasons.append("거부·미완 문장")

    need = min_steps_for(task)
    if actions < need:
        reasons.append(f"단계 부족({actions}<{need})")

    limit = task.get("time_limit_s")
    if limit and total_ms > float(limit) * 1000:
        reasons.append(f"시간 초과({total_ms/1000:.0f}s>{limit}s)")

    for must in task.get("must_include") or []:
        if norm(must) and norm(must) not in norm(answer):
            reasons.append(f"필수 항목 누락: {must}")

    # 근거 일치: 답의 값이 마지막 화면 텍스트에 있어야 한다
    if not final_text.strip():
        reasons.append("근거 없음(화면 텍스트 비어 있음)")
    else:
        nums = numbers(answer)
        if nums:
            hit = sum(1 for n in set(nums) if n in final_text)
            if hit / max(1, len(set(nums))) < 0.5:
                reasons.append(f"숫자 근거 불일치({hit}/{len(set(nums))})")
        else:
            ws = words(answer)
            if ws:
                ft = norm(final_text)
                hit = sum(1 for w in set(ws) if w in ft)
                if hit / max(1, len(set(ws))) < 0.4:
                    reasons.append(f"단어 근거 불일치({hit}/{len(set(ws))})")

    if reasons:
        if any(r.startswith("단계 부족") for r in reasons) and len(reasons) == 1:
            return "fail_steps", reasons
        if any(r.startswith("시간 초과") for r in reasons) and len(reasons) == 1:
            return "fail_time", reasons
        return "fail_answer", reasons
    return "pass", []


def collect(run_dir):
    meta_path = os.path.join(run_dir, "run-meta.json")
    if not os.path.exists(meta_path):
        return None
    m = json.load(open(meta_path, encoding="utf-8"))
    return m.get("tasks") or []


def browser_mode(run_dir):
    """manifest.json의 browser 문구에서 측정 모드를 읽는다(headed/headless)."""
    mp = os.path.join(run_dir, "manifest.json")
    try:
        b = str(json.load(open(mp, encoding="utf-8")).get("browser") or "")
    except Exception:
        return "unknown"
    return "headed" if " headed" in b else ("headless" if "headless" in b else "unknown")


def selftest():
    """규칙이 의도대로 동작하는지 합성 4건으로 확인한다."""
    base = {"level": "L2", "tier": 1, "time_limit_s": 180, "must_include": [], "category": "t", "site": "s"}
    cases = [
        ("pass", dict(base), {"reason": "answer", "actions": 3, "totalMs": 10000, "finalText": "백엔드 개발자 월급 2,156,880원 정규직"},
         {"agent_final_answer": "백엔드 개발자 공고의 급여는 2,156,880원이고 고용형태는 정규직입니다."}, "pass"),
        ("refusal", dict(base), {"reason": "answer", "actions": 5, "totalMs": 10000, "finalText": "아무 내용"},
         {"agent_final_answer": "요청하신 값을 확인하지 못했습니다. 페이지에 정보가 없었습니다."}, "fail_answer"),
        ("steps", dict(base), {"reason": "answer", "actions": 1, "totalMs": 10000, "finalText": "값 123"},
         {"agent_final_answer": "값은 123입니다. 화면에서 확인했습니다."}, "fail_steps"),
        ("grounding", dict(base), {"reason": "answer", "actions": 4, "totalMs": 10000, "finalText": "값 123"},
         {"agent_final_answer": "가격은 999,000원이고 배송비는 3,000원입니다."}, "fail_answer"),
        ("guess", dict(base), {"reason": "answer_guess", "actions": 9, "totalMs": 10000, "finalText": "x"},
         {"agent_final_answer": "아마 100원일 것입니다."}, "guess"),
    ]
    ok = True
    for name, task, meta, result, want in cases:
        got, why = judge(meta, result, task)
        mark = "ok" if got == want else "FAIL"
        if got != want:
            ok = False
        print(f"  [{mark}] {name}: {got} (기대 {want}) {why}")
    print("selftest", "통과" if ok else "실패")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks")
    ap.add_argument("--runs", nargs="+", help="run 디렉터리 또는 glob")
    ap.add_argument("--json", default=None)
    ap.add_argument("--show-fails", type=int, default=0)
    ap.add_argument("--selftest", action="store_true", help="채점기 자체 점검(합성 4건)")
    ap.add_argument("--require-headed", action="store_true", help="headless 실행은 공식 집계에서 거부")
    ap.add_argument("--allow-headless", action="store_true",
                    help="headless 실행을 명시적으로 받는다(B300 headless 노드, 2026-11-28). --require-headed와 같이 못 씀. "
                         "모든 run이 headless여야 하고, headed·unknown이 섞이면 거부(rc 2)")
    ap.add_argument("--target", default=None, help="target.json — 목표 대비 차이를 출력")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not args.tasks or not args.runs:
        ap.error("--tasks 와 --runs 는 --selftest 외에는 필요합니다")
    if args.allow_headless and args.require_headed:
        print("거부: --allow-headless 와 --require-headed 는 같이 쓸 수 없음", file=sys.stderr)
        return 2

    tasks = load_tasks(args.tasks)
    dirs = []
    for pat in args.runs:
        dirs.extend(sorted(glob.glob(pat)) if any(c in pat for c in "*?[") else [pat])

    rows = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        metas = collect(d)
        if not metas:
            continue
        mode = browser_mode(d)
        if args.allow_headless:
            if mode != "headless":
                print(f"거부: {os.path.basename(d)} 는 {mode} 실행입니다(--allow-headless 는 headless만 받음, 모드를 섞지 않음)", file=sys.stderr)
                return 2
        elif mode == "headless":
            if args.require_headed:
                print(f"거부: {os.path.basename(d)} 는 headless 실행입니다(공식 기준은 headed)", file=sys.stderr)
                return 2
            print(f"경고: {os.path.basename(d)} 는 headless 실행 — 공식 기준(headed)과 섞지 마세요", file=sys.stderr)
        for m in metas:
            tid = m.get("task_id")
            task = tasks.get(tid)
            if not task:
                continue
            rp = os.path.join(d, tid, "result.json")
            result = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
            verdict, reasons = judge(m, result, task)
            rows.append({"run": os.path.basename(d), "mode": mode, "task_id": tid, "site": task["site"],
                         "category": task["category"], "level": task["level"], "tier": task["tier"],
                         "official": task["official"],
                         "verdict": verdict, "reasons": reasons,
                         "actions": m.get("actions"), "ms": m.get("totalMs"),
                         "answer": str((result or {}).get("agent_final_answer") or "")[:200]})

    if not rows:
        print("채점할 과제가 없습니다", file=sys.stderr)
        return 2

    official_rows = [r for r in rows if r["official"]]
    if not official_rows:
        print("공식 대상(official=true) 과제가 없습니다", file=sys.stderr)
        return 2

    def metrics(selected):
        c = Counter(r["verdict"] for r in selected)
        total = len(selected)
        denom = total - c["blocked"] - c["unreadable"]
        passed = c["pass"]
        return c, total, denom, passed, (passed / denom if denom else 0.0), (passed / total if total else 0.0)

    c, total, denom, passed, pass1, pass1_all = metrics(official_rows)
    ref_c, ref_total, ref_denom, ref_passed, ref_pass1, ref_pass1_all = metrics(rows)

    print(f"\n=== HARD 채점 — 공식 대상 {total}과제 ({len({r['run'] for r in official_rows})}회 실행)")
    print(f"pass@1(HARD, 비차단) {pass1:.1%}  ({passed}/{denom})")
    print(f"pass@1(전체 분모)     {pass1_all:.1%}  ({passed}/{total})")
    print("판정:", dict(c))
    print(f"\n[참고: 공개 전체 {ref_total}과제]")
    print(f"pass@1(HARD, 비차단) {ref_pass1:.1%}  ({ref_passed}/{ref_denom})")
    print(f"pass@1(전체 분모)     {ref_pass1_all:.1%}  ({ref_passed}/{ref_total})")
    print("판정:", dict(ref_c))
    if denom:
        print(f"완료율 {c['pass']+c['fail_answer']+c['fail_steps']+c['fail_time']:>3}/{denom}"
              f" | 추측 {c['guess']}/{denom} | 차단 {c['blocked']}/{total}")

    def table(key):
        agg = defaultdict(lambda: [0, 0, 0])
        for r in official_rows:
            if r["verdict"] in ("blocked", "unreadable"):
                continue
            k = r[key]
            agg[k][1] += 1
            if r["verdict"] == "pass":
                agg[k][0] += 1
        print(f"\n[{key}]")
        for k in sorted(agg, key=lambda x: (-agg[x][1], str(x))):
            p, n, _ = agg[k]
            print(f"  {str(k):<14} {p:>3}/{n:<3} {p/n:6.1%}")

    table("category")
    table("level")
    if any(r["tier"] == 2 for r in rows):
        table("tier")

    if args.target:
        try:
            tg = json.load(open(args.target, encoding="utf-8"))
            print("\n[목표 대비]")
            for t in tg.get("targets", []):
                print(f"  {t['by']}: {t['pass1_hard']:.0%} → {pass1 - t['pass1_hard']:+.1%}")
            g = tg.get("guardrails", {})
            if g.get("blocked_rate_max") is not None:
                print(f"  가드레일 차단률 ≤ {g['blocked_rate_max']:.0%} → 현재 {c['blocked']/total:.1%}")
        except Exception as e:
            print("목표 파일 읽기 실패:", e)

    if args.show_fails:
        print("\n[실패 사유 상위]")
        why = Counter(r["reasons"][0] for r in official_rows if r["verdict"].startswith("fail"))
        for k, v in why.most_common(args.show_fails):
            print(f"  {v:>3}  {k}")

    if args.json:
        json.dump({"official": {"pass1_hard": pass1, "pass1_all": pass1_all, "verdicts": dict(c), "task_count": total},
                   "reference_all_public": {"pass1_hard": ref_pass1, "pass1_all": ref_pass1_all,
                                            "verdicts": dict(ref_c), "task_count": ref_total,
                                            "denominator": ref_denom, "passed": ref_passed},
                   "modes": sorted({r["mode"] for r in rows}), "rows": rows},
                  open(args.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\n저장: {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
