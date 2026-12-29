# resume.yaml format

Content is yaml, layout is `jobhunt render`. Personal details (name, email, phone) stay out of the yaml and are read from `data/profile/profile.yaml`.

The machine-readable version is `references/resume.schema.json` (JSON Schema). `render.py` and `check.py` validate against it before anything else, so an unknown key (a typo such as `sumary`), a wrong type or a value outside the allowed set stops the build with its location. Keep the schema and this page in sync when either changes. Start every resume yaml with the schema line so editors (VS Code YAML extension and others using yaml-language-server) autocomplete and flag errors as you type:

```yaml
# yaml-language-server: $schema=../../references/resume.schema.json      (in data/resumes/)
```

## Inline markup

| Write | Result |
|---|---|
| `**굵게**` | bold |
| `` `코드` `` | monospace code |
| `[글자](https://주소)` | link |
| `[확인 필요] 문장` | yellow highlight. The checker flags it as an error. Remove the tag after the user confirms |

Use only the markup above; HTML tags print as literal text.

## Full structure

```yaml
meta:
  job: Backend                 # 2nd filename slot. If empty, the header job title below → 홍길동_Backend_가나다_v1.pdf
  version: 가나다_v1           # 3rd filename slot
  position: 서비스 백엔드       # target position (memo)
  design: D                    # A editorial / B Swiss grid / C flow line (large name, each project's steps joined by one vertical line) / D open space (default: B's frame, no boxes around options or results)
  target_pages: [2, 3]         # check target. A single integer also works
  posting: data/job_postings/2026-10-01_가나다_백엔드.md   # posting file (optional)
  omit_sections: []            # section keys to drop: summary, skills, experience, projects, other

header:
  role: Backend Developer      # the one job-title line under the name, no subtitle. If empty, profile role; with neither, the line is dropped

portfolio:                     # if absent, the PORTFOLIO box and header links are dropped
  items:
    - { label: github.com/me, url: "https://github.com/me" }
  desc: "기술 블로그. …"

summary:
  lead: "… 4년차입니다. … 담당하고 있습니다."   # '~합니다' style (checked)
  bullets: ["…", "…"]                         # clipped style

skills:
  - { name: Backend, items: "Kotlin · Spring Boot · MySQL" }

experience:
  - company: 회사명
    title: 백엔드 개발자
    period: "2022.03 ~ 재직 중"
    tenure: 4년차              # years label. If empty, the period shows without parentheses
    intro: "회사·제품 한두 줄"
    timeline:
      - { period: "2025.07 ~", desc: "…" }

projects:                      # max 5. Numbered 01, 02 … in order
  - title: "주문 API p99 820ms → 240ms : …"
    period: "2025.02 ~ 05"
    role: 원인 분석·설계·구현     # free text
    techs: [Kotlin, Redis]
    summary: "…"               # shaded box under the title. Always printed, so fill it
    rows:                      # any of the shapes below, in any order and number
      - { label: "…", text: "문단 하나" }
      - { label: "…", text: ["문단1", "문단2"] }
      - { label: "…", bullets: ["…", "…"] }
      - label: "…"             # alternatives side by side, the adopted one marked
        options:
          - { title: "DB 읽기 복제본 추가", adopted: false, body: "…" }
          - { title: "조회 묶기", adopted: true, body: "…" }
      - label: "…"             # large figures with a caption
        kpis:
          - { value: "820ms → 240ms", label: "주문 API p99" }
      # to split one project into A/B
      - sub: { num: "A.", title: "소제목" }
      - group: { num: "B.", title: "점선 아래 하위 블록", rows: [ …same row format… ] }
    links:                     # 1–2 per project
      - { title: "글 제목", url: "https://…" }

other:
  - "**제목** (기간) — 한 줄"

extra_sections:                # user-added sections (optional)
  - title: CERTIFICATES
    title_ko: 자격증            # Korean title used by design C
    after: other               # placed after this section
    items: ["정보처리기사 (2020)"]
```

A row takes one shape. `label` is free text and always gets a marker, so give every row one that says what the row is about. Which rows a project needs is the writing guide's question (`modes/tailor.md` step 4), not the format's.

Section order is fixed: header → PORTFOLIO → SUMMARY → SKILLS → EXPERIENCE → PROJECTS → OTHER (→ extra). Education, certificates or awards go in `extra_sections`; someone without company experience drops `experience` with `omit_sections`.
