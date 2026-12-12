"""Offline end-to-end test: every source is fed a canned response.

Run:  python -m pytest tests -q
"""
from datetime import datetime, timedelta, timezone
from unittest import mock

import pytest

from job_tracker import main as main_mod
from job_tracker import outputs, sources
from job_tracker.config import Settings

NOW = datetime.now(timezone.utc)
ISO = NOW.isoformat()

RESPONSES = {
    "community.n8n.io": {"topic_list": {"topics": [
        {"id": 1, "slug": "about-jobs", "title": "About the Jobs category", "pinned": True},
        {"id": 42, "slug": "need-n8n-expert", "title": "Need n8n expert for CRM workflows",
         "created_at": ISO, "excerpt": "Looking for an n8n developer, worldwide, APIs + webhooks"},
    ]}},
    "remotive.com": {"jobs": [
        {"id": 7, "url": "https://remotive.com/remote-jobs/ai-automation-7?utm_source=x",
         "title": "AI Automation Engineer (n8n)", "company_name": "Acme",
         "candidate_required_location": "Worldwide", "description": "<p>Build AI agents with n8n and OpenAI</p>",
         "tags": ["n8n", "python"], "publication_date": ISO},
        {"id": 8, "url": "https://remotive.com/remote-jobs/accountant-8", "title": "Accountant",
         "company_name": "Beta", "candidate_required_location": "USA", "description": "Excel",
         "publication_date": ISO},
    ]},
    "remoteok.com": [
        {"legal": "notice"},
        {"position": "Voice AI Agent Developer", "company": "Callbot", "url": "https://remoteok.com/l/1",
         "location": "US only", "description": "Vapi, Retell, voice agent", "tags": ["ai"], "epoch": int(NOW.timestamp())},
        {"position": "Old n8n job", "company": "Stale", "url": "https://remoteok.com/l/2",
         "description": "n8n", "epoch": int((NOW - timedelta(days=60)).timestamp())},
    ],
    "jobicy.com": {"jobs": [
        {"id": 9, "url": "https://jobicy.com/jobs/9", "jobTitle": "Shopify &amp; API Integration Specialist",
         "companyName": "Shopz", "jobGeo": "Anywhere", "jobExcerpt": "Shopify, webhooks, automation",
         "jobIndustry": ["Dev"], "jobType": ["full-time"], "pubDate": ISO},
    ]},
    "himalayas.app": {"jobs": [
        # same role as Remotive's, different URL: must be deduped by company+title
        {"title": "AI Automation Engineer (n8n)", "companyName": "Acme", "applicationLink": "https://himalayas.app/x",
         "locationRestrictions": [], "excerpt": "n8n", "pubDate": int(NOW.timestamp())},
    ]},
    "google.serper.dev": {"organic": [
        {"title": "n8n Workflow Developer - Globex | LinkedIn", "link": "https://www.linkedin.com/jobs/view/123?trk=abc",
         "snippet": "Remote, Philippines. n8n, Make.com, API integrations"},
    ]},
}

RSS = f"""<?xml version="1.0"?><rss><channel>
<item><title>Initech: n8n Automation Specialist</title><link>https://weworkremotely.com/remote-jobs/initech-n8n</link>
<region>Anywhere in the World</region><description>&lt;p&gt;n8n, Zapier, AI agents&lt;/p&gt;</description>
<pubDate>{NOW.strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate></item>
</channel></rss>"""


class FakeResp:
    def __init__(self, url):
        self.url = url
        self.content = RSS.encode()

    def raise_for_status(self):
        pass

    def json(self):
        return next(v for k, v in RESPONSES.items() if k in self.url)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "jobs.db"))
    monkeypatch.setenv("SERPER_API_KEY", "test")
    monkeypatch.setenv("SERPER_SITES", "linkedin.com/jobs")
    monkeypatch.setenv("JOB_KEYWORDS", "n8n")
    monkeypatch.setenv("JOBICY_TAGS", "n8n")
    monkeypatch.setenv("WWR_FEEDS", "https://weworkremotely.com/x.rss")
    for k in ("SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO", "GOOGLE_SHEET_ID"):
        monkeypatch.setenv(k, "")
    with mock.patch.object(sources.requests, "get", side_effect=lambda url, **kw: FakeResp(url)), \
         mock.patch.object(sources.requests, "post", side_effect=lambda url, **kw: FakeResp(url)):
        yield


def test_full_run_then_dedupe(env):
    with mock.patch.object(main_mod, "send_email") as email, mock.patch.object(main_mod, "append_to_sheet") as sheet:
        new = main_mod.run_once()
    titles = {j.title for j in new}
    assert "AI Automation Engineer (n8n)" in titles
    assert "n8n Automation Specialist" in titles            # WWR "Company: Title" split
    assert "Shopify & API Integration Specialist" in titles  # html unescaped
    assert "Need n8n expert for CRM workflows" in titles     # pinned topic skipped
    assert "n8n Workflow Developer" in titles                # Serper title parsing
    assert "Accountant" not in titles                         # low score
    assert "Old n8n job" not in titles                        # too old
    assert sum(j.title == "AI Automation Engineer (n8n)" for j in new) == 1  # cross-source dedupe
    assert new == sorted(new, key=lambda j: -j.score)
    email.assert_called_once()
    sheet.assert_called_once()

    # second run: everything already in the DB, nothing is sent
    with mock.patch.object(main_mod, "send_email") as email:
        assert main_mod.run_once() == []
    email.assert_not_called()


def test_us_only_is_penalised(env):
    new = main_mod.run_once(dry_run=True)
    voice = next((j for j in new if "Voice" in j.title), None)
    assert voice is None or "location-restricted" in voice.score_reasons


def test_failing_source_does_not_stop_run(env):
    with mock.patch.dict(main_mod.SOURCES, {"remotive": mock.Mock(side_effect=RuntimeError("boom"))}):
        new = main_mod.run_once(dry_run=True)
    assert new  # other sources still delivered


def test_digest_and_sheet_row():
    s = Settings.from_env()
    j = sources.Job(source="X", title="n8n dev <script>", company="Acme", url="https://a.b/c", score=9)
    subject, text, body = outputs.build_digest([j], s)
    assert "1 new" in subject and "&lt;script&gt;" in body
    row = outputs.map_for_sheet(j, s)
    assert len(row) == len(outputs.SHEET_COLUMNS) and row[-1] == "New"
