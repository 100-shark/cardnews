"""
Google Sheets 클라이언트
- 입력 시트에서 대기 중인 아이템 읽기
- 카피 시트에 생성된 카피 기록
- 승인된 아이템 폴링
- 피그마 처리 상태 업데이트
"""

import os
import gspread
from google.oauth2.service_account import Credentials
from rich.console import Console

from .models import (
    CardNewsItem,
    CopyAngle,
    ProcessStatus,
    ApprovalStatus,
    FigmaStatus,
    SheetCopyRow,
)

console = Console()

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# 카피 시트 헤더 (34컬럼)
COPY_SHEET_HEADERS = [
    "ID", "주제",
    "앵글1_유형", "앵글1_훅", "앵글1_제목", "앵글1_소제목", "앵글1_본문", "앵글1_CTA",
    "앵글2_유형", "앵글2_훅", "앵글2_제목", "앵글2_소제목", "앵글2_본문", "앵글2_CTA",
    "앵글3_유형", "앵글3_훅", "앵글3_제목", "앵글3_소제목", "앵글3_본문", "앵글3_CTA",
    "앵글4_유형", "앵글4_훅", "앵글4_제목", "앵글4_소제목", "앵글4_본문", "앵글4_CTA",
    "앵글5_유형", "앵글5_훅", "앵글5_제목", "앵글5_소제목", "앵글5_본문", "앵글5_CTA",
    "승인앵글",
    "피그마상태",
]


