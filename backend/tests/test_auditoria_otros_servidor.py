"""Pruebas de los demás hallazgos de las auditorías del servidor (semillas, /docs, Excel, adjuntos, avisos, HEAD, censo)."""

import io
import unittest
from unittest.mock import patch

import env_setup  # noqa: F401  (va antes de importar la app)

from openpyxl import load_workbook

from auth import generate_token
from extensions import db
from models import DevicePushToken, Pqrs, PqrsMessage, User
from routes.community import MAX_CONVERSATION_MESSAGES
from services import excel_service
from structure_fixtures import apartment_for
from web_testing import WebTestCase


class OtrosServidorTests(WebTestCase):
    def headers(self, user):
        return {"Authorization": f"Bearer {generate_token(user)}"}

    # --- B8: la semilla respeta las contraseñas que alguien cambió ---------------------------------
    def test_la_semilla_no_pisa_una_contraseña_cambiada(self):
        import seed
        from werkzeug.security import check_password_hash
        email = "maria@domux.com"
        demo = User(
            name="Maria", email=email, role="RESIDENT", is_active=True,
            password_hash=__import__("werkzeug.security", fromlist=["x"]).generate_password_hash("Vieja-clave-1*"),
        )
        db.session.add(demo)
        db.session.commit()
        with patch.dict("os.environ", {"SEED_RESIDENT_PASSWORD": "Compartida-nueva-1*"}):
            seed.sync_demo_passwords()
            db.session.refresh(demo)
            self.assertTrue(check_password_hash(demo.password_hash, "Compartida-nueva-1*"))
            # La persona la cambia: el siguiente arranque ya no la toca.
            response = self.client.put(
                "/api/auth/password", headers=self.headers(demo),
                json={"currentPassword": "Compartida-nueva-1*", "newPassword": "Mia-propia-2*"},
            )
            self.assertEqual(response.status_code, 200, response.get_json())
            seed.sync_demo_passwords()
            db.session.refresh(demo)
            self.assertTrue(check_password_hash(demo.password_hash, "Mia-propia-2*"))
            self.assertFalse(check_password_hash(demo.password_hash, "Compartida-nueva-1*"))

    # --- B9 y B10: /docs ---------------------------------------------------------------------------
    def test_docs_no_guarda_el_token_y_trae_politica_de_seguridad_y_huellas(self):
        page = self.client.get("/docs")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertEqual(html.count("integrity=\"sha384-"), 2)
        self.assertNotIn("<script>", html)   # nada de scripts dentro de la página
        csp = page.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self' https://cdn.jsdelivr.net", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        init = self.client.get("/docs/init.js").get_data(as_text=True)
        self.assertIn("persistAuthorization: false", init)
        self.assertNotIn("persistAuthorization: true", init)

    # --- B11: el Excel no falla con caracteres de control --------------------------------------------
    def test_el_excel_quita_los_caracteres_de_control(self):
        raw = excel_service.generate_list_xlsx("PQRS", ["Asunto"], [["Hola\x01mundo"], ["=1+1"]], [])
        sheet = load_workbook(io.BytesIO(raw))["PQRS"]
        self.assertEqual(sheet["A2"].value, "Holamundo")
        self.assertEqual(sheet["A3"].value, "'=1+1")   # sigue guardándose como texto, no como fórmula

    def test_el_respaldo_legal_no_falla_con_una_pqrs_con_caracter_de_control(self):
        pqrs = Pqrs(resident_id=self.resident.id, subject="Hola\x01mundo", message="prueba\x02")
        db.session.add(pqrs)
        db.session.commit()
        response = self.client.get("/api/admin/export/legal-report", headers=self.headers(self.admin))
        self.assertEqual(response.status_code, 200)

    # --- B12: tope de la conversación ----------------------------------------------------------------
    def test_un_residente_no_puede_pasar_el_tope_de_mensajes_de_su_pqrs(self):
        pqrs = Pqrs(resident_id=self.resident.id, subject="Tema", message="uno")
        db.session.add(pqrs)
        db.session.flush()
        for number in range(MAX_CONVERSATION_MESSAGES):
            db.session.add(PqrsMessage(pqrs_id=pqrs.id, author_id=self.resident.id, author_role="RESIDENT", message=str(number)))
        db.session.commit()
        response = self.client.post(
            f"/api/pqrs/{pqrs.id}/messages", headers=self.headers(self.resident), json={"message": "otro"},
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("máximo de mensajes", response.get_json()["error"])

    def test_una_pqrs_normal_sigue_aceptando_mensajes(self):
        pqrs = Pqrs(resident_id=self.resident.id, subject="Tema", message="uno")
        db.session.add(pqrs)
        db.session.commit()
        response = self.client.post(
            f"/api/pqrs/{pqrs.id}/messages", headers=self.headers(self.resident), json={"message": "otro"},
        )
        self.assertEqual(response.status_code, 201, response.get_json())

    # --- B13: sin sesión, sin avisos -------------------------------------------------------------------
    def test_al_restablecer_la_contraseña_se_borran_los_tokens_de_avisos(self):
        db.session.add(DevicePushToken(user_id=self.resident.id, token="fcm-prueba", device_id="celular-prueba"))
        db.session.commit()
        response = self.client.put(
            f"/api/admin/users/{self.resident.id}/password", headers=self.headers(self.admin),
            json={"password": "Nueva-clave-9*"},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(DevicePushToken.query.filter_by(user_id=self.resident.id).count(), 0)

    # --- B14: HEAD no ejecuta formularios --------------------------------------------------------------
    def test_un_head_no_ejecuta_el_formulario_de_reglas(self):
        self.log_in()
        self.assertEqual(self.client.head("/web/reglas").status_code, 405)
        self.assertEqual(self.client.get("/web/reglas").status_code, 200)

    # --- B15: el censo no toca cuentas de administración o portería ---------------------------------------
    def test_el_censo_no_convierte_en_residente_a_una_cuenta_de_portería(self):
        apartment_for("Torre 2 · Apto 202")
        csv = f"Apartamento,Nombre,Correo,Documento\nTorre 2 Apto 202,Guardia,{self.guard.email},999\n"
        result = excel_service.import_census_from_bytes(csv.encode(), "censo.csv", self.admin)
        self.assertEqual(len(result["errors"]), 1)
        db.session.refresh(self.guard)
        self.assertEqual(self.guard.role, "GUARD")


if __name__ == "__main__":
    unittest.main()
