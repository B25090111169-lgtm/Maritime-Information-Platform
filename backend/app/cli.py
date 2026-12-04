"""Maintenance CLI. No public write endpoints exist.

Usage:
    python -m app.cli import-content --source ../content_seed [--dry-run]
    python -m app.cli submissions list [--status pending] [--limit 20]
    python -m app.cli submissions show <id>
    python -m app.cli submissions mark <id> --status accepted|rejected
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import select

from .core.config import get_settings
from .db.session import session_scope
from .models import Submission
from .services.importer import ImportError_, import_content


def _cmd_import(args: argparse.Namespace) -> int:
    source = Path(args.source).resolve()
    if not source.is_dir():
        print(f"导入失败：{source} 不是目录", file=sys.stderr)
        return 2
    get_settings()  # fail fast on bad env
    try:
        with session_scope() as session:
            report = import_content(session, source, dry_run=args.dry_run)
            if args.dry_run:
                session.rollback()
    except ImportError_ as exc:
        print("导入校验失败：", file=sys.stderr)
        for line in exc.errors:
            print(f"  {line}", file=sys.stderr)
        return 1
    print(report.summary())
    if report.diffs and not args.dry_run:
        for line in report.diffs[:40]:
            print(f"  {line}")
        if len(report.diffs) > 40:
            print(f"  ……共 {len(report.diffs)} 项变更")
    elif not report.diffs and not args.dry_run:
        print("  内容无变化")
    return 0


def _cmd_submissions(args: argparse.Namespace) -> int:
    with session_scope() as session:
        if args.action == "list":
            stmt = select(Submission).order_by(Submission.created_at.desc()).limit(args.limit)
            if args.status:
                stmt = stmt.where(Submission.status == args.status)
            rows = list(session.scalars(stmt))
            if not rows:
                print("没有待处理投稿")
                return 0
            print(f"共 {len(rows)} 条（最多显示 {args.limit} 条）")
            for row in rows:
                summary = row.description[:40].replace("\n", " ")
                print(
                    f"{row.id}  {row.created_at:%Y-%m-%d %H:%M}  {row.type:<10} "
                    f"{row.status:<9} {(row.entry_slug or '-'):<42} {summary}"
                )
            return 0
        if args.action == "show":
            row = session.get(Submission, args.id)
            if row is None:
                print("投稿不存在", file=sys.stderr)
                return 1
            print(f"id: {row.id}")
            print(f"类型: {row.type}｜状态: {row.status}｜关联条目: {row.entry_slug or '（未填写）'}")
            print(f"提交时间: {row.created_at.isoformat()}")
            print(f"说明: {row.description}")
            print(f"建议: {row.suggestion or '（未填写）'}")
            print(f"来源: {row.source_url or '（未填写）'}")
            print(f"联系: {row.contact or '（未填写）'}")
            return 0
        if args.action == "mark":
            row = session.get(Submission, args.id)
            if row is None:
                print("投稿不存在", file=sys.stderr)
                return 1
            row.status = args.status
            print(f"{row.id} 已标记为 {args.status}")
            return 0
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    import_parser = sub.add_parser("import-content", help="校验并导入内容种子")
    import_parser.add_argument("--source", required=True)
    import_parser.add_argument("--dry-run", action="store_true")
    import_parser.set_defaults(func=_cmd_import)

    sub_parser = sub.add_parser("submissions", help="查看与处理投稿")
    sub_parser.add_argument("action", choices=["list", "show", "mark"])
    sub_parser.add_argument("id", nargs="?")
    sub_parser.add_argument("--status", choices=["pending", "accepted", "rejected"])
    sub_parser.add_argument("--limit", type=int, default=20)
    sub_parser.set_defaults(func=_cmd_submissions)

    args = parser.parse_args(argv)
    if args.command == "submissions" and args.action in ("show", "mark") and not args.id:
        parser.error("show/mark 需要投稿 id")
    if args.command == "submissions" and args.action == "mark" and not args.status:
        parser.error("mark 需要 --status")
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
