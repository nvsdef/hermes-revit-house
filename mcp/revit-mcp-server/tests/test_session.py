# -*- coding: utf-8 -*-
"""Offline tests for start-screen session control (revit_mcp/session.py)."""

import importlib
import inspect
import json
import sys
import types

import pytest


def _load_session(monkeypatch):
    fake_routes = types.SimpleNamespace(
        make_response=lambda data=None, status=200: {"data": data, "status": status})
    fake_pyrevit = types.ModuleType("pyrevit")
    fake_pyrevit.routes = fake_routes
    fake_pyrevit.DB = types.SimpleNamespace(SaveAsOptions=lambda: types.SimpleNamespace())
    monkeypatch.setitem(sys.modules, "pyrevit", fake_pyrevit)
    monkeypatch.delitem(sys.modules, "revit_mcp.session", raising=False)
    session = importlib.import_module("revit_mcp.session")
    registered = {}

    class FakeAPI:
        def route(self, path, methods=None):
            def deco(fn):
                registered[path] = fn
                return fn
            return deco

    session.register_session_routes(FakeAPI())
    return session, registered


class FakeDoc(object):
    def __init__(self, title, path=""):
        self.Title, self.PathName = title, path
        self.IsFamilyDocument = self.IsModified = self.IsLinked = False
        self.IsValidObject = True
        self.saved_as = None

    def SaveAs(self, path, _opts):
        self.saved_as = path

    def Equals(self, other):
        return self is other

    def Close(self, _save):
        pass


def _uiapp(tmp_path, active=None):
    template = tmp_path / "default.rte"
    template.write_text("x")
    app = types.SimpleNamespace(
        VersionNumber="2027", VersionBuild="b", DefaultProjectTemplate=str(template),
        Documents=[active] if active else [])
    opened = {}

    def new_project(tpl):
        opened["template"] = tpl
        return FakeDoc("Project1")

    app.NewProjectDocument = new_project

    def open_activate(path):
        opened["activated"] = path
        return types.SimpleNamespace(Document=FakeDoc("House", path))

    uiapp = types.SimpleNamespace(
        Application=app,
        ActiveUIDocument=types.SimpleNamespace(Document=active) if active else None,
        OpenAndActivateDocument=open_activate)
    return uiapp, opened, str(template)


def test_routes_request_uiapp_so_they_run_without_a_document(monkeypatch):
    # pyRevit only runs a handler in API context if it takes uiapp/uidoc/doc;
    # these must take uiapp (doc would be None at the start screen).
    _, routes = _load_session(monkeypatch)
    assert set(routes) == {"/app_status/", "/new_project/", "/open_document/"}
    for fn in routes.values():
        args = inspect.getfullargspec(fn).args
        assert "uiapp" in args and "doc" not in args


def test_app_status_reports_start_screen(monkeypatch, tmp_path):
    _, routes = _load_session(monkeypatch)
    uiapp, _, template = _uiapp(tmp_path)
    resp = routes["/app_status/"](uiapp)
    assert resp["status"] == 200
    assert resp["data"]["state"] == "start_screen"
    assert resp["data"]["active_document"] is None
    assert resp["data"]["default_template"] == template


def test_new_project_saves_then_activates(monkeypatch, tmp_path):
    _, routes = _load_session(monkeypatch)
    uiapp, opened, template = _uiapp(tmp_path)
    target = str(tmp_path / "out" / "House")
    req = types.SimpleNamespace(data=json.dumps({"file_path": target}))
    resp = routes["/new_project/"](uiapp, req)
    assert resp["status"] == 200, resp
    assert opened["template"] == template
    assert opened["activated"] == target + ".rvt"
    assert resp["data"]["document"]["title"] == "House"


def test_new_project_requires_file_path(monkeypatch, tmp_path):
    _, routes = _load_session(monkeypatch)
    uiapp, _, _ = _uiapp(tmp_path)
    resp = routes["/new_project/"](uiapp, types.SimpleNamespace(data="{}"))
    assert resp["status"] == 400


def test_missing_template_is_an_error(monkeypatch, tmp_path):
    session, _ = _load_session(monkeypatch)
    app = types.SimpleNamespace(DefaultProjectTemplate=None, VersionNumber="2027")
    with pytest.raises(ValueError):
        session.resolve_template(app, str(tmp_path / "nope.rte"))
