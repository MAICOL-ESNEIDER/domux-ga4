"""Pruebas de los fallos medios de las auditorías de seguridad (censo, documento en portería, visitas).

- Un residente no puede quedarse con la cuenta de un residente nuevo poniéndose antes su correo.
- La portería encuentra por documento solo si lo escribe completo (no puede reconstruirlo por trozos).
- Las visitas de un hogar no pasan al hogar nuevo cuando quien las autorizó se muda.
"""

import unittest

import env_setup  # noqa: F401  (va antes de importar la app)

from werkzeug.security import check_password_hash, generate_password_hash

from app import create_app
from auth import generate_token
from extensions import db
from models import AuditLog, User, Visit
from services.excel_service import import_census_from_bytes
from structure_fixtures import apartment_for


class AuditoriaBase(unittest.TestCase):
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
        self.apt_a = apartment_for("Torre 1 · Apto 101")
        self.apt_b = apartment_for("Torre 2 · Apto 202")
        self.admin = self.person("ADMIN", "admin@auditoria.test", "Admin")
        self.guard = self.person("GUARD", "guardia@auditoria.test", "Guardia")
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        self.context.pop()

    def person(self, role, email, name, **fields):
        user = User(
            name=name, email=email, role=role, is_active=True,
            password_hash=generate_password_hash("Clave-de-prueba-1*"), **fields,
        )
        db.session.add(user)
        db.session.flush()
        return user

    def auth(self, user):
        return {"Authorization": f"Bearer {generate_token(user)}"}


class CensoNoUneCuentasPorCorreoSinVerificarTests(AuditoriaBase):
    CSV = "Apartamento,Nombre,Correo,Documento\nTorre 2 Apto 202,Vecina Nueva,nueva.vecina@example.com,5550001\n"

    def test_correo_cambiado_por_el_residente_no_sirve_para_que_el_censo_le_pase_otro_hogar(self):
        atacante = self.person("RESIDENT", "atacante@auditoria.test", "Atacante", apartment_ref=self.apt_a)
        db.session.commit()
        # El residente cambia su correo por el de una persona que todavía no tiene cuenta.
        atacante.email = "nueva.vecina@example.com"
        atacante.contact_unverified = True
        db.session.commit()

        result = import_census_from_bytes(self.CSV.encode(), "censo.csv", self.admin)

        self.assertEqual(result["createdUsers"], 0)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("no está verificado", result["errors"][0])
        db.session.refresh(atacante)
        self.assertEqual(atacante.apartment_id, self.apt_a.id)
        self.assertEqual(atacante.name, "Atacante")
        self.assertFalse(atacante.document_id)

    def test_el_censo_no_muda_de_apartamento_una_cuenta_solo_por_el_correo(self):
        vecino = self.person(
            "RESIDENT", "nueva.vecina@example.com", "Vecina", apartment_ref=self.apt_a, document_id="111",
        )
        db.session.commit()

        result = import_census_from_bytes(self.CSV.encode(), "censo.csv", self.admin)

        self.assertEqual(len(result["errors"]), 1)
        db.session.refresh(vecino)
        self.assertEqual(vecino.apartment_id, self.apt_a.id)
        self.assertEqual(vecino.document_id, "111")

    def test_una_cuenta_que_coincide_por_documento_si_se_actualiza_y_cierra_sus_sesiones(self):
        persona = self.person(
            "RESIDENT", "otra@auditoria.test", "Persona", apartment_ref=self.apt_a, document_id="5550001",
        )
        db.session.commit()
        version = persona.token_version

        result = import_census_from_bytes(self.CSV.encode(), "censo.csv", self.admin)

        self.assertEqual(result["errors"], [])
        db.session.refresh(persona)
        self.assertEqual(persona.apartment_id, self.apt_b.id)
        self.assertEqual(persona.token_version, version + 1)

    def test_una_fila_de_una_persona_nueva_crea_cuenta_sin_clave_conocida(self):
        result = import_census_from_bytes(self.CSV.encode(), "censo.csv", self.admin)
        self.assertEqual(result["createdUsers"], 1)
        nueva = User.query.filter_by(email="nueva.vecina@example.com").one()
        self.assertFalse(check_password_hash(nueva.password_hash, "Clave-de-prueba-1*"))


