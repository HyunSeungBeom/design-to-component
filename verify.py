"""
검증(Verification) 레이어.

WHY 검증을 두 단계로 나누는가:
  루프 엔지니어링에서 가장 흔한 실패는 "에이전트가 다 됐다고 거짓말하는 것"이다.
  이를 막는 방어선을 두 겹으로 둔다.

  1) 구조 검증 (structural)  — 싸고 결정론적. 코드 자체가 말이 되는가?
     LLM 호출 없이 즉시 판정. 깨진 출력을 비싼 LLM 비평 전에 걸러낸다.
  2) 의미 검증 (semantic)    — 비싸고 확률적. 이미지와 코드가 실제로 닮았는가?
     비평가 LLM이 담당(agent.py 에서 호출). 여기선 구조 검증만 다룬다.

  순서가 중요하다: 싼 검증으로 먼저 거르고, 통과한 것만 비싼 검증으로 넘긴다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class StructuralResult:
    ok: bool
    reasons: list[str]  # 실패 이유들 — 다음 사이클 피드백으로 재사용 가능(메모리)


def check_structure(code: str) -> StructuralResult:
    """LLM 없이 즉시 판정하는 결정론적 검증."""
    reasons: list[str] = []

    if not code or not code.strip():
        return StructuralResult(False, ["빈 출력"])

    # export default 컴포넌트가 있는가
    if "export default" not in code:
        reasons.append("export default 가 없음")

    # JSX 반환이 있는가 (대략적 신호: return ( 또는 return < )
    if not re.search(r"return\s*\(", code) and not re.search(r"return\s*<", code):
        reasons.append("JSX 를 return 하는 부분이 안 보임")

    # 중괄호/소괄호 균형 (가장 흔한 깨진 출력 신호)
    for open_ch, close_ch, name in [("{", "}", "중괄호"), ("(", ")", "소괄호")]:
        if code.count(open_ch) != code.count(close_ch):
            reasons.append(f"{name} 짝이 안 맞음 ({code.count(open_ch)} vs {code.count(close_ch)})")

    # 설명을 코드인 척 섞어 내보냈는지 대략 점검 (마크다운 헤더 등)
    if re.search(r"^\s*#{1,6}\s", code, re.MULTILINE):
        reasons.append("코드에 마크다운 설명이 섞여 있음")

    return StructuralResult(len(reasons) == 0, reasons)


CODE_FENCE = re.compile(r"```(?:jsx|tsx|javascript|js)?\s*\n(.*?)```", re.DOTALL)


def extract_code(raw: str) -> str:
    """모델 출력에서 첫 코드블록을 뽑아낸다.

    WHY: 시스템 프롬프트로 '코드만' 요구해도 모델이 가끔 코드펜스로 감싼다.
         파싱은 항상 방어적으로. 펜스가 없으면 원문을 그대로 코드로 본다.
    """
    m = CODE_FENCE.search(raw)
    return (m.group(1) if m else raw).strip()
