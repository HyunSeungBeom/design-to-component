"""
디자인 시안 → React 컴포넌트 에이전트 루프.

이 파일이 '루프 엔지니어링' 학습의 핵심이다. 한 번의 호출이 아니라
  생성 → 관찰(검증) → 판단 → 재시도
사이클을 목표 달성 또는 중단 조건까지 돌린다.

루프 5요소가 코드 어디에 있는지 [PILLAR] 주석으로 표시해 두었다.
실행:
    python agent.py designs/your_mockup.png
"""
from __future__ import annotations

import base64
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field

import prompts

load_dotenv()  # .env 의 ANTHROPIC_API_KEY 를 환경변수로 로드
from verify import check_structure, extract_code

MODEL = "claude-opus-4-8"

# ── [PILLAR 4] 예산(Budget) ──────────────────────────────────────────────
# 루프가 무한히 돌거나 토큰을 태우지 못하도록 하는 하드 상한.
# WHY: 자율 루프에서 '언제 멈추는가'를 코드가 강제하지 않으면, 모델이 영원히
#      "조금만 더 고치면 돼요"를 반복할 수 있다. 상한은 협상 대상이 아니다.
MAX_ITERATIONS = 5
MAX_OUTPUT_TOKENS = 8000


class Verdict(BaseModel):
    """비평가의 구조화된 판정. messages.parse 로 스키마를 강제한다.

    WHY 구조화 출력인가: 비평을 자유 텍스트로 받으면 다시 파싱해야 하고,
    그 파싱이 또 깨진다. 스키마를 강제하면 검증 단계 자체가 신뢰 가능해진다.
    """
    satisfied: bool = Field(description="실무 1차 시안으로 쓸 만하면 true")
    score: int = Field(description="0~100, 디자인 일치도")
    feedback: str = Field(description="구체적이고 실행 가능한 개선 지적. satisfied=true면 빈 문자열 가능")


def load_image(path: Path) -> tuple[str, str]:
    """이미지를 base64 로 인코딩하고 media_type 을 추론한다."""
    suffix = path.suffix.lower()
    media_type = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(suffix)
    if media_type is None:
        sys.exit(f"지원하지 않는 이미지 형식: {suffix} (png/jpg/webp/gif 만)")
    data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
    return media_type, data


def image_block(media_type: str, data: str) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}}


def generate(client, media_type, data, feedback) -> str:
    """[PILLAR 1] 컨텍스트 관리 + 생성.

    매 사이클 모델에게 보여줄 컨텍스트를 여기서 명시적으로 조립한다.
    - 항상: 디자인 이미지 + "이걸 컴포넌트로 만들어라"
    - 첫 사이클이 아니면: 직전 피드백을 [PILLAR 5] 메모리로 주입.
    WHY 직전 코드를 다시 안 넣고 피드백만 넣는가: 컨텍스트를 군더더기 없이 유지하기
        위해서다. 모델은 이미지를 다시 보고 새로 그리는 게 누적 코드를 붙들고
        패치하는 것보다 깨끗한 결과를 낸다(컨텍스트 오염 방지).
    """
    user_content: list = [image_block(media_type, data)]
    if feedback:
        user_content.append({"type": "text", "text": prompts.REVISION_INSTRUCTION.format(feedback=feedback)})
    else:
        user_content.append({"type": "text", "text": "이 디자인 시안을 React 컴포넌트로 구현하세요."})

    resp = client.messages.create(
        model=MODEL,
        max_tokens=MAX_OUTPUT_TOKENS,
        thinking={"type": "adaptive"},          # 권장 기본값(가변 사고)
        output_config={"effort": "high"},        # 디자인 충실도엔 high 가 적합
        system=prompts.GENERATOR_SYSTEM,
        messages=[{"role": "user", "content": user_content}],
    )
    text = next((b.text for b in resp.content if b.type == "text"), "")
    usage = resp.usage
    print(f"   ↳ 생성 토큰: in={usage.input_tokens} out={usage.output_tokens}")
    return extract_code(text)


def critique(client, media_type, data, code) -> Verdict:
    """[PILLAR 2] 의미 검증 — 이미지 vs 코드를 비평가 LLM이 적대적으로 본다."""
    resp = client.messages.parse(
        model=MODEL,
        max_tokens=2000,
        system=prompts.CRITIC_SYSTEM,
        messages=[{
            "role": "user",
            "content": [
                image_block(media_type, data),
                {"type": "text", "text": f"아래 구현 코드를 위 시안과 비교해 평가하세요.\n\n```jsx\n{code}\n```"},
            ],
        }],
        output_format=Verdict,
    )
    return resp.parsed_output


def run(image_path: Path) -> None:
    client = anthropic.Anthropic()  # ANTHROPIC_API_KEY 를 환경에서 읽음
    media_type, data = load_image(image_path)

    feedback = ""                 # [PILLAR 5] 메모리: 사이클 간 전달되는 상태
    best_code, best_score = "", -1

    # ── 루프 본체 ────────────────────────────────────────────────────────
    for i in range(1, MAX_ITERATIONS + 1):       # [PILLAR 4] 예산: 반복 상한
        print(f"\n=== 사이클 {i}/{MAX_ITERATIONS} ===")

        # 1. 생성
        code = generate(client, media_type, data, feedback)

        # 2. 싼 검증 먼저 (구조). 깨졌으면 비싼 LLM 비평 건너뛰고 바로 재시도.
        structural = check_structure(code)
        if not structural.ok:
            feedback = "구조적 문제부터 고치세요: " + "; ".join(structural.reasons)
            print(f"   ✗ 구조 검증 실패 → {feedback}")
            continue

        # 3. 비싼 검증 (의미). 이미지와 실제로 닮았는지.
        verdict = critique(client, media_type, data, code)
        print(f"   비평 점수: {verdict.score}/100, 통과여부: {verdict.satisfied}")

        # 항상 '지금까지 최선'을 보관 — 예산 소진 시 이걸 내보낸다.
        if verdict.score > best_score:
            best_code, best_score = code, verdict.score

        # 4. [PILLAR 3] 중단 조건: 비평가가 통과시키면 즉시 종료.
        if verdict.satisfied:
            print("   ✓ 통과! 루프 종료.")
            _save(image_path, code, i, verdict.score)
            return

        # 5. [PILLAR 5] 메모리 갱신: 지적을 다음 사이클로 넘긴다.
        feedback = verdict.feedback

    # 예산을 다 썼는데 통과 못 함 → 침묵하지 말고 명시적으로 알린다.
    print(f"\n⚠ {MAX_ITERATIONS}회 내 통과 실패. 최고 점수({best_score})본을 저장합니다.")
    _save(image_path, best_code, MAX_ITERATIONS, best_score, passed=False)


def _save(image_path, code, iteration, score, passed=True) -> None:
    tag = "PASS" if passed else "BEST"
    out = Path("output") / f"{image_path.stem}.{tag}.score{score}.iter{iteration}.jsx"
    out.write_text(code, encoding="utf-8")
    print(f"   💾 저장: {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("사용법: python agent.py designs/<mockup>.png")
    path = Path(sys.argv[1])
    if not path.exists():
        sys.exit(f"파일 없음: {path}")
    run(path)
