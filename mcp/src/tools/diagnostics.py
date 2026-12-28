"""Engineering diagnostics, assembly kinematics, dimension editing, and save/rebuild tools."""

from __future__ import annotations

import json
import logging
import math
import os

import pythoncom
import win32com.client
from mcp.server.fastmcp import FastMCP

from errors import SWError, ToolError
from sw_connection import SWConnection

logger = logging.getLogger(__name__)

SW_DOC_PART = 1
SW_DOC_ASSEMBLY = 2
SW_DOC_DRAWING = 3

SOLVING_MAP = {
    0: "rigid",
    1: "flexible",
}

UNIT_FACTORS = {
    "mm": (1e-3, 1e3, "length"),
    "m": (1.0, 1.0, "length"),
    "in": (0.0254, 1.0 / 0.0254, "length"),
    "deg": (math.pi / 180.0, 180.0 / math.pi, "angle"),
    "rad": (1.0, 1.0, "angle"),
}


def _resolve_doc(sw_conn: SWConnection, doc_name: str | None):
    """Return active document or find an open document by title/basename."""
    if doc_name is None:
        return sw_conn.get_active_doc()

    app = sw_conn.get_app()
    docs = app.GetDocuments
    if not docs:
        raise SWError(f"Document not found: {doc_name}")

    target_lower = doc_name.lower()
    for d in docs:
        title = d.GetTitle or ""
        path_name = d.GetPathName or ""
        basename = os.path.basename(path_name) if path_name else ""
        if title.lower() == target_lower or basename.lower() == target_lower:
            return d

    raise SWError(f"Document not found: {doc_name}")


def _should_skip_save_path(path: str) -> bool:
    """Skip read-only Toolbox library parts and temporary STEP import files."""
    low = path.lower()
    return ("solidworks data" in low) or ("\\temp\\" in low) or ("/temp/" in low)


def _convert_to_si(value: float, unit: str) -> float:
    key = unit.strip().lower()
    if key not in UNIT_FACTORS:
        raise SWError(f"Unsupported unit '{unit}'. Supported: {sorted(UNIT_FACTORS)}")
    to_si, _, _ = UNIT_FACTORS[key]
    return float(value) * to_si


def _convert_from_si(value_si: float, unit: str) -> float:
    key = unit.strip().lower()
    if key not in UNIT_FACTORS:
        raise SWError(f"Unsupported unit '{unit}'. Supported: {sorted(UNIT_FACTORS)}")
    _, from_si, _ = UNIT_FACTORS[key]
    return float(value_si) * from_si


