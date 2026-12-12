from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit


@dataclass
class Job:
    source: str
    title: str
    company: str
    url: str
    location: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    salary: str = ""
    job_type: str = ""
    posted_at: datetime | None = None
    score: int = 0
    score_reasons: list[str] = field(default_factory=list)

    @property
    def job_key(self) -> str:
        """Stable dedup key: the cleaned URL, so the same posting is never stored twice."""
        return hashlib.sha1(canonical_url(self.url).encode()).hexdigest()

    @property
    def fuzzy_key(self) -> str:
        """Catches the same role cross-posted on two boards (same company + title)."""
        norm = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
        return hashlib.sha1(f"{norm(self.company)}|{norm(self.title)}".encode()).hexdigest()

    def to_row(self) -> dict:
        d = asdict(self)
        d["tags"] = ", ".join(self.tags)
        d["score_reasons"] = ", ".join(self.score_reasons)
        d["posted_at"] = self.posted_at.isoformat() if self.posted_at else ""
        d["job_key"] = self.job_key
        return d


_TRACKING = re.compile(r"^(utm_|ref|refId|trackingId|trk|src)", re.I)


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = "&".join(
        p for p in parts.query.split("&") if p and not _TRACKING.match(p.split("=", 1)[0])
    )
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), query, ""))
