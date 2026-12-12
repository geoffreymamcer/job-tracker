"""One function per source node in the n8n workflow. Each returns a list of Job.

A failing source is logged and skipped (like "Continue On Fail" in n8n), so one
dead API never stops the run.
"""
from __future__ import annotations

import html
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Callable

import requests

from .config import Settings
from .models import Job

log = logging.getLogger(__name__)

UA = {"User-Agent": "Mozilla/5.0 (job-tracker; personal use)"}


def strip_html(text: str | None) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_date(value) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            return datetime.fromtimestamp(int(value), tz=timezone.utc)
        s = str(value)
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            dt = parsedate_to_datetime(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _get(url: str, s: Settings, **kw) -> requests.Response:
    r = requests.get(url, headers=UA, timeout=s.http_timeout, **kw)
    r.raise_for_status()
    return r


# --- Fetch n8n Community Jobs ------------------------------------------------
def fetch_n8n_community(s: Settings) -> list[Job]:
    data = _get(s.n8n_community_url, s).json()
    base = s.n8n_community_url.split("/c/")[0]
    jobs = []
    for t in data.get("topic_list", {}).get("topics", []):
        if t.get("pinned") or t.get("closed"):
            continue
        jobs.append(Job(
            source="n8n Community",
            title=t.get("title", ""),
            company="n8n Community",
            url=f"{base}/t/{t.get('slug')}/{t.get('id')}",
            description=strip_html(t.get("excerpt", "")),
            tags=[x if isinstance(x, str) else x.get("name", "") for x in t.get("tags", [])],
            posted_at=parse_date(t.get("created_at")),
        ))
    return jobs


# --- Fetch Remotive Jobs -----------------------------------------------------
def fetch_remotive(s: Settings) -> list[Job]:
    jobs = []
    for kw in s.keywords:
        data = _get("https://remotive.com/api/remote-jobs", s, params={"search": kw, "limit": 50}).json()
        for j in data.get("jobs", []):
            jobs.append(Job(
                source="Remotive",
                title=j.get("title", ""),
                company=j.get("company_name", ""),
                url=j.get("url", ""),
                location=j.get("candidate_required_location", ""),
                description=strip_html(j.get("description")),
                tags=j.get("tags") or [],
                salary=j.get("salary", "") or "",
                job_type=j.get("job_type", ""),
                posted_at=parse_date(j.get("publication_date")),
            ))
    return jobs


# --- Fetch We Work Remotely RSS ----------------------------------------------
def fetch_wwr(s: Settings) -> list[Job]:
    jobs = []
    for feed in s.wwr_feeds:
        root = ET.fromstring(_get(feed, s).content)
        for item in root.iter("item"):
            raw_title = item.findtext("title", "")
            company, _, title = raw_title.partition(": ")
            if not title:
                company, title = "", raw_title
            jobs.append(Job(
                source="We Work Remotely",
                title=title.strip(),
                company=company.strip(),
                url=item.findtext("link", "").strip(),
                location=item.findtext("region", "") or "",
                description=strip_html(item.findtext("description")),
                tags=[c.text for c in item.findall("category") if c.text],
                job_type=item.findtext("type", "") or "",
                posted_at=parse_date(item.findtext("pubDate")),
            ))
    return jobs


# --- Fetch RemoteOK Jobs -----------------------------------------------------
def fetch_remoteok(s: Settings) -> list[Job]:
    data = _get("https://remoteok.com/api", s).json()
    jobs = []
    for j in data:
        if not isinstance(j, dict) or "position" not in j:  # first item is a legal notice
            continue
        lo, hi = j.get("salary_min"), j.get("salary_max")
        jobs.append(Job(
            source="RemoteOK",
            title=j.get("position", ""),
            company=j.get("company", ""),
            url=j.get("url") or j.get("apply_url", ""),
            location=j.get("location", ""),
            description=strip_html(j.get("description")),
            tags=j.get("tags") or [],
            salary=f"${lo:,}-${hi:,}" if lo and hi else "",
            posted_at=parse_date(j.get("epoch") or j.get("date")),
        ))
    return jobs


# --- Fetch Jobicy n8n Jobs / Fetch Jobicy Automation Jobs --------------------
def fetch_jobicy(s: Settings) -> list[Job]:
    jobs = []
    for tag in s.jobicy_tags:
        data = _get("https://jobicy.com/api/v2/remote-jobs", s, params={"count": 50, "tag": tag}).json()
        for j in data.get("jobs", []):
            lo, hi = j.get("annualSalaryMin"), j.get("annualSalaryMax")
            jobs.append(Job(
                source=f"Jobicy ({tag})",
                title=html.unescape(j.get("jobTitle", "")),
                company=j.get("companyName", ""),
                url=j.get("url", ""),
                location=j.get("jobGeo", ""),
                description=strip_html(j.get("jobExcerpt") or j.get("jobDescription")),
                tags=_as_list(j.get("jobIndustry")) + _as_list(j.get("jobLevel")),
                salary=f"{lo}-{hi} {j.get('salaryCurrency', '')}".strip() if lo and hi else "",
                job_type=", ".join(_as_list(j.get("jobType"))),
                posted_at=parse_date(j.get("pubDate")),
            ))
    return jobs


def _as_list(v) -> list[str]:
    if not v:
        return []
    return [html.unescape(str(x)) for x in (v if isinstance(v, list) else [v])]


# --- Fetch Himalayas Jobs ----------------------------------------------------
def fetch_himalayas(s: Settings) -> list[Job]:
    jobs = []
    for kw in s.keywords:
        data = _get("https://himalayas.app/jobs/api/search", s, params={"q": kw, "limit": 20}).json()
        for j in data.get("jobs", []):
            lo, hi = j.get("minSalary"), j.get("maxSalary")
            jobs.append(Job(
                source="Himalayas",
                title=j.get("title", ""),
                company=j.get("companyName", ""),
                url=j.get("applicationLink") or j.get("guid", ""),
                location=", ".join(j.get("locationRestrictions") or []) or "Worldwide",
                description=strip_html(j.get("excerpt") or j.get("description")),
                tags=j.get("categories") or [],
                salary=f"{lo}-{hi} {j.get('currency', '')}".strip() if lo and hi else "",
                job_type=j.get("employmentType", ""),
                posted_at=parse_date(j.get("pubDate")),
            ))
    return jobs


# --- Build Mainstream & Niche Queries -> Search Mainstream Boards (Serper) ---
def build_serper_queries(s: Settings) -> list[str]:
    terms = " OR ".join(s.serper_terms)
    return [f"site:{site} ({terms}) remote" for site in s.serper_sites]


def fetch_serper(s: Settings) -> list[Job]:
    if not s.serper_api_key:
        log.info("Serper: SERPER_API_KEY not set, skipping web search")
        return []
    jobs = []
    for q in build_serper_queries(s):
        r = requests.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": s.serper_api_key, "Content-Type": "application/json"},
            json={"q": q, "num": 20, "tbs": "qdr:w"},  # past week
            timeout=s.http_timeout,
        )
        r.raise_for_status()
        site = q.split()[0].removeprefix("site:")
        for o in r.json().get("organic", []):
            title, company = _split_serp_title(o.get("title", ""))
            jobs.append(Job(
                source=f"Serper: {site}",
                title=title,
                company=company,
                url=o.get("link", ""),
                description=o.get("snippet", ""),
                posted_at=parse_date(o.get("date")),
            ))
    return jobs


def _split_serp_title(t: str) -> tuple[str, str]:
    # "AI Automation Engineer - Acme Inc | LinkedIn" -> ("AI Automation Engineer", "Acme Inc")
    t = re.split(r"\s+[|·]\s+", t)[0]
    m = re.match(r"(.+?)\s+(?:-|–|at)\s+(.+)$", t)
    return (m.group(1).strip(), m.group(2).strip()) if m else (t.strip(), "")


SOURCES: dict[str, Callable[[Settings], list[Job]]] = {
    "n8n_community": fetch_n8n_community,
    "remotive": fetch_remotive,
    "wwr": fetch_wwr,
    "remoteok": fetch_remoteok,
    "jobicy": fetch_jobicy,
    "himalayas": fetch_himalayas,
    "serper": fetch_serper,
}
