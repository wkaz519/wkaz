"""What UIKit says about the app and its window, through rubicon-objc.

Every value is read on its own and left out if it can't be. An Objective-C
exception ends the app and Python can't catch it, so nothing is called before
asking whether the object has that method.
"""

from __future__ import annotations

import os
import sys
from ctypes import byref, c_bool, c_double, c_long, c_uint, c_ulong, c_void_p
from typing import Any, Callable

INFO_KEYS = (
    "CFBundleShortVersionString",
    "CFBundleVersion",
    "CFBundleIdentifier",
    "DTSDKName",
    "DTXcode",
)
# UIViewLayoutRegionAdaptivityAxis (iOS 26)
CORNER_AXES = {"none": 0, "horizontal": 1, "vertical": 2}


def available() -> bool:
    return sys.platform == "ios"


def _try(out: dict, key: str, read: Callable[[], Any]) -> None:
    try:
        value = read()
    except Exception as error:
        value = f"error: {type(error).__name__}: {error}"
    if value is not None:
        out[key] = value


def responds(obj: Any, selector: str) -> bool:
    from rubicon.objc import SEL
    from rubicon.objc.runtime import send_message

    return bool(
        send_message(
            obj, "respondsToSelector:", SEL(selector), restype=c_bool, argtypes=[SEL]
        )
    )


def get(obj: Any, selector: str, restype: Any = None, *args: Any, argtypes: Any = ()) -> Any:
    """The result of a method, or None if obj is None or doesn't have it.
    Without a restype it is an object."""
    from rubicon.objc import ObjCInstance
    from rubicon.objc.runtime import objc_id, send_message

    if obj is None or not responds(obj, selector):
        return None
    result = send_message(
        obj, selector, *args, restype=restype or objc_id, argtypes=list(argtypes)
    )
    if restype is None:
        pointer = getattr(result, "value", result)
        return ObjCInstance(result) if pointer else None
    return result


def _class(name: str) -> Any:
    from rubicon.objc import ObjCClass

    try:
        return ObjCClass(name)
    except NameError:
        return None


def _rect(r: Any) -> list[float] | None:
    if r is None:
        return None
    return [round(v, 1) for v in (r.origin.x, r.origin.y, r.size.width, r.size.height)]


def _insets(i: Any) -> list[float] | None:
    """top, right, bottom, left, as in CSS"""
    if i is None:
        return None
    return [round(v, 1) for v in (i.top, i.right, i.bottom, i.left)]


def _items(array: Any) -> list[Any]:
    return [
        get(array, "objectAtIndex:", None, i, argtypes=[c_ulong])
        for i in range(get(array, "count", c_ulong) or 0)
    ]


def app_info() -> dict:
    """What doesn't change while the app runs."""
    out: dict = {}
    if not available():
        return out
    from rubicon.objc import at

    def info(key: str) -> str | None:
        plist = get(get(_class("NSBundle"), "mainBundle"), "infoDictionary")
        value = plist.objectForKey_(at(key))
        return None if value is None else str(value)

    for key in INFO_KEYS:
        _try(out, key, lambda key=key: info(key))
    _try(out, "ios", lambda: str(get(get(_class("UIDevice"), "currentDevice"), "systemVersion")))
    _try(out, "model", lambda: os.uname().machine)
    return out


def _view(win_id: int) -> Any:
    from rubicon.objc import ObjCInstance

    return ObjCInstance(c_void_p(win_id))


def window_info(win_id: int) -> dict:
    """win_id: the winId() of the main window, a UIView."""
    out: dict = {}
    if not available():
        return out
    from rubicon.objc import CGRect
    from rubicon.objc.types import UIEdgeInsets

    def rect(obj: Any, selector: str) -> list[float] | None:
        return _rect(get(obj, selector, CGRect))

    def scene() -> Any:
        return get(get(_view(win_id), "window"), "windowScene")

    _try(out, "view", lambda: rect(_view(win_id), "bounds"))
    _try(out, "window", lambda: rect(get(_view(win_id), "window"), "frame"))
    _try(out, "windowSafe", lambda: _insets(
        get(get(_view(win_id), "window"), "safeAreaInsets", UIEdgeInsets)))
    _try(out, "scene", lambda: rect(get(scene(), "coordinateSpace"), "bounds"))
    _try(out, "sceneScreen", lambda: rect(get(scene(), "screen"), "bounds"))
    _try(out, "mainScreen", lambda: rect(get(_class("UIScreen"), "mainScreen"), "bounds"))
    _try(out, "scale", lambda: get(get(scene(), "screen"), "scale", c_double))
    _try(out, "statusBar", lambda: rect(get(scene(), "statusBarManager"), "statusBarFrame"))
    _try(out, "statusBarHidden", lambda: get(
        get(scene(), "statusBarManager"), "isStatusBarHidden", c_bool))
    _try(out, "orientation", lambda: get(scene(), "interfaceOrientation", c_long))
    _try(out, "sizeClasses", lambda: _size_classes(_view(win_id)))
    _try(out, "cornerInsets", lambda: _corner_insets(_view(win_id)))
    return out


