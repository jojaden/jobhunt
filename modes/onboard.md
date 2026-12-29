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

### 2. Draft, then confirm once

Write what the document says; leave out what it doesn't say.

| File | From the resume |
|---|---|
| `profile/profile.yaml` | name, job title (`role`), email, phone, education |
| `experience/project_index.yaml` | one entry per project: period, role, numbers, `evidence` naming the document. All start as `needs_check` |
| `profile/targets.yaml` | `gates.stack_languages` (languages used at work), years of experience, a guess at the target roles |

Show the draft as one short Korean summary: 연차, 쓰는 언어, 프로젝트마다 한 줄(수치 포함). Ask which lines are wrong, using the four replies in `_shared.md` "Facts and evidence". Entries the user confirms become `confirmed`; the rest stay `needs_check`.

### 3. Ask only what a resume can't say

Four questions, in one round (the host's choice UI if it has one, otherwise plain text). Put the guess from step 2 first where there is one.

1. 목표 역할 1–3개와 우선순위
2. 연봉 하한 (세전). "정하지 않음" is a valid answer: leave `compensation.floor` out
3. 근무지: 되는 곳, 안 되는 곳, 재택
4. 제외할 것: 영어 필수, SI·파견·상주, 안 써 본 언어를 꼭 요구하는 공고

Write `targets.yaml` using the key structure of `targets.example.yaml`, never its values. Always write a `scoring` block of the user's own: `prefer_work` from the target roles, and `avoid_work` and `signals` empty (`{}`) until step 6. Without the block, `score` falls back to the example person's preferences.

### 4. Build the brief

`brief.md`: targets plus 3–8 key achievements, only from `confirmed` entries. Show it and get confirmation.

### 5. Fit the search conditions

Build `data/search/sources.yaml` from the structure of `sources.example.yaml`. Its values fit a backend developer with four years, so go through each one:

- `title_filter`: `positive` from the target roles, Korean and English spellings. Remove from `negative` anything the user is looking for (the example excludes 프론트엔드, 인턴, 신입, Junior and QA).
- `career_filter` and `location_filter`: the same years and places as `targets.yaml`. Collection reads only this file, so whenever one changes, change the other.
- `boards`: keywords for the target roles. The Wanted and Remember job codes in the example are backend codes. For any other role look the codes up on the site and confirm that a dry run returns postings of that role; a board whose codes you can't confirm gets `enabled: false`, and you tell the user which one and why.
- `companies`: start with an empty list; drop the fictional ones. Offer `jobhunt discover` later (`modes/scan.md` step 0).

Run `jobhunt scan --dry-run`, show the count and a few titles, and adjust the filters if they look wrong for the user.

### 6. First results, then calibrate

Run `jobhunt status` (everything should be 완료), then offer the first scan (`modes/scan.md`). After it, go over 3–5 postings together and ask whether each verdict feels right. This is the time to ask what was left out of step 3, a little at a time:

- why they are leaving and the environment they want (their own words, verbatim, into `narrative.exit_story`)
- work they want less of (`avoid_work`), bonus and penalty signals, priority companies
- desired salary range, company size

## Changing conditions later

For "내 조건 바꿀래" or "목표 역할 추가": change `targets.yaml` (keep the old value, per `_shared.md` "Getting sharper"), then carry the change through the files built from it: `brief.md` (step 4), and `sources.yaml` (step 5) when the role, years or place changed. Done when `jobhunt status` shows every item 완료 and the user has seen the new brief.

## Keep learning

- Apply the user's corrections after evaluation or screening right away, per `_shared.md` "Getting sharper".
- Once a month, or once 3+ application results have come in, offer to check whether `targets.yaml` and `brief.md` still match recent judgments.
