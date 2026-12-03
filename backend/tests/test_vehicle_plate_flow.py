"""Registrar entrada por placa: residente con conductor, visitante nuevo con varias personas y un solo vehículo."""

import unittest

import env_setup  # noqa: F401  (va antes de importar la app)

from app import create_app
from auth import generate_token
from extensions import db
from models import User, Vehicle, VehicleMovement, Visit, VisitorVehicleEntry
from structure_fixtures import apartment_for, parking_spot
from werkzeug.security import generate_password_hash


class VehiclePlateFlowTests(unittest.TestCase):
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
        self.apartment = apartment_for("Torre 1 · Apto 101")
        self.other_apartment = apartment_for("Torre 2 · Apto 202")
        self.admin = self.user("Admin", "admin", "ADMIN")
        self.guard = self.user("Guardia", "guard", "GUARD")
        self.maria = self.user("María", "maria", "RESIDENT", self.apartment)
        self.juan = self.user("Juan", "juan", "RESIDENT", self.apartment)
        self.gone = self.user("Antiguo", "gone", "RESIDENT", self.apartment)
        self.gone.is_active = False
        self.neighbor = self.user("Vecino", "vecino", "RESIDENT", self.other_apartment)
        db.session.add_all([self.admin, self.guard, self.maria, self.juan, self.gone, self.neighbor])
        self.spot1 = parking_spot("V-01", kind="visitante", location="Entrada")
        self.spot2 = parking_spot("V-02", kind="visitante", location="Entrada")
        self.moto_spot = parking_spot("V-M1", kind="visitante", location="Entrada")
        self.moto_spot.for_motos = True
        self.resident_spot = parking_spot("P-101", kind="residente", apartment=self.apartment)
        db.session.add(Vehicle(
            unit_id=self.apartment.unit.id, plate="ABC123", vehicle_type="carro",
            make_model="Mazda 3", year=2020, registered_owner="María", color="Rojo",
        ))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        self.context.pop()

    def user(self, name, key, role, apartment=None):
        return User(
            name=name, email=f"{key}@placa.test", role=role, is_active=True,
            password_hash=generate_password_hash("Prueba123*"), apartment_ref=apartment,
        )

    def auth(self, user):
        return {"Authorization": f"Bearer {generate_token(user)}"}

    def lookup(self, plate, user=None):
        return self.client.get(f"/api/vehicle-entries/lookup?plate={plate}", headers=self.auth(user or self.guard))

    def arrive(self, people=None, **extra):
        body = {
            "plate": "XYZ789", "vehicleType": "carro", "residentId": self.maria.id,
            "people": people if people is not None else [
                {"visitorName": "Pedro Gómez", "visitorDocument": "123456789", "mediaConsent": True},
                {"visitorName": "Ana Gómez", "documentRefused": True},
            ],
        }
        body.update(extra)
        return self.client.post("/api/vehicle-arrivals", headers=self.auth(self.guard), json=body)

    # --- Buscar la placa --------------------------------------------------

    def test_a_short_plate_is_not_searched_yet(self):
        found = self.lookup("ABC1").get_json()
        self.assertEqual(found["kind"], "incompleta")
        self.assertEqual(found["drivers"], [])

    def test_a_resident_plate_brings_the_residents_of_that_apartment_only(self):
        found = self.lookup("abc-123").get_json()
        self.assertEqual(found["kind"], "residente")
        self.assertEqual(found["vehicle"]["plate"], "ABC123")
        self.assertEqual(found["vehicle"]["apartment"], "Torre 1 · Apto 101")
        self.assertFalse(found["vehicle"]["isInside"])
        names = [driver["name"] for driver in found["drivers"]]
        self.assertEqual(sorted(names), ["Juan", "María"])  # ni el vecino ni la cuenta inactiva
        self.assertNotIn("Vecino", names)

    def test_an_unknown_plate_is_new(self):
        found = self.lookup("ZZZ999").get_json()
        self.assertEqual(found["kind"], "nueva")
        self.assertEqual(found["visitors"], [])

    def test_a_wrong_plate_format_is_refused(self):
        self.assertEqual(self.lookup("12-ABC9").status_code, 400)

    def test_only_the_guard_can_look_a_plate_up(self):
        for user in (self.admin, self.maria):
            self.assertEqual(self.lookup("ABC123", user).status_code, 403)
        self.assertEqual(self.client.get("/api/vehicle-entries/lookup?plate=ABC123").status_code, 401)

    # --- Entró / salió con el conductor -----------------------------------

    def test_a_resident_vehicle_movement_records_who_drives(self):
        response = self.client.post(
            "/api/resident-vehicles/ABC123/movements", headers=self.auth(self.guard),
            json={"type": "entrada", "driverId": self.juan.id},
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        movement = response.get_json()["movement"]
        self.assertEqual(movement["driverName"], "Juan")
        self.assertEqual(movement["driverId"], self.juan.id)
        self.assertTrue(response.get_json()["vehicle"]["isInside"])
        self.assertEqual(VehicleMovement.query.one().driver_id, self.juan.id)
        self.assertEqual(self.lookup("ABC123").get_json()["vehicle"]["isInside"], True)

    def test_the_driver_must_live_in_the_vehicle_apartment(self):
        for driver in (self.neighbor.id, self.gone.id, self.admin.id, 9999, "uno", True):
            with self.subTest(driver=driver):
                response = self.client.post(
                    "/api/resident-vehicles/ABC123/movements", headers=self.auth(self.guard),
                    json={"type": "entrada", "driverId": driver},
                )
                self.assertEqual(response.status_code, 400)
        self.assertEqual(VehicleMovement.query.count(), 0)

    def test_the_movement_still_works_without_a_driver(self):
        response = self.client.post(
            "/api/resident-vehicles/ABC123/movements", headers=self.auth(self.guard), json={"type": "salida"},
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertIsNone(response.get_json()["movement"]["driverName"])

    # --- Varias personas, un solo vehículo ---------------------------------

    def test_several_people_share_the_same_vehicle_and_spot(self):
        response = self.arrive(spotId=self.spot2.id)
        self.assertEqual(response.status_code, 201, response.get_json())
        visits = response.get_json()["visits"]
        self.assertEqual(len(visits), 2)
        for visit in visits:
            self.assertEqual(visit["vehiclePlate"], "XYZ789")
            self.assertEqual(visit["vehicleType"], "carro")
            self.assertEqual(visit["vehicleSpotId"], self.spot2.id)
            self.assertEqual(visit["approvalStatus"], "pendiente")
            self.assertEqual(visit["residentId"], self.maria.id)
        self.assertEqual(Visit.query.count(), 2)
        # La visita se registra por residente y se le avisa una sola vez por todos.
        from models import Notification
        notes = Notification.query.filter_by(user_id=self.maria.id).all()
        self.assertEqual(len(notes), 1)
        self.assertIn("Pedro Gómez", notes[0].message)
        self.assertIn("Ana Gómez", notes[0].message)

    def test_the_lookup_then_lists_the_people_waiting_with_that_vehicle(self):
        self.arrive()
        found = self.lookup("XYZ789").get_json()
        self.assertEqual(found["kind"], "visitante_esperando")
        self.assertEqual([v["visitorName"] for v in found["visitors"]], ["Pedro Gómez", "Ana Gómez"])
        self.assertEqual(found["visitors"][0]["approvalStatus"], "pendiente")
        self.assertEqual(found["visitors"][0]["apartment"], "Torre 1 · Apto 101")

    def test_once_authorized_the_vehicle_enters_with_the_existing_rules(self):
        visit_id = self.arrive().get_json()["visits"][0]["id"]
        before = self.client.post(
            "/api/vehicle-entries", headers=self.auth(self.guard), json={"plate": "XYZ789", "visitId": visit_id},
        )
        self.assertEqual(before.status_code, 409)  # sin autorización no entra (RN-010)
        self.client.put(f"/api/visits/{visit_id}/decision", headers=self.auth(self.maria), json={"decision": "aprobada"})
        entered = self.client.post(
            "/api/vehicle-entries", headers=self.auth(self.guard),
            json={"plate": "XYZ789", "visitId": visit_id, "spotId": self.spot1.id},
        )
        self.assertEqual(entered.status_code, 201)
        self.assertEqual(self.lookup("XYZ789").get_json()["kind"], "visitante_adentro")
        # Ya con entrada, las dos personas dejan de aparecer como «esperando».
        self.assertEqual(VisitorVehicleEntry.query.count(), 1)

    def test_a_motorbike_keeps_its_type_and_the_shared_spot(self):
        response = self.arrive(plate="MOT45D", vehicleType="moto", spotId=self.moto_spot.id)
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(response.get_json()["visits"][0]["vehicleType"], "moto")

    def test_a_car_cannot_take_the_motorbike_spot(self):
        response = self.arrive(spotId=self.moto_spot.id)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Visit.query.count(), 0)

    def test_without_spot_is_kept_and_cannot_be_mixed_with_a_spot(self):
        ok = self.arrive(withoutSpot=True)
        self.assertEqual(ok.status_code, 201)
        self.assertTrue(ok.get_json()["visits"][0]["vehicleWithoutSpot"])
        # Otro vehículo distinto: así no hace falta borrar visitas (PostgreSQL no deja si tienen eventos).
        mixed = self.arrive(plate="OTR111", withoutSpot=True, spotId=self.spot1.id)
        self.assertEqual(mixed.status_code, 400)

    def test_a_resident_plate_cannot_be_registered_as_a_visitor(self):
        response = self.arrive(plate="ABC123")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Visit.query.count(), 0)

    def test_the_same_vehicle_cannot_be_registered_twice_while_it_waits(self):
        self.assertEqual(self.arrive().status_code, 201)
        self.assertEqual(self.arrive().status_code, 409)
        self.assertEqual(Visit.query.count(), 2)

    def test_one_bad_person_saves_nobody(self):
        response = self.arrive(people=[
            {"visitorName": "Pedro Gómez", "visitorDocument": "123456789", "mediaConsent": True},
            {"visitorName": "Ana Gómez"},  # sin documento ni «no quiso darlo»
        ])
        self.assertEqual(response.status_code, 400)
        self.assertIn("Persona 2", response.get_json()["error"])
        self.assertEqual(Visit.query.count(), 0)

    def test_the_document_is_still_required_for_every_person(self):
        response = self.arrive(people=[{"visitorName": "Pedro Gómez"}])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Visit.query.count(), 0)

    def test_people_and_resident_are_required_and_limited(self):
        self.assertEqual(self.arrive(people=[]).status_code, 400)
        self.assertEqual(self.arrive(people=["Pedro"]).status_code, 400)
        many = [{"visitorName": f"Persona {n}", "documentRefused": True} for n in range(9)]
        self.assertEqual(self.arrive(people=many).status_code, 400)
        self.assertEqual(self.arrive(residentId=None).status_code, 400)
        self.assertEqual(self.arrive(residentId=self.admin.id).status_code, 400)
        self.assertEqual(Visit.query.count(), 0)

    def test_only_the_guard_registers_arrivals(self):
        for user in (self.admin, self.maria):
            response = self.client.post(
                "/api/vehicle-arrivals", headers=self.auth(user),
                json={"plate": "XYZ789", "residentId": self.maria.id, "people": [{"visitorName": "Pedro Gómez", "documentRefused": True}]},
            )
            self.assertEqual(response.status_code, 403)

    def test_an_inactive_spot_or_a_resident_spot_is_refused(self):
        self.assertEqual(self.arrive(spotId=self.resident_spot.id).status_code, 400)
        self.assertEqual(self.arrive(spotId=9999).status_code, 404)


if __name__ == "__main__":
    unittest.main()
