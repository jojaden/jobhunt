# Resume guide: goal

How to reach the goal in `modes/tailor.md`. You choose the structure, depth and order of each project from the posting. No part, line count or label is required.

## What makes a project answer

- **Responsibility.** The scope this person owned and what depended on it. `role: 주도` alone does not say it; a sentence does.
- **Decision.** The judgment they made and the constraint that forced it. This is where a resume tells one engineer from another, so it earns the most space. A rejected alternative, the hunt for a cause, or profiling detail goes in only when it shows judgment this company needs. Work any engineer would have done the same way can go.
- **Change.** What became different for the people who use, run or depend on it.

The three look different by field, and none of them needs a number or a company:

| Material | Responsibility | Decision | Change |
|---|---|---|---|
| Newcomer, team project | 4명 중 화면 전체와 배포 | 전역 상태를 걷어 내고 주소에 검색 조건을 담음. 링크를 공유하면 조건이 사라진다는 말 때문 | 공유한 링크가 같은 결과를 엶 |
| QA | 결제 회귀 테스트의 범위와 도구 | 모든 화면 대신 환불까지 이어지는 흐름 6개만 자동화. 화면은 매주 바뀌어 유지하기 어려움 | 배포 전날 하던 수동 확인이 없어짐 |

Say why the problem mattered when it isn't obvious. For a side or school project, say why it was built and who used it, even if that was only the team. Failed or stopped work counts when the judgment in it was sound and is told honestly.

## Choosing what goes in

- For each line, name what in the posting it answers. If nothing, it goes, however true or impressive.
- Give depth to the projects that answer the posting best and keep the rest short. One project told through beats several listed.
- The same project reads differently for different teams. A platform team looks for scale, failure and operation; a product team for the user's problem and what the fix did for it; a data team for whether the numbers can be trusted and who decides with them. Choose which decision leads, not just which words.
- Page 1 should make the case alone: a SUMMARY that opens with the strongest match, SKILLS the posting asks for or the projects show, and the start of the lead project.

The yaml's row types (`text`, `bullets`, `options`, `kpis`, `group`) are shapes to pick from, and labels are free text. `examples/example.yaml` tells two projects in two different shapes.

## Where this comes from (checked 2026-12-28)

What Korean companies publicly ask for, summarized:

- Toss asks for impact over lists of experience, in a free format, and tells applicants to follow the advice in each posting ([joining guide](https://toss.im/career/joining-guide)). Its postings vary by role: finding problems and digging to the cause for [SRE](https://toss.im/career/job-detail?job_id=7984081003), the few projects with the largest contribution told in depth for [productivity](https://toss.im/career/job-detail?job_id=6288478003). Interviews dig into the resume ([server chapter FAQ](https://toss.im/career/article/toss-serverchapter-faq10)).
- [PFCT](https://www.wanted.co.kr/wd/388360) screens for problems the applicant defined and led, causes pursued to the end, and grounds for technical choices.
- People who have hired advise dropping whatever does not help win the interview, and stating one's own part in shared work ([wonny.space](https://wonny.space/writing/work/engineer-resume), 2020); experience far from the company's work counts against you ([Woowahan](https://techblog.woowahan.com/2531/), 2017).

None of them prescribes fixed sections or line counts.
