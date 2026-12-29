# Resume guide: detailed

Step-by-step writing guidance: a project block with fixed parts, and a target for each part. `modes/tailor.md` holds the rules on facts, numbers and checks.

## Whole document

- A 15-second scan document. Page 1 must show the summary, skills, and the start of the lead project.
- 3–4 projects, 5 at most, picked with the table in `modes/tailor.md` step 1. The rest drop to one OTHER line.
- With company experience, the EXPERIENCE timeline runs without a long blank stretch (up to 3–4 lines per year). Without it, side, school or open-source projects lead.
- Tech stack: what overlaps with the posting, up to 8–12 items. Someone who has used fewer lists fewer.

## Project block

```
[번호] 임팩트가 보이는 제목 (가능하면 숫자: "주문 API p99 820ms → 240ms : …")
기간 · 역할(단독/주도/원인 분석·구현) · 기술 칩
요약 바    맡은 범위: 무엇을 누구와 나눠 어디까지 맡았나 1~2줄 (문제와 결과는 아래 칸에서)
문제       상황 + 왜 중요한지(사용자·서비스·팀에 준 영향) 2~3줄
원인 규명  어떻게 찾았나 (로그, 재현, 코드 추적, 측정, 사용자 관찰, 데이터 비교) 1~2줄
선택지     실제로 견준 안만, 3개까지. 안마다 **장점** · **단점**을 같은 말로 적고, 채택안에는 단점을 어떻게 다뤘는지 **보완**까지 (자료에 없으면 묻고, 모르면 뺌)
실행       불릿 1~4개. 위 칸에서 말하지 않은 것만. 행동 동사 + 구체 기법
결과       KPI 1~3개 (큰 숫자 + 설명). 숫자가 없으면 달라진 점을 짧은 말로 같은 칸에 ("수동 확인 → 없음")
↳ 관련 글  1~2개
```

- Write each part from the material. A part the material says nothing about, or that would repeat the part before it, is left out, not filled. All projects keep the same parts in the same order, so leave such a part out of every project. 선택지 and 결과 are the exception and always stay: with nothing else weighed, 선택지 holds only the adopted option, and a project with no change to show goes to OTHER.
- Interviewers look at "why that choice" more than execution. The options row matters most.
- Keep each paragraph within 3 lines and each bullet within one and a half; split a 5–7 line project paragraph.

In yaml, the parts are rows with these labels:

```yaml
rows:
  - { label: 문제, text: "…" }
  - { label: 원인 규명, text: "…" }
  - label: 선택지
    options:
      - { title: "① DB 읽기 복제본 추가", adopted: false, body: "**장점** … **단점** …" }
      - { title: "② 조회 묶기 + 캐시 키 분산", adopted: true, body: "**장점** … **단점** … **보완** …" }
  - { label: 실행, bullets: ["…", "…"] }
  - { label: 결과, kpis: [{ value: "820ms → 240ms", label: "주문 API p99" }] }
```

## Numbers

- Look in four directions: scale, rate of change, frequency, savings (첫 화면 4.1초 → 1.6초, 수동 확인 4시간 → 20분).

## Speaking the company's language

Rewrite the same experience for each target.
- Infra/platform orgs: scale (servers, traffic, data volume), systems integrated, that field's domain terms
- Service companies: results users felt (response time, incidents, conversion), correct data under load
- Frontend and mobile: screen speed, crashes, accessibility, how design and API changes were absorbed
- Data: correctness and freshness of the numbers, cost, who uses them
- QA: what escaped before and what is caught now, how the scope was chosen
- A tailored version copies the base, unifies terms to the posting's, moves relevant experience up, and deletes unrelated lines.

## Before the reader check

- [ ] Summary, skills, lead project on page 1
- [ ] Every result names its cause, with before and after where a number exists
- [ ] Tech stack overlaps the posting
- [ ] 15-second scan test: what stays in memory?