def register_tools(mcp: FastMCP, sw: SWConnection) -> None:

    @mcp.tool()
    async def check_model_health(doc_name: str | None = None) -> str:
        """Audit all features and subfeatures (including MateGroup mates) for errors and warnings.
        doc_name: Optional open document title or filename; defaults to active document.
        Returns error_count, warning_count, errors, and warnings."""
        try:
            result = await sw.execute(_check_model_health, doc_name)
            return json.dumps(result, ensure_ascii=False)
        except SWError as e:
            raise ToolError(f"check_model_health failed: {e}")

    @mcp.tool()
    async def check_interferences(
        treat_coincidence_as_interference: bool = False,
        include_multibody: bool = False,
    ) -> str:
        """Run InterferenceDetectionManager on the active assembly.
        Returns interfering component pairs and exact overlap volume in mm^3."""
        try:
            result = await sw.execute(
                _check_interferences,
                treat_coincidence_as_interference,
                include_multibody,
            )
            return json.dumps(result, ensure_ascii=False)
        except SWError as e:
            raise ToolError(f"check_interferences failed: {e}")

    @mcp.tool()
    async def list_assembly_components(top_level_only: bool = True) -> str:
        """List components in the active assembly with path, configuration, fixed/suppressed state,
        and subassembly solving mode (rigid vs flexible)."""
        try:
            result = await sw.execute(_list_assembly_components, top_level_only)
            return json.dumps(result, ensure_ascii=False)
        except SWError as e:
            raise ToolError(f"list_assembly_components failed: {e}")

    @mcp.tool()
    async def set_subassembly_flexible(
        component_name: str,
        flexible: bool = True,
    ) -> str:
        """Switch a top-level subassembly instance between Flexible (solving=1) and Rigid (solving=0),
        then rebuild so mechanisms/wheels articulate inside the parent assembly."""
        try:
            result = await sw.execute(_set_subassembly_flexible, component_name, flexible)
            return json.dumps(result, ensure_ascii=False)
        except SWError as e:
            raise ToolError(f"set_subassembly_flexible failed: {e}")

    @mcp.tool()
    async def get_dimensions(doc_name: str | None = None) -> str:
        """Read display dimensions from the active or specified document (mm for lengths, deg for angles)."""
        try:
            result = await sw.execute(_get_dimensions, doc_name)
            return json.dumps(result, ensure_ascii=False)
        except SWError as e:
            raise ToolError(f"get_dimensions failed: {e}")

    @mcp.tool()
    async def set_dimension(
        dimension_name: str,
        value: float,
        unit: str = "mm",
        doc_name: str | None = None,
    ) -> str:
        """Set a named dimension (e.g. 'D1@Boss-Extrude1'), force-rebuild, and return verified readback.
        unit: 'mm', 'm', 'in', 'deg', or 'rad'."""
        try:
            result = await sw.execute(_set_dimension, dimension_name, value, unit, doc_name)
            return json.dumps(result, ensure_ascii=False)
        except SWError as e:
            raise ToolError(f"set_dimension failed: {e}")

    @mcp.tool()
    async def rebuild_document(
        force: bool = True,
        doc_name: str | None = None,
    ) -> str:
        """Rebuild the active or specified document (ForceRebuild3 when force=True, else EditRebuild3)."""
        try:
            result = await sw.execute(_rebuild_document, force, doc_name)
            return json.dumps(result, ensure_ascii=False)
        except SWError as e:
            raise ToolError(f"rebuild_document failed: {e}")

    @mcp.tool()
    async def save_document(
        doc_name: str | None = None,
        save_all: bool = False,
    ) -> str:
        """Save the active/named document, or save all modified non-Toolbox open documents (parts before assemblies)."""
        try:
            result = await sw.execute(_save_document, doc_name, save_all)
            return json.dumps(result, ensure_ascii=False)
        except SWError as e:
            raise ToolError(f"save_document failed: {e}")


