from pathlib import Path

import pytest

from notewell.core import Vault

SAMPLES = Path(__file__).resolve().parent.parent


@pytest.fixture
def vault(tmp_path: Path) -> Vault:
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "alpha.md").write_text(
        "---\ntitle: Alpha\ntags: [one, Two]\n---\n# Alpha\nSee [[Beta]] and [[Gamma|the third]] #inline\n"
        "`[[ignored]]` #notatag\n",
        encoding="utf-8",
    )
    (notes / "beta.md").write_text("# Beta\nBack to [[alpha]]. Searching things quickly.\n", encoding="utf-8")
    (notes / "gamma.md").write_text("No heading here, links to [[Alpha#section]].\n", encoding="utf-8")
    return Vault(tmp_path)


@pytest.fixture
def sample_vault() -> Vault:
    return Vault(SAMPLES)
