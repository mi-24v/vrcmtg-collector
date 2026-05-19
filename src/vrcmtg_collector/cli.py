from __future__ import annotations

import argparse
from pathlib import Path

from .collect_posts import collect_and_save
from .extract_creators import extract_and_save


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vrcmtg-collector")
    subcommands = parser.add_subparsers(dest="command", required=True)

    extract = subcommands.add_parser("extract-creators")
    extract.add_argument("--out-dir", type=Path, default=Path("data"))
    extract.add_argument("--url", default="https://vrcmtg.jp/creators2026")
    extract.add_argument("--no-browser", action="store_true")

    collect = subcommands.add_parser("collect-posts")
    collect.add_argument("--profiles", type=Path, default=Path("data/creators2026_profiles.json"))
    collect.add_argument("--out-dir", type=Path, default=Path("data"))
    collect.add_argument("--seed-post-urls", type=Path)
    collect.add_argument("--seed-only", action="store_true")
    collect.add_argument("--no-download", action="store_true")

    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "extract-creators":
        profiles = extract_and_save(args.out_dir, args.url, use_browser=not args.no_browser)
        print(f"saved {len(profiles)} profiles to {args.out_dir}")
    elif args.command == "collect-posts":
        posts = collect_and_save(
            args.profiles,
            args.out_dir,
            download=not args.no_download,
            seed_post_urls_path=args.seed_post_urls,
            seed_only=args.seed_only,
        )
        print(f"saved {len(posts)} posts to {args.out_dir}")


if __name__ == "__main__":
    main()
