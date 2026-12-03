"""Los QR de visitas: estado, personas con su estado, nombre, archivo, reactivación y avisos al residente."""

import unittest
from datetime import timedelta

import env_setup  # noqa: F401  (va antes de importar la app)

from app import create_app
from auth import generate_token
from extensions import db
from models import AuditLog, Notification, User, VisitQrPass
from structure_fixtures import apartment_for
from time_utils import colombia_today
from werkzeug.security import generate_password_hash


class QrPassTests(unittest.TestCase):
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
        self.guard = self.user("Guardia", "guard", "GUARD")
        self.resident = self.user("Residente", "resident", "RESIDENT", apartment_for("Torre 1 · Apto 101"))
        self.neighbor = self.user("Vecino", "neighbor", "RESIDENT", apartment_for("Torre 2 · Apto 202"))
        db.session.add_all([self.admin, self.guard, self.resident, self.neighbor])
        db.session.commit()
        self.client = self.app.test_client()
        self.today = colombia_today()

    def tearDown(self):
        db.session.remove()
        self.context.pop()

    def user(self, name, key, role, apartment=None):
        return User(
            name=name, email=f"{key}@qr.test", role=role, is_active=True,
            password_hash=generate_password_hash("Prueba123*"), apartment_ref=apartment,
        )

    def auth(self, user):
        return {"Authorization": f"Bearer {generate_token(user)}"}

    def create(self, **fields):
        body = {
            "validFrom": self.today.isoformat(), "validUntil": (self.today + timedelta(days=2)).isoformat(),
            "maxPeople": 3,
            "visitors": [
                {"name": "Pedro Gómez", "document": "12345678"},
                {"name": "Laura Ríos", "document": "87654321"},
            ],
        }
        body.update(fields)
        response = self.client.post("/api/visits/qr-passes", json=body, headers=self.auth(self.resident))
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["qrPass"]

    def put(self, user, path, **body):
        return self.client.put(path, json=body, headers=self.auth(user))

    def inspect(self, token):
        return self.client.get(f"/api/visits/qr/{token}", headers=self.auth(self.guard)).get_json()

    def enter(self, token, name):
        return self.client.post(
            f"/api/visits/qr/{token}/entry", json={"visitorName": name}, headers=self.auth(self.guard)
        )

    # --- Estado y personas -----------------------------------------------------------------------

    def test_a_new_qr_is_valid_and_lists_its_people_as_waiting(self):
        qr = self.create(label="Fiesta de Pedro")
        self.assertEqual(qr["status"], "vigente")
        self.assertEqual(qr["label"], "Fiesta de Pedro")
        self.assertFalse(qr["archived"])
        self.assertEqual([(p["name"], p["document"], p["status"]) for p in qr["people"]],
                         [("Pedro Gómez", "12345678", "pendiente"), ("Laura Ríos", "87654321", "pendiente")])

    def test_the_guard_sees_who_is_inside_and_who_left_after_scanning_again(self):
        qr = self.create()
        self.assertEqual(self.enter(qr["token"], "Pedro Gómez").status_code, 201)
        self.assertEqual(self.enter(qr["token"], "Laura Ríos").status_code, 201)
        pedro = next(p for p in self.inspect(qr["token"])["qrPass"]["people"] if p["name"] == "Pedro Gómez")
        exit_response = self.client.post(
            f"/api/visits/qr/{qr['token']}/exit", json={"visitId": pedro["visitId"], "returningToday": True},
            headers=self.auth(self.guard),
        )
        self.assertEqual(exit_response.status_code, 200)
        states = {p["name"]: p["status"] for p in self.inspect(qr["token"])["qrPass"]["people"]}
        self.assertEqual(states, {"Pedro Gómez": "salio", "Laura Ríos": "dentro"})

    def test_a_revoked_qr_says_so_and_cannot_register_but_shows_who_is_inside(self):
        qr = self.create()
        self.enter(qr["token"], "Pedro Gómez")
        self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/revoke")
        seen = self.inspect(qr["token"])
        self.assertFalse(seen["canRegister"])
        self.assertEqual(seen["qrPass"]["status"], "revocado")
        self.assertEqual(len(seen["inside"]), 1)

    def test_an_expired_qr_says_so(self):
        qr = self.create()
        row = db.session.get(VisitQrPass, qr["id"])
        row.valid_from = (self.today - timedelta(days=5)).isoformat()
        row.valid_until = (self.today - timedelta(days=3)).isoformat()
        db.session.commit()
        seen = self.inspect(qr["token"])
        self.assertEqual(seen["qrPass"]["status"], "vencido")
        self.assertFalse(seen["canRegister"])

    # --- Avisos al residente ---------------------------------------------------------------------

    def test_the_resident_hears_about_every_entry_and_exit(self):
        qr = self.create(label="Cumpleaños")
        visit = self.enter(qr["token"], "Pedro Gómez").get_json()["visit"]
        self.client.post(
            f"/api/visits/qr/{qr['token']}/exit", json={"visitId": visit["id"], "returningToday": False},
            headers=self.auth(self.guard),
        )
        notes = Notification.query.filter_by(user_id=self.resident.id).order_by(Notification.id).all()
        self.assertEqual([n.title for n in notes], ["Entró una visita con tu QR", "Salió una visita de tu QR"])
        self.assertIn("Cumpleaños", notes[0].message)
        self.assertIn("no vuelve", notes[1].message)

    # --- Nombre, archivo y reactivación ---------------------------------------------------------

    def test_the_resident_can_name_and_unname_a_qr(self):
        qr = self.create()
        named = self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/label", label="  Visita   del abuelo ")
        self.assertEqual(named.get_json()["qrPass"]["label"], "Visita del abuelo")
        cleared = self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/label", label=None)
        self.assertIsNone(cleared.get_json()["qrPass"]["label"])
        too_long = self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/label", label="x" * 61)
        self.assertEqual(too_long.status_code, 400)

    def test_only_the_owner_can_change_a_qr(self):
        qr = self.create()
        for action in ("label", "archive", "reactivate"):
            with self.subTest(action=action):
                response = self.put(self.neighbor, f"/api/visits/qr-passes/{qr['id']}/{action}")
                self.assertEqual(response.status_code, 403)

    def test_a_valid_qr_cannot_be_archived_but_a_revoked_one_can(self):
        qr = self.create()
        self.assertEqual(self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/archive").status_code, 400)
        self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/revoke")
        archived = self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/archive")
        self.assertEqual(archived.status_code, 200)
        self.assertTrue(archived.get_json()["qrPass"]["archived"])
        normal = self.client.get("/api/visits/qr-passes", headers=self.auth(self.resident)).get_json()["qrPasses"]
        aside = self.client.get("/api/visits/qr-passes?archived=true", headers=self.auth(self.resident)).get_json()["qrPasses"]
        self.assertEqual([item["id"] for item in normal], [])
        self.assertEqual([item["id"] for item in aside], [qr["id"]])
        back = self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/archive", archived=False)
        self.assertFalse(back.get_json()["qrPass"]["archived"])

    def test_a_revoked_qr_comes_back_with_its_people(self):
        qr = self.create()
        self.enter(qr["token"], "Pedro Gómez")
        self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/revoke")
        again = self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/reactivate")
        self.assertEqual(again.status_code, 200)
        reactivated = again.get_json()["qrPass"]
        self.assertEqual(reactivated["status"], "vigente")
        self.assertEqual(reactivated["registeredPeople"], 1)
        self.assertEqual(self.enter(qr["token"], "Laura Ríos").status_code, 201)

    def test_an_expired_qr_is_reactivated_with_new_days_or_the_same_length(self):
        qr = self.create()
        row = db.session.get(VisitQrPass, qr["id"])
        row.valid_from = (self.today - timedelta(days=6)).isoformat()
        row.valid_until = (self.today - timedelta(days=4)).isoformat()
        db.session.commit()
        same = self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/reactivate").get_json()["qrPass"]
        self.assertEqual(same["validFrom"], self.today.isoformat())
        self.assertEqual(same["validUntil"], (self.today + timedelta(days=2)).isoformat())
        row = db.session.get(VisitQrPass, qr["id"])
        row.valid_until = (self.today - timedelta(days=1)).isoformat()
        row.valid_from = (self.today - timedelta(days=2)).isoformat()
        db.session.commit()
        chosen = self.put(
            self.resident, f"/api/visits/qr-passes/{qr['id']}/reactivate",
            validFrom=self.today.isoformat(), validUntil=(self.today + timedelta(days=9)).isoformat(),
        )
        self.assertEqual(chosen.get_json()["qrPass"]["validUntil"], (self.today + timedelta(days=9)).isoformat())
        too_long = self.put(
            self.resident, f"/api/visits/qr-passes/{qr['id']}/reactivate", validUntil=(self.today + timedelta(days=400)).isoformat()
        )
        self.assertEqual(too_long.status_code, 400)

    def test_a_valid_qr_does_not_need_reactivating(self):
        qr = self.create()
        self.assertEqual(self.put(self.resident, f"/api/visits/qr-passes/{qr['id']}/reactivate").status_code, 400)


if __name__ == "__main__":
    unittest.main()


class QrByAdministrationTests(QrPassTests):
    """La administración crea un QR en nombre de un residente (atención asistida)."""

    def body(self, **fields):
        base = {
            "residentId": self.resident.id, "validFrom": self.today.isoformat(),
            "validUntil": (self.today + timedelta(days=1)).isoformat(), "maxPeople": 2,
            "visitors": [{"name": "Pedro Gómez", "document": "12345678"}],
        }
        base.update(fields)
        return base

    def test_admin_creates_the_qr_for_the_resident_who_is_warned(self):
        response = self.client.post("/api/visits/qr-passes", json=self.body(), headers=self.auth(self.admin))
        self.assertEqual(response.status_code, 201, response.get_json())
        qr = response.get_json()["qrPass"]
        self.assertEqual(qr["residentId"], self.resident.id)
        self.assertTrue(qr["createdByAdministration"])
        self.assertNotIn("token", qr)  # el código solo lo ve el residente
        saved = VisitQrPass.query.one()
        self.assertEqual(saved.created_by_admin_id, self.admin.id)
        self.assertEqual(
            Notification.query.filter_by(
                user_id=self.resident.id, title="La administración creó un QR de visitas por ti"
            ).count(),
            1,
        )
        self.assertEqual(
            AuditLog.query.filter_by(
                entity_type="VISIT_QR_PASS", entity_id=saved.id, action="created_by_administration"
            ).count(),
            1,
        )
        # El residente lo ve en su lista, con el código, y marcado como hecho por la administración.
        listed = self.client.get("/api/visits/qr-passes", headers=self.auth(self.resident)).get_json()["qrPasses"]
        self.assertEqual(len(listed), 1)
        self.assertTrue(listed[0]["token"])
        self.assertTrue(listed[0]["createdByAdministration"])

    def test_admin_needs_a_valid_active_resident(self):
        for resident_id in (None, 999999, self.guard.id, True):
            response = self.client.post(
                "/api/visits/qr-passes", json=self.body(residentId=resident_id), headers=self.auth(self.admin)
            )
            self.assertEqual(response.status_code, 400, resident_id)
        self.assertEqual(VisitQrPass.query.count(), 0)

    def test_the_rules_of_the_qr_still_apply_to_the_admin(self):
        response = self.client.post(
            "/api/visits/qr-passes", json=self.body(maxPeople=999), headers=self.auth(self.admin)
        )
        self.assertEqual(response.status_code, 400)

    def test_the_resident_own_qr_is_not_marked_and_guards_cannot_create(self):
        own = self.create()
        self.assertFalse(own["createdByAdministration"])
        denied = self.client.post("/api/visits/qr-passes", json=self.body(), headers=self.auth(self.guard))
        self.assertEqual(denied.status_code, 403)
