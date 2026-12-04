"""AX-R3-005: one data store for the server, revalidation and legacy replay."""
import importlib.util
from pathlib import Path

import pytest

from algoxray import paths
from algoxray.v4_preparation_compatibility import require_certificate

TOOL = Path(__file__).resolve().parents[2] / "tools/revalidate_published_suites.py"
ENV = ("ALGOXRAY_DATA_ROOT", "ALGOXRAY_V4_PACKAGE_STORE", "ALGOXRAY_V4_PREPARATION_STORE", "ALGOXRAY_V4_REPAIR_STORE")


@pytest.fixture
def clean_env(monkeypatch):
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_default_stores_live_in_results_with_one_preparation_name(clean_env):
    assert paths.package_store() == paths.ROOT / "results" / "v4-packages"
    assert paths.preparation_store() == paths.ROOT / "results" / "v4-packages-preparation"
    assert paths.repair_store() == paths.ROOT / "results" / "v4-packages-repairs"


def test_data_root_moves_every_store_outside_the_checkout(clean_env, tmp_path):
    clean_env.setenv("ALGOXRAY_DATA_ROOT", str(tmp_path))
    assert paths.package_store() == tmp_path / "v4-packages"
    assert paths.preparation_store() == tmp_path / "v4-packages-preparation"
    assert paths.repair_store() == tmp_path / "v4-packages-repairs"


def test_explicit_store_variables_still_win(clean_env, tmp_path):
    clean_env.setenv("ALGOXRAY_DATA_ROOT", str(tmp_path / "data"))
    clean_env.setenv("ALGOXRAY_V4_PREPARATION_STORE", str(tmp_path / "prep"))
    assert paths.preparation_store() == tmp_path / "prep"
    clean_env.setenv("ALGOXRAY_V4_PACKAGE_STORE", str(tmp_path / "pk"))
    clean_env.delenv("ALGOXRAY_V4_PREPARATION_STORE")
    assert paths.preparation_store() == tmp_path / "pk-preparation"


def test_legacy_replay_reads_certificates_without_an_environment_variable(clean_env, tmp_path):
    # Before AX-R3-005 this raised "requires a configured revalidation store"
    # whenever ALGOXRAY_V4_PREPARATION_STORE was unset, so every published
    # suite became unusable after an engine change on start.bat and Dokploy.
    clean_env.setenv("ALGOXRAY_DATA_ROOT", str(tmp_path))
    with pytest.raises(ValueError, match="needs current-oracle revalidation"):
        require_certificate({}, {"engine_revision": "old", "tests": []}, "sha256:" + "0" * 64)


def test_revalidation_tool_uses_the_server_stores(clean_env, tmp_path):
    spec = importlib.util.spec_from_file_location("revalidate_tool", TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert tool.stores(tmp_path) == (tmp_path / "v4-packages", tmp_path / "v4-packages-preparation")
