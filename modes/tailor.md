# Mode: tailor — resume tailored to a posting

**Goal:** someone at the hiring company who reads only this resume can tell, for every project, what this person was responsible for, what they decided and why, and what changed, finds no line this company would not care about, and wants to meet them.

Read `modes/_shared.md` first. The resume is a yaml file that `jobhunt render` builds into a PDF. To revise or rebuild an existing resume, start at step 4 with the parts the request touches.

## What always holds

When rules disagree, the higher one wins: this list → the user's requests for this posting → `data/preferences/standing.md` → the posting's own resume advice ("이력서 작성 추천사항") → the writing guide (step 4). The posting's advice decides emphasis and order and never adds a fact; where the user asked for something else, the user's request wins and you tell them about the clash.

**No posting** (a base resume): the target role stands in for it, here and in the writing guide. Its measure is what postings for that role commonly ask for, and the reader check gets the role instead of a posting.

- **Facts only.** Every line stands on the user's material (`_shared.md` "Facts and evidence"). A sentence about what happened that is filled in by inference starts with `[확인 필요]`. Once the user confirms it, remove the tag and write the fact to `data/experience/facts.md`; if it is wrong, fix or drop it.
- **Own part, told apart from the team's.** For shared work, say what the team did and which part was this person's; solo work says it was solo. The verb claims no more than the evidence shows: 설계, 주도, 구현 and 참여 are different claims. Titles and the SUMMARY lead are held to the project text below them: one phone checked is not "모든 기기", one project is not "해 왔습니다", 3 cases left is not "없앰".
- **Results as they are.** A number comes with its before and the change that produced it, and only when confirmed; a figure from real use beats one from the user's own test. When there is no number, say what can be seen or done now that could not before. Never press the user for an estimate. The result answers the problem the project opens with: if the material does not say how that turned out, ask; still unknown, open with something it does answer, and give the open problem as the reason for the choice, never as solved. Resumes for different companies may tell different parts, but the same result keeps the same causes.
- **Lessons learned** appear only when the material holds a confirmed one and the posting asks for it or it shapes the story.
- **Nothing internal.** In-house and client names follow `references/writing_rules.md`.
- **Only technologies the user has used**, without proficiency marks. A motivation statement goes in only when the company asks for one.

## Steps

Ask a few questions at a time. When `data/` already holds an answer, show it as the recommendation. When nobody can answer (an unattended run), go with your recommendation, leave out what you would have to infer, skip files that only record the user's answers (requests, confirmed facts), and list your assumptions at the end. Such a run stops with a draft, before the hand-over (step 6.3).

### 0. Direction

