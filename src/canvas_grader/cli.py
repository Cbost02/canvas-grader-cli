import argparse
import os
from canvas_grader.api import CanvasClient
from canvas_grader.grading import run_grading_flow


def main() -> None:
    parser = argparse.ArgumentParser(prog="canvas-grader", description="CLI to speed up Canvas grading.")
    parser.add_argument("--course", type=int, required=True, help="Canvas course id")
    parser.add_argument("--assignment", type=int, required=True, help="Canvas assignment id")
    parser.add_argument("--zero-missing", action="store_true", help="Set 0 for missing/unsubmitted")
    parser.add_argument("--full-credit-submitted", action="store_true", help="Set full credit for submitted students")
    parser.add_argument("--fudge", type=float, default=0.0, help="Add/subtract points (e.g., 2, -1.5)")
    parser.add_argument("--apply", action="store_true", help="Actually write grades to Canvas (otherwise dry-run)")
    parser.add_argument("--tui", action="store_true", help="Launch terminal UI")

    args = parser.parse_args()

    base_url = os.environ.get("CANVAS_BASE_URL", "").rstrip("/")
    token = os.environ.get("CANVAS_TOKEN", "")
    if not base_url or not token:
        raise SystemExit("Set CANVAS_BASE_URL and CANVAS_TOKEN environment variables first.")

    client = CanvasClient(base_url=base_url, token=token)
    
    if args.tui:
        from canvas_grader.tui import run_tui
        run_tui(client, args.course, args.assignment, apply=args.apply)
        return
    

    run_grading_flow(
        client=client,
        course_id=args.course,
        assignment_id=args.assignment,
        zero_missing=args.zero_missing,
        full_credit_submitted=args.full_credit_submitted,
        fudge=args.fudge,
        dry_run=not args.apply,
    )


if __name__ == "__main__":
    main()