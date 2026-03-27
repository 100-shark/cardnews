"""
Playwright 기반 Figma 자동화

흐름:
  1. Figma 로그인
  2. 브랜드 템플릿 파일 열기
  3. 플러그인 실행 (Plugins 메뉴 → FIGMA_PLUGIN_NAME)
  4. 카피 JSON 데이터를 플러그인에 붙여넣기 → 실행
  5. 완료 확인 후 반환

주의:
  - FIGMA_PLUGIN_NAME 환경변수에 실제 플러그인 이름을 정확히 입력하세요.
  - 플러그인이 JSON 입력 필드를 사용하는 구조를 전제합니다.
    (플러그인 UI가 다르면 _interact_with_plugin() 수정 필요)
"""

import json
import os
import time

from playwright.sync_api import sync_playwright, Page, TimeoutError as PWTimeout
from rich.console import Console

from .models import CardNewsItem

console = Console()

FIGMA_URL = "https://www.figma.com"
LOGIN_TIMEOUT = 30_000   # ms
NAV_TIMEOUT = 60_000
PLUGIN_TIMEOUT = 45_000


def _login(page: Page) -> None:
    """Figma 이메일/비밀번호 로그인"""
    email = os.environ["FIGMA_EMAIL"]
    password = os.environ["FIGMA_PASSWORD"]

    page.goto(f"{FIGMA_URL}/login", wait_until="networkidle", timeout=NAV_TIMEOUT)

    # 이메일 입력
    page.wait_for_selector('input[type="email"]', timeout=LOGIN_TIMEOUT)
    page.fill('input[type="email"]', email)
    page.click('button[type="submit"]')  # Continue 버튼

    # 비밀번호 입력
    page.wait_for_selector('input[type="password"]', timeout=LOGIN_TIMEOUT)
    page.fill('input[type="password"]', password)
    page.click('button[type="submit"]')  # Log in 버튼

    # 로그인 완료 대기 (피그마 홈 화면)
    page.wait_for_url("**/files/**", timeout=NAV_TIMEOUT)
    console.log("[green]✓ Figma 로그인 완료[/green]")


def _open_template_file(page: Page) -> None:
    """브랜드 템플릿 파일 열기"""
    file_url = os.environ["FIGMA_FILE_URL"]
    page.goto(file_url, wait_until="networkidle", timeout=NAV_TIMEOUT)

    # 캔버스 로딩 완료 대기 — 메뉴바 등장 확인
    page.wait_for_selector('[data-testid="toolbar-view-menu"]', timeout=NAV_TIMEOUT)
    console.log("[green]✓ 템플릿 파일 열기 완료[/green]")


def _open_plugin_menu(page: Page) -> None:
    """상단 메뉴 → Plugins 클릭"""
    # Figma 메뉴 버튼 (햄버거 아이콘 or 'Main menu')
    try:
        page.click('[aria-label="Main menu"]', timeout=10_000)
    except PWTimeout:
        # 구버전 Figma UI fallback
        page.click('div[data-testid="main-menu-btn"]', timeout=10_000)

    # Plugins 항목 클릭
    page.click('text=Plugins', timeout=10_000)
    console.log("[cyan]Plugins 메뉴 열림[/cyan]")


def _launch_plugin(page: Page, plugin_name: str) -> None:
    """플러그인 이름으로 검색 후 실행"""
    # 플러그인 검색창 (있는 경우)
    try:
        search_input = page.wait_for_selector(
            'input[placeholder*="Search"], input[placeholder*="검색"]',
            timeout=5_000,
        )
        search_input.fill(plugin_name)
        time.sleep(0.5)
    except PWTimeout:
        pass  # 검색창 없으면 목록에서 직접 클릭

    # 플러그인 항목 클릭
    page.click(f'text="{plugin_name}"', timeout=PLUGIN_TIMEOUT)
    console.log(f"[cyan]플러그인 '{plugin_name}' 실행 중...[/cyan]")

    # 플러그인 iframe 로딩 대기
    page.wait_for_selector('iframe[title*="plugin"], iframe[id*="plugin"]', timeout=PLUGIN_TIMEOUT)
    console.log("[green]✓ 플러그인 iframe 로드 완료[/green]")


def _build_plugin_payload(item: CardNewsItem) -> dict:
    """플러그인에 전달할 JSON 페이로드 구성"""
    if not item.angles:
        raise ValueError(f"아이템 {item.item_id}: 승인된 앵글 카피가 없습니다")

    angle = item.angles[0]  # 승인된 앵글 1개
    payload = {
        "id": item.item_id,
        "topic": item.topic,
        "angle_number": item.approved_angle,
        "angle_name": angle.angle_name,
        "hook": angle.hook,
        "title": angle.title,
        "subtitle": angle.subtitle,
        "body": angle.body,
        "cta": angle.cta,
        "background_image_url": item.image_urls[0] if item.image_urls else "",
    }
    return payload