class PorteriaDocumentoSoloExactoTests(AuditoriaBase):
    def setUp(self):
        super().setUp()
        self.ana = self.person(
            "RESIDENT", "ana@auditoria.test", "Ana", last_name="Prueba",
            apartment_ref=self.apt_a, document_id="1234567890",
        )
        db.session.commit()

    def residentes(self, search, user=None, extra=""):
        response = self.client.get(
            f"/api/residents?id={self.ana.id}&search={search}{extra}", headers=self.auth(user or self.guard),
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["residents"]

    def test_la_porteria_no_encuentra_un_residente_por_un_trozo_del_documento(self):
        self.assertEqual(self.residentes("4567"), [])
        self.assertEqual(self.residentes("7"), [])

    def test_la_porteria_si_lo_encuentra_con_el_documento_completo_y_no_recibe_el_documento(self):
        found = self.residentes("1234567890")
        self.assertEqual(len(found), 1)
        self.assertNotIn("documentId", found[0])
        self.assertEqual(len(self.residentes("1.234.567.890")), 1)  # sin puntos ni espacios es el mismo número
        self.assertEqual(len(self.residentes("1234567890 ")), 1)

    def test_la_porteria_sigue_buscando_por_nombre_y_apartamento_con_contiene(self):
        self.assertEqual(len(self.residentes("na")), 1)
        self.assertEqual(len(self.residentes("Apto 101")), 1)

    def test_los_comodines_se_buscan_como_texto(self):
        self.assertEqual(self.residentes("%"), [])
        self.assertEqual(self.residentes("1_3"), [])

    def test_el_buscador_general_tiene_la_misma_regla(self):
        def personas(q):
            response = self.client.get(f"/api/search?q={q}&in=personas", headers=self.auth(self.guard))
            self.assertEqual(response.status_code, 200, response.get_json())
            return [item for group in response.get_json()["groups"] for item in group["items"]]

        self.assertEqual(personas("4567"), [])
        self.assertEqual(len(personas("1234567890")), 1)
        self.assertEqual(len(personas("Ana")), 1)

    def test_el_administrador_sigue_buscando_por_parte_del_documento(self):
        self.assertEqual(len(self.residentes("4567", user=self.admin)), 1)

    def test_la_busqueda_de_la_porteria_no_deja_rastro_de_auditoria(self):
        self.residentes("1234567890")
        self.assertEqual(AuditLog.query.count(), 0)


class VisitasSeQuedanConSuApartamentoTests(AuditoriaBase):
    def setUp(self):
        super().setUp()
        self.resident = self.person("RESIDENT", "res@auditoria.test", "Residente", apartment_ref=self.apt_a)
        self.housemate = self.person("RESIDENT", "comp@auditoria.test", "Compañero", apartment_ref=self.apt_a)
        self.neighbor = self.person("RESIDENT", "vec@auditoria.test", "Vecino", apartment_ref=self.apt_b)
        db.session.commit()
        visit = Visit(
            resident_id=self.resident.id, registered_by=self.guard.id, visitor_name="Visita de la 101",
            visitor_document="CC-777", media_consent=True, type="visitante", approval_status="aprobada",
        )
        db.session.add(visit)
        db.session.commit()
        self.visit = visit

    def nombres(self, user, query=""):
        response = self.client.get(f"/api/visits?{query}", headers=self.auth(user))
        self.assertEqual(response.status_code, 200, response.get_json())
        return [item["visitorName"] for item in response.get_json()["visits"]]

    def test_la_visita_guarda_el_apartamento_al_que_iba(self):
        self.assertEqual(self.visit.apartment_id, self.apt_a.id)
        self.assertEqual(self.visit.to_dict()["apartment"], "Torre 1 · Apto 101")

    def test_si_el_residente_se_muda_sus_visitas_viejas_no_las_ve_el_hogar_nuevo(self):
        self.assertEqual(self.nombres(self.neighbor), [])
        response = self.client.put(
            f"/api/admin/users/{self.resident.id}", headers=self.auth(self.admin),
            json={"apartmentId": self.apt_b.id},
        )
        self.assertEqual(response.status_code, 200, response.get_json())

        self.assertEqual(self.nombres(self.neighbor), [])
        self.assertEqual(self.nombres(self.housemate), ["Visita de la 101"])
        self.assertEqual(self.nombres(self.admin, f"apartmentId={self.apt_a.id}"), ["Visita de la 101"])
        self.assertEqual(self.nombres(self.admin, f"apartmentId={self.apt_b.id}"), [])

    def test_las_visitas_de_la_unidad_no_tienen_apartamento(self):
        unidad = Visit(
            resident_id=self.admin.id, registered_by=self.admin.id, visitor_name="Técnico", type="contratista",
            approval_status="aprobada", for_unit=True,
        )
        db.session.add(unidad)
        db.session.commit()
        self.assertIsNone(unidad.apartment_id)


if __name__ == "__main__":
    unittest.main()
