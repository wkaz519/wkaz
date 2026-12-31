"""The probe's own logic, and its iOS code against a stand-in for rubicon-objc
(the real one needs an Apple system). The stand-in checks argument counts and
that nothing is sent to an object that doesn't have the method."""

import importlib.util
import json
import sys
import types
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


layout = load("probe_layout", ROOT / "probe/layout.py")
native = load("probe_native", ROOT / "probe/native.py")
build = load("duo_build", ROOT / "tools/build.py")


@pytest.mark.parametrize(
    "size, insets, name, column",
    [
        ((375, 667), (0, 0), "pocket", None),
        ((667, 375), (0, 0), "strip", None),
        ((466, 678), (0, 84), "pocket", "right"),
        ((678, 466), (0, 84), "strip", "right"),
        ((951, 669), (0, 84), "book", "right"),
        ((669, 951), (0, 0), "tall", None),
        ((475, 669), (84, 0), "pocket", "left"),
        ((475, 669), (0, 84), "pocket", "right"),
        # the edges of the rules
        ((820, 500), (0, 0), "book", None),
        ((819, 500), (0, 0), "tall", None),
        ((600, 499), (0, 0), "strip", None),
        ((599, 500), (59, 0), "pocket", None),
    ],
)
def test_layout(size, insets, name, column):
    assert layout.choose(*size, *insets) == layout.Layout(name, column)


@pytest.mark.parametrize(
    "encoding, kind",
    [
        ("@24@0:8q16", "integer"),
        ('@"NSArray"24@0:8Q16', "integer"),
        ("@24@0:8@16", "object"),
        ("@16@0:8", None),
        ("v24@0:8q16", None),
        ("@32@0:8q16@24", None),
        ("@48@0:8{CGRect={CGPoint=dd}{CGSize=dd}}16", None),
    ],
)
def test_argument_kind(encoding, kind):
    assert native.argument_kind(encoding) == kind


class Obj:
    def __init__(self, **methods):
        self.methods = {k.replace("_", ":"): v for k, v in methods.items()}


def rect(x, y, w, h):
    return NS(origin=NS(x=x, y=y), size=NS(width=w, height=h))


def edges(top, left, bottom, right):
    return NS(top=top, left=left, bottom=bottom, right=right)


def array(*items):
    return Obj(count=len(items), objectAtIndex_=lambda i: items[i])


