"""
카드뉴스 자동화 에이전트 진입점

사용법:
  python main.py                  # 전체 파이프라인 (카피 생성 + 승인 감시 + Figma)
  python main.py --copy-only      # 카피 생성만
  python main.py --figma-only     # 승인된 항목 Figma 임포트만
  python main.py --watch          # 승인 감시만 (Figma 포함)
"""

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console

console = Console()


def _check_env() -> bool:
    """필수 환경변수 확인"""
    required = [
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GOOGLE_SERVICE_ACCOUNT_JSON",
        "SPREADSHEET_ID",
        "FIGMA_EMAIL",
        "FIGMA_PASSWORD",
        "FIGMA_FILE_URL",
    ]
    missing = [k for k in required if not __import__("os").environ.get(k)]
    if missing:
        console.print(f"[red]필수 환경변수 누락: {', '.join(missing)}[/red]")
        console.print("[dim].env.example 을 참고해 .env 파일을 작성하세요.[/dim]")
        return False
    return True


def main() -> None:
    # .env 로드 (있는 경우)
    env_path = Path(__file__).parent / ".env"
    load_dotenv(env_path)

    parser = argparse.ArgumentParser(
        description="카드뉴스 자동화 에이전트",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--copy-only", action="store_true", help="카피 생성만 실행")
    parser.add_argument("--figma-only", action="store_true", help="Figma 임포트만 실행 (1회)")
    parser.add_argument("--watch", action="store_true", help="승인 감시 + Figma 임포트")
    args = parser.parse_args()

    if not _check_env():
        sys.exit(1)

    # 임포트는 환경변수 로드 후에
    from src.agent import CardNewsAgent

    agent = CardNewsAgent()

    if args.copy_only:
        agent.run_copy_only()
    elif args.figma_only:
        agent.run_figma_only()
    elif args.watch:
        agent.run_approval_watcher()
    else:
        agent.run_full_pipeline()


if __name__ == "__main__":
    main()
