"""La página de la web se pone al día sola, pero nunca le quita nada a quien está trabajando.

El comportamiento vive en ``web/static/domux.js``. Aquí se revisa que el script tenga las protecciones:
no recarga si la persona escribe o tiene una ventana abierta, no toca las páginas con formularios para
editar y, cuando no puede recargar, solo avisa.
"""

import shutil
import subprocess
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "web" / "static"


class WebAutoUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = (STATIC / "domux.js").read_text(encoding="utf-8")

    def test_it_asks_the_server_once_a_minute_and_only_on_pages_with_a_menu(self):
        self.assertIn("var EVERY_MS = 60000;", self.script)
        self.assertIn('document.querySelector(".sidebar")', self.script)

    def test_it_never_reloads_while_the_person_is_busy(self):
        self.assertIn("personIsBusy()", self.script)
        for protection in ("dialog[open]", "defaultValue", "getSelection", "aria-expanded=true", "isContentEditable"):
            self.assertIn(protection, self.script)
        self.assertIn("showNotice();", self.script)
        self.assertIn("Hay cambios nuevos en esta página.", self.script)

    def test_pages_with_editing_forms_are_left_alone(self):
        self.assertIn("hasEditingForm()", self.script)
        self.assertIn('method === "post"', self.script)

    def test_a_flash_message_or_a_hidden_token_is_not_a_change(self):
        self.assertIn(".notice-flash", self.script)
        self.assertIn("input[type=hidden]", self.script)

    @unittest.skipUnless(shutil.which("node"), "Hace falta Node para revisar la sintaxis del script")
    def test_the_script_is_valid_javascript(self):
        result = subprocess.run(["node", "--check", str(STATIC / "domux.js")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