def _check_model_health(doc_name: str | None) -> dict:
    sw_conn = SWConnection.get_instance()
    doc = _resolve_doc(sw_conn, doc_name)

    errors: list[dict] = []
    warnings: list[dict] = []

    feat = doc.FirstFeature
    while feat is not None:
        try:
            is_warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
            code = feat.GetErrorCode2(is_warn)
            if code != 0:
                entry = {
                    "feature": feat.Name,
                    "type": feat.GetTypeName2,
                    "code": int(code),
                }
                if is_warn.value:
                    warnings.append(entry)
                else:
                    errors.append(entry)

            sub = feat.GetFirstSubFeature
            while sub is not None:
                is_warn2 = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
                code2 = sub.GetErrorCode2(is_warn2)
                if code2 != 0:
                    entry2 = {
                        "feature": f"{feat.Name}/{sub.Name}",
                        "type": sub.GetTypeName2,
                        "code": int(code2),
                    }
                    if is_warn2.value:
                        warnings.append(entry2)
                    else:
                        errors.append(entry2)
                sub = sub.GetNextSubFeature
        except Exception as e:
            logger.warning("Health check traversal error on %s: %s", getattr(feat, "Name", "?"), e)
        feat = feat.GetNextFeature

    path_name = doc.GetPathName or ""
    return {
        "doc_name": os.path.basename(path_name) if path_name else doc.GetTitle,
        "healthy": len(errors) == 0 and len(warnings) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _check_interferences(
    treat_coincidence_as_interference: bool,
    include_multibody: bool,
) -> dict:
    sw_conn = SWConnection.get_instance()
    doc = sw_conn.get_active_doc()
    if doc.GetType != SW_DOC_ASSEMBLY:
        raise SWError("Active document is not an assembly.")

    idm = doc.InterferenceDetectionManager
    if idm is None:
        raise SWError("Unable to obtain InterferenceDetectionManager.")

    idm.TreatCoincidenceAsInterference = bool(treat_coincidence_as_interference)
    idm.TreatSubAssembliesAsComponents = False
    idm.IncludeMultibodyPartInterferences = bool(include_multibody)
    idm.IgnoreHiddenBodies = True

    interferences = []
    try:
        raw = idm.GetInterferences
        if raw:
            for itf in raw:
                comps = [c.Name2 for c in (itf.Components or [])]
                vol_mm3 = round(float(itf.Volume) * 1e9, 4)
                interferences.append({
                    "volume_mm3": vol_mm3,
                    "components": comps,
                })
    finally:
        idm.Done()

    interferences.sort(key=lambda x: x["volume_mm3"], reverse=True)
    return {
        "assembly": doc.GetTitle,
        "interference_count": len(interferences),
        "interferences": interferences,
    }


def _list_assembly_components(top_level_only: bool) -> dict:
    sw_conn = SWConnection.get_instance()
    doc = sw_conn.get_active_doc()
    if doc.GetType != SW_DOC_ASSEMBLY:
        raise SWError("Active document is not an assembly.")

    comps = doc.GetComponents(bool(top_level_only)) or []
    items = []
    for c in comps:
        path = c.GetPathName or ""
        solving_val = int(c.Solving)
        items.append({
            "name": c.Name2,
            "path": path,
            "configuration": c.ReferencedConfiguration or "",
            "is_fixed": bool(c.IsFixed),
            "is_suppressed": bool(c.IsSuppressed),
            "is_subassembly": path.lower().endswith(".sldasm"),
            "solving": SOLVING_MAP.get(solving_val, f"unknown({solving_val})"),
        })

    return {
        "assembly": doc.GetTitle,
        "top_level_only": bool(top_level_only),
        "count": len(items),
        "components": items,
    }


def _set_subassembly_flexible(component_name: str, flexible: bool) -> dict:
    sw_conn = SWConnection.get_instance()
    doc = sw_conn.get_active_doc()
    if doc.GetType != SW_DOC_ASSEMBLY:
        raise SWError("Active document is not an assembly.")

    target = None
    for c in (doc.GetComponents(True) or []):
        if c.Name2 == component_name:
            target = c
            break
    if target is None:
        raise SWError(f"Top-level component not found: {component_name}")

    solving = 1 if flexible else 0
    sd = doc.SelectionManager.CreateSelectData
    doc.ClearSelection2(True)
    target.Select4(False, sd, False)
    ok = bool(
        doc.CompConfigProperties5(
            2,  # swComponentFullyResolved
            solving,
            True,
            True,
            target.ReferencedConfiguration,
            False,
            False,
        )
    )
    doc.ClearSelection2(True)
    doc.ForceRebuild3(False)

    actual_solving = int(target.Solving)
    return {
        "component": component_name,
        "ok": ok,
        "solving": SOLVING_MAP.get(actual_solving, f"unknown({actual_solving})"),
    }


def _get_dimensions(doc_name: str | None) -> dict:
    sw_conn = SWConnection.get_instance()
    doc = _resolve_doc(sw_conn, doc_name)

    dims: list[dict] = []
    seen: set[str] = set()

    def _collect_from_feature(f) -> None:
        dd = f.GetFirstDisplayDimension
        while dd is not None:
            try:
                dim = dd.GetDimension2(0)
                if dim is not None:
                    full_name = dim.FullName
                    if full_name not in seen:
                        seen.add(full_name)
                        # Dimension.GetType: 1=angular, 2=linear (most others linear)
                        dim_type = int(dim.GetType)
                        raw_si = float(dim.GetSystemValue2(""))
                        if dim_type == 1:
                            val = round(math.degrees(raw_si), 4)
                            unit = "deg"
                        else:
                            val = round(raw_si * 1000.0, 4)
                            unit = "mm"
                        dims.append({
                            "name": full_name,
                            "value": val,
                            "unit": unit,
                            "driven": bool(dim.DrivenState == 2),
                        })
            except Exception as e:
                logger.debug("Skipping dimension on %s: %s", getattr(f, "Name", "?"), e)
            dd = f.GetNextDisplayDimension(dd)

    feat = doc.FirstFeature
    while feat is not None:
        _collect_from_feature(feat)
        sub = feat.GetFirstSubFeature
        while sub is not None:
            _collect_from_feature(sub)
            sub = sub.GetNextSubFeature
        feat = feat.GetNextFeature

    path_name = doc.GetPathName or ""
    return {
        "doc_name": os.path.basename(path_name) if path_name else doc.GetTitle,
        "count": len(dims),
        "dimensions": dims,
    }


def _set_dimension(
    dimension_name: str,
    value: float,
    unit: str,
    doc_name: str | None,
) -> dict:
    sw_conn = SWConnection.get_instance()
    doc = _resolve_doc(sw_conn, doc_name)

    dim = doc.Parameter(dimension_name)
    if dim is None:
        raise SWError(f"Dimension not found: {dimension_name}")

    si_val = _convert_to_si(value, unit)
    dim.SystemValue = si_val
    rebuilt = bool(doc.ForceRebuild3(False))
    readback_si = float(dim.SystemValue)
    readback = round(_convert_from_si(readback_si, unit), 4)

    return {
        "dimension": dimension_name,
        "requested": value,
        "readback": readback,
        "unit": unit,
        "rebuilt": rebuilt,
    }


def _rebuild_document(force: bool, doc_name: str | None) -> dict:
    sw_conn = SWConnection.get_instance()
    doc = _resolve_doc(sw_conn, doc_name)

    if force:
        ok = bool(doc.ForceRebuild3(False))
    else:
        ok = bool(doc.EditRebuild3())

    return {
        "doc_name": doc.GetTitle,
        "force": bool(force),
        "rebuilt": ok,
    }


def _save_document(doc_name: str | None, save_all: bool) -> dict:
    sw_conn = SWConnection.get_instance()
    err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)

    if save_all:
        app = sw_conn.get_app()
        docs = list(app.GetDocuments or [])
        # Save parts (1) before assemblies (2) before drawings (3)
        docs.sort(key=lambda d: int(d.GetType))
        saved = []
        skipped_unsaved = []
        for d in docs:
            path = d.GetPathName or ""
            if not path:
                skipped_unsaved.append(d.GetTitle)
                continue
            if _should_skip_save_path(path):
                continue
            if d.GetSaveFlag:
                d.Save3(1, err, warn)
                saved.append({
                    "file_name": os.path.basename(path),
                    "error": int(err.value),
                    "warning": int(warn.value),
                })
        return {
            "mode": "save_all",
            "saved_count": len(saved),
            "saved": saved,
            "skipped_unsaved_new_docs": skipped_unsaved,
        }

    doc = _resolve_doc(sw_conn, doc_name)
    path = doc.GetPathName or ""
    if not path:
        raise SWError(f"Document '{doc.GetTitle}' has no file path yet; save it with a path first.")
    doc.Save3(1, err, warn)
    return {
        "mode": "single",
        "file_name": os.path.basename(path),
        "file_path": path,
        "error": int(err.value),
        "warning": int(warn.value),
    }
