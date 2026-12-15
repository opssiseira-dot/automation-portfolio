"""CLI: CSV in, verified PDF + XLSX out, with hashes printed for audit."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .aggregate import summarize
from .load import DataError, load_csv
from .render_pdf import build_pdf
from .render_xlsx import build_xlsx


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="reportgen", description=__doc__)
    p.add_argument("--csv", required=True, help="source data file")
    p.add_argument("--out", default="out/report", help="output prefix, no extension")
    p.add_argument("--title", default="Activity report")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        rows = load_csv(args.csv)
    except DataError as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2
    summary = summarize(rows)
    prefix = Path(args.out)
    pdf_path = build_pdf(summary, prefix.with_suffix(".pdf"), args.title,
                         source_name=Path(args.csv).name)
    xlsx_path = build_xlsx(rows, summary, prefix.with_suffix(".xlsx"), args.title)
    print(json.dumps({
        "summary": summary.as_dict(),
        "pdf": {"path": str(pdf_path), "bytes": pdf_path.stat().st_size,
                "sha256": sha256_of(pdf_path)},
        "xlsx": {"path": str(xlsx_path), "bytes": xlsx_path.stat().st_size,
                 "sha256": sha256_of(xlsx_path)},
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
