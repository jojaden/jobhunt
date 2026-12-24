"""README 이미지 재생성: python3 assets/src/render.py

동일한 Chromium·폰트 환경에서 같은 PNG를 생성한다.
의존성이나 폰트가 없으면 bash scripts/setup.sh로 설치한다.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    source = Path(__file__).resolve().parent
    options = {}
    if os.environ.get("RESUME_CHROMIUM"):
        options["executable_path"] = os.environ["RESUME_CHROMIUM"]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(**options)
        page = browser.new_page(
            viewport={"width": 900, "height": 1000},
            device_scale_factor=2,
            color_scheme="light",
            locale="ko-KR",
            timezone_id="Asia/Seoul",
        )
        for name in ("flow.ko", "flow.en", "eval.ko", "eval.en"):
            page.goto((source / f"{name}.html").as_uri())
            page.evaluate("document.fonts.ready")
            output = source.parent / f"{name}.png"
            page.locator(".capture").screenshot(
                path=str(output), animations="disabled", omit_background=False
            )
            print(f"{output.name}: {output.stat().st_size / 1024:.1f} KB")
        page.set_viewport_size({"width": 800, "height": 1000})
        sheets(page, source.parent)
        browser.close()


# 견본 날짜를 고정해야 다시 찍어도 같은 그림이 나온다 (견본의 마감·고른 날은 이 날 기준)
DEMO_DAY = "2026-12-22"


def sheets(page, assets: Path):
    """공고 현황표와 준비 자료 쪽 견본(가상 회사, report_html.py --demo)의 첫 화면."""
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp, "postings.html")
        subprocess.run([sys.executable, str(assets.parent / "scripts" / "report_html.py"), "--demo", "--today", DEMO_DAY,
                        "--since", DEMO_DAY, "-o", str(report)], check=True, stdout=subprocess.DEVNULL)
        shots = [(report, "report.ko.png", "#band-권장 tbody tr[data-row]"), (next(Path(tmp, "prep").glob("*.html")), "prep.ko.png", "#todo tbody tr:nth-child(3)")]
        for html, name, last in shots:
            page.goto(html.as_uri())
            page.evaluate("document.fonts.ready")
            box = page.locator(last).first.bounding_box()
            output = assets / name
            page.screenshot(path=str(output), clip={"x": 0, "y": 0, "width": 800, "height": box["y"] + box["height"] + 1},
                            animations="disabled")
            print(f"{output.name}: {output.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
