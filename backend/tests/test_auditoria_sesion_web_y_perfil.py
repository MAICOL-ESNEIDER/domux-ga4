"""Pruebas de fallos bajos de las auditorías: sesión de la web y contraseña del perfil.

- La sesión de la web vence a las 8 horas aunque haya actividad, y una cookie copiada no sirve
  después de «Cerrar sesión».
- PUT /api/profile cuenta y bloquea los intentos equivocados de la contraseña actual.
"""

import unittest
from unittest.mock import patch

import env_setup  # noqa: F401  (va antes de importar la app)

from auth import generate_token
from extensions import db
from models import LoginAttempt
from services.login_attempt_service import MAX_FAILED_ATTEMPTS
from web_testing import PASSWORD, WebTestCase


class SesionWebTests(WebTestCase):
    def cookie(self):
        found = self.client.get_cookie("domux_web", path="/web")
        self.assertIsNotNone(found)
        return found.value

    def test_el_limite_de_8_horas_corre_aunque_haya_actividad_constante(self):
        import time as real_time
        start = real_time.time()
        with patch("time.time", return_value=start):
            self.log_in()
            self.assertEqual(self.client.get("/web/").status_code, 200)
        statuses = []
        moment = start
        for _ in range(18):   # una visita cada 29 minutos: nunca hay 30 minutos sin actividad
            moment += 29 * 60
            with patch("time.time", return_value=moment):
                statuses.append(self.client.get("/web/").status_code)
        self.assertEqual(statuses[:16], [200] * 16)   # hasta 7 h 44 min
        self.assertEqual(statuses[-1], 302)           # pasadas las 8 horas, a iniciar sesión

    def test_una_cookie_copiada_no_sirve_despues_de_cerrar_la_sesion(self):
        self.log_in()
        copia = self.cookie()
        self.assertEqual(self.client.get("/web/").status_code, 200)

        self.post("/web/logout")
        self.assertEqual(self.client.get("/web/").status_code, 302)

        otro = self.app.test_client()
        otro.set_cookie("domux_web", copia, path="/web")
        self.assertEqual(otro.get("/web/").status_code, 302)


class PerfilBloqueaIntentosTests(WebTestCase):
    def headers(self):
        return {"Authorization": f"Bearer {generate_token(self.resident)}"}

    def cambiar_correo(self, password):
        return self.client.put(
            "/api/profile", headers=self.headers(),
            json={"email": "nuevo@example.com", "currentPassword": password},
        )

    def test_cinco_contrasenas_equivocadas_bloquean_y_la_sexta_responde_429(self):
        respuestas = [self.cambiar_correo("equivocada-1") for _ in range(MAX_FAILED_ATTEMPTS)]
        self.assertEqual([r.status_code for r in respuestas], [403] * (MAX_FAILED_ATTEMPTS - 1) + [429])

        sexta = self.cambiar_correo(PASSWORD)
        self.assertEqual(sexta.status_code, 429)
        self.assertEqual(int(sexta.headers["Retry-After"]) > 0, True)
        db.session.refresh(self.resident)
        self.assertEqual(self.resident.email, "residente-web@test.local")

    def test_un_dato_invalido_se_rechaza_sin_mirar_ni_contar_la_contrasena(self):
        for _ in range(10):
            response = self.client.put(
                "/api/profile", headers=self.headers(), json={"email": "sin-arroba", "currentPassword": "mala"},
            )
            self.assertEqual(response.status_code, 400)
        self.assertEqual(LoginAttempt.query.count(), 0)

    def test_la_contrasena_correcta_cambia_el_correo_y_reinicia_el_conteo(self):
        for _ in range(MAX_FAILED_ATTEMPTS - 1):
            self.assertEqual(self.cambiar_correo("equivocada-1").status_code, 403)
        self.assertEqual(self.cambiar_correo(PASSWORD).status_code, 200)
        db.session.refresh(self.resident)
        self.assertEqual(self.resident.email, "nuevo@example.com")
        self.assertTrue(self.resident.contact_unverified)
        fila = LoginAttempt.query.first()
        self.assertEqual(fila.failed_count, 0)

    def test_cambiar_solo_las_redes_no_pide_contrasena_ni_cuenta_intentos(self):
        response = self.client.put("/api/profile", headers=self.headers(), json={"socialNetworks": "@marta"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(LoginAttempt.query.count(), 0)


if __name__ == "__main__":
    unittest.main()
