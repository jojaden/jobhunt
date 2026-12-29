# Mode: onboard — first-time setup and personalization

Fill a new user's `data/` from their resume, and afterwards keep the personalization files from going empty. Read `modes/_shared.md` first.

## Session-start check

Run `jobhunt status`. It reports each personalization file as 완료 / 예시 그대로 / 덜 채움 / 없음 and prints the next thing to do.

- Everything 완료: say nothing and go on with the request.
- Nothing filled yet: run "First setup" below.
- Some items left: name them in one line, then do only the step below that writes that file. When the user is starting scan or evaluate and 목표·조건 or 선별 요약 is not 완료, ask first: "선별 기준이 아직 예시라 점수가 내 기준이 아닙니다. 먼저 채울까요?"

`data/applications/tracker.md` is not part of the check; create an empty table when it is first needed (format in `modes/track.md`).

## First setup

The user hands over one document and corrects a draft; they never fill in yaml themselves. Files feed each other in this order, so keep it: experience → targets → brief → search conditions.

### 1. Take the resume

Ask for one thing: "가지고 있는 이력서나 경력을 적은 글을 주세요. PDF·Word 파일 경로, 붙여 넣은 글, 어느 것이든 됩니다."

- Read the file with the host's own reader. If it can't open the file or finds no text in it (a scan), ask the user to paste the text.
- No resume: ask for it directly, with the "Nothing to read" questions in `modes/tailor.md` step 1.
- Git logs, GitLab, a blog and API keys are not asked for here. Mention in one line that they can be added later and make the evidence stronger.

### Developer roles only

Judge this as soon as you know the target role, from what the user says or from the resume, before drafting or asking anything else. The tool covers developer roles: server, web, mobile, data, ML, DevOps·SRE, security, embedded, game, QA and engineering management. For design, planning/PM, marketing, sales, HR or any other role, say so and stop, writing no file:

> "이 도구는 개발 직군 채용을 기준으로 만들어져 있어 {직군}은 지원 범위 밖입니다. 공고 수집과 점수가 맞지 않아 설정을 여기서 멈춥니다. 개발 직무로 옮기려는 거라면 알려 주세요."

A non-developer resume with a developer target (a career change) goes on as 신입.

### Career level

Decide it from the resume, and show it in the draft of step 2 for the user to correct. It picks the questions of step 3 and the values of step 5.

| Level | Meaning |
|---|---|
| 신입 | no full-time developer job yet; internships, bootcamp, school and side projects do not count as one |
| 경력 | full-time developer experience |
| 시니어 | 8 years or more, or has led a team. Everything said for 경력 applies too |

### 2. Draft, then confirm once

Write what the document says; leave out what it doesn't say.

| File | From the resume |
|---|---|
| `profile/profile.yaml` | name, job title (`role`), email, phone, education |
| `experience/project_index.yaml` | one entry per project: period, role, numbers, `evidence` naming the document. All start as `needs_check` |
| `profile/targets.yaml` | `gates.stack_languages` (languages used at work; 신입: leave it and `gates.stack` out, so no posting is excluded for its language), a guess at the target roles (confirmed by question 1 of step 3), each with `level` (career level and years) |

Education keeps the graduation date or expected date as the resume states it.

Show the draft as one short Korean summary: 신입·경력 여부와 연차, 쓰는 언어, 졸업(예정) 시점(신입), 프로젝트마다 한 줄(수치 포함). Ask which lines are wrong, using the four replies in `_shared.md` "Facts and evidence". Entries the user confirms become `confirmed`; the rest stay `needs_check`.

### 3. Ask only what a resume can't say

