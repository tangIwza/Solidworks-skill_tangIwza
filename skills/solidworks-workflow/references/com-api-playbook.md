# SOLIDWORKS 2024 Python COM API Playbook

Battle-tested `win32com.client` patterns and gotchas verified on SOLIDWORKS 2024 (64-bit Windows, Python 3.10–3.11).

## 1. Connecting & Mandatory `VARIANT` Wrappers

```python
import pythoncom
import win32com.client

sw = win32com.client.Dispatch("SldWorks.Application")

# Mandatory COM wrappers (passing raw Python None or ints fails with Type Mismatch)
NULL_DISP = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
is_warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
```

- `SelectByID2`: 8th argument (`Callout`) **must** be `NULL_DISP`.
- `SaveAs3`: 4th & 5th arguments (`ExportData`, `AdvancedSaveAsOptions`) **must** be `NULL_DISP`.
- `GetErrorCode2`: argument **must** be `VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)`.
- `AddMate5`: last argument (`ErrorStatus`) **must** be `VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)`.

## 2. Property vs. Method Cheat Sheet (`win32com` Late-Binding)

In late-binding `win32com`, calling a property with `()` raises `TypeError` or `Member not found`, while omitting `()` on a method returns a bound method object.

| Object | Properties (NO `()`) | Methods (USE `()`) |
|---|---|---|
| `ISldWorks` | `ActiveDoc`, `GetDocuments` | `OpenDoc6(...)`, `ActivateDoc3(...)`, `CloseDoc(...)`, `CloseAllDocuments(...)`, `ExitApp()` |
| `IModelDoc2` | `FirstFeature`, `GetTitle`, `GetPathName`, `GetType`, `GetSaveFlag`, `Extension`, `SketchManager`, `FeatureManager`, `SelectionManager` | `ForceRebuild3(False)`, `Save3(1, err, warn)`, `ClearSelection2(True)`, `EditSketch()`, `EditDelete()`, `GetBodies2(0, False)`, `GetComponents(top_only)`, `CompConfigProperties5(...)`, `AddMate5(...)`, `ShowNamedView2(...)`, `ViewZoomtofit2()`, `SaveBMP(...)` |
| `IFeature` | `Name`, `GetTypeName2`, `GetNextFeature`, `GetFirstSubFeature`, `GetNextSubFeature`, `GetSpecificFeature2`, `IsSuppressed` | `GetErrorCode2(is_warn)` |
| `IComponent2` | `Name2`, `GetPathName`, `Solving`, `IsFixed`, `ReferencedConfiguration`, `Transform2`, `GetChildren` | `GetBodies2(0)`, `GetBox(False, False)`, `Select4(append, sd, False)` |
| `IBody2` | — | `GetFirstFace()`, `GetEdges()`, `GetBodyBox()` |
| `IFace2` | `GetNextFace`, `GetSurface`, `GetArea`, `GetBox` | `Select4(append, sd)` |
| `IEdge` | `GetCurve`, `GetStartVertex`, `GetEndVertex` | `Select4(append, sd)` |
| `IVertex` | `GetPoint` | — |
| `ISurface` | `IsPlane`, `IsCylinder`, `IsCone`, `PlaneParams`, `CylinderParams`, `ConeParams` | — |
| `ISketch` | `GetSketchSegments`, `ModelToSketchTransform`, `RelationManager` | — |
| `IMate2` | `Type`, `GetMateEntityCount` (note: may be property or method depending on early/late binding — wrap safely) | `MateEntity(i)` |

> **Important:** After calling `doc.ForceRebuild3(False)`, previously fetched `IFace2`/`IEdge` COM pointers become disconnected. Always re-fetch faces/edges after a rebuild.

## 3. Exact `ModelToSketchTransform` Mapping

`MathTransform.ArrayData` is **column-major** (`[R00, R10, R20, R01, R11, R21, R02, R12, R22, tx, ty, tz, scale, ...]`).
To project a 3D model point `(x_m, y_m, z_m)` (in meters) onto the active sketch plane:

```python
m2s = sk.ModelToSketchTransform.ArrayData
sx = m2s[0] * x_m + m2s[3] * y_m + m2s[6] * z_m + m2s[9]
sy = m2s[1] * x_m + m2s[4] * y_m + m2s[7] * z_m + m2s[10]
```

Always verify created cylindrical holes after `ForceRebuild3(False)` by reading `Face2.GetSurface.CylinderParams` and confirming alignment error `< 0.01 mm`.

## 4. Flexible Subassembly Toggle (`CompConfigProperties5`)

```python
sd = doc.SelectionManager.CreateSelectData
doc.ClearSelection2(True)
comp.Select4(False, sd, False)
# (Suppression=2 Resolved, Solving=1 Flexible / 0 Rigid, Visible=True,
#  UseNamedRefConfig=True, RefConfigName, ExcludeFromBOM=False, IsEnvelope=False)
ok = doc.CompConfigProperties5(2, 1, True, True, comp.ReferencedConfiguration, False, False)
```

## 5. Full Feature + Mate Health Check

```python
def audit_errors(doc):
    errors, warnings = [], []
    feat = doc.FirstFeature
    while feat:
        iw = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
        code = feat.GetErrorCode2(iw)
        if code != 0:
            (warnings if iw.value else errors).append((feat.Name, feat.GetTypeName2, code))
        sub = feat.GetFirstSubFeature
        while sub:
            iw2 = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
            code2 = sub.GetErrorCode2(iw2)
            if code2 != 0:
                (warnings if iw2.value else errors).append((f"{feat.Name}/{sub.Name}", sub.GetTypeName2, code2))
            sub = sub.GetNextSubFeature
        feat = feat.GetNextFeature
    return errors, warnings
```

## 6. Interference Detection (Assemblies)

```python
idm = doc.InterferenceDetectionManager
idm.TreatCoincidenceAsInterference = False
idm.TreatSubAssembliesAsComponents = False
idm.IgnoreHiddenBodies = True
itfs = idm.GetInterferences
results = [
    (round(itf.Volume * 1e9, 3), [c.Name2 for c in itf.Components])
    for itf in (itfs or [])
]
idm.Done()
```