def _size_classes(view: Any) -> list[int] | None:
    """horizontal, vertical: 1 compact, 2 regular"""
    traits = get(view, "traitCollection")
    if traits is None:
        return None
    return [
        get(traits, "horizontalSizeClass", c_long),
        get(traits, "verticalSizeClass", c_long),
    ]


def _corner_insets(view: Any) -> dict | None:
    """iOS 26: the safe area that also avoids things in the window's corners."""
    from rubicon.objc.runtime import objc_id
    from rubicon.objc.types import UIEdgeInsets

    regions = _class("UIViewLayoutRegion")
    if regions is None:
        return None
    out = {}
    for name, axis in CORNER_AXES.items():
        region = get(regions, "safeAreaLayoutRegionWithCornerAdaptation:", None, axis,
                     argtypes=[c_long])
        if region is None:
            continue
        insets = get(view, "edgeInsetsForLayoutRegion:", UIEdgeInsets, region,
                     argtypes=[objc_id])
        if insets is not None:
            out[name] = _insets(insets)
    return out or None


# iOS 27.1's reserved regions: "division" is the fold, "occlusion" what the
# clock and camera cover. In Swift: view.reservedRegions(kind: .division).
# The Objective-C spelling isn't documented anywhere we could read, so it is
# looked up in UIView's own list of methods.


def _methods(cls: Any, word: str) -> list[tuple[str, str]]:
    """(selector, type encoding) of cls's own methods with word in their name"""
    from rubicon.objc.runtime import Class, libc, libobjc

    count = c_uint()
    pointer = getattr(cls, "ptr", cls)
    methods = libobjc.class_copyMethodList(Class(pointer.value), byref(count))
    try:
        found = []
        for i in range(count.value):
            name = libobjc.sel_getName(libobjc.method_getName(methods[i])).decode()
            if word.lower() in name.lower():
                found.append((name, (libobjc.method_getTypeEncoding(methods[i]) or b"").decode()))
        return found
    finally:
        libc.free(methods)


def region_methods() -> list[str]:
    """For the log: only looks, calls nothing it finds."""
    if not available():
        return []
    try:
        return [f"{name} {types}" for name, types in _methods(_class("UIView"), "reservedRegion")]
    except Exception as error:
        return [f"error: {type(error).__name__}: {error}"]


def argument_kind(encoding: str) -> str | None:
    """The type of a one-argument method's argument when it returns an object:
    "integer", "object", or None for anything else. Encodings look like
    @24@0:8q16: the result, self, _cmd, then the argument."""
    import re

    types = re.findall(r"([@:#a-zA-Z^*{}=?\"<>]+?)\d+", encoding)
    if len(types) != 4 or not types[0].startswith("@"):
        return None
    if types[3] in ("q", "Q"):
        return "integer"
    return "object" if types[3].startswith("@") else None


def reserved_regions(win_id: int) -> dict:
    """Only on the user's tap: if the method turns out to want something else,
    iOS ends the app."""
    if not available():
        return {"error": "not on iOS"}
    try:
        for name, encoding in _methods(_class("UIView"), "reservedRegions"):
            kind = argument_kind(encoding)
            if name.startswith("_") or name.count(":") != 1 or kind is None:
                continue
            arguments = _kinds() if kind == "object" else {"kind 0": 0, "kind 1": 1}
            if not arguments:
                return {"error": f"{name}: no kinds found"}
            return {
                "method": name,
                "regions": [
                    region
                    for label, argument in arguments.items()
                    for region in _regions(_view(win_id), name, kind, label, argument)
                ],
            }
        return {"error": "this iOS has no such method"}
    except Exception as error:
        return {"error": f"{type(error).__name__}: {error}"}


def _kinds() -> dict:
    out = {}
    for class_name in ("UIViewReservedRegionKind", "UIReservedRegionKind", "UIViewReservedRegion"):
        cls = _class(class_name)
        for word in ("division", "occlusion"):
            for selector in (word, f"{word}Kind"):
                if cls is not None and word not in out:
                    kind = get(cls, selector)
                    if kind is not None:
                        out[word] = kind
    return out


def _regions(view: Any, method: str, kind: str, label: str, argument: Any) -> list[dict]:
    from rubicon.objc import CGRect
    from rubicon.objc.runtime import objc_id

    argtypes = [objc_id if kind == "object" else c_long]
    return [
        {
            "kind": label,
            "frame": _rect(get(region, "frame", CGRect)),
            "active": get(region, "isActive", c_bool),
        }
        for region in _items(get(view, method, None, argument, argtypes=argtypes))
    ]
