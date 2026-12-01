import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .market import MarketError, timestamp
from .series import MANIFEST


DEFAULT_REPO = "Tawfik-Metwally/crypto-radar-ai"
ARTIFACTS = {"radar": ("radar.yml", "relatorios-crypto-radar", ("radar.json", "radar.md", MANIFEST)),
             "pulso": ("pulso.yml", "pulso-crypto-radar", ("pulso.json",))}


def gh(*arguments):
    try:
        return subprocess.run(["gh", *arguments], capture_output=True, text=True, encoding="utf-8",
                              timeout=25, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MarketError("O GitHub CLI precisa estar disponível e conectado com acesso de leitura.") from error


def latest_report(repository, kind, directory, now, max_age):
    # Consulta a linha do tempo do workflow. Execuções ainda abertas jamais substituem o último artefato verificável.
    workflow, artifact, files = ARTIFACTS[kind]
    listing = gh("run", "list", "--repo", repository, "--workflow", workflow,
                 "--status", "completed", "--limit", "8", "--json", "databaseId,url,event,headSha")
    if listing.returncode:
        raise MarketError("Não foi possível listar execuções do GitHub. Verifique a conexão e a leitura de Actions.")
    for run in json.loads(listing.stdout):
        with tempfile.TemporaryDirectory() as staging:
            outcome = gh("run", "download", str(run["databaseId"]), "--repo", repository,
                         "--name", artifact, "--dir", staging)
            root = Path(staging)
            if outcome.returncode or not all((root / name).is_file() for name in files):
                continue
            report = json.loads((root / files[0]).read_text(encoding="utf-8"))
            stamp = report["referencia_utc"]
            if kind == "radar":
                manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
                if manifest["referencia_utc"] != stamp:
                    continue
            age = now - timestamp(stamp)
            coverage = report["cobertura"]
            current = 0 <= age <= max_age * 60
            state = "ATRASADO" if not current else "PARCIAL" if coverage["atualizados"] < coverage["esperados"] else "ATUALIZADO"
            directory.mkdir(parents=True, exist_ok=True)
            for name in files:
                shutil.copyfile(root / name, directory / name)
            return {"estado": state, "referencia_utc": stamp, "idade_segundos": age, "cobertura": coverage,
                    "url": run["url"], "evento": run["event"], "commit": run["headSha"],
                    "arquivos": [str(directory / name) for name in files],
                    "series": report.get("series_historicas", {}).get("estado")}
    raise MarketError(f"Nenhum artefato {artifact} completo e disponível entre as execuções recentes.")
