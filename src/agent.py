"""
카드뉴스 자동화 에이전트 오케스트레이터

전체 파이프라인:
  [STEP 1] 구글 시트에서 '대기' 항목 읽기
  [STEP 2] Claude API로 P.D.A. 5가지 앵글 카피 생성
  [STEP 3] 생성된 카피를 카피 시트에 기록
  [STEP 4] 담당자 승인 폴링 (승인앵글 컬럼)
  [STEP 5] 승인된 카피로 DALL-E 배경 이미지 생성
  [STEP 6] Playwright로 Figma 플러그인 실행 → 카드 파일 생성
"""

import os
import time

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from .models import CardNewsItem, ProcessStatus, FigmaStatus
from .sheets import SheetsClient
from .copy_gen import generate_copies
from .image_gen import generate_background_image
from .figma import import_to_figma

console = Console()


class CardNewsAgent:
    def __init__(self):
        self.sheets = SheetsClient()
        self.poll_interval = int(os.environ.get("POLL_INTERVAL_SECONDS", "30"))
        self.max_poll_attempts = int(os.environ.get("MAX_POLL_ATTEMPTS", "120"))

    # ------------------------------------------------------------------
    # STEP 1~3: 카피 생성 파이프라인
    # ------------------------------------------------------------------

    def run_copy_generation(self) -> int:
        """대기 중인 아이템의 카피를 생성하고 시트에 기록. 처리 수 반환."""
        console.print(Panel("[bold cyan]STEP 1~3: 카피 생성 파이프라인[/bold cyan]"))

        pending = self.sheets.get_pending_items()
        if not pending:
            console.print("[yellow]대기 중인 항목이 없습니다.[/yellow]")
            return 0

        console.print(f"[bold]{len(pending)}개 항목 처리 시작[/bold]")
        processed = 0

        for item in pending:
            console.print(f"\n[bold]▶ [{item.item_id}] {item.topic} / {item.persona}[/bold]")

            # 상태 → 생성중
            self.sheets.update_input_status(item.row_index, ProcessStatus.GENERATING)

            try:
                # Claude API 카피 생성
                console.print("  [cyan]P.D.A. 카피 생성 중 (Claude API)...[/cyan]")
                angles = generate_copies(item)
                item.angles = angles

                if not angles:
                    raise RuntimeError("카피 앵글이 하나도 생성되지 않았습니다")

                # 카피 시트 기록
                self.sheets.write_copy_row(item)
                console.print(f"  [green]✓ {len(angles)}개 앵글 카피 시트 기록 완료[/green]")

                # 상태 → 완료
                self.sheets.update_input_status(item.row_index, ProcessStatus.DONE)
                processed += 1

            except Exception as e:
                console.print(f"  [red]✗ 오류: {e}[/red]")
                self.sheets.update_input_status(item.row_index, ProcessStatus.ERROR)

        console.print(f"\n[bold green]카피 생성 완료: {processed}/{len(pending)}건[/bold green]")
        return processed

    # ------------------------------------------------------------------
    # STEP 4~6: 승인 폴링 → 피그마 파이프라인
    # ------------------------------------------------------------------

    def run_approval_watcher(self) -> None:
        """
        카피 시트를 폴링해 승인된 항목을 피그마로 임포트합니다.
        max_poll_attempts 횟수만큼 반복 후 종료합니다.
        """
        console.print(Panel("[bold cyan]STEP 4~6: 승인 감지 & Figma 임포트[/bold cyan]"))
        console.print(
            f"[dim]{self.poll_interval}초 간격으로 최대 {self.max_poll_attempts}회 폴링합니다.[/dim]"
        )

        for attempt in range(1, self.max_poll_attempts + 1):
            console.print(
                f"\n[dim][{attempt}/{self.max_poll_attempts}] 승인 확인 중...[/dim]"
            )
            approved_items = self.sheets.get_approved_items()

            if approved_items:
                console.print(f"[bold green]{len(approved_items)}개 승인 항목 발견![/bold green]")
                for item in approved_items:
                    self._process_approved_item(item)
            else:
                console.print("[dim]승인된 항목 없음[/dim]")

            if attempt < self.max_poll_attempts:
                time.sleep(self.poll_interval)

        console.print("[yellow]최대 폴링 횟수 도달. 감시 종료.[/yellow]")

    def _process_approved_item(self, item: CardNewsItem) -> None:
        """승인된 단일 항목을 이미지 생성 → Figma 임포트까지 처리"""
        copy_row_idx = self.sheets.get_copy_row_index(item.item_id)
        if not copy_row_idx:
            console.print(f"[red]카피 시트에서 ID '{item.item_id}' 를 찾을 수 없습니다[/red]")
            return

        console.print(f"\n[bold]▶ [{item.item_id}] {item.topic} — 앵글 {item.approved_angle}[/bold]")

        # 피그마 상태 → 처리중
        self.sheets.update_figma_status(copy_row_idx, FigmaStatus.PROCESSING)

        try:
            # DALL-E 배경 이미지 생성
            if item.angles:
                angle = item.angles[0]
                console.print("  [cyan]DALL-E 배경 이미지 생성 중 (OpenAI)...[/cyan]")
                try:
                    img_url = generate_background_image(item.topic, angle)
                    item.image_urls = [img_url]
                except Exception as img_err:
                    console.print(f"  [yellow]이미지 생성 실패 (계속 진행): {img_err}[/yellow]")

            # Figma 임포트
            console.print("  [cyan]Figma 플러그인 실행 중 (Playwright)...[/cyan]")
            import_to_figma(item)

            # 피그마 상태 → 완료
            self.sheets.update_figma_status(copy_row_idx, FigmaStatus.DONE)
            console.print(f"  [bold green]✓ Figma 카드 생성 완료[/bold green]")

        except Exception as e:
            console.print(f"  [red]✗ Figma 임포트 오류: {e}[/red]")
            self.sheets.update_figma_status(copy_row_idx, FigmaStatus.ERROR)

    # ------------------------------------------------------------------
    # 전체 파이프라인 실행
    # ------------------------------------------------------------------

    def run_full_pipeline(self) -> None:
        """카피 생성 → 승인 감시 → Figma 임포트 전체 실행"""
        console.print(
            Panel(
                "[bold magenta]카드뉴스 자동화 에이전트 시작[/bold magenta]\n"
                "Google Sheets → Claude P.D.A. → 승인 → DALL-E → Figma",
                title="CardNews Agent",
            )
        )
        self.run_copy_generation()
        self.run_approval_watcher()
        console.print(Panel("[bold green]전체 파이프라인 완료[/bold green]"))

    def run_copy_only(self) -> None:
        """카피 생성만 실행 (피그마 없이)"""
        self.run_copy_generation()

    def run_figma_only(self) -> None:
        """승인된 항목 피그마 임포트만 실행 (1회)"""
        approved = self.sheets.get_approved_items()
        if not approved:
            console.print("[yellow]승인된 항목이 없습니다.[/yellow]")
            return
        for item in approved:
            self._process_approved_item(item)
