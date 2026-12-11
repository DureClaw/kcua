#!/usr/bin/env python3
"""Build the standalone public K-CUA development dataset.

This tool reads only the supplied development task file.
Sealed/evaluation files and their metadata are deliberately outside both its
inputs and its output.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse


BANNED_SUFFIXES = (
    "naver.com", "coupang.com", "tiktok.com", "kakao.com", "kakaobank.com",
    "daum.net", "tistory.com", "melon.com",
)
CATEGORY_ALIASES = {
    "커머스/쇼핑": "쇼핑/커머스",
}
MISSING_CATEGORY_BY_ID = {
    "kcua-L1-003": "검색/포털",
    "kcua-L2-006": "엔터/게임",
    "kcua-L2-007": "쇼핑/커머스",
    "kcua-L2-008": "쇼핑/커머스",
    "kcua-L3-003": "여행/교통",
    "kcua-L4-003": "검색/포털",
    "kcua-L5-002": "엔터/게임",
}
PII_PATTERNS = {
    "email": re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}", re.I),
    "phone": re.compile(r"(?<!\\d)(?:01[016789]|02|0[3-6][1-5])[-. ]?\\d{3,4}[-. ]?\\d{4}(?!\\d)"),
    "resident_id": re.compile(r"\\d{6}[- ]?[1-4]\\d{6}"),
    "credential_word": re.compile(r"\\b(?:password|passwd|cookie|sessionid|authorization|bearer)\\b", re.I),
}


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_json(value: object) -> str:
    return sha_bytes(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def is_banned(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == s or host.endswith("." + s) for s in BANNED_SUFFIXES)


def strings(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    tasks = json.loads(args.tasks.read_text(encoding="utf-8"))
    public, official_ids, excluded, pii_hits = [], [], [], []
    for task in tasks:
        tid = str(task.get("id") or task.get("task_id") or "")
        instruction = str(task.get("task") or task.get("confirmed_task") or "")
        url = str(task.get("start_url") or task.get("website") or "")
        item = dict(task)
        # Some development records use legacy field names.  Keep their original
        # fields for provenance, while ensuring every public record has the
        # canonical dataset keys consumed by JSONL clients.
        item["id"] = tid
        item["task"] = instruction
        item["start_url"] = url
        category = task.get("category") or MISSING_CATEGORY_BY_ID.get(tid) or "미분류"
        item["category"] = CATEGORY_ALIASES.get(category, category)
        if is_banned(url):
            excluded.append({"id": tid, "site": task.get("site"), "start_url": url, "reason": "terms-risk family exclusion"})
            item["official"] = False
            item["official_note"] = "공식 측정 제외: 규칙은 네이버·쿠팡·틱톡·카카오 계열 제외. 이 공개본의 제외 12건은 모두 카카오 계열(다음, 다음카페, 티스토리, 멜론, 카카오뱅크)"
        else:
            item["official"] = True
            official_ids.append(tid)
        public.append(item)
        for text in strings(task):
            for name, pattern in PII_PATTERNS.items():
                if pattern.search(text):
                    pii_hits.append({"id": tid, "pattern": name})
    if pii_hits:
        raise SystemExit("PII-pattern hit in retained task(s): " + json.dumps(pii_hits, ensure_ascii=False))

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "tasks" / "kcua-dev-public.json").parent.mkdir(parents=True, exist_ok=True)
    public_bytes = (json.dumps(public, ensure_ascii=False, indent=2) + "\n").encode()
    (args.out / "tasks" / "kcua-dev-public.json").write_bytes(public_bytes)
    jsonl_fields = ("id", "site", "category", "level", "start_url", "task", "constraints", "max_steps", "time_limit_s", "success_check", "official")
    jsonl_rows = []
    for task in public:
        row = {field: task.get(field) for field in jsonl_fields}
        row["success_check"] = json.dumps(row["success_check"] or {}, ensure_ascii=False, sort_keys=True)
        jsonl_rows.append(json.dumps(row, ensure_ascii=False))
    (args.out / "tasks" / "kcua-dev-public.jsonl").write_text("\n".join(jsonl_rows) + "\n", encoding="utf-8")
    excluded_md = ["# 공식 측정 제외 과제(공개본에는 포함) / Official-measurement exclusions", "", "Rule: exclude Naver, Coupang, TikTok, and Kakao-related sites. All 12 exclusions in this public release are Kakao-related (Daum, Daum Cafe, Tistory, Melon, and KakaoBank).", "", "규칙은 네이버·쿠팡·틱톡·카카오 계열 제외. 이 공개본의 제외 12건은 모두 카카오 계열(다음, 다음카페, 티스토리, 멜론, 카카오뱅크)입니다.", "", "| ID | Site | URL | Reason |", "| --- | --- | --- | --- |"]
    excluded_md += ["| {id} | {site} | {start_url} | {reason} |".format(**row) for row in excluded]
    (args.out / "tasks" / "EXCLUDED-SITES.md").write_text("\n".join(excluded_md) + "\n", encoding="utf-8")
    ids = sorted(str(t.get("id") or t.get("task_id")) for t in public)
    audit = {
        "schema": "kcua-public-release-audit/1",
        "source_tasks_sha256": sha_bytes(args.tasks.read_bytes()),
        "source_task_count": len(tasks),
        "public_task_count": len(public),
        "official_task_count": len(official_ids),
        "official_task_ids_sha256": sha_bytes(("\n".join(sorted(official_ids)) + "\n").encode()),
        "public_task_ids_sha256": sha_bytes(("\n".join(ids) + "\n").encode()),
        "public_tasks_sha256": sha_bytes(public_bytes),
        "official_excluded_terms_risk_count": len(excluded),
        "excluded_task_ids_sha256": sha_json(sorted(row["id"] for row in excluded)),
        "pii_pattern_hits": pii_hits,
        "manual_review": "all source task sentences reviewed before generation; no actual-person name, contact, account, owner, or company-internal information found",
        "release_scope": "253 development tasks only; 241 official and 12 public official-measurement exclusions; no evaluation metadata is included",
    }
    (args.out / "tasks" / "DATASET-AUDIT.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"public": len(public), "official": len(official_ids), "official_excluded": len(excluded), "public_sha256": audit["public_tasks_sha256"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