- **Posting.** With an evaluation (`data/job_postings/<posting>.eval.md`), take its requirement map, project order and gap handling as the recommendation. Without one, extract the 3–5 key requirements and show them. Save the posting to `data/job_postings/<YYYY-MM-DD>_<회사>_<포지션>.md` with the link, full text, requirements, and a term map (the posting's word for something the user has done, same meaning only).
- **Preparation**, if there is `<posting>.prep.yaml`: `role.wants` sets emphasis and terms, `fit` and `company` shape the SUMMARY lead, and `questions` shows which lines will be probed. Claim only what the user can defend two follow-ups deep.
- **Target position:** one of `roles` in `data/profile/targets.yaml`, or typed in.
- **Job title under the name** (`header.role`): recommend the evaluation's title, else the posting's, and let the user settle the wording. Write their usual wording to `role` in `data/profile/profile.yaml`.
- **Base:** if `data/resumes/base_*.yaml` exists, copy the closest one.

### 1. Material

Start from `data/experience/` and collect only what this posting still needs.

- Documents and earlier resumes: move the wording over, then check it against facts.
- Git, when there is a repository: `jobhunt git-log <repo> "<email|name>" [since] [until]` → `data/experience/git_<repo>.md`. Reverts, downgrades and abandoned commits (marked ⟲) are trial-and-error stories. Why something was done, when read from a diff, is inference. Merge requests on GitHub or GitLab: read them by author with a connected tool, or ask for an exported list.
- **Nothing to read:** ask for companies, periods and positions (most recent first), and for side, school, bootcamp or open-source projects, which carry a newcomer's resume. Then per project: what was wrong or needed and why it mattered, what they were responsible for next to the team, how they found the cause, what they weighed and chose, what they did, and what changed (before and after).

Save the candidates to `data/experience/project_index.yaml`, each with its evidence (document, commit or MR, source of the number). Then pick the projects, before writing any of them. The set should leave the reader sure that this person can do what the posting needs most, each project proving something the others don't. Weigh every candidate in one table and show it to the user:

| Answers | Choice | Change | Own part | In or out, and why |
|---|---|---|---|---|
| the posting's line, required ones first | what was weighed, and its cost | what is different now, in real use if possible | what this person did | one phrase |

Recommend three or four (fewer when there is less material, 5 at most), the strongest answer first. A candidate that answers nothing stays out; one that answers something but has no change to show yet, answers only weakly, or repeats a stronger pick, becomes an OTHER line. Size and effort don't decide it, so reconsider work that earlier resumes kept to one line. The user makes the final pick.

### 2. Requests

Ask what to emphasize or leave out, the page count (`meta.target_pages`, default 2–3; 1–2 suits a short career), which sections to add or drop, and how to show years of experience, if any. Someone without company experience drops `experience` with `meta.omit_sections`. Education (from `data/profile/profile.yaml`), certificates or awards go in `extra_sections` when the posting asks for them or accepts newcomers, when there is little work experience to judge by, or when the user wants them. A school or graduation project earns a place the way any project does: by answering the posting better than the work it would push out. What applies to this posting goes to `data/preferences/<posting>_requests.md`, what applies from now on to `data/preferences/standing.md`, dated. When unclear, ask which.

### 3. Portfolio

Ask about GitHub, a blog and the like. Links go in `portfolio.items`; leave it empty when there are none. From the post list, propose 1–2 related posts per project and put only the confirmed ones in `links`. Save the list, choices and check date to `data/portfolio/portfolio.yaml`.

### 4. Write

Read exactly one writing guide, chosen by the model you run on (not the version of the tool that runs it). Decide it yourself, without asking the user.

| Your model | Guide |
|---|---|
| Claude Fable 5.2 or later, any other Claude 5.6 or later, GPT 6.3 or later | `references/resume_guide_goal.md` |
| Anything else: an older version, another vendor's model, or you can't tell | `references/resume_guide_detailed.md` |

Write `data/resumes/<회사>_<포지션>.yaml` (`base_<포지션>.yaml` without a posting) in the format of `references/yaml_schema.md`, with sentences per `references/writing_rules.md`. First line: `# yaml-language-server: $schema=../../references/resume.schema.json`.

### 5. Build and check

1. **Build:** `jobhunt render data/resumes/<file>.yaml` writes `data/output/이름_직무_버전.pdf`, `_p1.png …` and `.html`, then runs the checks (`jobhunt check <yaml> <pdf>` runs them alone). `--design A|C|D` changes the design on request (D is the plainest: near black and white, with **장점**, **단점** and **보완** of each option on their own lines), `--offline` skips the link check.
   - Without a build environment, run `jobhunt setup`. If the user's machine still can't build, upload only `scripts/`, `references/`, the yaml and the profile to a cloud workspace, build there, and bring the PDF and PNGs back to `data/output/`.
2. **Machine checks:** fix until there are 0 errors, apart from names `references/writing_rules.md` lets stand; show warnings and let the user decide. Page overflow and orphaned headings are solved by cutting or reordering content; the CSS stays as is. When a link comes back "확인 불가", run `jobhunt check-links --pdf <pdf>` on the user's machine or open it in a browser, and record the result in `last_link_check` of `data/portfolio/portfolio.yaml`.
3. **Reader check:** follow `references/reader_check.md` with someone who has not seen the material: a fresh subagent when the host has one, otherwise reread it yourself as the hiring team and say so.

### 6. Review and hand over

1. Show the user the check results, the PNG pages, what the reader check cut, and every reworded sentence before and after. Confirm `[확인 필요]` sentences one by one.
2. Repeat steps 4–5 until the user calls it final.
3. Then:
   - the PDF in `data/output/` and the yaml in `data/resumes/` (also in the host's connected project space, if any)
   - the yaml name in the posting file in `data/job_postings/`
   - the PDF cell and memo of its row in `data/applications/tracker.md`

The user submits; when they say they did, change the state per `modes/track.md`.