def _interact_with_plugin(page: Page, payload: dict) -> None:
    """
    플러그인 iframe 내부에서 데이터 입력 후 실행

    플러그인 UI 구조에 따라 두 가지 방식을 시도합니다:
      1. JSON textarea 방식  — textarea에 JSON을 붙여넣고 Import 버튼 클릭
      2. 개별 필드 방식       — 각 input 필드에 값을 입력하고 Generate 버튼 클릭
    """
    # iframe 컨텍스트 가져오기
    plugin_frame = page.frame_locator('iframe[title*="plugin"], iframe[id*="plugin"]').first

    json_str = json.dumps(payload, ensure_ascii=False, indent=2)

    # --- 방식 1: JSON textarea ---
    try:
        textarea = plugin_frame.locator('textarea').first
        textarea.wait_for(timeout=8_000)
        textarea.fill("")
        textarea.fill(json_str)
        console.log("[cyan]JSON textarea 방식으로 데이터 입력[/cyan]")

        # Import / Generate / Run 버튼 클릭
        for btn_text in ("Import", "Generate", "Run", "적용", "임포트", "생성"):
            try:
                plugin_frame.get_by_role("button", name=btn_text).click(timeout=3_000)
                console.log(f"[green]'{btn_text}' 버튼 클릭[/green]")
                break
            except PWTimeout:
                continue
    except PWTimeout:
        # --- 방식 2: 개별 필드 ---
        console.log("[cyan]개별 필드 방식으로 데이터 입력[/cyan]")
        field_map = {
            "title": payload.get("title", ""),
            "subtitle": payload.get("subtitle", ""),
            "hook": payload.get("hook", ""),
            "body": payload.get("body", ""),
            "cta": payload.get("cta", ""),
        }
        for field_name, value in field_map.items():
            try:
                input_el = plugin_frame.locator(
                    f'input[name="{field_name}"], textarea[name="{field_name}"]'
                ).first
                input_el.fill(value, timeout=3_000)
            except PWTimeout:
                console.log(f"[yellow]필드 '{field_name}' 를 찾지 못해 건너뜁니다[/yellow]")

        for btn_text in ("Generate", "Create", "Apply", "생성", "적용"):
            try:
                plugin_frame.get_by_role("button", name=btn_text).click(timeout=3_000)
                console.log(f"[green]'{btn_text}' 버튼 클릭[/green]")
                break
            except PWTimeout:
                continue

    # 완료 메시지 대기 (플러그인 성공 문구)
    try:
        plugin_frame.get_by_text(
            ["완료", "Done", "Success", "Created", "생성 완료"], exact=False
        ).wait_for(timeout=PLUGIN_TIMEOUT)
        console.log("[green]✓ 플러그인 실행 완료[/green]")
    except PWTimeout:
        console.log("[yellow]완료 메시지를 찾지 못했습니다. 결과를 직접 확인하세요.[/yellow]")


def import_to_figma(item: CardNewsItem) -> None:
    """
    Playwright로 Figma를 열고 플러그인을 통해 카드뉴스 파일을 생성합니다.
    성공 시 반환, 실패 시 예외를 발생시킵니다.
    """
    plugin_name = os.environ.get("FIGMA_PLUGIN_NAME", "Card News Importer")
    headless = os.environ.get("FIGMA_HEADLESS", "true").lower() == "true"

    payload = _build_plugin_payload(item)
    console.log(f"[bold]Figma 임포트 시작: {item.item_id} — {item.topic}[/bold]")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(viewport={"width": 1600, "height": 900})
        page = context.new_page()

        try:
            _login(page)
            _open_template_file(page)
            _open_plugin_menu(page)
            _launch_plugin(page, plugin_name)
            _interact_with_plugin(page, payload)
            console.log(f"[bold green]✓ Figma 카드 생성 완료: {item.item_id}[/bold green]")
        except Exception as e:
            # 디버그용 스크린샷 저장
            screenshot_path = f"/tmp/figma_error_{item.item_id}.png"
            page.screenshot(path=screenshot_path)
            console.log(f"[red]오류 스크린샷: {screenshot_path}[/red]")
            raise RuntimeError(f"Figma 임포트 실패 ({item.item_id}): {e}") from e
        finally:
            context.close()
            browser.close()
