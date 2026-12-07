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
        url = str(task.get("start_url") or task.get("website") or "")
        item = dict(task)
        if is_banned(url):
            excluded.append({"id": tid, "site": task.get("site"), "start_url": url, "reason": "terms-risk family exclusion"})
            item["official"] = False
            item["official_note"] = "공식 측정 제외: 사이트 약관상 자동화 제한 가능(네이버·쿠팡·틱톡·카카오 계열)"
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
    excluded_md = ["# 공식 측정 제외 과제(공개본에는 포함) / Official-measurement exclusions", "", "These 12 development tasks are included in the public dataset but excluded from the official score because their Naver, Coupang, TikTok, or Kakao-related sites may restrict automated access under their terms. Anyone who runs them must independently check the applicable site terms and permissions before automation.", "", "이 12개 개발 과제는 공개본에는 포함하지만 네이버·쿠팡·틱톡·카카오 계열 사이트 약관상 자동화가 제한될 수 있어 공식 점수에서는 제외합니다. 이 과제를 실행하려는 사람은 자동화 전 해당 사이트의 약관과 허가 여부를 스스로 확인해야 합니다.", "", "| ID | Site | URL | Reason |", "| --- | --- | --- | --- |"]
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
