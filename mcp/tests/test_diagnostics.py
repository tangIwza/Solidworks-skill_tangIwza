"""Unit tests for tools/diagnostics.py (no live SOLIDWORKS instance required)."""

from unittest.mock import MagicMock, patch
import math
import pytest

from errors import SWError
from tools.diagnostics import (
    _convert_from_si,
    _convert_to_si,
    _should_skip_save_path,
    _check_model_health,
    _list_assembly_components,
    _set_dimension,
    _check_interferences,
)


def test_unit_conversions():
    assert math.isclose(_convert_to_si(25.0, "mm"), 0.025)
    assert math.isclose(_convert_from_si(0.025, "mm"), 25.0)
    assert math.isclose(_convert_to_si(90.0, "deg"), math.pi / 2)
    assert math.isclose(_convert_from_si(math.pi / 2, "deg"), 90.0)
    assert math.isclose(_convert_to_si(1.0, "in"), 0.0254)
    with pytest.raises(SWError):
        _convert_to_si(10.0, "km")


def test_should_skip_save_path():
    assert _should_skip_save_path(r"C:\SOLIDWORKS Data\browser\Ansi Metric\bolt.SLDPRT")
    assert _should_skip_save_path(r"C:\Users\DELL\AppData\Local\Temp\swx123\part.SLDPRT")
    assert not _should_skip_save_path(r"C:\Projects\swerve\stator_plate.SLDPRT")


def test_check_model_health_reports_errors_and_warnings():
    sub_err = MagicMock()
    sub_err.Name = "Angle2"
    sub_err.GetTypeName2 = "MatePlanarAngleDim"
    sub_err.GetNextSubFeature = None

    def sub_err_code(is_warn_var):
        is_warn_var.value = False
        return 51

    sub_err.GetErrorCode2.side_effect = sub_err_code

    feat1 = MagicMock()
    feat1.Name = "Sketch2"
    feat1.GetTypeName2 = "ProfileFeature"
    feat1.GetFirstSubFeature = None

    def feat1_code(is_warn_var):
        is_warn_var.value = True
        return 51

    feat1.GetErrorCode2.side_effect = feat1_code

    feat2 = MagicMock()
    feat2.Name = "MateGroup1"
    feat2.GetTypeName2 = "MateGroup"
    feat2.GetFirstSubFeature = sub_err
    feat2.GetNextFeature = None
    feat2.GetErrorCode2.return_value = 0

    feat1.GetNextFeature = feat2

    doc = MagicMock()
    doc.FirstFeature = feat1
    doc.GetPathName = r"C:\work\test.SLDASM"
    doc.GetTitle = "test"

    mock_conn = MagicMock()
    mock_conn.get_active_doc.return_value = doc

    with patch("tools.diagnostics.SWConnection.get_instance", return_value=mock_conn):
        res = _check_model_health(None)

    assert res["healthy"] is False
    assert res["error_count"] == 1
    assert res["warning_count"] == 1
    assert res["errors"][0]["feature"] == "MateGroup1/Angle2"
    assert res["warnings"][0]["feature"] == "Sketch2"


def test_list_assembly_components():
    c1 = MagicMock()
    c1.Name2 = "swerve_module-1"
    c1.GetPathName = r"C:\work\swerve_module.SLDASM"
    c1.ReferencedConfiguration = "Default"
    c1.IsFixed = False
    c1.IsSuppressed = False
    c1.Solving = 1

    doc = MagicMock()
    doc.GetType = 2
    doc.GetTitle = "chassis"
    doc.GetComponents.return_value = [c1]

    mock_conn = MagicMock()
    mock_conn.get_active_doc.return_value = doc

    with patch("tools.diagnostics.SWConnection.get_instance", return_value=mock_conn):
        res = _list_assembly_components(True)

    assert res["count"] == 1
    assert res["components"][0]["solving"] == "flexible"
    assert res["components"][0]["is_subassembly"] is True


def test_set_dimension_converts_and_rebuilds():
    dim = MagicMock()
    dim.SystemValue = 0.050

    doc = MagicMock()
    doc.Parameter.return_value = dim
    doc.ForceRebuild3.return_value = True

    mock_conn = MagicMock()
    mock_conn.get_active_doc.return_value = doc

    with patch("tools.diagnostics.SWConnection.get_instance", return_value=mock_conn):
        res = _set_dimension("D1@Boss-Extrude1", 50.0, "mm", None)

    assert math.isclose(dim.SystemValue, 0.050)
    assert res["readback"] == 50.0
    assert res["rebuilt"] is True


def test_check_interferences_converts_volume_to_mm3():
    c_a = MagicMock()
    c_a.Name2 = "gear-1"
    c_b = MagicMock()
    c_b.Name2 = "plate-1"

    itf = MagicMock()
    itf.Components = [c_a, c_b]
    itf.Volume = 1.25e-8  # 12.5 mm^3

    idm = MagicMock()
    idm.GetInterferences = [itf]

    doc = MagicMock()
    doc.GetType = 2
    doc.GetTitle = "assem"
    doc.InterferenceDetectionManager = idm

    mock_conn = MagicMock()
    mock_conn.get_active_doc.return_value = doc

    with patch("tools.diagnostics.SWConnection.get_instance", return_value=mock_conn):
        res = _check_interferences(False, False)

    assert res["interference_count"] == 1
    assert res["interferences"][0]["volume_mm3"] == 12.5
    assert res["interferences"][0]["components"] == ["gear-1", "plate-1"]
    idm.Done.assert_called_once()
