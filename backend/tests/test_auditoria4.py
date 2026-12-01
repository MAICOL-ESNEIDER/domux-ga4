"""Pruebas de los hallazgos de la auditoría 4: ficha del hogar, sesiones al reactivar, apartamento de la visita, etc."""

import unittest
from datetime import timedelta

import env_setup  # noqa: F401  (va antes de importar la app)

from werkzeug.security import generate_password_hash

from app import create_app
from auth import generate_token
from extensions import db
from models import (
    AuditLog, DevicePushToken, HouseholdMember, LoginAttempt, Pet, User, Vehicle, Visit, VisitQrPass,
)
from routes.community import MAX_MESSAGE_CHARS
from services import excel_service
from services.household_service import retire_household_if_empty
from services.structure_service import ensure_unit
from structure_fixtures import apartment_for
from time_utils import colombia_today

APTO_101 = "Torre 1 · Apto 101"
APTO_202 = "Torre 2 · Apto 202"
CLAVE = "Clave-de-prueba-1*"


class Auditoria4Base(unittest.TestCase):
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
        self.admin = self.persona("ADMIN", "admin-a4@test.local")
        self.guard = self.persona("GUARD", "guardia-a4@test.local")
        self.a = self.persona("RESIDENT", "a-a4@test.local", apartment_ref=apartment_for(APTO_101))
        apartment_for(APTO_202)
        db.session.commit()
        unit = ensure_unit(self.a.apartment_ref)
        db.session.add_all([
            HouseholdMember(unit=unit, name="Hija", last_name="Ríos", document_id="TI-123456",
                            birth_date="2012-05-20", phone="3001234567", relationship="hija"),
            Pet(unit=unit, name="Firulais", species="perro", breed="criollo", age_years=3),
            Vehicle(unit=unit, plate="ABC123", vehicle_type="carro", make_model="Marca Modelo", year=2020,
                    registered_owner="Residente A"),
        ])
        unit.pet_insurance = True
        unit.pet_insurer = "Aseguradora Uno"
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        self.context.pop()

    def persona(self, role, email, **fields):
        person = User(name=role.title(), email=email, role=role, is_active=True,
                      password_hash=generate_password_hash(CLAVE), **fields)
        db.session.add(person)
        db.session.flush()
        return person

    def headers(self, user):
        return {"Authorization": f"Bearer {generate_token(user)}"}

    def put_user(self, user, **data):
        return self.client.put(f"/api/users/{user.id}", json=data, headers=self.headers(self.admin))

    def ficha(self):
        unit = ensure_unit(apartment_for(APTO_101))
        return unit, unit.active_members, unit.active_pets, unit.active_vehicles


