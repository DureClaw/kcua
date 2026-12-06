---
language:
- ko
license: cc-by-4.0
task_categories:
- question-answering
tags:
- browser-agent
- computer-use
- korean
- benchmark
pretty_name: K-CUA (draft)
size_categories:
- n<1K
---

# K-CUA — Korean Computer-Use Agent Benchmark

Repository: <https://github.com/DureClaw/kcua>  
Hugging Face dataset: <https://huggingface.co/datasets/DureClaw/kcua> (prepared; upload follows creation of the DureClaw organization)

K-CUA measures browser agents on Korean websites with read-only information tasks. A task starts at a live public website and asks the agent to find, compare, or report information. Login, purchases, reservations, applications, CAPTCHA bypass, and browser fingerprint evasion are prohibited.

This release contains 241 development tasks (`tasks/kcua-dev-public.json`). It starts from a 253-task site-checked development candidate and removes 12 tasks in the Naver, Coupang, TikTok, and Kakao-related site families selected by the owner. Its audit records that the sealed list was not read and that the precomputed source metadata reports zero sealed-ID overlap. It contains no screenshots, raw traces, browser profiles, cookies, credentials, or task answers. Live websites change; a run must timestamp its execution and must not treat a failed site as a model failure without reporting access conditions.

## What is scored

The primary metric is HARD pass@1:

`pass / (all tasks - blocked - unreadable)`

A pass requires all of: autonomous `answer` termination, the task's minimum number of actions, completion within the time limit, an answer of at least 20 characters without refusal text, every required field, and grounding in final-screen text. `answer_guess`, timeouts, repeats, and ungrounded answers do not pass. `blocked` and `unreadable` are excluded from the denominator but reported separately.

Run the local scoring code against a compatible harness output:

```bash
python3 scoring/score.py --tasks tasks/kcua-dev-public.json --runs /path/to/run
```

`scripts/run-example.sh` is a non-executing command template for the WebClaw/Online-Mind2Web harness. It does not provide credentials, does not invoke any API, and uses a fresh logged-out browser profile when eventually run.

## Data and licences

Task wording and schemas are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (see `DATA-LICENSE.md`). Code is released under Apache-2.0 (see `LICENSE`). Website pages, logos, screenshots, and text remain owned by their respective sites. This package deliberately excludes screenshots and captured page/traces; a future release should include only task metadata, scorer code, aggregate results, and reproducibility manifests.

The sealed evaluation files are excluded and retained for private scoring. To submit a system, use `SUBMISSION.md`: provide a container or immutable revision plus a public development run; an authorized maintainer runs the sealed score and reports the aggregate. Do not request or infer sealed task IDs, answers, screenshots, or traces.

## Citation

Use the following citation:

```bibtex
@misc{kcua2026,
  title  = {K-CUA: Korean Computer-Use Agent Benchmark},
  author = {K-CUA contributors},
  year   = {2026},
  howpublished = {\url{https://github.com/DureClaw/kcua}}
}
```

---

# K-CUA — 한국 웹 컴퓨터 사용 에이전트 벤치마크

K-CUA는 한국 사이트에서 브라우저 에이전트가 읽기 전용 정보 찾기·비교·보고 과제를 얼마나 제대로 하는지 잽니다. 로그인, 결제, 예약, 지원 확정, CAPTCHA 우회, 브라우저 지문 위장은 금지합니다.

공개본에는 개발 과제 241건이 있습니다. 사이트 확인을 통과한 253건에서 네이버·쿠팡·틱톡·카카오 계열 12건을 뺐습니다. 봉인·평가 세트는 비공개 채점 전용이며, 그 목록·정답·스크린샷·원시 실행 기록·브라우저 프로필·쿠키·자격 정보는 넣지 않았습니다.

## 포함물

- `tasks/kcua-dev-public.json`: 공개 개발 과제 241건
- `tasks/DATASET-AUDIT.json`: 개인정보 검사·해시·봉인 분리 근거
- `tasks/EXCLUDED-SITES.md`: 약관 주의 계열로 제외한 12건
- `scoring/score.py`: HARD 채점기
- `scripts/run-example.sh`: 실행 명령 템플릿
- `results/RESULTS.md`: 공개 가능한 집계 결과의 초안

봉인 점수 제출은 `SUBMISSION.md`를 따릅니다. Hugging Face 데이터셋 경로는 `https://huggingface.co/datasets/DureClaw/kcua`이며, DureClaw 조직 생성 뒤 데이터 파일만 올립니다.

## 인용·재현 주의

같은 과제, 같은 브라우저 손, 같은 HARD 채점으로만 모델을 비교합니다. 실사이트는 시시각각 바뀌므로 실행 시각·브라우저 모드·차단률·제외 수를 함께 기록합니다.
