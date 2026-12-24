from __future__ import annotations

import importlib
from pathlib import Path

import rss_reader.app as app_module
from rss_reader.storage import Storage

from test_app import FakeFetcher, FakePage, has_text, root


def test_run_launches_flet_with_main(monkeypatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(app_module.ft, "run", lambda handler: calls.append(handler))
    app_module.run()
    assert calls == [app_module.main]


def test_python_m_entrypoint_invokes_run(monkeypatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(app_module.ft, "run", lambda handler: calls.append(handler))
    module = importlib.import_module("rss_reader.__main__")
    assert calls == [app_module.main]
    calls.clear()
    importlib.reload(module)
    assert calls == [app_module.main]


def test_main_builds_default_app_and_mounts(monkeypatch, tmp_path: Path) -> None:
    holder: dict[str, Storage] = {}

    def fake_storage() -> Storage:
        storage = Storage(tmp_path / "default.sqlite")
        holder["storage"] = storage
        return storage

    monkeypatch.setattr(app_module, "build_default_storage", fake_storage)
    monkeypatch.setattr(app_module, "HttpFetcher", lambda: FakeFetcher())
    page = FakePage()
    app_module.main(page)
    try:
        assert page.title == "Leitor RSS"
        assert has_text(root(page), "Modo local (sem servidor)")
        assert page.on_resize is not None
    finally:
        holder["storage"].close()


def test_build_default_storage_uses_env_or_home(monkeypatch, tmp_path: Path) -> None:
    env_db = tmp_path / "custom" / "rss.sqlite"
    monkeypatch.setenv("LEITOR_RSS_DB", str(env_db))
    storage = app_module.build_default_storage()
    try:
        assert env_db.exists()
        assert storage.schema_version() == 2
    finally:
        storage.close()

    home = tmp_path / "home"
    monkeypatch.delenv("LEITOR_RSS_DB", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    storage = app_module.build_default_storage()
    try:
        assert (home / ".leitor_rss" / "rss.sqlite").exists()
    finally:
        storage.close()
