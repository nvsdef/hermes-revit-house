# -*- coding: utf-8 -*-
"""Session tools: control Revit from the start screen (no document needed)."""

from .utils import Context, format_response


def register_session_tools(mcp, revit_get, revit_post, revit_image=None):
    """Register get_revit_app_status, new_revit_project, open_revit_document."""
    _ = revit_image

    @mcp.tool()
    async def get_revit_app_status(ctx: Context = None) -> str:
        """Report Revit's application state; works from the start screen.

        Returns the Revit version, whether a document is active
        (state = 'start_screen' or 'document_open'), the open documents, the
        default project template, and every installed .rte template. Call this
        first when Revit may have no project open (get_revit_status needs one).
        """
        return format_response(await revit_get("/app_status/", ctx, timeout=20.0))

    @mcp.tool()
    async def new_revit_project(
        file_path: str,
        template_path: str | None = None,
        overwrite: bool = True,
        ctx: Context = None,
    ) -> str:
        """Create a new Revit project from a template and make it the active document.

        Works from the start screen. The project is saved to file_path first
        (Revit can only activate a document on disk), then opened in the UI so
        every other tool operates on it.

        Args:
            file_path: Full .rvt path for the new project, e.g.
                "C:\\Users\\me\\RevitModels\\House.rvt".
            template_path: Optional .rte template. Defaults to Revit's
                configured default project template, then an installed
                English-Imperial/English default. List options with
                get_revit_app_status.
            overwrite: Overwrite an existing file at file_path (default True).
        """
        data = {"file_path": file_path, "template_path": template_path,
                "overwrite": overwrite}
        return format_response(await revit_post("/new_project/", data, ctx, timeout=180.0))

    @mcp.tool()
    async def open_revit_document(file_path: str, ctx: Context = None) -> str:
        """Open an existing .rvt (or .rfa) and make it the active document.

        Works from the start screen.

        Args:
            file_path: Full path of the file to open.
        """
        return format_response(
            await revit_post("/open_document/", {"file_path": file_path}, ctx, timeout=180.0))
