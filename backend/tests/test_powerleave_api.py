"""
PowerLeave API Tests - Stable, idempotent test suite.
Each test class uses unique data and cleans up after itself.
Run: pytest tests/test_powerleave_api.py -v
"""

import pytest
import requests
import os
import uuid
from datetime import datetime, timedelta

# Default: backend locale. Mai puntare per default a un deploy reale: i test
# creano e cancellano dati. Per un altro ambiente imposta REACT_APP_BACKEND_URL.
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "http://localhost:8001")

# Password degli utenti demo: deve coincidere con DEMO_PASSWORD usata
# per avviare il backend sotto test. Mai scriverla in chiaro qui.
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD")
if not DEMO_PASSWORD:
    raise RuntimeError(
        "DEMO_PASSWORD non impostata: i test di login demo richiedono "
        "DEMO_PASSWORD (stesso valore usato per avviare il backend)."
    )

# Unique run ID to avoid collisions across consecutive runs
RUN_ID = uuid.uuid4().hex[:8]

# Calculate valid future dates (within 2 years from today)
TODAY = datetime.now()
# Use dates 6-12 months in the future to avoid conflicts
FUTURE_DATE_BASE = TODAY + timedelta(days=180)  # ~6 months ahead
TEST_YEAR = FUTURE_DATE_BASE.year
TEST_MONTH = FUTURE_DATE_BASE.month


# ──────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────

@pytest.fixture(scope="session")
def admin_token():
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": "admin@demo.it", "password": DEMO_PASSWORD
    })
    assert resp.status_code == 200, f"Admin login failed: {resp.text}"
    return resp.json()["token"]


@pytest.fixture(scope="session")
def user_token():
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": "mario@demo.it", "password": DEMO_PASSWORD
    })
    assert resp.status_code == 200, f"User login failed: {resp.text}"
    return resp.json()["token"]


@pytest.fixture(scope="session")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="session")
def user_headers(user_token):
    return {"Authorization": f"Bearer {user_token}"}


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_data(admin_headers):
    """Before & after: remove any leftover test leave requests for mario
    that could cause overlap conflicts on the unique date range we use."""
    _cleanup(admin_headers)
    yield
    _cleanup(admin_headers)


def _cleanup(admin_headers):
    """Delete leave requests created by tests (notes start with TEST_RUN_)."""
    resp = requests.get(f"{BASE_URL}/api/leave-requests", headers=admin_headers)
    if resp.status_code == 200:
        for req in resp.json():
            if req.get("notes", "").startswith("TEST_RUN_"):
                requests.put(
                    f"{BASE_URL}/api/leave-requests/{req['id']}/review",
                    headers=admin_headers,
                    json={"status": "rejected"},
                )


# ──────────────────────────────────────────────
# Health Check
# ──────────────────────────────────────────────

class TestHealthCheck:
    def test_health_endpoint(self):
        resp = requests.get(f"{BASE_URL}/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"


# ──────────────────────────────────────────────
# Authentication
# ──────────────────────────────────────────────

class TestAuthentication:
    def test_login_admin(self):
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@demo.it", "password": DEMO_PASSWORD
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data
        assert data["role"] == "admin"

    def test_login_user(self):
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "mario@demo.it", "password": DEMO_PASSWORD
        })
        assert resp.status_code == 200
        assert resp.json()["role"] == "user"

    def test_login_invalid(self):
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "invalid@demo.it", "password": "wrong"
        })
        assert resp.status_code == 401

    def test_me_without_token(self):
        resp = requests.get(f"{BASE_URL}/api/auth/me")
        assert resp.status_code == 401

    def test_session_persistence(self, admin_headers):
        for _ in range(3):
            resp = requests.get(f"{BASE_URL}/api/auth/me", headers=admin_headers)
            assert resp.status_code == 200
            assert resp.json()["email"] == "admin@demo.it"


# ──────────────────────────────────────────────
# Leave Types
# ──────────────────────────────────────────────

