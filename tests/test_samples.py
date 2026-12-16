"""Regression on real specs from samples/ (not in git: client data).
Conversion only, no image descriptions (LLM).

The first run writes a <name>.expected.md snapshot next to the docx, later runs compare to it.
Update snapshots after an intended conversion change: UPDATE_SNAPSHOTS=1 pytest.
"""

import os
from pathlib import Path

import pytest

from tests.conftest import requires_pandoc
from tests.test_convert import post

SAMPLES = Path(__file__).parent.parent / "samples"
DOCS = sorted(SAMPLES.glob("*/*.docx"))


@requires_pandoc
@pytest.mark.skipif(not DOCS, reason="no samples/*/*.docx")
@pytest.mark.parametrize("doc", DOCS, ids=lambda p: f"{p.parent.name}/{p.name[:30]}")
def test_sample(client, doc):
    r = post(client, doc.read_bytes(), name=doc.name, describe_images="false")
    assert r.status_code == 200, r.text
    md = r.json()["markdown"]
    assert md.strip()

    snap = doc.with_suffix(".expected.md")
    if os.environ.get("UPDATE_SNAPSHOTS") or not snap.exists():
        snap.write_text(md)
        return
    assert md == snap.read_text(), f"md changed, compare with {snap}"
