from __future__ import annotations
from typing import Dict, List, Optional
from notion_client import Client


DEFAULT_PROP_NAMES = {
    "title": "Nom",
    "url": "URL",
    "views": "Vues",
    "likes": "Likes",
    "comments": "Commentaires",
    "published": "Date de publication",
    "id": "ID",
    # "duration" is optional: only used if mapped via NOTION_PROP_DURATION
}


class NotionVideos:
    def __init__(self, token: str, database_id: str, property_names: Optional[Dict[str, str]] = None):
        self.client = Client(auth=token)
        self.database_id = database_id
        self.props = {**DEFAULT_PROP_NAMES, **(property_names or {})}

    def _build_properties(self, video: Dict) -> Dict:
        props = {
            self.props["title"]: {"title": [{"text": {"content": video["title"] or "Sans titre"}}]},
            self.props["url"]: {"url": video["url"]},
            self.props["views"]: {"number": video["viewCount"]},
            self.props["likes"]: {"number": video["likeCount"]},
            self.props["comments"]: {"number": video["commentCount"]},
            self.props["published"]: {"date": {"start": video["publishedAt"]}},
            self.props["id"]: {"rich_text": [{"type": "text", "text": {"content": video["id"]}}]},
        }
        # Optionally include duration if the DB has such a column mapped
        if "duration" in self.props and "durationSeconds" in video:
            props[self.props["duration"]] = {"number": int(video["durationSeconds"])}
        return props

    def find_page_by_video_id(self, video_id: str) -> Optional[str]:
        """Return page_id if a row with property ID == video_id exists."""
        res = self.client.databases.query(
            **{
                "database_id": self.database_id,
                "filter": {
                    "property": self.props["id"],
                    "rich_text": {"equals": video_id},
                },
            }
        )
        results = res.get("results", [])
        if not results:
            return None
        return results[0]["id"]

    def upsert_video(self, video: Dict) -> str:
        existing = self.find_page_by_video_id(video["id"])
        props = self._build_properties(video)
        if existing:
            self.client.pages.update(page_id=existing, properties=props)
            return existing
        res = self.client.pages.create(parent={"database_id": self.database_id}, properties=props)
        return res["id"]

    def _query_all_sorted(self) -> List[Dict]:
        """Return all pages sorted by published date desc, with pagination."""
        results: List[Dict] = []
        start_cursor: Optional[str] = None
        while True:
            payload = {
                "database_id": self.database_id,
                "sorts": [
                    {"property": self.props["published"], "direction": "descending"}
                ],
            }
            if start_cursor:
                payload["start_cursor"] = start_cursor
            res = self.client.databases.query(**payload)
            results.extend(res.get("results", []))
            if not res.get("has_more"):
                break
            start_cursor = res.get("next_cursor")
        return results

    def prune(self, keep: int) -> int:
        """Archive all but the N most recent pages. Returns number archived."""
        if keep <= 0:
            return 0
        pages = self._query_all_sorted()
        to_archive = pages[keep:]
        count = 0
        for p in to_archive:
            self.client.pages.update(page_id=p["id"], archived=True)
            count += 1
        return count

    def prune_by_duration(self, min_seconds: int) -> int:
        """Archive pages with duration < min_seconds or missing. Requires a mapped duration property."""
        if "duration" not in self.props:
            return 0
        count = 0
        start_cursor: Optional[str] = None
        while True:
            payload = {
                "database_id": self.database_id,
                "filter": {
                    "or": [
                        {
                            "property": self.props["duration"],
                            "number": {"less_than": min_seconds},
                        },
                        {
                            "property": self.props["duration"],
                            "number": {"is_empty": True},
                        },
                    ]
                },
            }
            if start_cursor:
                payload["start_cursor"] = start_cursor
            res = self.client.databases.query(**payload)
            for p in res.get("results", []):
                self.client.pages.update(page_id=p["id"], archived=True)
                count += 1
            if not res.get("has_more"):
                break
            start_cursor = res.get("next_cursor")
        return count

    def prune_by_duration_max(self, max_seconds: int) -> int:
        """Archive pages with duration > max_seconds. Requires a mapped duration property."""
        if "duration" not in self.props:
            return 0
        count = 0
        start_cursor: Optional[str] = None
        while True:
            payload = {
                "database_id": self.database_id,
                "filter": {
                    "property": self.props["duration"],
                    "number": {"greater_than": max_seconds},
                },
            }
            if start_cursor:
                payload["start_cursor"] = start_cursor
            res = self.client.databases.query(**payload)
            for p in res.get("results", []):
                self.client.pages.update(page_id=p["id"], archived=True)
                count += 1
            if not res.get("has_more"):
                break
            start_cursor = res.get("next_cursor")
        return count