Four questions, in one round (the host's choice UI if it has one, otherwise plain text), worded for the user's level. Put the guess from step 2 first where there is one.

| | 신입 | 경력 | 시니어 adds |
|---|---|---|---|
| 1 | 어떤 직무를 찾나요? 1–3개를 우선순위대로 | same | 팀장·매니저 자리를 원하나요, 직접 개발하는 자리를 원하나요? |
| 2 | 일할 수 있는 지역, 안 되는 지역, 재택 선호 | same | |
| 3 | 빼고 싶은 공고: 영어 필수, SI·파견·고객사 상주 | the same, plus 써 본 적 없는 언어를 꼭 요구하는 공고 | |
| 4 | 정규직만 볼까요, 채용전환형 인턴·계약직도 볼까요? | 연봉 하한(세전)이 있나요? "정하지 않음"도 됩니다 | |

- Add to question 4 "병역특례(산업기능요원·전문연구요원) 자리를 찾나요?" only when the resume says military service is not finished or mentions these programmes. Never guess it from a name, age or gender. A yes goes into `brief.md` so that screening looks for them; it excludes nothing.
- 신입: ask about salary only if they raise it. Ask the graduation date only when the resume shows study in progress without one.
- "정하지 않음" for the salary floor: leave `compensation.floor` out.

Write `targets.yaml` using the key structure of `targets.example.yaml`, never its values; leave out a key you have no answer for.

- `gates.years`: the range of required years in postings the user would apply to. 신입: `{ min: 0, max: 1 }`. 경력: from about two years below their own to four above (4년차 `{ min: 2, max: 8 }`). 시니어: from about four below to eight above (12년차 `{ min: 8, max: 20 }`). A posting fails it only when its required range lies wholly outside; "N년 이상" has no upper end.
- `gates.employment`: the excluded types. A 신입 who wants 정규직 only adds `계약직` and `인턴`. One who also takes 채용전환형 internships writes `채용전환 없는 인턴` in place of `인턴`.
- Always write a `scoring` block of the user's own: `prefer_work` from the target roles, and `avoid_work` and `signals` empty (`{}`) until step 6. A 시니어 answer to the management question goes in now: managing → a `prefer_work` key for team-lead work, hands-on → an `avoid_work` key for mainly people management; either → neither. Without the block, `score` falls back to the example person's preferences.

### 4. Build the brief

`brief.md`: targets plus 3–8 key achievements, only from `confirmed` entries. Show it and get confirmation.

### 5. Fit the search conditions

Build `data/search/sources.yaml` from the structure of `sources.example.yaml`. Its values fit a backend developer with four years, so for a new file go through each one. In a user's existing file, edit only what their change touches (a new role adds its keywords) and keep the rest, `companies` included: the replacements and empty lists below are for a new file.

- `title_filter`: postings often name two roles or both levels in one title ("프론트엔드/백엔드 개발자", "신입/경력"), so a word that would hit such a title goes under `negative_unless`, not `negative`.
  - `positive`: the target roles, Korean and English spellings.
  - `negative`: words that exclude whatever else the title says (`QA` unless it is their role).
  - `negative_unless`: each entry drops a title holding one of `words` only when none of `unless` is there. For other developer roles, `words` are the roles they don't want and `unless` only words naming their own role, nothing as broad as Software Engineer or 개발자. For level: 경력·시니어 `{ words: [신입, Junior], unless: [경력, 시니어, Senior, 년차, 년 이상] }`; 신입 `{ words: [시니어, Senior, 팀장, Staff, Principal, "word:Lead", 테크 리드, 2년 이상, 3년 이상, 4년 이상, 5년 이상, 6년 이상, 7년 이상, 8년 이상, 9년 이상, 10년 이상], unless: [신입, 주니어, Junior] }` (`word:` matches a whole word only). For interns, the example's `인턴` entry stays only for a user who excludes every internship. Remove it for a user who takes any, 채용전환형 ones only included: a title such as "프론트엔드 인턴" may not say which kind it is, so the `채용전환 없는 인턴` gate judges the body. The `unless` of an entry that stays names the user's level, so that "(인턴/신입/경력)" stays: 경력 `[경력, 년 이상, 시니어, Senior]`; 신입 `[신입]`.
- `career_filter` and `location_filter`: the same years and places as `targets.yaml`. Collection reads only this file, so whenever one changes, change the other. `exclude_if_max_below` is `years.min`, `exclude_if_min_at_least` is `years.max` + 1 or more; 신입 takes `{ exclude_if_min_at_least: 2 }` and no `exclude_if_max_below`.
- `boards`: keywords for the target roles, then by level:
  - `saramin.career` and `jobkorea.career`: `신입` for 신입, `경력` for 경력·시니어, `전체` for someone under a year who wants both.
  - `wanted.years`: the user's years, 0 for 신입.
  - `max_pages` (saramin, jobkorea, jumpit per keyword; wanted for its one list): raise it when a board's first pages are too few for the user's keywords or codes, usually a 신입, a wide keyword or `job_ids: []` (`references/sources.md`).
  - `wanted.job_ids`: the codes of the target roles. `jobhunt discover jobs` prints every developer job with its code; pick them yourself, so the user looks nothing up. When any target role has no code of its own (game, security, data analysis), even beside a role that has one, set `job_ids: []`: it searches the whole developer group and `title_filter.positive` keeps the roles; write the empty list, since leaving the key out searches backend codes. Keep `job_group_id: 518`, the developer group. When the command fails, set `wanted` to `enabled: false` and tell the user.
  - `remember.job_category_ids`: the codes of the target roles, listed in `references/sources.md`. A role with no code there drops the key and gets `keywords` instead.
  - Confirm with a dry run that each board returns postings of the target role; a board that cannot be set gets `enabled: false`, and you tell the user which one and why. A refused or rate-limited request (403, 429) is not a setting problem: leave that board as it is and tell the user.
- `companies`: start with an empty list; drop the fictional ones. Offer `jobhunt discover` later (`modes/scan.md` step 0).

Run `jobhunt scan --dry-run`, show the count and a few titles, and adjust the filters if they look wrong for the user. After loosening an existing `title_filter` (a word moved to `negative_unless`, a new `positive` word), postings skipped by title stay recorded and do not come back by themselves. Run `jobhunt scan --recheck --dry-run` and show the user the list, which also holds other postings never judged (seeded ones, for one); it is empty when nothing was skipped. Then run `jobhunt scan --recheck`; the next `jobhunt scan` fetches the open ones.

### 6. First results, then calibrate

Run `jobhunt status` (everything should be 완료), then offer the first scan (`modes/scan.md`). After it, go over 3–5 postings together and ask whether each verdict feels right. This is the time to ask what was left out of step 3, a little at a time:

- why they are leaving and the environment they want (their own words, verbatim, into `narrative.exit_story`)
- work they want less of (`avoid_work`), bonus and penalty signals, priority companies
- desired salary range, company size

## Changing conditions later

For "내 조건 바꿀래", "수집 조건 맞춰줘" or "목표 역할 추가": change `targets.yaml` (keep the old value, per `_shared.md` "Getting sharper"), then carry the change through the files built from it: `brief.md` (step 4), and `sources.yaml` (step 5) when the role, years (and with them the career level) or place changed, or the request is about which postings collection keeps or drops. Done when `jobhunt status` shows every item 완료 and the user has seen the new brief.

## Keep learning

- Apply the user's corrections after evaluation or screening right away, per `_shared.md` "Getting sharper".
- Once a month, or once 3+ application results have come in, offer to check whether `targets.yaml` and `brief.md` still match recent judgments.
