from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import requests


@dataclass
class CanvasClient:
    base_url: str
    token: str

    @property
    def headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def _raise(self, r: requests.Response) -> None:
        if r.status_code >= 400:
            try:
                payload = r.json()
            except Exception:
                payload = r.text
            raise RuntimeError(f"Canvas API error {r.status_code}: {payload}")

    def _paginate(self, url: str, params: Optional[dict] = None) -> List[dict]:
        out: List[dict] = []
        while url:
            r = requests.get(url, headers=self.headers, params=params)
            self._raise(r)
            out.extend(r.json())

            next_url = None
            link = r.headers.get("Link", "")
            if link:
                for part in [p.strip() for p in link.split(",")]:
                    if 'rel="next"' in part:
                        next_url = part[part.find("<") + 1 : part.find(">")]
                        break

            url = next_url
            params = None
        return out

    def get_assignment(self, course_id: int, assignment_id: int) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/courses/{course_id}/assignments/{assignment_id}"
        r = requests.get(url, headers=self.headers)
        self._raise(r)
        return r.json()

    def get_submissions(self, course_id: int, assignment_id: int) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions"
        params = {"per_page": 100, "include[]": ["user"]}
        return self._paginate(url, params=params)

    def grade_submission(self, course_id: int, assignment_id: int, user_id: int, posted_grade: float) -> None:
        url = f"{self.base_url}/api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/{user_id}"
        data = {"submission[posted_grade]": str(posted_grade)}
        r = requests.put(url, headers=self.headers, data=data)
        self._raise(r)