class FichaDelHogarTests(Auditoria4Base):
    def test_desactivar_al_unico_residente_retira_la_ficha(self):
        self.assertEqual(self.put_user(self.a, isActive=False).status_code, 200)
        unit, members, pets, vehicles = self.ficha()
        self.assertEqual((members, pets, vehicles), ([], [], []))
        self.assertFalse(unit.pet_insurance)
        self.assertIsNone(unit.pet_insurer)
        # Se retira, no se borra.
        self.assertEqual(HouseholdMember.query.count(), 1)
        self.assertEqual(Vehicle.query.count(), 1)
        self.assertEqual(AuditLog.query.filter_by(action="household_cleared_without_residents").count(), 1)

    def test_el_residente_nuevo_no_recibe_la_ficha_del_anterior(self):
        self.put_user(self.a, isActive=False)
        b = self.persona("RESIDENT", "b-a4@test.local", apartment_ref=apartment_for(APTO_101))
        db.session.commit()
        response = self.client.get("/api/profile/unit", headers=self.headers(b))
        self.assertEqual(response.status_code, 200)
        unit = response.get_json()["unit"]
        self.assertEqual((unit["members"], unit["pets"], unit["vehicles"]), ([], [], []))
        # La cuenta desactivada ya no sale en la lista de residentes del apartamento.
        self.assertEqual([r["id"] for r in unit["residents"]], [b.id])
        self.assertFalse(unit["petInsurance"])

    def test_mudar_al_unico_residente_retira_la_ficha_del_apartamento_que_deja(self):
        destino = apartment_for(APTO_202)
        self.assertEqual(self.put_user(self.a, apartmentId=destino.id).status_code, 200)
        _, members, pets, vehicles = self.ficha()
        self.assertEqual((members, pets, vehicles), ([], [], []))

    def test_pasar_a_otro_rol_retira_la_ficha(self):
        self.assertEqual(self.put_user(self.a, role="GUARD").status_code, 200)
        _, members, pets, vehicles = self.ficha()
        self.assertEqual((members, pets, vehicles), ([], [], []))

    def test_si_otro_residente_sigue_activo_la_ficha_se_queda(self):
        vecino = self.persona("RESIDENT", "c-a4@test.local", apartment_ref=apartment_for(APTO_101))
        db.session.commit()
        self.put_user(self.a, isActive=False)
        _, members, pets, vehicles = self.ficha()
        self.assertEqual((len(members), len(pets), len(vehicles)), (1, 1, 1))
        self.assertTrue(vecino.is_active)

    def test_editar_solo_el_nombre_no_toca_la_ficha(self):
        self.put_user(self.a, name="Otro Nombre")
        _, members, _, _ = self.ficha()
        self.assertEqual(len(members), 1)

    def test_el_residente_no_recibe_documentos_ni_telefonos_de_los_integrantes(self):
        unit = self.client.get("/api/profile/unit", headers=self.headers(self.a)).get_json()["unit"]
        member = unit["members"][0]
        self.assertEqual(member["name"], "Hija")
        self.assertEqual(member["birthDate"], "2012-05-20")
        self.assertEqual(member["documentId"], "")
        self.assertIsNone(member["phone"])
        # La administración sí ve el dato completo.
        completo = self.client.get(
            f"/api/admin/units?apartment={APTO_101}", headers=self.headers(self.admin)
        )
        if completo.status_code == 200 and completo.get_json().get("unit"):
            self.assertEqual(completo.get_json()["unit"]["members"][0]["documentId"], "TI-123456")

    def test_la_mudanza_por_censo_retira_la_ficha_del_hogar_que_queda_vacio(self):
        self.a.document_id = "CC-1001"
        self.a.occupancy_type = "propietario"
        db.session.commit()
        csv_text = (
            "Nombre,Apellido,Correo,Documento,Apartamento,Tipo_Ocupacion\n"
            f"Residente,Uno,a-a4@test.local,CC-1001,{APTO_202},propietario\n"
        )
        result = excel_service.import_census_from_bytes(csv_text.encode("utf-8"), "censo.csv", self.admin)
        self.assertEqual(result["errors"], [], result)
        db.session.expire_all()
        _, members, pets, vehicles = self.ficha()
        self.assertEqual((members, pets, vehicles), ([], [], []))

    def test_retire_household_if_empty_no_hace_nada_si_aun_vive_alguien(self):
        self.assertEqual(retire_household_if_empty(self.a.apartment_ref, self.admin), 0)
        self.assertEqual(len(self.ficha()[1]), 1)


class SesionesAlReactivarTests(Auditoria4Base):
    def test_el_token_anterior_no_sirve_despues_de_desactivar_y_reactivar(self):
        viejo = generate_token(self.a)
        self.put_user(self.a, isActive=False)
        self.put_user(self.a, isActive=True)
        response = self.client.get("/api/auth/session", headers={"Authorization": f"Bearer {viejo}"})
        self.assertEqual(response.status_code, 401)
        # Una sesión nueva sí sirve.
        db.session.refresh(self.a)
        nuevo = self.client.get("/api/auth/session", headers=self.headers(self.a))
        self.assertEqual(nuevo.status_code, 200)

    def test_desactivar_sigue_contando_los_avisos_y_los_qr_que_quita(self):
        db.session.add(DevicePushToken(user_id=self.a.id, token="celular-a"))
        db.session.add(VisitQrPass(
            resident_id=self.a.id, token="qr-a4", valid_from=colombia_today().isoformat(),
            valid_until=(colombia_today() + timedelta(days=2)).isoformat(), max_people=2,
        ))
        db.session.commit()
        self.put_user(self.a, isActive=False)
        log = AuditLog.query.filter_by(action="deactivated", entity_id=self.a.id).one()
        self.assertIn('"revokedQrPasses": 1', log.details)
        self.assertIn('"removedPushTokens": 1', log.details)

    def test_rotar_la_clave_de_prueba_cierra_las_sesiones_abiertas(self):
        import seed
        from unittest.mock import patch
        demo = self.persona("RESIDENT", "maria@domux.com", apartment_ref=apartment_for(APTO_202))
        db.session.commit()
        viejo = generate_token(demo)
        with patch.dict("os.environ", {"SEED_RESIDENT_PASSWORD": "Compartida-nueva-9*"}):
            seed.sync_demo_passwords()
        response = self.client.get("/api/auth/session", headers={"Authorization": f"Bearer {viejo}"})
        self.assertEqual(response.status_code, 401)


