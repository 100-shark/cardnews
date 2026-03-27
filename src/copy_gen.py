"""
P.D.A. 프레임워크 기반 카드뉴스 카피 생성기 (Claude API)

P.D.A. = Problem → Desire → Action
  P (문제): 타겟 페르소나가 겪는 페인포인트를 구체적으로 짚음
  D (욕망): 그들이 원하는 이상적 상태·꿈을 자극함
  A (행동): 명확한 해결책·다음 행동을 제시함

5가지 앵글:
  1. 문제 집중형   — 페인포인트로 시작, 공감 유발
  2. 욕망 집중형   — 이상적 결과·비전으로 시작, 희망 자극
  3. 해결책 집중형 — 솔루션·행동을 전면에, 실용적 접근
  4. 대비형        — Before vs After 구조, 변화의 드라마
  5. 스토리텔링형  — 페르소나의 하루/상황을 이야기로 풀어냄
"""

import json
import os

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential
from rich.console import Console

from .models import CardNewsItem, CopyAngle

console = Console()

ANGLE_NAMES = {
    1: "문제 집중형",
    2: "욕망 집중형",
    3: "해결책 집중형",
    4: "대비형",
    5: "스토리텔링형",
}

SYSTEM_PROMPT = """당신은 SNS 카드뉴스 전문 카피라이터입니다.
P.D.A.(Problem → Desire → Action) 프레임워크를 활용해 타겟 페르소나의 마음을 움직이는 카피를 작성합니다.

카피 작성 원칙:
- 훅(Hook): 스크롤을 멈추게 하는 첫 문장. 15자 이내 강렬한 문장.
- 제목: 카드 메인 헤드라인. 20자 이내.
- 소제목: 제목을 보완하는 서브 카피. 30자 이내.
- 본문: 핵심 메시지 3~4줄. 각 줄 25자 이내. 개행 포함.
- CTA: 독자를 움직이는 행동 유도 문구. 15자 이내.

반드시 JSON 형식으로만 응답하세요.
"""


def _build_user_prompt(item: CardNewsItem, angle_number: int) -> str:
    angle_name = ANGLE_NAMES[angle_number]
    angle_descriptions = {
        1: "페인포인트·문제로 시작해 공감을 이끌어낸 뒤, 욕망을 건드리고 해결책으로 마무리하세요.",
        2: "이상적인 결과·꿈의 상태를 먼저 그려주고, 왜 그게 가능한지 설득한 뒤 행동을 유도하세요.",
        3: "솔루션·행동을 전면에 내세워 실용적 가치를 보여주고, 문제→욕망 순으로 강화하세요.",
        4: "Before(지금의 문제 상황)와 After(변화 후 이상적 상태)를 극명하게 대비시키세요.",
        5: "페르소나의 실제 하루·상황을 짧은 이야기로 시작해 공감 → 욕망 → 행동으로 이어가세요.",
    }

    return f"""다음 정보로 카드뉴스 카피 1개를 작성하세요.

주제: {item.topic}
타겟 페르소나: {item.persona}
키워드: {item.keywords or "없음"}
앵글 유형: {angle_name} (앵글 {angle_number})
앵글 방향: {angle_descriptions[angle_number]}

아래 JSON 스키마로만 응답하세요:
{{
  "angle_name": "{angle_name}",
  "hook": "훅 문장",
  "title": "카드 제목",
  "subtitle": "소제목",
  "body": "본문 줄1\\n본문 줄2\\n본문 줄3",
  "cta": "CTA 문구",
  "pda_problem": "이 카피에서 다룬 문제 (1줄)",
  "pda_desire": "이 카피에서 자극한 욕망 (1줄)",
  "pda_action": "이 카피에서 유도한 행동 (1줄)"
}}"""


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
)
def _call_claude(client: anthropic.Anthropic, prompt: str) -> dict:
    model = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")
    message = client.messages.create(
        model=model,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = message.content[0].text.strip()

    # JSON 블록 추출 (```json ... ``` 감싸진 경우 대비)
    if "```" in raw:
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    return json.loads(raw.strip())


def generate_copies(item: CardNewsItem) -> list[CopyAngle]:
    """P.D.A. 5가지 앵글 카피 생성 후 CopyAngle 리스트 반환"""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    angles: list[CopyAngle] = []

    for angle_num in range(1, 6):
        console.log(f"  [cyan]앵글 {angle_num} ({ANGLE_NAMES[angle_num]}) 생성 중...[/cyan]")
        prompt = _build_user_prompt(item, angle_num)
        try:
            data = _call_claude(client, prompt)
            angle = CopyAngle(
                angle_number=angle_num,
                angle_name=data.get("angle_name", ANGLE_NAMES[angle_num]),
                hook=data.get("hook", ""),
                title=data.get("title", ""),
                subtitle=data.get("subtitle", ""),
                body=data.get("body", ""),
                cta=data.get("cta", ""),
                pda_problem=data.get("pda_problem", ""),
                pda_desire=data.get("pda_desire", ""),
                pda_action=data.get("pda_action", ""),
            )
            angles.append(angle)
            console.log(f"  [green]✓ 앵글 {angle_num} 완료: {angle.title}[/green]")
        except Exception as e:
            console.log(f"  [red]✗ 앵글 {angle_num} 생성 실패: {e}[/red]")

    return angles
