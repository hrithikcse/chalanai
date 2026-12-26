"""Measure extraction accuracy on labelled receipts.

    python -m eval.run --draft eval/private     # let the AI write draft labels, then correct them by hand
    python -m eval.run eval/private             # score the AI against the labels

A dataset is a folder of receipts, each with a .json label of the same name (InvoiceData format).
"""
import argparse
import asyncio
import sys
from datetime import date
from pathlib import Path

from app.config import get_settings
from app.schemas import InvoiceData
from app.services.errors import ExtractionError
from app.services.file_utils import ALLOWED_TYPES, prepare_image, sniff_mime
from app.services.pipeline import extract_checked

from .metrics import FIELDS, ReceiptScore, score_receipt

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}


def receipts(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in SUFFIXES)


async def extract_file(path: Path) -> InvoiceData:
    content = path.read_bytes()
    mime = sniff_mime(content)
    if mime not in ALLOWED_TYPES:
        raise ExtractionError("Unsupported file type.")
    if mime != "application/pdf":
        content, mime = prepare_image(content)
    return await extract_checked(content, mime)


def report(scores: dict[str, ReceiptScore], failed: dict[str, str], model: str) -> str:
    lines = [
        f"# Extraction accuracy — `{model}`", "",
        f"{date.today().isoformat()} · {len(scores) + len(failed)} receipts · {len(failed)} failed to process", "",
        "| Field | Correct | Accuracy |", "|---|---|---|",
    ]
    for name in FIELDS:
        total = sum(s.total[name] for s in scores.values())
        correct = sum(s.correct[name] for s in scores.values())
        if total:
            lines.append(f"| {name} | {correct}/{total} | {correct / total:.1%} |")
    if scores:
        perfect = sum(not s.wrong_numbers for s in scores.values())
        silent = [n for n, s in scores.items() if s.silent_error]
        lines += [
            "", f"- **Receipts with every number right:** {perfect}/{len(scores)}",
            f"- **Silent errors** (any field is wrong but the app says Verified): {len(silent)}/{len(scores)}"
            + (f" — {', '.join(silent)}" if silent else ""),
            f"- Errors the automatic checks missed (caught only because Bengali receipts need confirmation, or silent): "
            f"{sum(s.undetected for s in scores.values())}/{len(scores)}",
            f"- Extra rows invented by the AI: {sum(s.extra_rows for s in scores.values())}",
        ]
    wrong = [f"- `{n}`: {'; '.join(s.details)} [{s.status}]" for n, s in scores.items() if s.details]
    wrong += [f"- `{n}`: failed — {reason}" for n, reason in failed.items()]
    if wrong:
        lines += ["", "## Mistakes (correct -> AI) [app status]", *wrong]
    lines += ["", "Vendor and item names count as correct at 85% character similarity or more; numbers must match exactly."]
    return "\n".join(lines) + "\n"


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--draft", action="store_true", help="write draft labels for unlabelled receipts")
    parser.add_argument("--delay", type=float, default=0, help="seconds between calls (for free-tier rate limits)")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.ai_configured:
        print("Set an API key in backend/.env first.", file=sys.stderr)
        return 1
    if not args.dataset.is_dir():
        print(f"No such folder: {args.dataset}", file=sys.stderr)
        return 1

    scores: dict[str, ReceiptScore] = {}
    failed: dict[str, str] = {}
    quota_failures = 0
    todo = [p for p in receipts(args.dataset) if p.with_suffix(".json").exists() != args.draft]
    if not todo:
        print("Nothing to do: no " + ("unlabelled" if args.draft else "labelled") + " receipts found.", file=sys.stderr)
        return 1

    for index, path in enumerate(todo):
        if index and args.delay:
            await asyncio.sleep(args.delay)
        label = path.with_suffix(".json")
        try:
            if args.draft:
                data = await extract_file(path)
                label.write_text(data.model_dump_json(indent=2) + "\n", encoding="utf-8")
                print(f"draft  {label.name}  <- check every value against the receipt")
                continue
            expected = InvoiceData.model_validate_json(label.read_text(encoding="utf-8"))
            scores[path.name] = score_receipt(expected, await extract_file(path), settings.total_tolerance)
            print(f"{'ok   ' if not scores[path.name].details else 'wrong'}  {path.name}")
        except ExtractionError as exc:
            failed[path.name] = str(exc)
            print(f"FAILED {path.name}: {exc}")
            quota_failures += exc.code in ("rate_limit", "daily_quota")
            if exc.code == "daily_quota" or quota_failures >= 3:
                print("Stopping: the AI quota is used up. The report covers only the receipts read so far.")
                break

    if not args.draft:
        text = report(scores, failed, settings.model_name)
        out = args.dataset / "RESULTS.md"
        out.write_text(text, encoding="utf-8")
        print("\n" + text + f"\nSaved to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
