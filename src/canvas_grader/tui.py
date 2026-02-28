from __future__ import annotations

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, Static, ListView, ListItem, Label
from textual.reactive import reactive

from canvas_grader.api import CanvasClient
from canvas_grader.grading import clamp, is_missing, name_for, email_for, current_score


class StudentItem(ListItem):
    def __init__(self, sub: dict):
        super().__init__()
        self.sub = sub


class CanvasGraderTUI(App):
    CSS = """
    Screen { padding: 1; }
    .panel { border: round $accent; padding: 1; height: 1fr; }
    #left { width: 45%; }
    #right { width: 55%; }
    #status { height: auto; }
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("f", "full_credit", "Full Credit"),
        ("z", "zero", "Zero"),
        ("g", "zero_missing_bulk", "Zero Missing (Bulk)"),
        ("+", "fudge_up", "Fudge +0.5"),
        ("-", "fudge_down", "Fudge -0.5"),
        ("j", "down", "Down"),
        ("k", "up", "Up"),
    ]

    fudge: float = reactive(0.0)

    def __init__(self, client: CanvasClient, course_id: int, assignment_id: int, apply: bool):
        super().__init__()
        self.client = client
        self.course_id = course_id
        self.assignment_id = assignment_id
        self.apply = apply

        self.assignment: dict = {}
        self.max_points: float = 0.0
        self.subs: list[dict] = []

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="left", classes="panel"):
                yield Static("Students", id="status")
                yield ListView(id="students")
            with Vertical(id="right", classes="panel"):
                yield Static("Details", id="details")
        yield Footer()

    def on_mount(self) -> None:
        self.assignment = self.client.get_assignment(self.course_id, self.assignment_id)
        self.max_points = float(self.assignment.get("points_possible") or 0.0)
        self.subs = self.client.get_submissions(self.course_id, self.assignment_id)

        # Populate list
        lv = self.query_one("#students", ListView)
        for s in self.subs:
            status = "MISSING" if is_missing(s) else "SUBMITTED"
            nm = name_for(s)
            sc = current_score(s)
            line = f"{status:9} | {nm} | score={sc}"
            lv.append(StudentItem(s), Label(line))

        self._update_header()
        self._show_selected_details()

    def _update_header(self) -> None:
        mode = "APPLY" if self.apply else "DRY RUN"
        title = f"{self.assignment.get('name')} (max={self.max_points}) | mode={mode} | fudge={self.fudge:+.1f}"
        self.title = title

    def _selected_submission(self) -> dict | None:
        lv = self.query_one("#students", ListView)
        if lv.index is None or lv.index < 0 or lv.index >= len(self.subs):
            return None
        # ListView stores items in same order we appended
        item = lv.children[lv.index]
        if isinstance(item, StudentItem):
            return item.sub
        # If widget structure differs, fall back:
        return self.subs[lv.index]

    def _show_selected_details(self) -> None:
        s = self._selected_submission()
        if not s:
            return
        nm = name_for(s)
        em = email_for(s)
        status = "MISSING" if is_missing(s) else "SUBMITTED"
        sc = current_score(s)
        submitted_at = s.get("submitted_at")

        details = (
            f"Name: {nm}\n"
            f"Email/Login: {em}\n"
            f"Status: {status}\n"
            f"Submitted At: {submitted_at}\n"
            f"Current Score: {sc}\n\n"
            f"Hotkeys: f=full, z=zero, g=bulk zero missing, +/- fudge, j/k move, q quit"
        )
        self.query_one("#details", Static).update(details)

    def on_list_view_selected(self) -> None:
        self._show_selected_details()

    def action_down(self) -> None:
        lv = self.query_one("#students", ListView)
        lv.action_cursor_down()
        self._show_selected_details()

    def action_up(self) -> None:
        lv = self.query_one("#students", ListView)
        lv.action_cursor_up()
        self._show_selected_details()

    def _grade(self, user_id: int, score: float) -> None:
        if not self.apply:
            return
        self.client.grade_submission(self.course_id, self.assignment_id, user_id, score)

    def action_full_credit(self) -> None:
        s = self._selected_submission()
        if not s:
            return
        uid = int(s["user_id"])
        score = clamp(self.max_points + self.fudge, 0.0, self.max_points)
        self._grade(uid, score)
        self._update_header()

    def action_zero(self) -> None:
        s = self._selected_submission()
        if not s:
            return
        uid = int(s["user_id"])
        self._grade(uid, 0.0)
        self._update_header()

    def action_zero_missing_bulk(self) -> None:
        for s in self.subs:
            if is_missing(s):
                uid = int(s["user_id"])
                self._grade(uid, 0.0)
        self._update_header()

    def action_fudge_up(self) -> None:
        self.fudge = round(self.fudge + 0.5, 1)
        self._update_header()

    def action_fudge_down(self) -> None:
        self.fudge = round(self.fudge - 0.5, 1)
        self._update_header()


def run_tui(client: CanvasClient, course_id: int, assignment_id: int, apply: bool) -> None:
    CanvasGraderTUI(client, course_id, assignment_id, apply).run()