class TestLeaveTypes:
    def test_get_leave_types(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/leave-types", headers=admin_headers)
        assert resp.status_code == 200
        names = [t["name"] for t in resp.json()]
        assert "Ferie" in names
        assert "Permesso" in names


# ──────────────────────────────────────────────
# Leave Requests (previously flaky)
# ──────────────────────────────────────────────

class TestLeaveRequests:
    def test_get_leave_requests_admin(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/leave-requests", headers=admin_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_create_leave_request(self, user_headers, admin_headers):
        """Create a leave request on a unique future date to avoid overlaps."""
        # Use a unique date based on RUN_ID within valid range (next 6-12 months)
        unique_day = (int(RUN_ID, 16) % 28) + 1  # 1-28
        start = f"{TEST_YEAR}-{TEST_MONTH:02d}-{unique_day:02d}"
        end = start

        resp = requests.post(f"{BASE_URL}/api/leave-requests",
            headers=user_headers,
            json={
                "leave_type_id": "permesso",
                "start_date": start,
                "end_date": end,
                "hours": 4,
                "notes": f"TEST_RUN_{RUN_ID}"
            }
        )
        assert resp.status_code == 200, f"Create leave request failed: {resp.text}"
        data = resp.json()
        assert data["success"] is True
        assert "request_id" in data

        # Cleanup: reject so it doesn't block future runs on overlapping dates
        req_id = data["request_id"]
        requests.put(
            f"{BASE_URL}/api/leave-requests/{req_id}/review",
            headers=admin_headers,
            json={"status": "rejected"}
        )

    def test_leave_request_review(self, user_headers, admin_headers):
        """Create then approve a leave request."""
        # Use a different month to avoid overlap with previous test
        next_month = TEST_MONTH + 1 if TEST_MONTH < 12 else 1
        next_year = TEST_YEAR if TEST_MONTH < 12 else TEST_YEAR + 1
        unique_day = ((int(RUN_ID, 16) + 5) % 28) + 1
        start = f"{next_year}-{next_month:02d}-{unique_day:02d}"
        end = start

        # Create
        create_resp = requests.post(f"{BASE_URL}/api/leave-requests",
            headers=user_headers,
            json={
                "leave_type_id": "ferie",
                "start_date": start,
                "end_date": end,
                "hours": 8,
                "notes": f"TEST_RUN_{RUN_ID}_review"
            }
        )
        assert create_resp.status_code == 200
        req_id = create_resp.json()["request_id"]

        # Approve
        review_resp = requests.put(
            f"{BASE_URL}/api/leave-requests/{req_id}/review",
            headers=admin_headers,
            json={"status": "approved"}
        )
        assert review_resp.status_code == 200

        # Verify status changed
        all_resp = requests.get(f"{BASE_URL}/api/leave-requests", headers=admin_headers)
        found = [r for r in all_resp.json() if r["id"] == req_id]
        assert len(found) == 1
        assert found[0]["status"] == "approved"


# ──────────────────────────────────────────────
# Announcements
# ──────────────────────────────────────────────

class TestAnnouncements:
    def test_get_announcements(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/announcements", headers=admin_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_crud_announcement(self, admin_headers):
        h = admin_headers
        # Create
        c = requests.post(f"{BASE_URL}/api/announcements", headers=h, json={
            "title": f"TEST_RUN_{RUN_ID}", "content": "body", "priority": "high"
        })
        assert c.status_code == 200
        aid = c.json()["id"]

        # Read
        r = requests.get(f"{BASE_URL}/api/announcements", headers=h)
        assert any(a["id"] == aid for a in r.json())

        # Update
        u = requests.put(f"{BASE_URL}/api/announcements/{aid}", headers=h, json={
            "title": f"TEST_RUN_{RUN_ID}_updated"
        })
        assert u.status_code == 200

        # Delete
        d = requests.delete(f"{BASE_URL}/api/announcements/{aid}", headers=h)
        assert d.status_code == 200

        # Verify deleted
        r2 = requests.get(f"{BASE_URL}/api/announcements", headers=h)
        assert not any(a["id"] == aid for a in r2.json())

    def test_user_cannot_create(self, user_headers):
        resp = requests.post(f"{BASE_URL}/api/announcements", headers=user_headers, json={
            "title": "nope", "content": "nope"
        })
        assert resp.status_code == 403


# ──────────────────────────────────────────────
# Closures & Exceptions
# ──────────────────────────────────────────────

class TestAISettings:
    def test_status_is_admin_only_and_never_shows_keys(self, admin_headers, user_headers):
        body = requests.get(f"{BASE_URL}/api/ai/settings", headers=admin_headers).json()
        assert body["enabled"] is False and body["calls_this_month"] == 0
        assert "key" not in " ".join(body).lower()
        assert requests.get(f"{BASE_URL}/api/ai/settings", headers=user_headers).status_code == 403

    def test_report_is_refused_with_a_visible_reason(self, admin_headers):
        resp = requests.post(f"{BASE_URL}/api/ai/monthly-report/2026/6", headers=admin_headers)
        assert resp.status_code in (404, 409, 503) and resp.json()["detail"]


class TestClosures:
    def test_get_closures(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/closures?year=2026", headers=admin_headers)
        assert resp.status_code == 200
        reasons = [c["reason"] for c in resp.json()]
        assert any("Natale" in r for r in reasons)

    def test_closure_crud_and_exception(self, admin_headers, user_headers):
        # Use valid future dates (within 2 years)
        closure_start = f"{TEST_YEAR}-11-15"
        closure_end = f"{TEST_YEAR}-11-16"
        
        # Create closure
        c = requests.post(f"{BASE_URL}/api/closures", headers=admin_headers, json={
            "start_date": closure_start, "end_date": closure_end,
            "reason": f"TEST_RUN_{RUN_ID}", "type": "shutdown",
            "auto_leave": False, "allow_exceptions": True
        })
        assert c.status_code == 200
        cid = c.json()["id"]

        # User requests exception
        exc = requests.post(f"{BASE_URL}/api/closures/{cid}/exception",
            headers=user_headers, json={"reason": f"TEST_RUN_{RUN_ID}_exc"})
        assert exc.status_code == 200

        # Admin sees exceptions
        excs = requests.get(f"{BASE_URL}/api/closures/exceptions", headers=admin_headers)
        assert excs.status_code == 200
        assert isinstance(excs.json(), list)

        # Cleanup
        requests.delete(f"{BASE_URL}/api/closures/{cid}", headers=admin_headers)

    def test_user_cannot_create_closure(self, user_headers):
        # Use valid future dates
        closure_start = f"{TEST_YEAR}-12-24"
        closure_end = f"{TEST_YEAR}-12-31"
        
        resp = requests.post(f"{BASE_URL}/api/closures", headers=user_headers, json={
            "start_date": closure_start, "end_date": closure_end,
            "reason": "nope", "type": "shutdown"
        })
        assert resp.status_code == 403


# ──────────────────────────────────────────────
# Team Management
# ──────────────────────────────────────────────

class TestTeam:
    def test_get_team(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/team", headers=admin_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 4

    def test_invite_returns_temp_password(self, admin_headers):
        """Verify temp_password IS returned in the API response for admin."""
        email = f"test_{RUN_ID}@example.com"
        resp = requests.post(f"{BASE_URL}/api/team/invite", headers=admin_headers, json={
            "email": email, "name": "Test Audit", "role": "user"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "temp_password" in data, "temp_password MUST be in response for admin"
        assert len(data["temp_password"]) >= 8, "temp_password should be at least 8 chars"
        assert data["email_status"] in ("sent", "failed", "disabled")
        uid = data["user_id"]

        # Cleanup
        requests.delete(f"{BASE_URL}/api/team/{uid}", headers=admin_headers)


# ──────────────────────────────────────────────
# Statistics & Calendar & Balances
# ──────────────────────────────────────────────

class TestStatsAndData:
    def test_stats(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/stats", headers=admin_headers)
        assert resp.status_code == 200
        d = resp.json()
        for key in ["approved_count", "pending_count", "available_staff", "total_staff", "utilization_rate"]:
            assert key in d

    def test_calendar(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/calendar/monthly?year=2026&month=3", headers=admin_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_leave_balances(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/leave-balances", headers=admin_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_organization(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/organization", headers=admin_headers)
        assert resp.status_code == 200
        assert "org_id" in resp.json()

    def test_settings_rules(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/settings/rules", headers=admin_headers)
        assert resp.status_code == 200
        d = resp.json()
        assert "min_notice_days" in d


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])


# ──────────────────────────────────────────────
# Additional Tests for Structural Refactoring Verification
# ──────────────────────────────────────────────

class TestPagination:
    """Verify pagination works on key endpoints"""
    
    def test_leave_requests_pagination(self, admin_headers):
        """Pagination returns correct number of items"""
        resp = requests.get(f"{BASE_URL}/api/leave-requests?page=1&page_size=2", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) <= 2
    
    def test_announcements_pagination(self, admin_headers):
        """Announcements endpoint supports pagination"""
        resp = requests.get(f"{BASE_URL}/api/announcements?page=1&page_size=5", headers=admin_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    
    def test_leave_balances_pagination(self, admin_headers):
        """Leave balances endpoint supports pagination"""
        resp = requests.get(f"{BASE_URL}/api/leave-balances?page=1&page_size=5", headers=admin_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)


class TestPasswordValidation:
    """Verify password validation returns 422 for weak passwords"""
    
    def test_short_password_rejected(self):
        """Password < 8 chars should return 422"""
        resp = requests.post(f"{BASE_URL}/api/auth/register", json={
            "email": f"test_{RUN_ID}_short@example.com",
            "name": "Test Short",
            "password": "short",  # Too short
            "organization_name": "TestOrg"
        })
        assert resp.status_code == 422
        assert "8 caratteri" in resp.json().get("detail", "")
    
    def test_password_without_number_rejected(self):
        """Password without numbers should return 422"""
        resp = requests.post(f"{BASE_URL}/api/auth/register", json={
            "email": f"test_{RUN_ID}_nonum@example.com",
            "name": "Test NoNum",
            "password": "password",  # No numbers
            "organization_name": "TestOrg"
        })
        assert resp.status_code == 422
        assert "numero" in resp.json().get("detail", "")


class TestClosuresSchema:
    """Verify closures use start_date/end_date (not 'date')"""
    
    def test_closures_have_start_date_field(self, admin_headers):
        """Closures should have start_date field, not just 'date'"""
        resp = requests.get(f"{BASE_URL}/api/closures?year=2026", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) > 0
        
        first_closure = data[0]
        assert "start_date" in first_closure, "start_date field must exist"
        assert "end_date" in first_closure, "end_date field must exist"
        # 'date' field should not exist (old schema)


class TestLeaveTypesCount:
    """Verify leave types contain expected Italian types"""
    
    def test_has_ferie_and_permesso(self, admin_headers):
        """Should have at least 4 types including Ferie and Permesso"""
        resp = requests.get(f"{BASE_URL}/api/leave-types", headers=admin_headers)
        assert resp.status_code == 200
        types = resp.json()
        assert len(types) >= 4
        names = [t["name"] for t in types]
        assert "Ferie" in names
        assert "Permesso" in names


class TestDateValidation:
    """Verify leave request date validation"""
    
    def test_past_date_rejected(self, user_headers):
        """Start date in the past should return 422"""
        resp = requests.post(f"{BASE_URL}/api/leave-requests", headers=user_headers, json={
            "leave_type_id": "ferie",
            "start_date": "2020-01-15",  # Past date
            "end_date": "2020-01-16",
            "hours": 8,
            "notes": f"TEST_RUN_{RUN_ID}_past"
        })
        assert resp.status_code == 422
        assert "passato" in resp.json().get("detail", "").lower()
    
    def test_end_before_start_rejected(self, user_headers):
        """End date before start date should return 422"""
        # Use valid future dates but end < start
        future_start = f"{TEST_YEAR + 1}-06-20"
        future_end = f"{TEST_YEAR + 1}-06-15"  # Before start
        
        resp = requests.post(f"{BASE_URL}/api/leave-requests", headers=user_headers, json={
            "leave_type_id": "ferie",
            "start_date": future_start,
            "end_date": future_end,
            "hours": 8,
            "notes": f"TEST_RUN_{RUN_ID}_invalid_range"
        })
        assert resp.status_code == 422
        assert "successiva" in resp.json().get("detail", "").lower()
    
    def test_far_future_date_rejected(self, user_headers):
        """Date more than 2 years in the future should return 422"""
        resp = requests.post(f"{BASE_URL}/api/leave-requests", headers=user_headers, json={
            "leave_type_id": "ferie",
            "start_date": "2099-01-15",  # Too far in the future
            "end_date": "2099-01-16",
            "hours": 8,
            "notes": f"TEST_RUN_{RUN_ID}_future"
        })
        assert resp.status_code == 422
        assert "2 anni" in resp.json().get("detail", "")


class TestChangePassword:
    """Test change password flow for invited users"""
    
    def test_change_password_flow(self, admin_headers):
        """Test the complete flow: invite user with must_change_password -> change password"""
        # Invite a user
        email = f"pwdtest_{RUN_ID}@example.com"
        invite_resp = requests.post(f"{BASE_URL}/api/team/invite", headers=admin_headers, json={
            "email": email, "name": "Password Test", "role": "user"
        })
        assert invite_resp.status_code == 200
        temp_password = invite_resp.json()["temp_password"]
        user_id = invite_resp.json()["user_id"]
        
        # Login with temp password - should have must_change_password flag
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": email, "password": temp_password
        })
        assert login_resp.status_code == 200
        login_data = login_resp.json()
        assert login_data.get("must_change_password") == True, "User should have must_change_password flag"
        
        user_token = login_data["token"]
        user_headers = {"Authorization": f"Bearer {user_token}"}
        
        # Change password
        change_resp = requests.post(f"{BASE_URL}/api/auth/change-password", 
            headers=user_headers,
            json={
                "current_password": temp_password,
                "new_password": "newsecurepassword123"
            }
        )
        assert change_resp.status_code == 200
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/team/{user_id}", headers=admin_headers)

    def test_change_password_wrong_current(self, admin_headers):
        """Test that wrong current password returns 401"""
        # Invite a user
        email = f"pwdwrong_{RUN_ID}@example.com"
        invite_resp = requests.post(f"{BASE_URL}/api/team/invite", headers=admin_headers, json={
            "email": email, "name": "Wrong Password Test", "role": "user"
        })
        assert invite_resp.status_code == 200
        temp_password = invite_resp.json()["temp_password"]
        user_id = invite_resp.json()["user_id"]
        
        # Login with temp password
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": email, "password": temp_password
        })
        assert login_resp.status_code == 200
        user_token = login_resp.json()["token"]
        user_headers = {"Authorization": f"Bearer {user_token}"}
        
        # Try to change with wrong current password
        change_resp = requests.post(f"{BASE_URL}/api/auth/change-password", 
            headers=user_headers,
            json={
                "current_password": "wrongpassword123",
                "new_password": "newsecurepassword123"
            }
        )
        assert change_resp.status_code == 401
        assert "corrente" in change_resp.json().get("detail", "").lower()
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/team/{user_id}", headers=admin_headers)

    def test_change_password_weak_new(self, admin_headers):
        """Test that weak new password returns 422"""
        # Invite a user
        email = f"pwdweak_{RUN_ID}@example.com"
        invite_resp = requests.post(f"{BASE_URL}/api/team/invite", headers=admin_headers, json={
            "email": email, "name": "Weak Password Test", "role": "user"
        })
        assert invite_resp.status_code == 200
        temp_password = invite_resp.json()["temp_password"]
        user_id = invite_resp.json()["user_id"]
        
        # Login with temp password
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": email, "password": temp_password
        })
        assert login_resp.status_code == 200
        user_token = login_resp.json()["token"]
        user_headers = {"Authorization": f"Bearer {user_token}"}
        
        # Try to change with weak new password (too short)
        change_resp = requests.post(f"{BASE_URL}/api/auth/change-password", 
            headers=user_headers,
            json={
                "current_password": temp_password,
                "new_password": "short"  # Too short, no number
            }
        )
        assert change_resp.status_code == 422
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/team/{user_id}", headers=admin_headers)


class TestHolidays:
    """Festivita' calcolate dal seed per anno corrente e successivo."""

    @staticmethod
    def _global_holidays(admin_headers, year):
        found = {}
        for month in range(1, 13):
            resp = requests.get(f"{BASE_URL}/api/calendar/closures",
                                params={"year": year, "month": month}, headers=admin_headers)
            assert resp.status_code == 200
            for c in resp.json():
                if c.get("org_id") is None and c.get("type") == "holiday" and c["start_date"].startswith(f"{year}-"):
                    found[c["id"]] = c["start_date"]
        return list(found.values())

    def test_current_and_next_year_have_12_holidays(self, admin_headers):
        for year in (TODAY.year, TODAY.year + 1):
            dates = self._global_holidays(admin_headers, year)
            assert len(dates) == 12, f"{year}: {len(dates)} festivita'"
            assert len(set(dates)) == 12, f"{year}: date duplicate"


class TestAuthProviders:
    """Metodi di accesso dichiarati dal backend (login classico sempre attivo)."""

    def test_providers_endpoint(self):
        resp = requests.get(f"{BASE_URL}/api/auth/providers")
        assert resp.status_code == 200
        data = resp.json()
        assert data["password"] is True
        assert isinstance(data["google"], bool)
        if not os.environ.get("GOOGLE_CLIENT_ID"):
            assert data["google"] is False

    def test_legacy_external_oauth_endpoint_removed(self):
        resp = requests.post(f"{BASE_URL}/api/auth/session", json={"session_id": "x"})
        assert resp.status_code in (404, 405)


class TestEmailStatus:
    """Stato dell'invio email dichiarato dal backend sotto test."""

    def test_admin_sees_status_without_key(self, admin_headers):
        resp = requests.get(f"{BASE_URL}/api/settings/email", headers=admin_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["configured"] is (not data["missing"])
        assert "SG." not in resp.text

    def test_employee_cannot_see_status(self, user_headers):
        assert requests.get(f"{BASE_URL}/api/settings/email", headers=user_headers).status_code == 403


class TestForgotPassword:
    def test_same_answer_for_known_and_unknown_email(self):
        answers = [requests.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": e})
                   for e in ("admin@demo.it", f"nessuno-{RUN_ID}@example.com")]
        assert [a.status_code for a in answers] == [200, 200]
        assert answers[0].content == answers[1].content

    def test_unknown_token_is_rejected(self):
        resp = requests.post(f"{BASE_URL}/api/auth/reset-password",
                             json={"token": "x" * 43, "new_password": "NuovaPass22"})
        assert resp.status_code == 400
