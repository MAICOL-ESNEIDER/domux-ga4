"""Visitas que vienen a la administración o a la unidad: quién las recibe y quién las decide."""

import unittest

import env_setup  # noqa: F401  (va antes de importar la app)

from app import create_app
from auth import generate_token
from extensions import db
from models import Notification, User, Visit
from structure_fixtures import apartment_for
from werkzeug.security import generate_password_hash


class VisitDestinationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config.update(TESTING=True)
        cls.addClassCleanup(env_setup.release_app, cls.app)

    def setUp(self):
        self.context = self.app.app_context()
        self.context.push()
        db.drop_all()
        db.create_all()
        self.admin = self.user("Admin", "admin", "ADMIN")
        self.second_admin = self.user("Admin2", "admin2", "ADMIN")
        self.guard = self.user("Guardia", "guard", "GUARD")
        self.resident = self.user("Residente", "resident", "RESIDENT", apartment_for("Torre 1 · Apto 101"))
        db.session.add_all([self.admin, self.second_admin, self.guard, self.resident])
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        self.context.pop()

    def user(self, name, key, role, apartment=None):
        return User(
            name=name, email=f"{key}@destino.test", role=role, is_active=True,
            password_hash=generate_password_hash("Prueba123*"), apartment_ref=apartment,
        )

    def auth(self, user):
        return {"Authorization": f"Bearer {generate_token(user)}"}

    def register(self, **fields):
        body = {"visitorName": "Pedro Gómez", "type": "visitante", "visitorDocument": "12345678", "mediaConsent": True}
        body.update(fields)
        return self.client.post("/api/visits", json=body, headers=self.auth(self.guard))

    def test_the_admin_summary_and_the_reports_count_the_visits_waiting_for_the_administration(self):
        def waiting():
            counts = self.client.get("/api/admin/summary", headers=self.auth(self.admin)).get_json()["counts"]
            overview = self.client.get("/api/admin/reports/overview", headers=self.auth(self.admin)).get_json()
            return counts["visitsAwaitingAdmin"], overview["visits"]["awaitingAdmin"]

        self.assertEqual(waiting(), (0, 0))
        # Una visita a un residente espera al residente, no a la administración.
        self.register(residentId=self.resident.id)
        self.assertEqual(waiting(), (0, 0))
        first = self.register(destination="administracion").get_json()["visit"]
        self.register(destination="unidad", visitorName="Técnico del ascensor", type="contratista")
        self.assertEqual(waiting(), (2, 2))
        decided = self.client.put(
            f"/api/visits/{first['id']}/decision", json={"decision": "aprobada"}, headers=self.auth(self.admin)
        )
        self.assertEqual(decided.status_code, 200, decided.get_json())
        self.assertEqual(waiting(), (1, 1))

    def test_a_visit_to_a_resident_is_still_the_default(self):
        response = self.register(residentId=self.resident.id)
        self.assertEqual(response.status_code, 201)
        visit = response.get_json()["visit"]
        self.assertEqual(visit["destination"], "residente")
        self.assertFalse(visit["forUnit"])
        self.assertEqual(visit["residentId"], self.resident.id)

    def test_a_visit_to_the_administration_goes_to_the_admin_account_and_notifies_every_admin(self):
        response = self.register(destination="administracion")
        self.assertEqual(response.status_code, 201)
        visit = response.get_json()["visit"]
        self.assertEqual(visit["destination"], "administracion")
        self.assertEqual(visit["residentId"], self.admin.id)
        self.assertFalse(visit["forUnit"])
        self.assertEqual(visit["approvalStatus"], "pendiente")
        for admin in (self.admin, self.second_admin):
            note = Notification.query.filter_by(user_id=admin.id).first()
            self.assertIsNotNone(note)
            self.assertIn("la administración", note.message)
        self.assertEqual(Notification.query.filter_by(user_id=self.resident.id).count(), 0)

    def test_a_visit_to_the_unit_is_marked_for_the_unit(self):
        visit = self.register(destination="unidad", type="contratista", description="Revisar la bomba").get_json()["visit"]
        self.assertEqual(visit["destination"], "unidad")
        self.assertTrue(visit["forUnit"])
        self.assertEqual(visit["approvalStatus"], "pendiente")

    def test_a_wrong_destination_is_refused(self):
        self.assertEqual(self.register(destination="vecino").status_code, 400)

    def test_a_resident_visit_still_needs_a_resident(self):
        self.assertEqual(self.register().status_code, 400)
        self.assertEqual(self.register(destination="residente", residentId=self.admin.id).status_code, 400)

    def test_the_document_is_still_asked_for_every_destination(self):
        body = {"visitorName": "Pedro Gómez", "type": "visitante", "destination": "administracion"}
        headers = self.auth(self.guard)
        self.assertEqual(self.client.post("/api/visits", json=body, headers=headers).status_code, 400)
        refused = self.client.post("/api/visits", json={**body, "documentRefused": True}, headers=headers)
        self.assertEqual(refused.status_code, 201, refused.get_json())

    def test_any_admin_can_decide_and_the_guard_hears_about_it(self):
        visit_id = self.register(destination="administracion").get_json()["visit"]["id"]
        response = self.client.put(
            f"/api/visits/{visit_id}/decision", json={"decision": "aprobada"}, headers=self.auth(self.second_admin)
        )
        self.assertEqual(response.status_code, 200)
        visit = response.get_json()["visit"]
        self.assertEqual(visit["approvalStatus"], "aprobada")
        self.assertEqual(visit["authorizationMethod"], "administracion")
        self.assertEqual(visit["events"][-1]["actorName"], "Admin2")
        self.assertTrue(Notification.query.filter_by(user_id=self.guard.id, title="La administración respondió").count())
        # Ya tiene decisión: no se cambia.
        again = self.client.put(
            f"/api/visits/{visit_id}/decision", json={"decision": "rechazada"}, headers=self.auth(self.admin)
        )
        self.assertEqual(again.status_code, 400)

    def test_an_admin_cannot_decide_for_a_resident_apartment(self):
        visit_id = self.register(residentId=self.resident.id).get_json()["visit"]["id"]
        response = self.client.put(
            f"/api/visits/{visit_id}/decision", json={"decision": "aprobada"}, headers=self.auth(self.admin)
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(db.session.get(Visit, visit_id).approval_status, "pendiente")

    def test_a_resident_cannot_decide_for_the_administration(self):
        visit_id = self.register(destination="administracion").get_json()["visit"]["id"]
        response = self.client.put(
            f"/api/visits/{visit_id}/decision", json={"decision": "aprobada"}, headers=self.auth(self.resident)
        )
        self.assertEqual(response.status_code, 403)

    def test_the_guard_can_register_the_call_and_let_the_visit_in(self):
        visit_id = self.register(destination="unidad", type="contratista").get_json()["visit"]["id"]
        call = self.client.put(f"/api/visits/{visit_id}/authorize-call", headers=self.auth(self.guard))
        self.assertEqual(call.status_code, 200)
        entry = self.client.post(f"/api/visits/{visit_id}/entry", json={}, headers=self.auth(self.guard))
        self.assertEqual(entry.status_code, 200)

    def test_a_long_stay_to_the_administration_does_not_make_a_resident_qr(self):
        visit_id = self.register(destination="administracion", expectedStayMinutes=5 * 24 * 60).get_json()["visit"]["id"]
        self.client.put(f"/api/visits/{visit_id}/decision", json={"decision": "aprobada"}, headers=self.auth(self.admin))
        entry = self.client.post(f"/api/visits/{visit_id}/entry", json={}, headers=self.auth(self.guard))
        self.assertEqual(entry.status_code, 200)
        self.assertIsNone(entry.get_json()["visit"]["qrPassId"])

    def test_a_long_stay_to_a_resident_makes_the_qr_only_after_the_entry(self):
        visit_id = self.register(residentId=self.resident.id, expectedStayMinutes=3 * 24 * 60).get_json()["visit"]["id"]
        self.client.put(f"/api/visits/{visit_id}/decision", json={"decision": "aprobada"}, headers=self.auth(self.resident))
        from models import VisitQrPass
        self.assertEqual(VisitQrPass.query.count(), 0)
        entry = self.client.post(f"/api/visits/{visit_id}/entry", json={}, headers=self.auth(self.guard))
        self.assertEqual(entry.status_code, 200)
        self.assertEqual(VisitQrPass.query.count(), 1)

    def test_the_visit_carries_the_resident_phone_so_the_guard_can_call(self):
        self.resident.phone = "3001234567"
        db.session.commit()
        visit = self.register(residentId=self.resident.id).get_json()["visit"]
        self.assertEqual(visit["approvalStatus"], "pendiente")
        self.assertEqual(visit["residentPhone"], "3001234567")
        listed = self.client.get("/api/visits", headers=self.auth(self.guard)).get_json()["visits"]
        self.assertEqual(listed[0]["residentPhone"], "3001234567")

    def test_the_phone_is_null_when_the_resident_has_none(self):
        self.resident.phone = ""
        db.session.commit()
        visit = self.register(residentId=self.resident.id).get_json()["visit"]
        self.assertIsNone(visit["residentPhone"])

    def test_the_phone_is_only_sent_while_the_authorization_is_pending(self):
        self.resident.phone = "3001234567"
        db.session.commit()
        visit_id = self.register(residentId=self.resident.id).get_json()["visit"]["id"]
        done = self.client.put(
            f"/api/visits/{visit_id}/authorize-call", json={"decision": "aprobada"}, headers=self.auth(self.guard)
        )
        self.assertEqual(done.status_code, 200)
        self.assertIsNone(done.get_json()["visit"]["residentPhone"])

    def test_visits_to_the_administration_or_the_unit_have_no_phone_to_call(self):
        self.admin.phone = "3009998888"
        db.session.commit()
        for destination in ("administracion", "unidad"):
            visit = self.register(destination=destination, type="contratista", description="Revisión").get_json()["visit"]
            self.assertIsNone(visit["residentPhone"], destination)

    def test_the_list_says_where_each_visit_goes(self):
        self.register(destination="administracion")
        self.register(residentId=self.resident.id)
        light = self.client.get("/api/visits?view=summary", headers=self.auth(self.admin)).get_json()["visits"]
        self.assertEqual(sorted(row["destination"] for row in light), ["administracion", "residente"])


if __name__ == "__main__":
    unittest.main()
