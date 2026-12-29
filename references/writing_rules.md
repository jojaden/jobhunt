# Sentence rules

For resumes and cover letters. `jobhunt check` and `jobhunt cover-check` catch what a pattern can catch, from the lists in `style_rules.yaml` (banned words, translationese, symbols, in-house names, glosses in parentheses). Those lists live only there; each entry carries its replacement hint. This page holds what needs a reader.

**The test for any sentence:** would the user say it this way, aloud, to an interviewer?

## Tone

| Where | Tone | Example |
|---|---|---|
| SUMMARY first paragraph, cover letters | `~합니다` | "주문·정산 서버 개발을 담당하고 있습니다." |
| SUMMARY bullets, project text, OTHER | clipped (noun endings, `~함`) | "이미지를 화면 크기에 맞춰 내려 첫 화면 4.1초 → 1.6초" |

- Say what was done and what came of it. A line that ends on 참여, 노력 or 기여 has not said it yet.
- Within a project each fact appears once: the title, the summary box and the rows share the story out. The title may name the result and the choice that the rows then explain.
- One modifier per phrase. Vary the length and shape of bullets, and the length of lists, instead of a steady three.
- `→` is for a figure before and after, a version or library replaced, or a state before and after in `kpis` ("수동 확인 → 없음"); describe flow and sequence in words.

## Readers outside the company

Rewrite a name that means something only in-house (function, type, field, service, module) as what the thing does. A client's name stays out unless the user decides otherwise. A count needs to say what is counted ("모듈 17개" alone tells an outsider nothing).

| Before | After |
|---|---|
| `CouponSheetV2` 렌더링 횟수를 줄임 | 쿠폰 선택 화면이 다시 그려지는 횟수를 줄임 |
| dw_sales_v3 적재를 moa로 옮김 | 매출 집계 테이블 적재를 사내 작업 관리 도구로 옮김 |

Public names (`react-query`, Airflow, GitHub) and the precise terms of the user's field stay (hydration, 트랜잭션 격리 수준, 회귀 테스트). The check can't see lowercase names like `moa`; look for them while reading.

## Handling what the check reports

An error is fixed, except when it hits a proper noun or an exact term (an award, a department, a metric's name): leave the word as it is and tell the user which error remains and why. A warning is a question: keep the word when it is the exact term, change it when a plainer one says the same. Parentheses stay when they add meaning (`결제 모듈(PG사 SDK)`), and go when they repeat the Korean in English (`점검 시간(maintenance window)`).

Show the user each reworded sentence before and after:

```
[projects[0].rows[1].bullets[0]] 상투어 '안정성 확보'
  전: 앱 실행 안정성 확보
  후: 앱을 켤 때 멈추던 기기 3종에서 정상 실행
```

A pattern that flags a correct sentence, or misses a cliché, is changed in `style_rules.yaml` (in a clone of the repository, with a sentence for each side in `tests/test_style_rules.py`).