class ApartamentoDeLaVisitaTests(Auditoria4Base):
    def nueva_visita(self, apartamento):
        visit = Visit(resident_id=self.a.id, registered_by=self.guard.id, visitor_name="Visita Vieja",
                      type="visitante", approval_status="aprobada")
        db.session.add(visit)
        db.session.flush()
        visit.apartment_ref = apartamento
        db.session.commit()
        return visit

    def qr(self):
        qr_pass = VisitQrPass(
            resident_id=self.a.id, token="qr-a4-vinculo", valid_from=colombia_today().isoformat(),
            valid_until=(colombia_today() + timedelta(days=2)).isoformat(), max_people=3,
        )
        db.session.add(qr_pass)
        db.session.commit()
        return qr_pass

    def test_una_visita_de_otro_apartamento_no_se_vincula_al_qr_de_hoy(self):
        visit = self.nueva_visita(apartment_for(APTO_202))
        self.qr()
        response = self.client.post(
            "/api/visits/qr/qr-a4-vinculo/entry", json={"visitId": visit.id},
            headers=self.headers(self.guard),
        )
        self.assertEqual(response.status_code, 400, response.get_json())

    def test_una_visita_del_apartamento_actual_si_se_vincula(self):
        visit = self.nueva_visita(apartment_for(APTO_101))
        self.qr()
        response = self.client.post(
            "/api/visits/qr/qr-a4-vinculo/entry", json={"visitId": visit.id},
            headers=self.headers(self.guard),
        )
        self.assertIn(response.status_code, (200, 201), response.get_json())

    def test_el_excel_de_visitas_usa_el_apartamento_guardado_en_la_visita(self):
        from web.downloads import _visit_apartment_id

        class Nombres:
            def apartment_of(self, user_id):
                return 999

        self.assertEqual(_visit_apartment_id({"apartment_id": 7, "resident_id": 1}, Nombres()), 7)
        # Una visita de la unidad (sin apartamento) no se deduce de nadie.
        self.assertIsNone(_visit_apartment_id({"apartment_id": None, "resident_id": 1}, Nombres()))
        # Solo un archivo viejo, que no traía el dato, usa el de quien la autorizó.
        self.assertEqual(_visit_apartment_id({"resident_id": 1}, Nombres()), 999)


class TopeDeMensajesYContadorTests(Auditoria4Base):
    def test_un_mensaje_de_pqrs_muy_largo_se_rechaza(self):
        from models import Pqrs
        pqrs = Pqrs(resident_id=self.a.id, category="Petición", subject="Asunto", message="Texto", status="abierta")
        db.session.add(pqrs)
        db.session.commit()
        largo = self.client.post(
            f"/api/pqrs/{pqrs.id}/messages", json={"message": "x" * (MAX_MESSAGE_CHARS + 1)},
            headers=self.headers(self.a),
        )
        self.assertEqual(largo.status_code, 400)
        normal = self.client.post(
            f"/api/pqrs/{pqrs.id}/messages", json={"message": "x" * MAX_MESSAGE_CHARS},
            headers=self.headers(self.a),
        )
        self.assertEqual(normal.status_code, 201, normal.get_json())

    def test_el_conteo_de_fallos_se_suma_en_la_base(self):
        from services.login_attempt_service import LOGIN, register_failure
        for _ in range(3):
            register_failure(LOGIN, "alguien@test.local")
        db.session.commit()
        self.assertEqual(LoginAttempt.query.filter_by(subject="alguien@test.local").one().failed_count, 3)


class VisitasDesdeLaLlegadaTests(Auditoria4Base):
    def visita(self, nombre, hace_dias):
        from time_utils import utc_now
        visit = Visit(resident_id=self.a.id, registered_by=self.guard.id, visitor_name=nombre,
                      type="visitante", approval_status="aprobada")
        db.session.add(visit)
        db.session.flush()
        visit.apartment_ref = self.a.apartment_ref
        visit.created_at = utc_now() - timedelta(days=hace_dias)
        db.session.commit()
        return visit

    def nombres(self, user):
        response = self.client.get("/api/visits", headers=self.headers(user))
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        items = body if isinstance(body, list) else body.get("items") or body.get("visits") or []
        return sorted(item["visitorName"] for item in items)

    def test_el_residente_nuevo_no_ve_las_visitas_de_antes_de_llegar(self):
        self.visita("Antigua", hace_dias=10)
        self.visita("Reciente", hace_dias=0)
        self.put_user(self.a, isActive=False)
        # La administración crea la cuenta de la persona que llega.
        creada = self.client.post("/api/users", json={
            "name": "Nuevo", "lastName": "Inquilino", "email": "nuevo-a4@test.local", "password": "Clave-nueva-1*",
            "role": "RESIDENT", "apartmentId": apartment_for(APTO_101).id, "occupancyType": "arrendatario",
            "dataProcessingConsent": True,
        }, headers=self.headers(self.admin))
        self.assertEqual(creada.status_code, 201, creada.get_json())
        nuevo = User.query.filter_by(email="nuevo-a4@test.local").one()
        self.assertIsNotNone(nuevo.apartment_since)
        # Lo que se registró antes de que llegara no sale, ni siquiera lo de hace un momento.
        nuevo.apartment_since = nuevo.apartment_since + timedelta(hours=1)
        nuevo.must_change_password = False
        nuevo.accepted_legal_version = None
        db.session.commit()
        self.assertEqual(self.nombres(nuevo), [])
        # La administración y la portería ven todo.
        self.assertEqual(self.nombres(self.admin), ["Antigua", "Reciente"])

    def test_una_cuenta_anterior_sin_fecha_de_llegada_sigue_viendo_todo(self):
        self.visita("Antigua", hace_dias=10)
        self.assertIsNone(self.a.apartment_since)
        self.assertEqual(self.nombres(self.a), ["Antigua"])

    def test_mudarse_de_apartamento_marca_la_llegada(self):
        destino = apartment_for(APTO_202)
        self.put_user(self.a, apartmentId=destino.id)
        db.session.refresh(self.a)
        self.assertIsNotNone(self.a.apartment_since)


