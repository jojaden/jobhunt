# Reader check

**Goal:** find out what the resume does to someone who has never seen the material: whether they want to meet this person, and what stands in the way. `modes/tailor.md` step 5.3.

Hand the reader the PNG pages (or the text), the posting and the questions below. Leave out the material, earlier verdicts and what was changed, so the answer isn't led.

1. **After 20 seconds on page 1:** what do you remember, would you call this person, what would you ask first?
2. **For each project, from the text alone:** what was theirs, what did they decide against what and at what cost, and what changed?
3. **What weakened it?** Quote the lines that made you doubt, guess or skip, and say why. Usual reasons:
   - *Doubt:* a result without its before, its condition or its cause in the rows; a claim larger than the text; a rejected choice nobody would have picked.
   - *Guess:* a phrase that needs inside knowledge; two places that don't agree.
   - *Skip:* a line this company doesn't need; a project that repeats another's ability or is laid out differently.
4. **As a whole:** which part of the posting is left unanswered, including its advice on the resume?

If nothing sticks after 20 seconds, the title, summary or lead project is wrong; fix that before any sentence. Otherwise fix the cause, not only the quoted line: a missing answer comes from the material or the user, a claim comes down to what the material shows, and a line nobody needs goes. A reader's suggestion never adds a fact.

Done when the reader would call this person, every project answers question 2, and each quoted line is fixed or left with a reason the user knows.

## Learning from a check

A remark that would hold for other people's resumes should make the skill better, not longer.

- **Ask what let it happen.** Fix the sentence in the guide that led there before adding a check.
- **Merge first.** Most remarks are a new case of a reason already named above; sharpen that one, or leave it. Add only what nothing covers.
- **One home each.** What a script can see goes to `style_rules.yaml` or `scripts/check.py`, with a passing and a failing case in `tests/`, and then leaves the prose. Selection lives in `modes/tailor.md` step 1, layout in the writing guides, sentences in `writing_rules.md`.
- **Goals over steps.** Say what the reader should get and why, and leave the how to the writer. A rule that only fits one field, career or person stays out; one person's taste goes to their `data/preferences/standing.md`.

In a clone of the repository, edit the files; on an installed tool, tell the user what should change and offer to file an issue (`SKILL.md`), without personal details.
