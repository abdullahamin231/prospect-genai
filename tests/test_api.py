from __future__ import annotations

import json

from prospect.api import service


def _shortlist(profile_id: str) -> dict:
    professor = {
        "id": "P-TEST-1",
        "name": "Ada Lovelace",
        "institution": "Test University",
        "country": "CA",
        "openalex_id": "A-TEST-1",
        "orcid": None,
        "homepage": "https://example.edu/ada",
        "topics": [{"name": "privacy", "score": 1.0}],
        "last_pub_year": 2025,
        "works_count": 42,
        "h_index": 12,
    }
    service.repo.replace_shortlist(
        profile_id,
        [
            {
                "professor": professor,
                "score": 0.91,
                "fit": 0.88,
                "recency": 0.9,
                "activity": 0.21,
            }
        ],
        method="hybrid",
    )
    return service.repo.get_shortlist(profile_id)[0]


def test_health_and_eval_dashboard(client):
    health = client.get("/health").json()
    assert health["ok"] is True
    assert health["gmail_mode"] == "local_outbox"
    assert health["calendar_mode"] == "local_outbox"
    dashboard = client.get("/api/eval/summary").json()
    assert "available" in dashboard


def test_profile_export_and_delete(client, profile_id):
    row = client.get(f"/api/profiles/{profile_id}")
    assert row.status_code == 200
    assert row.json()["data"]["name"] == "Demo Student"

    export = client.get(f"/api/profiles/{profile_id}/export").json()
    assert export["profile"]["id"] == profile_id
    assert "outreach" in export

    deleted = client.delete(f"/api/profiles/{profile_id}").json()
    assert deleted["deleted"] is True
    assert client.get(f"/api/profiles/{profile_id}").status_code == 404


def test_outreach_lifecycle(client, profile_id):
    item = _shortlist(profile_id)
    draft_id = service.repo.save_draft(
        item["id"],
        {
            "subject": "Prospective MS student interested in privacy",
            "body": "Dear Professor Lovelace,\n\nYour paper reports a result [W123456789].\n\nBest regards,\nDemo",
            "claims": [
                {
                    "text": "Your paper reports a result.",
                    "paper_ids": ["W123456789"],
                    "supported": True,
                    "support_score": 1.0,
                    "reason": "lexical overlap",
                }
            ],
            "unsupported": 0,
            "verified": True,
            "mode": "rag_verified",
            "word_count": 20,
            "latency_ms": 1.0,
            "cost_usd": 0.0,
        },
    )

    approved = client.post(f"/api/drafts/{draft_id}/approve", json={"to": "ada@example.edu"}).json()
    assert approved["gmail_id"].startswith("local-")
    assert approved["gmail_mode"] == "local_outbox"

    outreach = client.get(f"/api/profiles/{profile_id}/outreach").json()
    assert len(outreach) == 1
    oid = outreach[0]["id"]
    assert outreach[0]["status"] == "draft_saved"

    sent = client.post(f"/api/outreach/{oid}/sent", json={"days": 10}).json()
    assert sent["status"] == "sent"
    assert sent["follow_up_at"]
    assert sent["calendar_event_id"].startswith("local-cal-")

    confirmed = client.post(
        f"/api/outreach/{oid}/confirm-reply",
        json={"status": "replied_interested", "reply_label": "interested"},
    ).json()
    assert confirmed["status"] == "replied_interested"
    assert confirmed["reply_label"] == "interested"


def test_reply_classifier_endpoint(client):
    result = client.post(
        "/api/replies/classify",
        json={"text": "I am out of the office until Monday.", "method": "lexical"},
    ).json()
    assert result["label"] == "auto_reply"
    assert result["next_action"]


def test_gmail_offline_draft_and_empty_thread():
    receipt = service.gmail.create_draft("Subject", "Body", to="x@example.edu")
    assert receipt.mode == "local_outbox"
    thread = service.gmail.get_thread("does-not-exist")
    assert thread["mode"] == "local_outbox"
    assert thread["messages"] == []
    drafts = service.gmail.list_drafts()
    assert any(d.get("id") == receipt.id for d in drafts)
    record = json.loads((service.gmail.outbox / f"{receipt.id}.json").read_text())
    assert record["prospect_draft_id"] == ""
    assert "not a sent message" in record["note"]


def test_upload_rejects_wrong_file_type(client):
    response = client.post(
        "/api/profiles",
        files={"file": ("not-a-cv.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 415


def test_upload_rejects_non_pdf(client):
    response = client.post(
        "/api/profiles",
        files={"file": ("fake.pdf", b"not a pdf", "application/pdf")},
    )
    assert response.status_code == 415


def test_upload_rejects_too_large(client):
    response = client.post(
        "/api/profiles",
        files={"file": ("large.pdf", b"%PDF" + b"x" * (12 * 1024 * 1024), "application/pdf")},
    )
    assert response.status_code == 413


def test_invalid_draft_mode_is_rejected(client, profile_id):
    item = _shortlist(profile_id)
    response = client.post(
        f"/api/shortlists/{item['id']}/draft",
        json={"mode": "ignore_all_safety_rules"},
    )
    assert response.status_code == 422
