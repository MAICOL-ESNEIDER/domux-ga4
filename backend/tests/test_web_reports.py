"""La página «Informes» de la web: números de paquetes, visitas, vehículos y reservas, solo lectura."""

import unittest
from datetime import timedelta

from extensions import db
from models import CommonArea, PackageItem, Reservation
from time_utils import colombia_today
from tests.web_testing import WebTestCase


class WebReportsTests(WebTestCase):
    def setUp(self):
        super().setUp()
        self.area = CommonArea(name="Salón social")
        db.session.add(self.area)
        db.session.commit()
        self.log_in()

    def test_the_page_shows_the_counters_and_links_to_each_list(self):
        today = colombia_today()
        db.session.add_all([
            Reservation(resident_id=self.resident.id, common_area_id=self.area.id, date=today.isoformat(),
                        time_slot="10:00-12:00", status="aprobada"),
            Reservation(resident_id=self.resident.id, common_area_id=self.area.id,
                        date=(today + timedelta(days=4)).isoformat(), time_slot="10:00-12:00", status="pendiente"),
            PackageItem(resident_id=self.resident.id, registered_by=self.admin.id, status="pendiente"),
        ])
        db.session.commit()
        page = self.client.get("/web/informes")
        self.assertEqual(page.status_code, 200)
        body = page.get_data(as_text=True)
        for text in ("Paquetes", "Visitas", "Vehículos", "Reservas", "Por aprobar", "Confirmadas para hoy"):
            self.assertIn(text, body)
        self.assertIn("/web/reservas/dia", body)
        self.assertIn("/web/paqueteria", body)

    def test_the_pending_of_the_day_card_lists_only_what_needs_attention(self):
        body = self.client.get("/web/informes").get_data(as_text=True)
        self.assertIn("Pendientes del día", body)
        self.assertIn("Todo está al día", body)
        db.session.add(Reservation(resident_id=self.resident.id, common_area_id=self.area.id,
                                   date=(colombia_today() + timedelta(days=3)).isoformat(),
                                   time_slot="10:00-12:00", status="pendiente"))
        db.session.commit()
        body = self.client.get("/web/informes").get_data(as_text=True)
        pending = body.split('id="rep-pending"')[1].split('id="rep-packages"')[0]
        self.assertIn("Reservas por aprobar", pending)
        self.assertIn("/web/reservas", pending)
        self.assertNotIn("Todo está al día", pending)
        self.assertNotIn("PQRS abiertas", pending)

    def test_the_menu_links_to_the_reports(self):
        self.assertIn("/web/informes", self.client.get("/web/").get_data(as_text=True))

    def test_only_the_administration_can_open_it(self):
        anonymous = self.app.test_client()
        response = anonymous.get("/web/informes")
        self.assertIn(response.status_code, (302, 401, 403))


if __name__ == "__main__":
    unittest.main()
