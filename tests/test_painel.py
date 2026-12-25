import shutil
import subprocess
import unittest
from pathlib import Path

PAINEL = Path(__file__).resolve().parents[1] / "painel"


class PainelTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js ausente")
    def test_calculos_do_painel(self):
        result = subprocess.run(["node", "--test", "testes.js"], cwd=PAINEL, capture_output=True, text=True,
                                encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dados_locais_ficam_fora_do_repositorio(self):
        ignored = (PAINEL / ".gitignore").read_text(encoding="utf-8").split()
        self.assertEqual(ignored, ["dados/", "diario/", "leituras.js"])


if __name__ == "__main__":
    unittest.main()
