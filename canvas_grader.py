import os
import sys
import time
import requests
from typing import Any, Dict, List, Optional, Tuple

BASE_URL = os.environ.get("CANVAS_BASE_URL", "").rstrip("/")
TOKEN = os.environ.get("CANVAS_TOKEN", "")

if not BASE_URL or not TOKEN:
    print("Missing CANVAS_BASE_URL and/or CANVAS_TOKEN env vars.")
    sys.exit(1)

HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def _raise_for_api(r: requests.Response) -> None:
    if r.status_code >= 400:
        try:
            payload = r.json()
        except Exception:
            payload = r.text
        raise RuntimeError(f"Canvas API error {r.status_code}: {payload}")


def _paginate(url: str, params: Optional[dict] = None) -> List[dict]:
    out: List[dict] = []
    while url:
        r = requests.get(url, headers=HEADERS, params=params)
        _raise_for_api(r)
        out.extend(r.json())
        # Canvas pagination uses Link header
        next_url = None
        link = r.headers.get("Link", "")
        if link:
            parts = [p.strip() for p in link.split(",")]
            for p in parts:
                if 'rel="next"' in p:
                    next_url = p[p.find("<") + 1 : p.find(">")]
                    break
        url = next_url
        params = None  # only send params on first page
    return out


def get_assignment(course_id: int, assignment_id: int) -> Dict[str, Any]:
    url = f"{BASE_URL}/api/v1/courses/{course_id}/assignments/{assignment_id}"
    r = requests.get(url, headers=HEADERS)
    _raise_for_api(r)
    return r.json()


def get_submissions(course_id: int, assignment_id: int) -> List[Dict[str, Any]]:
    # include[]=user pulls name/login_id; include[]=submission_history helpful sometimes
    url = f"{BASE_URL}/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions"
    params = {
        "per_page": 100,
        "include[]": ["user"],
    }
    return _paginate(url, params=params)


def grade_submission(
    course_id: int,
    assignment_id: int,
    user_id: int,
    posted_grade: float
) -> None:
    url = f"{BASE_URL}/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/{user_id}"
    data = {"submission[posted_grade]": str(posted_grade)}
    r = requests.put(url, headers=HEADERS, data=data)
    _raise_for_api(r)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def is_missing(sub: Dict[str, Any]) -> bool:
    """
    Canvas fields vary by config, but these are commonly reliable:
    - workflow_state: "unsubmitted" when missing
    - submitted_at: None when missing
    """
    if sub.get("submitted_at") is None:
        # covers truly missing; also covers some "not started"
        return sub.get("workflow_state") in (None, "unsubmitted", "missing", "graded", "submitted") or True
    return False


def current_score(sub: Dict[str, Any]) -> Optional[float]:
    # 'score' is numeric, may be None
    sc = sub.get("score")
    try:
        return None if sc is None else float(sc)
    except Exception:
        return None


def email_for(sub: Dict[str, Any]) -> str:
    user = sub.get("user") or {}
    # Often the best you can get without extra permissions is login_id (frequently the email)
    return str(user.get("login_id") or user.get("email") or "N/A")


def name_for(sub: Dict[str, Any]) -> str:
    user = sub.get("user") or {}
    return str(user.get("sortable_name") or user.get("name") or f"User {sub.get('user_id')}")


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: python canvas_grader.py <course_id> <assignment_id>")
        sys.exit(1)

    course_id = int(sys.argv[1])
    assignment_id = int(sys.argv[2])

    assignment = get_assignment(course_id, assignment_id)
    max_points = float(assignment.get("points_possible") or 0.0)

    subs = get_submissions(course_id, assignment_id)

    print(f"\nAssignment: {assignment.get('name')}  (max = {max_points})")
    print(f"Submissions fetched: {len(subs)}\n")

    # --- bulk actions ---
    # 1) Give 0 to missing
    choice = input("Bulk: give 0 to MISSING/unsubmitted? (y/n): ").strip().lower()
    if choice == "y":
        count = 0
        for s in subs:
            if is_missing(s):
                uid = int(s["user_id"])
                grade_submission(course_id, assignment_id, uid, 0.0)
                count += 1
                # gentle pacing to avoid rate limits
                time.sleep(0.1)
        print(f"Set 0 for {count} missing submissions.\n")

    # 2) Fudge modifier
    fudge_raw = input("Bulk: fudge modifier (e.g., +2, -1.5, or 0 for none): ").strip()
    try:
        fudge = float(fudge_raw)
    except Exception:
        print("Invalid fudge; using 0.")
        fudge = 0.0

    # 3) Optional bulk full-credit for submitted
    bulk_full = input("Bulk: set FULL credit for students who DID submit? (y/n): ").strip().lower()

    # --- per-student pass (no scrolling: just read and choose) ---
    print("\nNow stepping through students. Commands:")
    print("  [Enter] skip   f = full credit   z = zero   s = set exact score   q = quit\n")

    for s in subs:
        uid = int(s["user_id"])
        nm = name_for(s)
        em = email_for(s)
        submitted_at = s.get("submitted_at")
        missing = is_missing(s)
        cur = current_score(s)

        status = "MISSING" if missing else "SUBMITTED"
        print(f"{nm}  |  {em}  |  {status}  |  submitted_at={submitted_at}  |  current_score={cur}")

        # If bulk full credit requested, apply to submitted right away (with fudge)
        if bulk_full == "y" and not missing:
            new_score = clamp(max_points + fudge, 0.0, max_points)
            grade_submission(course_id, assignment_id, uid, new_score)
            print(f"  -> graded: {new_score}\n")
            time.sleep(0.1)
            continue

        cmd = input("cmd: ").strip().lower()
        if cmd == "q":
            break
        elif cmd == "":
            print()
            continue
        elif cmd == "f":
            new_score = clamp(max_points + fudge, 0.0, max_points)
            grade_submission(course_id, assignment_id, uid, new_score)
            print(f"  -> graded: {new_score}\n")
        elif cmd == "z":
            grade_submission(course_id, assignment_id, uid, 0.0)
            print("  -> graded: 0\n")
        elif cmd == "s":
            val = input("  exact score: ").strip()
            try:
                new_score = clamp(float(val) + fudge, 0.0, max_points)
            except Exception:
                print("  invalid score\n")
                continue
            grade_submission(course_id, assignment_id, uid, new_score)
            print(f"  -> graded: {new_score}\n")
        else:
            print("  unknown cmd\n")

        time.sleep(0.1)

    print("Done.")


if __name__ == "__main__":
    main()