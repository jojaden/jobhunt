# -*- coding: utf-8 -*-
"""설정 상태: 개인화 파일마다 완료 / 예시 그대로 / 덜 채움 / 없음, 그리고 다음 할 일 하나.

  jobhunt status

scan · score · report 도 warn() 으로 같은 검사를 써서, 내 기준이 아닌 결과임을 알린다.
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Callable, List, NamedTuple, Optional, TextIO, Tuple

import yaml

import jobkit as K

DONE, EXAMPLE, PARTIAL, MISSING = "완료", "예시 그대로", "덜 채움", "없음"


class Item(NamedTuple):
    key: str              # jobkit.P 의 키
    example: str          # 배포된 예시 파일 (data/ 아래 경로)
    label: str
    todo: str             # 다음 할 일로 보여 줄 문장
    check: Callable[[Any, Any], Tuple[str, str]]   # (내 내용, 예시 내용) → (상태, 설명)


def _same(mine: dict, example: dict, keys: Tuple[str, ...]) -> List[str]:
    return [k for k in keys if mine.get(k) and mine.get(k) == example.get(k)]


def _profile(mine: Any, ex: Any) -> Tuple[str, str]:
    if left := _same(mine, ex, ("name", "email", "phone")):
        return EXAMPLE, ", ".join(left)
    empty = [k for k in ("name", "email") if not mine.get(k)]      # 전화번호는 빼고 싶은 사람도 있다
    return (PARTIAL, "빈 칸: " + ", ".join(empty)) if empty else (DONE, "")


def _experience(mine: Any, ex: Any) -> Tuple[str, str]:
    if not all(isinstance(p, dict) for p in mine):
        return PARTIAL, "예시와 형식이 다름"
    if any(p in ex for p in mine):
        return EXAMPLE, "예시 프로젝트가 남아 있음"
    ok = sum(p.get("status") == "confirmed" for p in mine)
    return (DONE, f"프로젝트 {len(mine)}개, 확인됨 {ok}개") if ok else (PARTIAL, f"프로젝트 {len(mine)}개 중 확인받은 것이 없음")


def _targets(mine: Any, ex: Any) -> Tuple[str, str]:
    if left := _same(mine, ex, ("roles", "narrative", "scoring")):
        return EXAMPLE, ", ".join(left)
    if not mine.get("roles"):
        return PARTIAL, "목표 역할(roles)이 없음"
    if "scoring" not in mine:
        return PARTIAL, "scoring 이 없어 점수를 예시 인물의 선호로 계산함"
    return DONE, ""


def _brief(mine: Any, ex: Any) -> Tuple[str, str]:
    return (EXAMPLE, "") if mine.strip() == ex.strip() or "가상 인물" in mine.split("\n", 1)[0] else (DONE, "")


def _sources(mine: Any, ex: Any) -> Tuple[str, str]:
    names = {c.get("name") for c in ex.get("companies") or []}
    if left := [c["name"] for c in mine.get("companies") or [] if c.get("name") in names]:
        return EXAMPLE, "예시 회사: " + ", ".join(left)
    return (DONE, "") if mine.get("title_filter") else (PARTIAL, "제목 필터(title_filter)가 없음")


# 앞 항목이 뒤 항목의 재료가 되는 순서
ITEMS = (
    Item("profile", "profile/profile.example.yaml", "이름·연락처", "이력서를 에이전트에게 주고 \"처음 설정해줘\"", _profile),
    Item("projects", "experience/project_index.example.yaml", "경험 목록", "이력서나 경력 글을 에이전트에게 주고 \"처음 설정해줘\"", _experience),
    Item("targets", "profile/targets.example.yaml", "목표·조건", "에이전트에게 \"목표랑 조건 정하자\"", _targets),
    Item("brief", "profile/brief.example.md", "선별 요약", "에이전트에게 \"선별 요약 만들어줘\"", _brief),
    Item("sources", "search/sources.example.yaml", "수집 조건", "에이전트에게 \"수집 조건 맞춰줘\"", _sources),
)


def _load(path: str) -> Any:
    if path.endswith(".md"):
        return K.read_text(path)
    return K.load_yaml(path)


def example_path(item: Item) -> str:
    """저장소면 data/, 설치본이면 패키지 안 skeleton/data/."""
    skeleton = os.path.join(K.RES, "skeleton", "data")
    return os.path.join(skeleton if os.path.isdir(skeleton) else os.path.join(K.RES, "data"), item.example)


def check(item: Item) -> Tuple[str, str]:
    try:
        mine = _load(K.P[item.key])
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        return PARTIAL, "yaml 형식이 틀려 읽지 못함" + (f" ({mark.line + 1}번째 줄)" if mark else "")
    if not mine:
        return MISSING, ""
    example = _load(example_path(item))
    if type(mine) is not type(example):
        return PARTIAL, "예시와 형식이 다름"
    return item.check(mine, example)


def warn(*keys: str, out: Optional[TextIO] = None) -> None:
    """keys 중 끝나지 않은 항목이 있으면 한 줄로 알린다."""
    left = []
    for item in ITEMS:
        if item.key in keys:
            state, note = check(item)
            if state != DONE:
                left.append(f"{item.label} {state}" + (f"({note})" if note else ""))
    if left:
        print(f"⚠ 설정이 덜 끝나 내 기준의 결과가 아닐 수 있습니다: {' · '.join(left)}. 확인: jobhunt status", file=out)


def main(argv=None) -> int:
    argparse.ArgumentParser(description="설정 상태와 다음 할 일").parse_args(argv)
    print(f"설정 상태 ({K.DATA})\n")
    todo = ""
    for item in ITEMS:
        state, note = check(item)
        print(f"{'✓' if state == DONE else '·'} {item.label}: {state}" + (f" ({note})" if note else "")
              + f"  {os.path.relpath(K.P[item.key], K.DATA)}")
        if state != DONE and not todo:
            todo = item.todo
    if not todo:
        todo = "에이전트에게 \"공고 찾아줘\"" + ("" if os.path.exists(K.P["history"]) else " (첫 수집)")
    print(f"\n다음 할 일: {todo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
