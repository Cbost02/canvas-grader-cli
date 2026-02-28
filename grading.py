from __future__ import annotations
from typing import Any, Dict, List, Optional
import time
from canvas_grader.api import CanvasClient


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def is_missing(sub: Dict[str, Any]) -> bool:
    # Most reliable signal: no submitted_at
    return sub.get("submitted_at") is None


def email_for(sub: Dict[str, Any]) -> str:
    user = sub.get("user") or {}
    return str(user.get("login_id") or user.get("email") or "N/A")


def name_for(sub: Dict[str, Any]) -> str:
    user = sub.get("user") or {}
    return str(user.get("sortable_name") or user.get("name") or f"User {sub.get('user_id')}")


def current_score(sub: Dict[str, Any]) -> Optional[float]:
    sc = sub.get("score")
    try:
        return None if sc is None else float(sc)
    except Exception:
        return None


def run_grading_flow(
    client: CanvasClient,
    course_id: int,
    assignment_id: int,
    zero_missing: bool,
    full_credit_submitted: bool,
    fudge: float,
    dry_run: bool,
) -> None:
    assignment = client.get_assignment(course_id, assignment_id)
    max_points = float(assignment.get("points_possible") or 0.0)

    subs = client.get_submissions(course_id, assignment_id)

    print(f"\nAssignment: {assignment.get('name')}  (max = {max_points})")
    print(f"Submissions fetched: {len(subs)}\n")

    if zero_missing:
        n = 0
        for s in subs:
            if is_missing(s):
                uid = int(s["user_id"])
                if dry_run:
                    print(f"[dry-run] set 0 -> {name_for(s)} ({email_for(s)})")
                else:
                    client.grade_submission(course_id, assignment_id, uid, 0.0)
                    time.sleep(0.1)
                n += 1
        print(f"\nZeroed missing: {n}\n")

    if full_credit_submitted:
        n = 0
        for s in subs:
            if not is_missing(s):
                uid = int(s["user_id"])
                score = clamp(max_points + fudge, 0.0, max_points)
                if dry_run:
                    print(f"[dry-run] full credit {score} -> {name_for(s)} ({email_for(s)})")
                else:
                    client.grade_submission(course_id, assignment_id, uid, score)
                    time.sleep(0.1)
                n += 1
        print(f"\nFull-credited submitted: {n}\n")
        return

    print("Interactive mode:")
    print("  [Enter] skip   f=full credit   z=zero   s=set exact score   q=quit\n")

    for s in subs:
        uid = int(s["user_id"])
        nm = name_for(s)
        em = email_for(s)
        missing = is_missing(s)
        submitted_at = s.get("submitted_at")
        cur = current_score(s)

        status = "MISSING" if missing else "SUBMITTED"
        print(f"{nm} | {em} | {status} | submitted_at={submitted_at} | current_score={cur}")

        cmd = input("cmd: ").strip().lower()
        if cmd == "q":
            break
        if cmd == "":
            print()
            continue

        if cmd == "f":
            new_score = clamp(max_points + fudge, 0.0, max_points)
        elif cmd == "z":
            new_score = 0.0
        elif cmd == "s":
            raw = input("  exact score: ").strip()
            new_score = clamp(float(raw) + fudge, 0.0, max_points)
        else:
            print("  unknown cmd\n")
            continue

        if dry_run:
            print(f"[dry-run] would grade {new_score}\n")
        else:
            client.grade_submission(course_id, assignment_id, uid, new_score)
            print(f"  -> graded: {new_score}\n")
            time.sleep(0.1)