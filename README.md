# design-to-component

디자인 시안 이미지 → React 컴포넌트를 **에이전트 루프**로 생성하는 학습용 프로젝트.

단발 호출이 아니라 **생성 → 검증 → 판단 → 재시도**를 목표 달성/중단조건까지 반복한다.
이 레포의 진짜 목적은 "동작하는 도구"보다 **루프 엔지니어링 5요소를 직접 만지며 배우는 것**.

## 루프 5요소가 코드 어디에 있나

| 요소 | 위치 | 무엇을 배우나 |
|------|------|--------------|
| **컨텍스트 관리** | `agent.py` → `generate()` `[PILLAR 1]` | 매 사이클 모델에게 뭘 보여줄지 명시적으로 통제 |
| **검증(Verification)** | `verify.py`(싼·구조) + `agent.py` → `critique()`(비싼·의미) `[PILLAR 2]` | "다 됐다는 거짓말" 막는 2단 방어선 |
| **중단 조건** | `agent.py` → 비평 통과 시 `return` `[PILLAR 3]` | 언제 멈출지 |
| **예산(Budget)** | `agent.py` → `MAX_ITERATIONS` `[PILLAR 4]` | 무한루프·토큰 폭주 차단 |
| **메모리** | `agent.py` → `feedback` 변수 `[PILLAR 5]` | 사이클 간 학습(피드백 전달) |

## 셋업

```bash
cd ~/personal-seungbeom/design-to-component
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # 그리고 .env 에 ANTHROPIC_API_KEY 채우기
```

## 실행

```bash
# designs/ 에 시안 이미지(png/jpg/webp)를 넣고:
python agent.py designs/your_mockup.png
```

결과 컴포넌트는 `output/<이름>.PASS.scoreNN.iterN.jsx` 로 저장된다.
통과 못 하고 예산 소진 시 `.BEST.` 태그로 최고 점수본이 저장된다.

## 직접 실험해 볼 것 (배움은 여기서 일어남)

1. `MAX_ITERATIONS` 를 1로 줄여 보기 → 검증/재시도 없는 '단발 호출'과 뭐가 다른가
2. `generate()` 에서 직전 **코드까지** 컨텍스트에 넣어 보기 → 컨텍스트 오염이 결과를 어떻게 망치나
3. 비평가 통과 기준(`CRITIC_SYSTEM`)을 더 엄격하게 → 루프가 몇 바퀴 더 도는가, 비용은?
4. `Verdict` 에 필드 추가(예: `missing_elements: list[str]`) → 구조화 출력이 검증 신뢰도를 어떻게 바꾸나

## 모델

`claude-opus-4-8`, adaptive thinking + effort high, base64 vision 입력.
생성기/비평가를 **같은 모델 다른 역할**로 분리해 self-verification 을 구현했다.
"""