class SheetsClient:
    def __init__(self):
        creds_path = os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]
        spreadsheet_id = os.environ["SPREADSHEET_ID"]
        self.input_sheet_name = os.environ.get("INPUT_SHEET_NAME", "입력")
        self.copy_sheet_name = os.environ.get("COPY_SHEET_NAME", "카피")

        creds = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
        gc = gspread.authorize(creds)
        self.spreadsheet = gc.open_by_key(spreadsheet_id)
        self._ensure_copy_sheet()

    # ------------------------------------------------------------------
    # 초기화
    # ------------------------------------------------------------------

    def _ensure_copy_sheet(self) -> None:
        """카피 시트가 없으면 생성하고 헤더 추가"""
        sheet_names = [ws.title for ws in self.spreadsheet.worksheets()]
        if self.copy_sheet_name not in sheet_names:
            ws = self.spreadsheet.add_worksheet(
                title=self.copy_sheet_name, rows=1000, cols=len(COPY_SHEET_HEADERS)
            )
            ws.append_row(COPY_SHEET_HEADERS, value_input_option="RAW")
            console.log(f"[green]카피 시트 '{self.copy_sheet_name}' 생성 완료[/green]")

    # ------------------------------------------------------------------
    # 입력 시트 읽기
    # ------------------------------------------------------------------

    def get_pending_items(self) -> list[CardNewsItem]:
        """입력 시트에서 처리상태 = '대기' 인 행을 반환"""
        ws = self.spreadsheet.worksheet(self.input_sheet_name)
        records = ws.get_all_records()
        items = []
        for idx, row in enumerate(records, start=2):  # 헤더 제외, 2행부터
            status_val = str(row.get("처리상태", "")).strip()
            if status_val != ProcessStatus.PENDING:
                continue
            items.append(
                CardNewsItem(
                    row_index=idx,
                    item_id=str(row.get("ID", idx)),
                    topic=str(row.get("주제", "")).strip(),
                    persona=str(row.get("타겟_페르소나", "")).strip(),
                    keywords=str(row.get("키워드", "")).strip(),
                    status=ProcessStatus.PENDING,
                )
            )
        return items

    # ------------------------------------------------------------------
    # 입력 시트 상태 업데이트
    # ------------------------------------------------------------------

    def update_input_status(self, row_index: int, status: ProcessStatus) -> None:
        ws = self.spreadsheet.worksheet(self.input_sheet_name)
        headers = ws.row_values(1)
        try:
            col = headers.index("처리상태") + 1
        except ValueError:
            console.log("[red]입력 시트에 '처리상태' 컬럼이 없습니다[/red]")
            return
        ws.update_cell(row_index, col, status.value)

    # ------------------------------------------------------------------
    # 카피 시트 기록
    # ------------------------------------------------------------------

    def write_copy_row(self, item: CardNewsItem) -> int:
        """카피 시트에 생성된 카피를 기록. 행 번호를 반환"""
        ws = self.spreadsheet.worksheet(self.copy_sheet_name)
        copy_row = SheetCopyRow.from_card_item(item)
        ws.append_row(copy_row.to_sheet_row(), value_input_option="USER_ENTERED")
        all_vals = ws.col_values(1)   # ID 컬럼
        return len(all_vals)          # 방금 추가된 행 번호

    def get_copy_row_index(self, item_id: str) -> int | None:
        """카피 시트에서 item_id에 해당하는 행 번호를 반환"""
        ws = self.spreadsheet.worksheet(self.copy_sheet_name)
        id_col = ws.col_values(1)    # A열 = ID
        for idx, val in enumerate(id_col, start=1):
            if str(val).strip() == str(item_id).strip():
                return idx
        return None

    # ------------------------------------------------------------------
    # 승인 폴링
    # ------------------------------------------------------------------

    def get_approved_items(self) -> list[CardNewsItem]:
        """카피 시트에서 승인앵글이 채워진 항목을 반환"""
        ws = self.spreadsheet.worksheet(self.copy_sheet_name)
        records = ws.get_all_records()
        approved = []
        for idx, row in enumerate(records, start=2):
            approved_val = str(row.get("승인앵글", "")).strip()
            figma_val = str(row.get("피그마상태", "")).strip()

            # 승인 표기 있고 피그마 아직 미처리인 것만
            if approved_val and figma_val not in (
                FigmaStatus.PROCESSING, FigmaStatus.DONE
            ):
                try:
                    approved_angle = int(approved_val)
                except ValueError:
                    console.log(
                        f"[yellow]행 {idx}: 승인앵글 값 '{approved_val}' 은 1~5 숫자여야 합니다. 건너뜀[/yellow]"
                    )
                    continue

                # 해당 행에서 승인된 앵글 카피 추출
                angle = self._extract_angle_from_row(row, approved_angle)
                item = CardNewsItem(
                    row_index=idx,
                    item_id=str(row.get("ID", "")),
                    topic=str(row.get("주제", "")),
                    persona="",
                    approved_angle=approved_angle,
                    angles=[angle] if angle else [],
                )
                approved.append(item)
        return approved

    def _extract_angle_from_row(self, row: dict, angle_num: int) -> CopyAngle | None:
        n = angle_num
        try:
            return CopyAngle(
                angle_number=n,
                angle_name=str(row.get(f"앵글{n}_유형", "")),
                hook=str(row.get(f"앵글{n}_훅", "")),
                title=str(row.get(f"앵글{n}_제목", "")),
                subtitle=str(row.get(f"앵글{n}_소제목", "")),
                body=str(row.get(f"앵글{n}_본문", "")),
                cta=str(row.get(f"앵글{n}_CTA", "")),
                pda_problem="",
                pda_desire="",
                pda_action="",
            )
        except Exception as e:
            console.log(f"[red]앵글 추출 오류: {e}[/red]")
            return None

    # ------------------------------------------------------------------
    # 피그마 상태 업데이트
    # ------------------------------------------------------------------

    def update_figma_status(self, copy_row_index: int, status: FigmaStatus) -> None:
        ws = self.spreadsheet.worksheet(self.copy_sheet_name)
        headers = ws.row_values(1)
        try:
            col = headers.index("피그마상태") + 1
        except ValueError:
            col = len(COPY_SHEET_HEADERS)
        ws.update_cell(copy_row_index, col, status.value)
