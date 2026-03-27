"""
OpenAI DALL-E 3 기반 카드 배경 이미지 생성기

승인된 카피의 톤&무드에 맞는 배경 이미지를 생성합니다.
생성된 이미지 URL은 피그마 임포트 데이터에 포함됩니다.
"""

import os
from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential
from rich.console import Console

from .models import CopyAngle

console = Console()


def _build_image_prompt(topic: str, angle: CopyAngle) -> str:
    """카드뉴스 배경 이미지용 DALL-E 프롬프트 생성"""
    return (
        f"A clean, modern social media card background image for a Korean SNS post. "
        f"Topic: {topic}. "
        f"Mood: {angle.pda_desire or angle.subtitle}. "
        f"Style: minimalist, professional, brand-safe, no text, no people faces. "
        f"Color palette: soft gradients, contemporary Korean design aesthetics. "
        f"Aspect ratio: 1:1 square format."
    )


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
)
def generate_background_image(topic: str, angle: CopyAngle) -> str:
    """DALL-E 3로 배경 이미지 생성 후 URL 반환"""
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    size = os.environ.get("IMAGE_SIZE", "1024x1024")
    prompt = _build_image_prompt(topic, angle)

    console.log(f"  [cyan]DALL-E 이미지 생성 중... (앵글 {angle.angle_number})[/cyan]")

    response = client.images.generate(
        model="dall-e-3",
        prompt=prompt,
        size=size,          # type: ignore[arg-type]
        quality="standard",
        n=1,
    )
    url = response.data[0].url
    console.log(f"  [green]✓ 이미지 생성 완료[/green]")
    return url
