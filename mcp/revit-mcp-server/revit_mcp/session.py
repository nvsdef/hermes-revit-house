# -*- coding: UTF-8 -*-
"""
Session Module for Revit MCP
Application-level control that works from the Revit START SCREEN (no document
open): report app state, create a new project from a template, open an
existing model.

Handlers take ``uiapp`` (not ``doc``) so pyRevit Routes runs them in API
context even when there is no active document. Document creation/open must not
run inside a Transaction.
"""

from pyrevit import routes, DB
import json
import os
import logging

logger = logging.getLogger(__name__)

TEMPLATE_ROOT = r"C:\ProgramData\Autodesk\RVT {version}\Templates"


def _payload(request):
    if not request or not request.data:
        return {}
    data = request.data
    return json.loads(data) if isinstance(data, str) else data


def _active_doc(uiapp):
    uidoc = getattr(uiapp, "ActiveUIDocument", None) if uiapp else None
    return getattr(uidoc, "Document", None) if uidoc else None


def _doc_info(doc):
    return {
        "title": doc.Title,
        "path": doc.PathName or "",
        "is_family": bool(doc.IsFamilyDocument),
        "is_modified": bool(doc.IsModified),
    }


def _list_templates(version):
    root = TEMPLATE_ROOT.format(version=version)
    found = []
    if os.path.isdir(root):
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                if name.lower().endswith(".rte"):
                    found.append(os.path.join(dirpath, name))
    return sorted(found)


def resolve_template(app, template_path=None, version=None):
    """Return a usable .rte path.

    Order: explicit path -> Revit's configured default project template ->
    an installed English-Imperial/English default.
    """
    if template_path:
        if not os.path.isfile(template_path):
            raise ValueError("Template not found: {}".format(template_path))
        return template_path
    try:
        configured = app.DefaultProjectTemplate
    except Exception:
        configured = None
    if configured and os.path.isfile(configured):
        return configured
    root = TEMPLATE_ROOT.format(version=version or app.VersionNumber)
    for rel in (r"English-Imperial\default.rte",
                r"English-Imperial\Residential-Default.rte",
                r"English\DefaultUS-Canada.rte",
                r"English\DefaultMetric.rte"):
        candidate = os.path.join(root, rel)
        if os.path.isfile(candidate):
            return candidate
    raise ValueError("No project template found; pass template_path")


def _open_and_activate(uiapp, file_path):
    uidoc = uiapp.OpenAndActivateDocument(file_path)
    return uidoc.Document


def register_session_routes(api):
    """Register application/session routes (usable without an open document)."""

    @api.route("/app_status/", methods=["GET"])
    def app_status(uiapp):
        try:
            app = uiapp.Application
            active = _active_doc(uiapp)
            docs = [_doc_info(d) for d in app.Documents if not d.IsLinked]
            return routes.make_response(data={
                "status": "success",
                "revit_version": app.VersionNumber,
                "revit_build": app.VersionBuild,
                "state": "document_open" if active else "start_screen",
                "active_document": _doc_info(active) if active else None,
                "open_documents": docs,
                "default_template": resolve_template(app),
                "templates": _list_templates(app.VersionNumber),
            })
        except Exception as e:
            logger.error("app_status failed: {}".format(e))
            return routes.make_response(data={"error": str(e)}, status=500)

    @api.route("/new_project/", methods=["POST"])
    def new_project(uiapp, request):
        """Create a project from a template, save it, and make it active.

        Payload: {"file_path": "C:\\\\...\\\\House.rvt" (required),
                  "template_path": optional .rte, "overwrite": true}
        Revit can only activate a document that exists on disk, so the new
        project is saved to file_path first.
        """
        try:
            data = _payload(request)
            file_path = data.get("file_path")
            if not file_path:
                return routes.make_response(
                    data={"error": "file_path (.rvt) is required"}, status=400)
            if not file_path.lower().endswith(".rvt"):
                file_path += ".rvt"
            overwrite = bool(data.get("overwrite", True))
            if os.path.exists(file_path) and not overwrite:
                return routes.make_response(
                    data={"error": "File exists: {}".format(file_path)}, status=400)

            app = uiapp.Application
            template = resolve_template(app, data.get("template_path"))

            parent = os.path.dirname(file_path)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent)

            new_doc = app.NewProjectDocument(template)
            opts = DB.SaveAsOptions()
            opts.OverwriteExistingFile = overwrite
            new_doc.SaveAs(file_path, opts)

            doc = _open_and_activate(uiapp, file_path)
            # Close the background (pre-activation) handle if it is distinct.
            try:
                if not new_doc.Equals(doc) and new_doc.IsValidObject:
                    new_doc.Close(False)
            except Exception:
                pass

            return routes.make_response(data={
                "status": "success",
                "message": "Created and activated {}".format(doc.Title),
                "template": template,
                "document": _doc_info(doc),
            })
        except Exception as e:
            logger.error("new_project failed: {}".format(e))
            return routes.make_response(data={"error": str(e)}, status=500)

    @api.route("/open_document/", methods=["POST"])
    def open_document(uiapp, request):
        """Open an existing .rvt/.rfa and make it the active document.

        Payload: {"file_path": "C:\\\\...\\\\Model.rvt"}
        """
        try:
            data = _payload(request)
            file_path = data.get("file_path")
            if not file_path or not os.path.isfile(file_path):
                return routes.make_response(
                    data={"error": "File not found: {}".format(file_path)}, status=400)
            doc = _open_and_activate(uiapp, file_path)
            return routes.make_response(data={
                "status": "success",
                "message": "Opened {}".format(doc.Title),
                "document": _doc_info(doc),
            })
        except Exception as e:
            logger.error("open_document failed: {}".format(e))
            return routes.make_response(data={"error": str(e)}, status=500)

    logger.info("Session routes registered successfully")