@pytest.fixture
def ios(monkeypatch):
    """An open Duo with iOS 27.1. ios.method is how UIView spells the call."""
    state = NS(method=("reservedRegionsOfKind:", "@24@0:8q16"), seen=[])

    def regions(kind):
        state.seen.append(kind)
        if kind in (0, "div"):
            return array(Obj(frame=rect(455, 0, 40, 669), isActive=True))
        return array(Obj(frame=rect(867, 0, 84, 120), isActive=True))

    screen = Obj(bounds=rect(0, 0, 466, 678), scale=3.0)
    scene = Obj(
        coordinateSpace=Obj(bounds=rect(0, 0, 951, 669)),
        screen=screen,
        statusBarManager=Obj(statusBarFrame=rect(867, 0, 84, 120), isStatusBarHidden=False),
        interfaceOrientation=3,
    )
    window = Obj(frame=rect(0, 0, 951, 669), safeAreaInsets=edges(0, 0, 34, 84), windowScene=scene)
    view = Obj(
        bounds=rect(0, 0, 951, 669),
        window=window,
        traitCollection=Obj(horizontalSizeClass=2, verticalSizeClass=2),
        edgeInsetsForLayoutRegion_=lambda region: edges(0, 0, 34, 84 + region),
    )
    plist = NS(objectForKey_={"DTSDKName": "iphoneos27.1"}.get)
    classes = {
        "NSBundle": Obj(mainBundle=Obj(infoDictionary=plist)),
        "UIDevice": Obj(currentDevice=Obj(systemVersion="27.1")),
        "UIScreen": Obj(mainScreen=screen),
        "UIViewLayoutRegion": Obj(safeAreaLayoutRegionWithCornerAdaptation_=lambda axis: axis),
        "UIView": NS(ptr=NS(value=1)),
        "UIViewReservedRegionKind": Obj(division="div", occlusion="occ"),
    }

    def objc_class(name):
        if name not in classes:
            raise NameError(name)
        return classes[name]

    def send_message(obj, selector, *args, restype, argtypes=None):
        assert len(args) == len(argtypes or [])
        if selector == "respondsToSelector:":
            return isinstance(obj, Obj) and args[0] in obj.methods
        assert selector in obj.methods, f"would have closed the app: {selector}"
        found = obj.methods[selector]
        return found(*args) if callable(found) else found

    def copy_methods(_cls, count):
        count._obj.value = 3
        return [("frame", "@16@0:8"), ("_reservedRegionsX:", "@24@0:8q16"), state.method]

    objc = types.ModuleType("rubicon.objc")
    objc.SEL = lambda s: s
    objc.at = lambda s: s
    objc.CGRect = "CGRect"
    objc.ObjCInstance = lambda x: view if getattr(x, "value", None) == 42 else x
    objc.ObjCClass = objc_class
    runtime = types.ModuleType("rubicon.objc.runtime")
    runtime.objc_id = "id"
    runtime.send_message = send_message
    runtime.Class = lambda value: value
    runtime.libc = NS(free=lambda p: None)
    runtime.libobjc = NS(
        class_copyMethodList=copy_methods,
        method_getName=lambda m: m[0],
        sel_getName=lambda s: s.encode(),
        method_getTypeEncoding=lambda m: m[1].encode(),
    )
    kinds = types.ModuleType("rubicon.objc.types")
    kinds.UIEdgeInsets = "UIEdgeInsets"
    for module in (types.ModuleType("rubicon"), objc, runtime, kinds):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(sys, "platform", "ios")
    view.methods[state.method[0]] = regions
    state.view, state.window, state.regions = view, window, regions
    return state


def test_app_info(ios):
    info = native.app_info()
    assert info["DTSDKName"] == "iphoneos27.1"
    assert info["ios"] == "27.1"
    assert "CFBundleVersion" not in info  # missing, not an error


def test_window_info(ios):
    info = native.window_info(42)
    assert not [v for v in info.values() if str(v).startswith("error")]
    assert info["window"] == [0, 0, 951, 669]
    assert info["windowSafe"] == [0, 84, 34, 0]
    assert info["mainScreen"] == [0, 0, 466, 678]
    assert info["statusBar"] == [867, 0, 84, 120]
    assert info["cornerInsets"]["vertical"] == [0, 86, 34, 0]
    json.dumps(info)


def test_window_info_without_a_window(ios):
    """before the window is on screen, or on an older iOS"""
    del ios.view.methods["window"]
    info = native.window_info(42)
    assert "window" not in info and info["view"] == [0, 0, 951, 669]


def test_reserved_regions_by_number(ios):
    found = native.reserved_regions(42)
    assert ios.seen == [0, 1]
    assert [r["frame"] for r in found["regions"]] == [[455, 0, 40, 669], [867, 0, 84, 120]]


def test_reserved_regions_by_object(ios):
    ios.method = ("reservedRegionsWithKind:", "@24@0:8@16")
    ios.view.methods["reservedRegionsWithKind:"] = ios.regions
    found = native.reserved_regions(42)
    assert [r["kind"] for r in found["regions"]] == ["division", "occlusion"]


def test_reserved_regions_not_there(ios):
    ios.method = ("bounds", "@16@0:8")
    assert "error" in native.reserved_regions(42)
    assert ios.seen == []


def test_off_ios():
    assert native.app_info() == native.window_info(1) == {}


def test_build():
    names = zipfile.ZipFile(build.build("probe")).namelist()
    assert "manifest.json" in names and "web/probe.js" in names
    assert not [n for n in names if "__pycache__" in n or n.startswith(("probe/", "meta"))]
