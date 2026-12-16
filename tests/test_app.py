import os

import unittest


os.environ["DEMO_MODE"] = "1"
from app import DEMO_BOOKINGS, app, validate_booking  # noqa: E402


def valid_form():
    return {
        "name": "測試使用者",
        "email": "test@example.com",
        "contact": "0912345678",
        "service_id": "1",
        "booking_date": "2026-12-20",
        "start_time": "10:00",
        "end_time": "12:00",
        "options": "早餐",
    }


class BookingAppTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        DEMO_BOOKINGS.clear()
        self.client = app.test_client()
        self.client.get("/login")

    def csrf(self):
        with self.client.session_transaction() as session:
            return session["csrf_token"]

    def post(self, path, data, **kwargs):
        data = {**data, "csrf_token": self.csrf()}
        return self.client.post(path, data=data, **kwargs)

    def login(self, email="admin@example.com", password="admin123"):
        self.client.get("/login")
        return self.post("/login", {"email": email, "password": password})

    def test_date_validation_rejects_end_before_start(self):
        form = valid_form()
        form["end_time"] = "09:00"
        self.assertIn("結束時間必須晚於開始時間。", validate_booking(form))

    def test_home_page_lists_services(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("城市雙人房", response.get_data(as_text=True))

    def test_booking_page_and_invalid_submission(self):
        self.login()
        response = self.client.get("/book/1")
        self.assertEqual(response.status_code, 200)
        response = self.post("/book/1", {**valid_form(), "end_time": "09:00"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("結束時間必須晚於開始時間", response.get_data(as_text=True))

    def test_admin_page_and_booking_status_update(self):
        self.login()
        self.client.get("/book/1")
        self.post("/book/1", valid_form())
        response = self.client.get("/admin")
        self.assertEqual(response.status_code, 200)
        self.assertIn("測試使用者", response.get_data(as_text=True))
        response = self.post("/admin/bookings/1/status", {"status": "cancelled"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("cancelled", response.get_data(as_text=True))

    def test_booking_requires_login(self):
        response = self.client.get("/book/1")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_register_logout_and_login(self):
        response = self.post("/register", {"name": "新使用者", "email": "new@example.com", "contact": "0900000000", "password": "secret123"})
        self.assertEqual(response.status_code, 302)
        self.client.get("/logout")
        response = self.login("new@example.com", "secret123")
        self.assertEqual(response.status_code, 302)

    def test_conflicting_booking_is_rejected(self):
        self.login()
        response = self.post("/book/1", valid_form())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        response = self.post("/book/1", valid_form())
        self.assertEqual(response.status_code, 200)
        self.assertIn("已有預約", response.get_data(as_text=True))

    def test_csrf_protection_rejects_missing_token(self):
        self.login()
        response = self.client.post("/book/1", data=valid_form())
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
