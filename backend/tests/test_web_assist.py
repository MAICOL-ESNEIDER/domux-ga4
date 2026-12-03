"""«Ayudar a un residente» en la web: reservar una zona, crear una PQRS y crear un QR a nombre de un residente."""

import unittest
from datetime import timedelta

from extensions import db
from models import CommonArea, Notification, Reservation, VisitQrPass
from time_utils import colombia_today
from tests.web_testing import WebTestCase


class WebAssistTests(WebTestCase):
    def setUp(self):
        super().setUp()
        self.area = CommonArea(
            name="Salón social", open_time="08:00", close_time="20:00", slot_minutes=120,
            min_advance_days=0, max_advance_days=60,
        )
        db.session.add(self.area)
        db.session.commit()
        self.log_in()
        self.day = (colombia_today() + timedelta(days=5)).isoformat()

    def test_the_page_lists_the_residents_and_opens_the_three_helps_for_one(self):
        empty = self.client.get("/web/ayudar").get_data(as_text=True)
        self.assertIn("Marta Ríos", empty)
        self.assertNotIn("Reservar una zona", empty)
        page = self.client.get(f"/web/ayudar?residente={self.resident.id}").get_data(as_text=True)
        for text in ("Atención asistida", "Reservar una zona", "Crear una PQRS", "Crear un QR de visitas"):
            self.assertIn(text, page)
        self.assertIn(f"/web/pqrs/nueva?residente={self.resident.id}", page)

    def test_the_menu_links_to_the_page(self):
        self.assertIn("/web/ayudar", self.client.get("/web/").get_data(as_text=True))

    def test_it_shows_the_free_hours_and_books_in_the_name_of_the_resident(self):
        path = f"/web/ayudar?residente={self.resident.id}&zona={self.area.id}&fecha={self.day}"
        page = self.client.get(path).get_data(as_text=True)
        self.assertIn("Horario libre", page)
        slot = self.area.slots[0]
        response = self.post("/web/ayudar/reserva", {
            "residentId": self.resident.id, "commonAreaId": self.area.id, "date": self.day, "timeSlot": slot,
        })
        self.assertEqual(response.status_code, 302)
        reservation = Reservation.query.one()
        self.assertEqual(reservation.resident_id, self.resident.id)
        self.assertEqual(reservation.created_by_admin_id, self.admin.id)
        note = Notification.query.filter_by(user_id=self.resident.id).first()
        self.assertIsNotNone(note)
        self.assertIn("administración", note.message.lower())
        # Ese horario ya no sale libre.
        again = self.client.get(path).get_data(as_text=True)
        self.assertNotIn(f'<option value="{slot}"', again)

    def test_a_reservation_with_a_taken_slot_shows_the_error(self):
        slot = self.area.slots[0]
        body = {"residentId": self.resident.id, "commonAreaId": self.area.id, "date": self.day, "timeSlot": slot}
        self.post("/web/ayudar/reserva", body)
        self.client.get("/web/ayudar")  # recoge los avisos pendientes
        reservation = Reservation.query.one()
        reservation.status = "aprobada"
        db.session.commit()
        self.post("/web/ayudar/reserva", body)
        self.assertEqual(Reservation.query.count(), 1)
        self.assertIn("ya no está disponible", self.client.get("/web/ayudar").get_data(as_text=True))

    def test_it_creates_a_qr_in_the_name_of_the_resident_and_notifies_them(self):
        today = colombia_today().isoformat()
        response = self.post("/web/ayudar/qr", {
            "residentId": self.resident.id, "label": "Visita de Ana", "validFrom": today, "validUntil": today,
            "name_1": "Ana Pérez", "document_1": "12.345.678", "name_2": "", "document_2": "",
        })
        self.assertEqual(response.status_code, 302)
        qr_pass = VisitQrPass.query.one()
        self.assertEqual(qr_pass.resident_id, self.resident.id)
        self.assertEqual(qr_pass.created_by_admin_id, self.admin.id)
        self.assertEqual(qr_pass.max_people, 1)
        note = Notification.query.filter_by(user_id=self.resident.id).first()
        self.assertIn("QR", note.title + note.message)

    def test_a_qr_without_people_is_refused(self):
        today = colombia_today().isoformat()
        self.post("/web/ayudar/qr", {"residentId": self.resident.id, "validFrom": today, "validUntil": today})
        self.assertEqual(VisitQrPass.query.count(), 0)
        self.assertIn("al menos una persona", self.client.get("/web/ayudar").get_data(as_text=True))

    def test_the_pqrs_form_opens_with_the_resident_already_chosen(self):
        page = self.client.get(f"/web/pqrs/nueva?residente={self.resident.id}").get_data(as_text=True)
        self.assertIn(f'<option value="{self.resident.id}" selected', page)

    def test_the_guard_cannot_open_it(self):
        guard_client = self.app.test_client()
        self.assertIn(guard_client.get("/web/ayudar").status_code, (302, 401, 403))


if __name__ == "__main__":
    unittest.main()
