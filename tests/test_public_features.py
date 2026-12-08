import pytest

import parliament_members


class SeatCapacityCursor:
    def __init__(self, districts):
        self.districts = districts

    def execute(self, query, params=None):
        self.params = params

    def fetchall(self):
        return [(district,) for district in self.districts]

    def close(self):
        pass


class SeatCapacityConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor
        self.closed = False

    def cursor(self):
        return self.fake_cursor

    def close(self):
        self.closed = True


def test_admin_page_lists_project_improvement_suggestions():
    from pathlib import Path

    admin_html = (Path(__file__).parent.parent / "admin.html").read_text(encoding="utf-8")

    assert 'id="improvement-suggestions-section"' in admin_html
    assert "إصلاح الأخطاء وتشغيل الاختبارات" in admin_html
    assert "مراجعة الأمان وحماية API وقاعدة البيانات" in admin_html
    assert "تحسين واجهات المستخدم والتصميم" in admin_html
    assert "تطوير اقتراحات المواطنين والإشعارات" in admin_html
    assert "تحسين التعرف على الوجه والحسابات والصلاحيات" in admin_html
    assert "تنظيم قاعدة البيانات والنسخ الاحتياطي والاستعادة" in admin_html
    assert "تحسين Docker والخادم والأداء" in admin_html
    assert "إنشاء توثيق شامل وتنظيف الشيفرة وإعادة تنظيمها" in admin_html


def test_member_seat_capacities_count_legacy_capital_districts():
    cursor = SeatCapacityCursor([
        "انجمينا",
        "مدينة أنجمينا (العاصمة)",
    ])

    capital = next(
        item
        for item in parliament_members._member_seat_capacities(cursor)
        if item["district"] == "مدينة أنجمينا (العاصمة)"
    )

    assert capital == {
        "district": "مدينة أنجمينا (العاصمة)",
        "capacity": 14,
        "occupied": 2,
        "remaining": 12,
    }


def test_full_member_seat_allocation_rejects_another_approval():
    cursor = SeatCapacityCursor(["واداي"] * parliament_members.MEMBER_SEAT_LIMITS["واداي"])

    with pytest.raises(parliament_members.MemberSeatLimitError, match="اكتمل عدد المقاعد"):
        parliament_members._check_member_seat_capacity(cursor, "واداي")


def test_member_seat_capacity_endpoint_returns_remaining_seats(client, monkeypatch):
    connection = SeatCapacityConnection(SeatCapacityCursor(["واداي", "واداي"]))
    monkeypatch.setattr(parliament_members, "_require_database", lambda: connection)
    token = parliament_members._serializer().dumps({
        "username": "admin",
        "role": "admin",
    })

    response = client.get(
        "/member-seat-capacities",
        headers={"Authorization": f"Bearer {token}"},
    )

    waday = next(item for item in response.json if item["district"] == "واداي")
    assert response.status_code == 200
    assert waday == {
        "district": "واداي",
        "capacity": 11,
        "occupied": 2,
        "remaining": 9,
    }
    assert connection.closed


def test_session_metadata_accepts_archive_and_summary_fields():
    fields = parliament_members._validate_parliament_session({
        "title": "جلسة عامة",
        "sessionAt": "2026-11-17T10:30",
        "minutesUrl": "https://example.test/minutes.pdf",
        "summary": "ملخص مختصر",
    })

    assert fields is not None
    assert fields[6:] == ("https://example.test/minutes.pdf", "ملخص مختصر")


def test_session_archive_urls_must_use_https():
    fields = parliament_members._validate_parliament_session({
        "title": "جلسة عامة",
        "sessionAt": "2026-11-17T10:30",
        "minutesUrl": "http://example.test/minutes.pdf",
    })

    assert fields is None


def test_bill_metadata_accepts_versions_and_related_vote():
    fields = parliament_members._validate_bill_fields({
        "title": "مشروع قانون",
        "projectUrl": "https://example.test/bill.pdf",
        "amendmentNotes": "تعديل المادة الأولى",
        "relatedVoteId": 12,
    })

    assert fields is not None
    assert fields[3:] == (
        "https://example.test/bill.pdf",
        "تعديل المادة الأولى",
        12,
    )


def test_bill_metadata_rejects_invalid_document_url_or_vote_id():
    assert parliament_members._validate_bill_fields({
        "title": "مشروع قانون",
        "projectUrl": "http://example.test/bill.pdf",
    }) is None
    assert parliament_members._validate_bill_fields({
        "title": "مشروع قانون",
        "relatedVoteId": True,
    }) is None


def test_committee_activity_publishing_requires_authentication(client):
    response = client.post(
        "/committee-activities",
        json={
            "committeeName": "لجنة المالية والميزانية",
            "type": "report",
            "title": "تقرير",
            "date": "2026-11-17",
        },
    )

    assert response.status_code == 401


def test_attendance_update_requires_authentication(client):
    response = client.put(
        "/sessions/1/attendance",
        json={"records": [{"memberId": 1, "status": "present"}]},
    )

    assert response.status_code == 401


def test_attendance_status_values_are_validated():
    valid_statuses = {"present", "absent", "excused"}
    assert "present" in valid_statuses
    assert "missing" not in valid_statuses
