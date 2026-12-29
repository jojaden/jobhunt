# Resume guide: goal

How to reach the goal in `modes/tailor.md`: after this resume, the reader wants to meet the person. You choose the projects, the order and which decision leads. The projects of one resume share one layout, so the reader learns it once and can compare.

## What makes a project answer

- **Responsibility.** The scope this person owned and what depended on it. `role: 주도` alone does not say it; a sentence does.
- **Decision.** The judgment they made, against what, and what it cost. This is where a resume tells one engineer from another and what an interviewer wants to talk about, so it earns the most space. Work any engineer would have done the same way can go.
- **Change.** What became different for the people who use, run or depend on it.

The three look different by field, and none of them needs a number or a company:

| Material | Responsibility | Decision | Change |
|---|---|---|---|
| Newcomer, team project | 4명 중 화면 전체와 배포 | 전역 상태를 걷어 내고 주소에 검색 조건을 담음. 링크를 공유하면 조건이 사라진다는 말 때문 | 공유한 링크가 같은 결과를 엶 |
| QA | 결제 회귀 테스트의 범위와 도구 | 모든 화면 대신 환불까지 이어지는 흐름 6개만 자동화. 화면은 매주 바뀌어 유지하기 어려움 | 배포 전날 하던 수동 확인이 없어짐 |

Say why the problem mattered when it isn't obvious. For a side or school project, say why it was built and who used it, even if that was only the team. Failed or stopped work counts when the judgment in it was sound and is told honestly.

## One layout for every project

The reader learns the layout once and then compares projects, so choose it once per resume: the same rows, order and labels in every project. One that works:

| The reader asks | Where it is answered |
|---|---|
| What is this about? | Title: the change, then the choice behind it ("주문 API p99 820ms → 240ms : 서버를 늘리는 대신 쿼리 수를 줄임") |
| Why did it matter, and what was theirs? | Summary box |
| Did it work? | `kpis`, right under the box: the real changes, one to three, in words when there is no number ("수동 확인 → 없음") |
| Would I have chosen that? | `options`: each choice with **장점** and **단점**, the adopted one also with **보완**, how its cost was handled |
| How did they do it? | `bullets`: what the rows above have not said, even if that is one line |

The result and the trade-off are what make the reader want to meet the person, so those two rows stay in every project. When the material is thin, ask first, then:

- **Nothing else was weighed:** the row holds the adopted option alone. Leaving things as they are, the quick fix, or a version tried first and replaced are choices too, when they were really on the table; a rival made up for the page is not.
- **The strength or cost isn't written down:** what follows from the option itself (fewer files to change, one more service to run) can be written, and the user is shown it. What depends on what happened there, **보완** included, needs the material: ask, and leave it out if nobody knows.
- **No change to show:** the project becomes an OTHER line. A team's result counts when its label says so.

## Choosing what goes in

- Which projects: the table in `modes/tailor.md` step 1. One project told through beats several listed.
- For each line, name what in the posting it answers. If nothing, it goes, however true or impressive.
- The same project reads differently for different teams. A platform team looks for scale, failure and operation; a product team for the user's problem and what the fix did for it; a data team for whether the numbers can be trusted and who decides with them. Choose which decision leads, not just which words.
- Page 1 should make the case alone: a SUMMARY that opens with the strongest match and follows the project order, SKILLS the posting asks for or the projects show, and the lead project down to its result.

The yaml's row types (`text`, `bullets`, `options`, `kpis`, `group`) are shapes to pick from, and labels are free text. `examples/example.yaml` shows two different projects in one layout.

## Where this comes from (checked 2026-12-28)

What Korean companies publicly ask for, summarized:

- **Toss.** Most of some 50 postings read carry resume advice, and it keeps asking for the same things: which problem it was and why it mattered, under what constraints, which role the person had and what they judged, and what changed; and the person's own design and work told apart from the team's result. The purpose of the work counts for more than the tools, and a few projects with a large contribution for more than many. The format is free, and the [joining guide](https://toss.im/career/joining-guide) says to follow each posting's advice, since emphasis shifts by role. The two postings linked here, [SRE](https://toss.im/career/job-detail?job_id=7984081003) and [productivity](https://toss.im/career/job-detail?job_id=6288478003), and the [interview FAQ](https://toss.im/career/article/toss-serverchapter-faq10) are all server roles, and postings close; for another field, go by the posting in hand.
- [PFCT](https://www.wanted.co.kr/wd/388360) screens for problems the applicant defined and led, causes pursued to the end, and grounds for technical choices.
- People who have hired advise dropping whatever does not help win the interview, and stating one's own part in shared work ([wonny.space](https://wonny.space/writing/work/engineer-resume), 2020); experience far from the company's work counts against you ([Woowahan](https://techblog.woowahan.com/2531/), 2017).

None of them prescribes fixed sections or line counts. The shared layout above is this guide's own choice, made so a resume can be scanned.