class PrimerAdministradorTests(Auditoria4Base):
    def test_crea_la_cuenta_y_no_pisa_una_existente(self):
        from scripts.crear_admin import create_admin
        user, reason = create_admin("Primera@Conjunto.com", "Ana", "Pérez", "Clave-segura-1*")
        self.assertIsNone(reason)
        self.assertEqual((user.role, user.email, user.is_active), ("ADMIN", "primera@conjunto.com", True))
        self.assertTrue(AuditLog.query.filter_by(action="first_admin_created").count())
        otra, motivo = create_admin("primera@conjunto.com", "Otra", "", "Clave-segura-2*")
        self.assertIsNone(otra)
        self.assertIn("Ya existe", motivo)

    def test_rechaza_contrasenas_debiles_y_correos_malos(self):
        from scripts.crear_admin import create_admin
        self.assertIsNotNone(create_admin("a@b.com", "Ana", "", "corta")[1])
        self.assertIsNotNone(create_admin("sin-arroba", "Ana", "", "Clave-segura-1*")[1])
        self.assertIsNotNone(create_admin("a@b.com", " ", "", "Clave-segura-1*")[1])


class HerramientasDeExposicionTests(unittest.TestCase):
    def test_en_produccion_se_ignoran_sin_la_segunda_variable(self):
        from unittest.mock import patch
        import expo_data
        with patch.dict("os.environ", {"DOMUX_EXPO_ACCION": "limpiar", "APP_ENV": "production"}, clear=False):
            with patch.dict("os.environ", {}, clear=False):
                import os
                os.environ.pop("DOMUX_EXPO_CONFIRMAR_PRODUCCION", None)
                self.assertIsNone(expo_data.requested_action())
            with patch.dict("os.environ", {"DOMUX_EXPO_CONFIRMAR_PRODUCCION": "SI"}):
                self.assertEqual(expo_data.requested_action(), "limpiar")

    def test_fuera_de_produccion_funcionan_como_antes(self):
        from unittest.mock import patch
        import expo_data
        with patch.dict("os.environ", {"DOMUX_EXPO_ACCION": "inspeccionar", "APP_ENV": "development"}):
            import os
            os.environ.pop("RENDER", None)
            self.assertEqual(expo_data.requested_action(), "inspeccionar")


class ReservarIntentoTests(Auditoria4Base):
    def test_el_sexto_intento_ya_no_llega_a_probar_la_clave(self):
        from services.login_attempt_service import LOGIN, reserve_attempt
        # Cinco solicitudes que llegan a la vez: ninguna termina (no hay fallo registrado todavía).
        with self.app.test_request_context():
            resultados = [reserve_attempt(LOGIN, "x@test.local") for _ in range(6)]
        self.assertEqual(resultados[:5], [0, 0, 0, 0, 0])
        self.assertGreater(resultados[5], 0)

    def test_un_fallo_reservado_no_se_cuenta_dos_veces(self):
        from services.login_attempt_service import LOGIN, register_failure, reserve_attempt
        with self.app.test_request_context():
            self.assertEqual(reserve_attempt(LOGIN, "y@test.local"), 0)
            register_failure(LOGIN, "y@test.local")
            db.session.commit()
        self.assertEqual(LoginAttempt.query.filter_by(subject="y@test.local").one().failed_count, 1)


class MigracionesTests(unittest.TestCase):
    def test_los_nombres_de_las_migraciones_caben_en_postgresql(self):
        """PostgreSQL guarda el nombre de la versión en 32 letras; SQLite no avisa si se pasa."""
        import re
        from pathlib import Path
        carpeta = Path(__file__).resolve().parent.parent / "migrations" / "versions"
        for archivo in carpeta.glob("*.py"):
            encontrado = re.search(r"^revision = '([^']+)'", archivo.read_text(encoding="utf-8"), re.M)
            self.assertIsNotNone(encontrado, archivo.name)
            self.assertLessEqual(len(encontrado.group(1)), 32, archivo.name)


if __name__ == "__main__":
    unittest.main()
