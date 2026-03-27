from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class ProcessStatus(str, Enum):
    PENDING = "대기"
    GENERATING = "생성중"
    DONE = "완료"
    ERROR = "오류"


class ApprovalStatus(str, Enum):
    PENDING = ""
    APPROVED = "승인"
    REJECTED = "반려"


class FigmaStatus(str, Enum):
    PENDING = ""
    PROCESSING = "처리중"
    DONE = "완료"
    ERROR = "오류"


class CopyAngle(BaseModel):
    """P.D.A. 프레임워크 기반 카피 앵글 1개"""
    angle_number: int = Field(ge=1, le=5)
    angle_name: str            # 앵글 이름 (예: 문제 집중형)
    hook: str                  # 훅 / 첫 문장
    title: str                 # 카드 제목
    subtitle: str              # 소제목
    body: str                  # 본문 (3~5줄)
    cta: str                   # Call to Action
    pda_problem: str           # P: 다룬 문제
    pda_desire: str            # D: 건드린 욕망
    pda_action: str            # A: 유도한 행동


class CardNewsItem(BaseModel):
    """구글 시트 입력 1행 = 카드뉴스 아이템 1개"""
    row_index: int             # 시트 행 번호 (2부터 시작)
    item_id: str               # ID 컬럼
    topic: str                 # 주제
    persona: str               # 타겟 페르소나
    keywords: str = ""         # 키워드 (선택)
    status: ProcessStatus = ProcessStatus.PENDING
    angles: list[CopyAngle] = Field(default_factory=list)
    approved_angle: Optional[int] = None   # 승인된 앵글 번호 (1~5)
    image_urls: list[str] = Field(default_factory=list)
    figma_status: FigmaStatus = FigmaStatus.PENDING


class SheetCopyRow(BaseModel):
    """카피 시트에 기록할 행 데이터 (flat)"""
    item_id: str
    topic: str

    # 앵글 1~5 (각 6개 필드)
    angle1_name: str = ""
    angle1_hook: str = ""
    angle1_title: str = ""
    angle1_subtitle: str = ""
    angle1_body: str = ""
    angle1_cta: str = ""

    angle2_name: str = ""
    angle2_hook: str = ""
    angle2_title: str = ""
    angle2_subtitle: str = ""
    angle2_body: str = ""
    angle2_cta: str = ""

    angle3_name: str = ""
    angle3_hook: str = ""
    angle3_title: str = ""
    angle3_subtitle: str = ""
    angle3_body: str = ""
    angle3_cta: str = ""

    angle4_name: str = ""
    angle4_hook: str = ""
    angle4_title: str = ""
    angle4_subtitle: str = ""
    angle4_body: str = ""
    angle4_cta: str = ""

    angle5_name: str = ""
    angle5_hook: str = ""
    angle5_title: str = ""
    angle5_subtitle: str = ""
    angle5_body: str = ""
    angle5_cta: str = ""

    approved_angle: str = ""   # 담당자가 채움 (1~5)
    figma_status: str = ""

    @classmethod
    def from_card_item(cls, item: CardNewsItem) -> "SheetCopyRow":
        row = cls(item_id=item.item_id, topic=item.topic)
        for angle in item.angles:
            n = angle.angle_number
            setattr(row, f"angle{n}_name", angle.angle_name)
            setattr(row, f"angle{n}_hook", angle.hook)
            setattr(row, f"angle{n}_title", angle.title)
            setattr(row, f"angle{n}_subtitle", angle.subtitle)
            setattr(row, f"angle{n}_body", angle.body)
            setattr(row, f"angle{n}_cta", angle.cta)
        return row

    def to_sheet_row(self) -> list[str]:
        """시트에 기록할 순서대로 값 리스트 반환"""
        return [
            self.item_id, self.topic,
            self.angle1_name, self.angle1_hook, self.angle1_title,
            self.angle1_subtitle, self.angle1_body, self.angle1_cta,
            self.angle2_name, self.angle2_hook, self.angle2_title,
            self.angle2_subtitle, self.angle2_body, self.angle2_cta,
            self.angle3_name, self.angle3_hook, self.angle3_title,
            self.angle3_subtitle, self.angle3_body, self.angle3_cta,
            self.angle4_name, self.angle4_hook, self.angle4_title,
            self.angle4_subtitle, self.angle4_body, self.angle4_cta,
            self.angle5_name, self.angle5_hook, self.angle5_title,
            self.angle5_subtitle, self.angle5_body, self.angle5_cta,
            self.approved_angle,
            self.figma_status,
        ]
