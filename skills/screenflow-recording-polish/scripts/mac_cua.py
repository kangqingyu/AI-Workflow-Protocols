#!/usr/bin/env python3
"""
mac_cua.py — macOS Computer Use CLI for Antigravity (zero third-party dependencies).

Provides 1:1 equivalents to OpenAI/Codex `mcp__cua_repl` for operating ScreenFlow
(/Applications/ScreenFlow.app, bundle ID: net.telestream.screenflow10).
Works directly inside Antigravity's standard sandbox via native ApplicationServices & CoreGraphics.
"""
import argparse
import ctypes
import os
import subprocess
import sys
import time

# Load macOS native frameworks
cg = ctypes.cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
cf = ctypes.cdll.LoadLibrary('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
ax = ctypes.cdll.LoadLibrary('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
objc = ctypes.cdll.LoadLibrary('/usr/lib/libobjc.A.dylib')
ctypes.cdll.LoadLibrary('/System/Library/Frameworks/AppKit.framework/AppKit')

SCREENFLOW_APP_PATH = "/Applications/ScreenFlow.app"
SCREENFLOW_BUNDLE_ID = "net.telestream.screenflow10"


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class CGSize(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


# CoreFoundation signatures
cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
cf.CFStringCreateWithCString.restype = ctypes.c_void_p
cf.CFStringGetLength.argtypes = [ctypes.c_void_p]
cf.CFStringGetLength.restype = ctypes.c_long
cf.CFStringGetMaximumSizeForEncoding.argtypes = [ctypes.c_long, ctypes.c_uint32]
cf.CFStringGetMaximumSizeForEncoding.restype = ctypes.c_long
cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
cf.CFStringGetCString.restype = ctypes.c_bool
cf.CFArrayGetCount.argtypes = [ctypes.c_void_p]
cf.CFArrayGetCount.restype = ctypes.c_long
cf.CFArrayGetValueAtIndex.argtypes = [ctypes.c_void_p, ctypes.c_long]
cf.CFArrayGetValueAtIndex.restype = ctypes.c_void_p
cf.CFGetTypeID.argtypes = [ctypes.c_void_p]
cf.CFGetTypeID.restype = ctypes.c_ulong
cf.CFStringGetTypeID.argtypes = []
cf.CFStringGetTypeID.restype = ctypes.c_ulong
cf.CFArrayGetTypeID.argtypes = []
cf.CFArrayGetTypeID.restype = ctypes.c_ulong
cf.CFBooleanGetTypeID.argtypes = []
cf.CFBooleanGetTypeID.restype = ctypes.c_ulong
cf.CFBooleanGetValue.argtypes = [ctypes.c_void_p]
cf.CFBooleanGetValue.restype = ctypes.c_bool
cf.CFNumberGetTypeID.argtypes = []
cf.CFNumberGetTypeID.restype = ctypes.c_ulong
cf.CFNumberGetValue.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
cf.CFNumberGetValue.restype = ctypes.c_bool
cf.CFRelease.argtypes = [ctypes.c_void_p]
cf.CFRelease.restype = None

kCFBooleanTrue = ctypes.c_void_p.in_dll(cf, "kCFBooleanTrue")
kCFStringEncodingUTF8 = 0x08000100
kCFNumberDoubleType = 13

# AXUIElement signatures
ax.AXIsProcessTrusted.argtypes = []
ax.AXIsProcessTrusted.restype = ctypes.c_bool
ax.AXUIElementCreateApplication.argtypes = [ctypes.c_int32]
ax.AXUIElementCreateApplication.restype = ctypes.c_void_p
ax.AXUIElementCopyAttributeValue.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
]
ax.AXUIElementCopyAttributeValue.restype = ctypes.c_int32
ax.AXUIElementSetAttributeValue.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
]
ax.AXUIElementSetAttributeValue.restype = ctypes.c_int32
ax.AXUIElementPerformAction.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
ax.AXUIElementPerformAction.restype = ctypes.c_int32
ax.AXUIElementCopyElementAtPosition.argtypes = [
    ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.POINTER(ctypes.c_void_p)
]
ax.AXUIElementCopyElementAtPosition.restype = ctypes.c_int32
ax.AXValueGetValue.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
ax.AXValueGetValue.restype = ctypes.c_bool

kAXValueCGPointType = 1
kAXValueCGSizeType = 2

ax.AXValueCreate.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
ax.AXValueCreate.restype = ctypes.c_void_p

# CoreGraphics signatures
cg.CGPreflightScreenCaptureAccess.argtypes = []
cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
cg.CGRequestScreenCaptureAccess.argtypes = []
cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool

cg.CGMainDisplayID.restype = ctypes.c_uint32
cg.CGDisplayPixelsWide.argtypes = [ctypes.c_uint32]
cg.CGDisplayPixelsWide.restype = ctypes.c_size_t
cg.CGDisplayPixelsHigh.argtypes = [ctypes.c_uint32]
cg.CGDisplayPixelsHigh.restype = ctypes.c_size_t

cg.CGEventCreate.argtypes = [ctypes.c_void_p]
cg.CGEventCreate.restype = ctypes.c_void_p
cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
cg.CGEventGetLocation.restype = CGPoint
cg.CGWarpMouseCursorPosition.argtypes = [CGPoint]
cg.CGWarpMouseCursorPosition.restype = ctypes.c_int32

cg.CGEventCreateMouseEvent.argtypes = [
    ctypes.c_void_p, ctypes.c_uint32, CGPoint, ctypes.c_uint32
]
cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
cg.CGEventCreateKeyboardEvent.argtypes = [
    ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool
]
cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
cg.CGEventSetFlags.restype = None
cg.CGEventSetIntegerValueField.argtypes = [
    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int64
]
cg.CGEventSetIntegerValueField.restype = None
cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
cg.CGEventPost.restype = None
cg.CGEventCreateScrollWheelEvent.argtypes = [
    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32
]
cg.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p

objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.objc_getClass.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p

kCGEventLeftMouseDown = 1
kCGEventLeftMouseUp = 2
kCGEventRightMouseDown = 3
kCGEventRightMouseUp = 4
kCGEventMouseMoved = 5
kCGEventLeftMouseDragged = 6
kCGMouseButtonLeft = 0
kCGMouseButtonRight = 1
kCGHIDEventTap = 0
kCGMouseEventClickState = 1
kCGScrollEventUnitLine = 1

kCGEventFlagMaskShift = 0x00020000
kCGEventFlagMaskControl = 0x00040000
kCGEventFlagMaskAlternate = 0x00080000
kCGEventFlagMaskCommand = 0x00100000

KEYCODES = {
    'a': 0, 's': 1, 'd': 2, 'f': 3, 'h': 4, 'g': 5, 'z': 6, 'x': 7, 'c': 8, 'v': 9,
    'b': 11, 'q': 12, 'w': 13, 'e': 14, 'r': 15, 'y': 16, 't': 17, '1': 18, '2': 19,
    '3': 20, '4': 21, '6': 22, '5': 23, '=': 24, '9': 25, '7': 26, '-': 27, '8': 28,
    '0': 29, ']': 30, 'o': 31, 'u': 32, '[': 33, 'i': 34, 'p': 35, 'return': 36,
    'enter': 36, 'l': 37, 'j': 38, "'": 39, 'k': 40, ';': 41, '\\': 42, ',': 43,
    '/': 44, 'n': 45, 'm': 46, '.': 47, 'tab': 48, 'space': 49, '`': 50,
    'delete': 51, 'backspace': 51, 'escape': 53, 'esc': 53,
    'left': 123, 'right': 124, 'down': 125, 'up': 126,
}


def get_cursor_pos():
    ev = cg.CGEventCreate(None)
    if not ev:
        return (None, None)
    pt = cg.CGEventGetLocation(ev)
    cf.CFRelease(ev)
    return (round(pt.x, 1), round(pt.y, 1))


def cfstr(py_str: str) -> ctypes.c_void_p:
    return cf.CFStringCreateWithCString(None, py_str.encode('utf-8'), kCFStringEncodingUTF8)


def cf_to_py(val: ctypes.c_void_p):
    if not val:
        return None
    tid = cf.CFGetTypeID(val)
    if tid == cf.CFStringGetTypeID():
        length = cf.CFStringGetLength(val)
        max_size = cf.CFStringGetMaximumSizeForEncoding(length, kCFStringEncodingUTF8) + 1
        buf = ctypes.create_string_buffer(max_size)
        if cf.CFStringGetCString(val, buf, max_size, kCFStringEncodingUTF8):
            return buf.value.decode('utf-8', errors='replace')
        return ""
    elif tid == cf.CFBooleanGetTypeID():
        return bool(cf.CFBooleanGetValue(val))
    elif tid == cf.CFNumberGetTypeID():
        d = ctypes.c_double()
        if cf.CFNumberGetValue(val, kCFNumberDoubleType, ctypes.byref(d)):
            return d.value
        return None
    return None


def ax_get_attr(elem: ctypes.c_void_p, attr_name: str) -> ctypes.c_void_p:
    attr_cf = cfstr(attr_name)
    out = ctypes.c_void_p()
    err = ax.AXUIElementCopyAttributeValue(elem, attr_cf, ctypes.byref(out))
    cf.CFRelease(attr_cf)
    if err == 0 and out.value:
        return out.value
    return None


def ax_set_bool_true(elem: ctypes.c_void_p, attr_name: str) -> int:
    attr_cf = cfstr(attr_name)
    err = ax.AXUIElementSetAttributeValue(elem, attr_cf, kCFBooleanTrue)
    cf.CFRelease(attr_cf)
    return err


def ax_set_str(elem: ctypes.c_void_p, attr_name: str, value: str) -> int:
    attr_cf = cfstr(attr_name)
    val_cf = cfstr(value)
    err = ax.AXUIElementSetAttributeValue(elem, attr_cf, val_cf)
    cf.CFRelease(val_cf)
    cf.CFRelease(attr_cf)
    return err


def ax_perform_action(elem: ctypes.c_void_p, action_name: str = "AXPress") -> int:
    act_cf = cfstr(action_name)
    err = ax.AXUIElementPerformAction(elem, act_cf)
    cf.CFRelease(act_cf)
    return err


def ax_get_str(elem: ctypes.c_void_p, attr_name: str):
    val = ax_get_attr(elem, attr_name)
    if not val:
        return None
    res = cf_to_py(val)
    cf.CFRelease(val)
    return res


def ax_get_point(elem: ctypes.c_void_p):
    val = ax_get_attr(elem, "AXPosition")
    if not val:
        return None
    pt = CGPoint()
    ok = ax.AXValueGetValue(val, kAXValueCGPointType, ctypes.byref(pt))
    cf.CFRelease(val)
    return (round(pt.x, 1), round(pt.y, 1)) if ok else None


def ax_get_size(elem: ctypes.c_void_p):
    val = ax_get_attr(elem, "AXSize")
    if not val:
        return None
    sz = CGSize()
    ok = ax.AXValueGetValue(val, kAXValueCGSizeType, ctypes.byref(sz))
    cf.CFRelease(val)
    return (round(sz.width, 1), round(sz.height, 1)) if ok else None


def ax_get_children(elem: ctypes.c_void_p, attr_name="AXChildren"):
    val = ax_get_attr(elem, attr_name)
    if not val:
        return None
    if cf.CFGetTypeID(val) != cf.CFArrayGetTypeID():
        cf.CFRelease(val)
        return None
    count = cf.CFArrayGetCount(val)
    items = []
    for i in range(count):
        child = cf.CFArrayGetValueAtIndex(val, i)
        if child:
            items.append(child)
    return items, val


def dump_ax_tree(elem, depth=0, max_depth=12, filter_text=None, bbox=None, include_menubar=False, lines=None):
    if lines is None:
        lines = []
    if depth > max_depth or len(lines) > 1500:
        return lines

    role = ax_get_str(elem, "AXRole") or "Unknown"
    if role == "AXMenuBar" and not include_menubar:
        return lines

    subrole = ax_get_str(elem, "AXSubrole")
    title = ax_get_str(elem, "AXTitle")
    desc = ax_get_str(elem, "AXDescription")
    help_txt = ax_get_str(elem, "AXHelp")
    val = ax_get_str(elem, "AXValue")
    ident = ax_get_str(elem, "AXIdentifier")
    enabled = ax_get_str(elem, "AXEnabled")
    selected = ax_get_str(elem, "AXSelected")
    pos = ax_get_point(elem)
    size = ax_get_size(elem)

    in_bbox = True
    if bbox and pos and size:
        bx1, by1, bx2, by2 = bbox
        cx = pos[0] + size[0] / 2.0
        cy = pos[1] + size[1] / 2.0
        if not (bx1 <= cx <= bx2 and by1 <= cy <= by2):
            in_bbox = False

    parts = [f"[{role}{('/' + str(subrole)) if subrole else ''}]"]
    if title not in (None, ""):
        parts.append(f'title="{title}"')
    if desc not in (None, ""):
        parts.append(f'desc="{desc}"')
    if help_txt not in (None, ""):
        help_clean = str(help_txt).replace('\n', ' ')
        if len(help_clean) > 90:
            help_clean = help_clean[:87] + "..."
        parts.append(f'help="{help_clean}"')
    if val not in (None, ""):
        val_str = str(val).replace('\n', ' ')
        if len(val_str) > 80:
            val_str = val_str[:77] + "..."
        parts.append(f'value="{val_str}"')
    if ident not in (None, ""):
        parts.append(f'id="{ident}"')
    if selected is True:
        parts.append("SELECTED")
    if enabled is False:
        parts.append("disabled")
    if pos and size:
        cx = round(pos[0] + size[0] / 2.0, 1)
        cy = round(pos[1] + size[1] / 2.0, 1)
        parts.append(f"rect=({pos[0]},{pos[1]},{size[0]},{size[1]}) center=({cx},{cy})")

    line = ("  " * depth) + " ".join(parts)
    if in_bbox and (not filter_text or (filter_text.lower() in line.lower())):
        lines.append(line)

    res = ax_get_children(elem, "AXChildren")
    if res is not None:
        children, arr_ref = res
        for c in children:
            dump_ax_tree(c, depth + 1, max_depth, filter_text, bbox, include_menubar, lines)
        cf.CFRelease(arr_ref)
    return lines


def find_and_press_ax(elem, keyword: str, depth=0, max_depth=12, include_menubar=True, role_filter=None) -> bool:
    if depth > max_depth:
        return False
    role = ax_get_str(elem, "AXRole") or ""
    if role == "AXMenuBar" and not include_menubar:
        return False
    if role != "AXStaticText" and (not role_filter or role == role_filter):
        title = ax_get_str(elem, "AXTitle") or ""
        desc = ax_get_str(elem, "AXDescription") or ""
        help_txt = ax_get_str(elem, "AXHelp") or ""
        val = str(ax_get_str(elem, "AXValue") or "")
        ident = ax_get_str(elem, "AXIdentifier") or ""
        combined = f"{title} | {desc} | {help_txt} | {val} | {ident}"
        if keyword.lower() in combined.lower():
            err = ax_perform_action(elem, "AXPress")
            pos = ax_get_point(elem)
            size = ax_get_size(elem)
            print(f"AXPress on [{role}] '{combined}' pos={pos} size={size} -> err={err}")
            if err == 0:
                return True

    res = ax_get_children(elem, "AXChildren")
    if res is not None:
        children, arr_ref = res
        for c in children:
            if find_and_press_ax(c, keyword, depth + 1, max_depth, include_menubar, role_filter):
                cf.CFRelease(arr_ref)
                return True
        cf.CFRelease(arr_ref)
    return False


def get_pid_by_bundle_id(bundle_id: str, require_regular: bool = False):
    try:
        cls = objc.objc_getClass(b"NSRunningApplication")
        sel = objc.sel_registerName(b"runningApplicationsWithBundleIdentifier:")
        msg = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(
            ("objc_msgSend", objc)
        )
        bid_cf = cfstr(bundle_id)
        arr = msg(cls, sel, bid_cf)
        cf.CFRelease(bid_cf)
        if arr:
            cnt = cf.CFArrayGetCount(arr)
            msg_int = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p)(
                ("objc_msgSend", objc)
            )
            sel_pid = objc.sel_registerName(b"processIdentifier")
            sel_pol = objc.sel_registerName(b"activationPolicy")
            for i in range(cnt):
                app = cf.CFArrayGetValueAtIndex(arr, i)
                if require_regular and int(msg_int(app, sel_pol)) != 0:
                    continue
                pid = int(msg_int(app, sel_pid))
                if pid > 0:
                    return pid
    except Exception:
        pass
    return None


def get_screenflow_pid():
    pid = get_pid_by_bundle_id(SCREENFLOW_BUNDLE_ID, require_regular=True)
    if pid:
        return pid
    # Fallback via pgrep if another ScreenFlow bundle ID is used
    try:
        out = subprocess.check_output(["pgrep", "-x", "ScreenFlow"], text=True).strip()
        if out:
            return int(out.splitlines()[0])
    except Exception:
        pass
    return None


def get_display_size():
    did = cg.CGMainDisplayID()
    return int(cg.CGDisplayPixelsWide(did)), int(cg.CGDisplayPixelsHigh(did))


def activate_pid_via_objc(pid: int):
    cls = objc.objc_getClass(b"NSRunningApplication")
    sel_with_pid = objc.sel_registerName(b"runningApplicationWithProcessIdentifier:")
    msg_pid = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int32)(
        ("objc_msgSend", objc)
    )
    ns_app = msg_pid(cls, sel_with_pid, int(pid))
    if ns_app:
        sel_act = objc.sel_registerName(b"activateWithOptions:")
        msg_act = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong)(
            ("objc_msgSend", objc)
        )
        msg_act(ns_app, sel_act, 3)


def ensure_windows_on_main_screen(pid: int = None):
    if not pid:
        pid = get_screenflow_pid()
    if not pid:
        return
    disp_w, disp_h = get_display_size()
    app_el = ax.AXUIElementCreateApplication(pid)
    wins = ax_get_attr(app_el, "AXWindows")
    moved = False
    for i in range(cf.CFArrayGetCount(wins) if wins else 0):
        w = cf.CFArrayGetValueAtIndex(wins, i)
        subrole = ax_get_str(w, "AXSubrole")
        pos = ax_get_point(w)
        sz = ax_get_size(w)
        if pos and (pos[1] < 0 or pos[0] < 0 or (sz and pos[0] + sz[0] > disp_w)):
            if subrole == "AXStandardWindow" or (sz and sz[0] > 1000):
                pt = CGPoint(0.0, 33.0)
                val_pt = ax.AXValueCreate(kAXValueCGPointType, ctypes.byref(pt))
                attr_pos = cfstr("AXPosition")
                ax.AXUIElementSetAttributeValue(w, attr_pos, val_pt)
                cf.CFRelease(attr_pos)
                cf.CFRelease(val_pt)
                if sz and (sz[0] > disp_w or sz[1] > disp_h - 33):
                    new_sz = CGSize(float(disp_w), float(disp_h - 33))
                    val_sz = ax.AXValueCreate(kAXValueCGSizeType, ctypes.byref(new_sz))
                    attr_sz = cfstr("AXSize")
                    ax.AXUIElementSetAttributeValue(w, attr_sz, val_sz)
                    cf.CFRelease(attr_sz)
                    cf.CFRelease(val_sz)
                moved = True
    if wins:
        cf.CFRelease(wins)
    cf.CFRelease(app_el)
    if moved:
        time.sleep(0.3)


def bring_to_front(force: bool = False):
    pid = get_screenflow_pid()
    if not pid:
        return None
    ensure_windows_on_main_screen(pid)
    app_elem = ax.AXUIElementCreateApplication(pid)
    is_front = ax_get_str(app_elem, "AXFrontmost")
    if force or not is_front:
        try:
            activate_pid_via_objc(pid)
        except Exception:
            pass
        ax_set_bool_true(app_elem, "AXFrontmost")
        time.sleep(0.2)
    cf.CFRelease(app_elem)
    return pid


def cmd_check_permissions(prompt=False):
    ax_ok = bool(ax.AXIsProcessTrusted())
    sc_ok = bool(cg.CGPreflightScreenCaptureAccess())
    print(f"Accessibility (AXIsProcessTrusted): {ax_ok}")
    print(f"Screen Recording (CGPreflightScreenCaptureAccess): {sc_ok}")
    if ax_ok and sc_ok:
        print("STATUS: All required macOS permissions are GRANTED.")
        return

    if prompt:
        if not sc_ok:
            cg.CGRequestScreenCaptureAccess()
        print("Please enable Screen Recording & Accessibility for Antigravity in System Settings -> Privacy & Security.")


def cmd_list_apps():
    pid = get_screenflow_pid()
    w, h = get_display_size()
    print(f"Display logical size: {w}x{h}")
    print(f"ScreenFlow ({SCREENFLOW_APP_PATH}, {SCREENFLOW_BUNDLE_ID}) main PID: {pid}")
    print(f"AXIsProcessTrusted: {bool(ax.AXIsProcessTrusted())}")
    print(f"Current cursor: {get_cursor_pos()}")


def cmd_activate():
    pid = get_screenflow_pid()
    if not pid:
        subprocess.run(['open', '-a', SCREENFLOW_APP_PATH], check=False)
        for _ in range(20):
            time.sleep(0.5)
            pid = get_screenflow_pid()
            if pid:
                break
    if not pid:
        print("ERROR: Failed to find or launch ScreenFlow.")
        sys.exit(1)

    bring_to_front(force=True)
    time.sleep(0.3)
    print(f"Activated ScreenFlow via NSRunningApplication & AXFrontmost (PID: {pid})")
    return pid


def parse_bbox(bbox_str):
    if not bbox_str:
        return None
    parts = [float(x.strip()) for x in bbox_str.split(',')]
    if len(parts) != 4:
        raise ValueError("bbox must be x1,y1,x2,y2")
    return tuple(parts)


def cmd_ax_state(filter_text=None, bbox_str=None, max_depth=12, include_menubar=False, head=None):
    pid = get_screenflow_pid()
    if not pid:
        print("ERROR: ScreenFlow is not running. Run `activate` first.")
        return

    bbox = parse_bbox(bbox_str)
    app_elem = ax.AXUIElementCreateApplication(pid)
    lines = dump_ax_tree(
        app_elem, depth=0, max_depth=max_depth,
        filter_text=filter_text, bbox=bbox, include_menubar=include_menubar
    )
    cf.CFRelease(app_elem)

    total = len(lines)
    if head and head > 0:
        lines = lines[:head]
    print(f"=== AX Tree for ScreenFlow PID {pid} (showing {len(lines)}/{total} nodes, max_depth={max_depth}) ===")
    for line in lines:
        print(line)


def cmd_ax_press(keyword: str, include_menubar=True):
    pid = bring_to_front()
    if not pid:
        print("ERROR: ScreenFlow is not running.")
        return
    app_elem = ax.AXUIElementCreateApplication(pid)
    ok = find_and_press_ax(app_elem, keyword, include_menubar=include_menubar)
    cf.CFRelease(app_elem)
    if not ok:
        print(f"AXPress did not find/succeed for keyword: {keyword}")


def cmd_screenshot(out_path: str, rect_str: str = None):
    bring_to_front()
    time.sleep(0.2)
    w, h = get_display_size()
    out_abs = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    if rect_str:
        parts = [int(float(v.strip())) for v in rect_str.split(',')]
        if len(parts) != 4:
            raise ValueError("--rect must be x,y,w,h")
        rx, ry, rw, rh = parts
        subprocess.run(['screencapture', '-x', '-R', f"{rx},{ry},{rw},{rh}", out_abs], check=True)
        subprocess.run(
            ['sips', '-z', str(rh), str(rw), out_abs],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
        )
        print(f"Region screenshot saved: {out_abs} (logical offset=({rx},{ry}), size={rw}x{rh})")
    else:
        subprocess.run(['screencapture', '-x', out_abs], check=True)
        subprocess.run(
            ['sips', '-z', str(h), str(w), out_abs],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
        )
        print(f"Full screenshot saved: {out_abs} (1:1 logical size: {w}x{h})")


def mouse_move(x: float, y: float):
    pt = CGPoint(x, y)
    cg.CGWarpMouseCursorPosition(pt)
    ev = cg.CGEventCreateMouseEvent(None, kCGEventMouseMoved, pt, kCGMouseButtonLeft)
    cg.CGEventSetFlags(ev, 0)
    cg.CGEventPost(kCGHIDEventTap, ev)
    cf.CFRelease(ev)


def mouse_click(x: float, y: float, button="left", count=1, focus_first=True, shift=False, cmd=False):
    if focus_first:
        bring_to_front()
    pt = CGPoint(x, y)
    mouse_move(x, y)
    time.sleep(0.08)
    if button == "right":
        down_type, up_type, btn = kCGEventRightMouseDown, kCGEventRightMouseUp, kCGMouseButtonRight
    else:
        down_type, up_type, btn = kCGEventLeftMouseDown, kCGEventLeftMouseUp, kCGMouseButtonLeft

    flags = 0
    if shift:
        flags |= kCGEventFlagMaskShift
    if cmd:
        flags |= kCGEventFlagMaskCommand

    for i in range(1, count + 1):
        ev_down = cg.CGEventCreateMouseEvent(None, down_type, pt, btn)
        cg.CGEventSetFlags(ev_down, flags)
        cg.CGEventSetIntegerValueField(ev_down, kCGMouseEventClickState, i)
        cg.CGEventPost(kCGHIDEventTap, ev_down)
        cf.CFRelease(ev_down)
        time.sleep(0.06)
        ev_up = cg.CGEventCreateMouseEvent(None, up_type, pt, btn)
        cg.CGEventSetFlags(ev_up, flags)
        cg.CGEventSetIntegerValueField(ev_up, kCGMouseEventClickState, i)
        cg.CGEventPost(kCGHIDEventTap, ev_up)
        cf.CFRelease(ev_up)
        if i < count:
            time.sleep(0.06)
    print(f"Mouse {button}-click (count={count}, shift={shift}, cmd={cmd}) at ({x}, {y}) -> actual cursor: {get_cursor_pos()}")


def mouse_drag(x1: float, y1: float, x2: float, y2: float, duration=0.6, steps=30):
    bring_to_front()
    p1 = CGPoint(x1, y1)
    mouse_move(x1, y1)
    time.sleep(0.1)
    ev_down = cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, p1, kCGMouseButtonLeft)
    cg.CGEventSetFlags(ev_down, 0)
    cg.CGEventPost(kCGHIDEventTap, ev_down)
    cf.CFRelease(ev_down)
    time.sleep(0.1)
    for i in range(1, steps + 1):
        t = i / float(steps)
        cx = x1 + (x2 - x1) * t
        cy = y1 + (y2 - y1) * t
        pt = CGPoint(cx, cy)
        cg.CGWarpMouseCursorPosition(pt)
        ev_drag = cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDragged, pt, kCGMouseButtonLeft)
        cg.CGEventSetFlags(ev_drag, 0)
        cg.CGEventPost(kCGHIDEventTap, ev_drag)
        cf.CFRelease(ev_drag)
        time.sleep(duration / steps)
    time.sleep(0.1)
    p2 = CGPoint(x2, y2)
    ev_up = cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, p2, kCGMouseButtonLeft)
    cg.CGEventSetFlags(ev_up, 0)
    cg.CGEventPost(kCGHIDEventTap, ev_up)
    cf.CFRelease(ev_up)
    print(f"Mouse dragged from ({x1}, {y1}) to ({x2}, {y2}) -> actual cursor: {get_cursor_pos()}")


def mouse_scroll(x: float, y: float, dy: int):
    bring_to_front()
    mouse_move(x, y)
    time.sleep(0.08)
    ev = cg.CGEventCreateScrollWheelEvent(None, kCGScrollEventUnitLine, 1, int(dy))
    cg.CGEventSetFlags(ev, 0)
    cg.CGEventPost(kCGHIDEventTap, ev)
    cf.CFRelease(ev)
    print(f"Mouse scrolled dy={dy} at ({x}, {y})")


def send_key(combo: str, focus_first=True):
    if focus_first:
        bring_to_front()
    parts = [p.strip().lower() for p in combo.split('+')]
    flags = 0
    key_name = parts[-1]
    for mod in parts[:-1]:
        if mod in ('cmd', 'command', 'super', 'meta'):
            flags |= kCGEventFlagMaskCommand
        elif mod in ('shift',):
            flags |= kCGEventFlagMaskShift
        elif mod in ('alt', 'option', 'opt'):
            flags |= kCGEventFlagMaskAlternate
        elif mod in ('ctrl', 'control'):
            flags |= kCGEventFlagMaskControl

    if key_name not in KEYCODES:
        raise ValueError(f"Unknown key: {key_name}. Supported: {sorted(KEYCODES.keys())}")
    kc = KEYCODES[key_name]
    ev_down = cg.CGEventCreateKeyboardEvent(None, kc, True)
    cg.CGEventSetFlags(ev_down, flags)
    cg.CGEventPost(kCGHIDEventTap, ev_down)
    cf.CFRelease(ev_down)
    time.sleep(0.05)
    ev_up = cg.CGEventCreateKeyboardEvent(None, kc, False)
    cg.CGEventSetFlags(ev_up, 0)
    cg.CGEventPost(kCGHIDEventTap, ev_up)
    cf.CFRelease(ev_up)
    print(f"Sent key combo: {combo}")


def type_unicode(text: str, select_all_first=False, press_enter=False, focus_first=True):
    if focus_first:
        bring_to_front()
    if select_all_first:
        send_key('cmd+a', focus_first=False)
        time.sleep(0.08)
    cg.CGEventKeyboardSetUnicodeString.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint16)]
    cg.CGEventKeyboardSetUnicodeString.restype = None
    utf16 = text.encode('utf-16-le')
    n_chars = len(utf16) // 2
    buf = (ctypes.c_uint16 * n_chars).from_buffer_copy(utf16)
    ev_down = cg.CGEventCreateKeyboardEvent(None, 0, True)
    cg.CGEventSetFlags(ev_down, 0)
    cg.CGEventKeyboardSetUnicodeString(ev_down, n_chars, buf)
    cg.CGEventPost(kCGHIDEventTap, ev_down)
    cf.CFRelease(ev_down)
    time.sleep(0.05)
    ev_up = cg.CGEventCreateKeyboardEvent(None, 0, False)
    cg.CGEventSetFlags(ev_up, 0)
    cg.CGEventKeyboardSetUnicodeString(ev_up, n_chars, buf)
    cg.CGEventPost(kCGHIDEventTap, ev_up)
    cf.CFRelease(ev_up)
    time.sleep(0.15)
    if press_enter:
        send_key('return', focus_first=False)
    print(f"Typed UTF-16 Unicode string ({len(text)} chars, select_all={select_all_first}, enter={press_enter}): {text}")


def paste_text(text: str, select_all_first=True, press_enter=False, focus_first=True):
    if focus_first:
        bring_to_front()
    proc = subprocess.Popen(['pbcopy'], stdin=subprocess.PIPE)
    proc.communicate(input=text.encode('utf-8'))
    time.sleep(0.08)
    if select_all_first:
        send_key('cmd+a', focus_first=False)
        time.sleep(0.1)
    send_key('cmd+v', focus_first=False)
    time.sleep(0.2)
    if press_enter:
        send_key('return', focus_first=False)
    print(f"Pasted UTF-8 text ({len(text)} chars): {text}")


def type_keys_in_field(x: float, y: float, text: str, press_enter: bool = True):
    """
    Double-click a ScreenFlow numeric field at (x, y), clear existing content via
    Right-Arrow + 8 Backspaces (to remove any '-', ',', or '%' that double-click word
    selection leaves behind), and send individual keycodes within the same process
    without triggering `bring_to_front()` or `cmd+a` (which ScreenFlow intercepts as
    Edit -> Select All Clips).
    """
    mouse_click(x, y, count=2, focus_first=False)
    time.sleep(0.1)
    send_key("right", focus_first=False)
    time.sleep(0.04)
    for _ in range(8):
        send_key("delete", focus_first=False)
        time.sleep(0.025)
    for ch in str(text):
        send_key(ch, focus_first=False)
        time.sleep(0.05)
    if press_enter:
        send_key("return", focus_first=False)
        time.sleep(0.25)


def collect_ax_nodes(elem, depth=0, max_depth=14, include_menubar=False, out=None):
    if out is None:
        out = []
    if depth > max_depth or len(out) > 2000:
        return out
    role = ax_get_str(elem, "AXRole") or ""
    if role == "AXMenuBar" and not include_menubar:
        return out
    title = ax_get_str(elem, "AXTitle") or ""
    desc = ax_get_str(elem, "AXDescription") or ""
    help_txt = ax_get_str(elem, "AXHelp") or ""
    val = ax_get_str(elem, "AXValue")
    val_str = str(val) if val is not None else ""
    pos = ax_get_point(elem)
    size = ax_get_size(elem)
    center = (round(pos[0] + size[0] / 2.0, 1), round(pos[1] + size[1] / 2.0, 1)) if (pos and size) else None
    out.append({
        "role": role,
        "title": title,
        "desc": desc,
        "help": help_txt,
        "val": val_str,
        "pos": pos,
        "size": size,
        "center": center,
    })
    res = ax_get_children(elem, "AXChildren")
    if res is not None:
        children, arr_ref = res
        for c in children:
            collect_ax_nodes(c, depth + 1, max_depth, include_menubar, out)
        cf.CFRelease(arr_ref)
    return out


def collect_active_nodes(pid: int, max_depth=14):
    """
    Collect AX nodes from the frontmost AXStandardWindow plus any floating panels
    (e.g., Clip Inspector, sheets, popups), ignoring background AXStandardWindows
    that may be exporting in parallel.
    """
    app = ax.AXUIElementCreateApplication(pid)
    wins = ax_get_attr(app, "AXWindows")
    out = []
    seen_standard = False
    for i in range(cf.CFArrayGetCount(wins) if wins else 0):
        w = cf.CFArrayGetValueAtIndex(wins, i)
        subrole = ax_get_str(w, "AXSubrole") or ""
        if subrole == "AXStandardWindow":
            if seen_standard:
                continue
            seen_standard = True
        collect_ax_nodes(w, depth=1, max_depth=max_depth, include_menubar=False, out=out)
    if wins:
        cf.CFRelease(wins)
    cf.CFRelease(app)
    return out


def close_clip_inspector(pid: int):
    app = ax.AXUIElementCreateApplication(pid)
    wins = ax_get_attr(app, "AXWindows")
    for i in range(cf.CFArrayGetCount(wins) if wins else 0):
        w = cf.CFArrayGetValueAtIndex(wins, i)
        if ax_get_str(w, "AXTitle") == "Clip Inspector":
            res = ax_get_children(w)
            if res:
                children, arr = res
                for ch in children:
                    if ax_get_str(ch, "AXRole") == "AXButton":
                        ax_perform_action(ch, "AXPress")
                cf.CFRelease(arr)
    if wins:
        cf.CFRelease(wins)
    cf.CFRelease(app)


def set_clip_scale_and_pos(pid: int, target_scale: int = None, pos_x: int = None, pos_y: int = None):
    """
    In Video Properties Tab, locate Scale: and Position: text fields and update them.
    """
    vnodes = collect_active_nodes(pid)

    if target_scale is not None:
        scale_lbl = next((n for n in vnodes if n["role"] == "AXStaticText" and n["val"] == "Scale:"), None)
        if scale_lbl and scale_lbl["center"]:
            sy = scale_lbl["center"][1]
            s_tf = next(
                (n for n in vnodes if n["role"] == "AXTextField" and n["center"] and abs(n["center"][1] - sy) < 10 and n["center"][0] > 1600),
                None
            )
            if s_tf and s_tf["val"].replace("%", "").strip() != str(target_scale):
                type_keys_in_field(s_tf["center"][0], s_tf["center"][1], str(target_scale), press_enter=True)

    if pos_x is not None or pos_y is not None:
        pos_lbl = next((n for n in vnodes if n["role"] == "AXStaticText" and n["val"] == "Position:"), None)
        if pos_lbl and pos_lbl["center"]:
            py = pos_lbl["center"][1]
            p_tfs = sorted(
                [n for n in vnodes if n["role"] == "AXTextField" and n["center"] and abs(n["center"][1] - py) < 10 and n["center"][0] > 1500],
                key=lambda x: x["center"][0]
            )
            if len(p_tfs) >= 2:
                x_tf, y_tf = p_tfs[0], p_tfs[1]
                if pos_x is not None and x_tf["val"].replace(",", "").strip() != str(pos_x):
                    type_keys_in_field(x_tf["center"][0], x_tf["center"][1], str(pos_x), press_enter=True)
                if pos_y is not None and y_tf["val"].replace(",", "").strip() != str(pos_y):
                    type_keys_in_field(y_tf["center"][0], y_tf["center"][1], str(pos_y), press_enter=True)


def run_polish_workflow(
    speed=115, width=3456, height=1944, volume=190,
    screen_y=64, cam_scale=50, cam_x=1288, cam_y=640,
    verify_shot=None
):
    """
    Single-process fast pipeline for Antigravity:
    1. Activate ScreenFlow & relocate off-screen windows to main display
    2. Identify timeline clips & apply target speed to each clip via Clip Inspector
    3. Set Canvas Crop dimensions (width x height) and align Screen Recording PPT frame (0, 64)
    4. Deselect all, select ONLY camera clip, set Audio Volume to target %
    5. Open Video Properties Tab, set Camera Scale to 50% & Top-Right Position (1288, 640),
       and enable Automatic Background Removal -> Blur
    6. Read back all final parameters and optionally save a verification screenshot
    """
    pid = cmd_activate()
    time.sleep(0.3)

    nodes = collect_active_nodes(pid)

    if any(n["role"] == "AXStaticText" and "Exporting:" in n["val"] for n in nodes):
        print("ABORT: Active ScreenFlow window is currently exporting a video. Do not interrupt active export.")
        sys.exit(1)

    clips = [n for n in nodes if n["role"] == "AXLayoutItem" and n["center"]]
    if len(clips) < 2:
        print(f"ERROR: Expected at least 2 timeline clips (screen + camera), found {len(clips)}")
        sys.exit(1)

    camera_clip = next((c for c in clips if "camera" in c["desc"].lower() or "facetime" in c["desc"].lower()), clips[0])
    screen_clip = next((c for c in clips if c is not camera_clip), clips[1])
    print(f"[Step 1] Found clips: Camera='{camera_clip['desc']}' at {camera_clip['center']}, Screen='{screen_clip['desc']}' at {screen_clip['center']}")

    # Step 2: Apply clip speed to both clips
    for idx, target_clip in enumerate([camera_clip, screen_clip]):
        cx, cy = 500.0, target_clip["center"][1]
        mouse_click(cx, cy, count=1, focus_first=False)
        time.sleep(0.25)
        cur_nodes = collect_active_nodes(pid)
        speed_field = next(
            (n for n in cur_nodes if n["role"] == "AXTextField" and "relative speed of the clip" in n["help"]),
            None
        )
        if not speed_field:
            mouse_click(cx, cy, button="right", count=1, focus_first=False)
            time.sleep(0.25)
            cmd_ax_press("Show Clip Inspector...")
            time.sleep(0.35)
            cur_nodes = collect_active_nodes(pid)
            speed_field = next(
                (n for n in cur_nodes if n["role"] == "AXTextField" and "relative speed of the clip" in n["help"]),
                None
            )
        if speed_field and speed_field["center"]:
            cur_val = speed_field["val"].replace("%", "").strip()
            try:
                already_set = abs(float(cur_val) - float(speed)) < 0.5
            except ValueError:
                already_set = False
            if not already_set:
                type_keys_in_field(speed_field["center"][0], speed_field["center"][1], str(speed), press_enter=True)
                time.sleep(0.3)
        print(f"[Step 2] Configured speed={speed}% for clip {idx + 1}: '{target_clip['desc']}'")

    close_clip_inspector(pid)
    time.sleep(0.2)

    # Step 3: Set canvas dimensions
    cmd_ax_press("Canvas Crop")
    time.sleep(0.35)
    crop_nodes = collect_active_nodes(pid)
    canvas_label = next((n for n in crop_nodes if n["role"] == "AXStaticText" and n["val"] == "Canvas:"), None)
    if canvas_label and canvas_label["center"]:
        cx0, cy = canvas_label["center"][0], canvas_label["center"][1]
        tf_nodes = sorted(
            [n for n in crop_nodes if n["role"] == "AXTextField" and n["center"] and abs(n["center"][1] - cy) < 15 and cx0 < n["center"][0] < cx0 + 250],
            key=lambda x: x["center"][0]
        )
        if len(tf_nodes) >= 2:
            w_field, h_field = tf_nodes[0], tf_nodes[1]
            if w_field["val"].strip() != str(width):
                type_keys_in_field(w_field["center"][0], w_field["center"][1], str(width), press_enter=True)
            if h_field["val"].strip() != str(height):
                type_keys_in_field(h_field["center"][0], h_field["center"][1], str(height), press_enter=True)
            # Find rightmost green check commit button inside the Canvas Crop bar (within cx0..cx0+560)
            btns = sorted(
                [n for n in crop_nodes if n["role"] == "AXButton" and n["center"] and abs(n["center"][1] - cy) < 15 and cx0 < n["center"][0] < cx0 + 560],
                key=lambda x: x["center"][0]
            )
            if btns:
                mouse_click(btns[-1]["center"][0], btns[-1]["center"][1], count=1, focus_first=False)
                time.sleep(0.3)
    print(f"[Step 3a] Set Canvas dimensions to {width} x {height}")

    # Step 3b: Align Screen Recording PPT frame to fit 1944 Canvas height (Position: 0, 64)
    mouse_click(500.0, 990.0, count=1, focus_first=False)
    time.sleep(0.2)
    mouse_click(500.0, screen_clip["center"][1], count=1, focus_first=False)
    time.sleep(0.25)
    cmd_ax_press("Video Properties Tab")
    time.sleep(0.3)
    set_clip_scale_and_pos(pid, target_scale=100, pos_x=0, pos_y=screen_y)
    print(f"[Step 3b] Aligned Screen Recording PPT frame to Position=(0, {screen_y}), Scale=100%")

    # Step 4: Deselect all, select ONLY camera clip, set Audio Volume
    mouse_click(500.0, 990.0, count=1, focus_first=False)
    time.sleep(0.2)
    mouse_click(500.0, camera_clip["center"][1], count=1, focus_first=False)
    time.sleep(0.25)
    cmd_ax_press("Audio Properties Tab")
    time.sleep(0.3)
    aud_nodes = collect_active_nodes(pid)
    vol_field = next(
        (n for n in aud_nodes if n["role"] == "AXTextField" and n["help"].startswith("The Volume of the selected clip")),
        None
    )
    if vol_field and vol_field["center"]:
        type_keys_in_field(vol_field["center"][0], vol_field["center"][1], str(volume), press_enter=True)
        time.sleep(0.25)
    print(f"[Step 4] Set Camera Audio Volume to {volume}%")

    # Step 5: Open Video Properties Tab, set Camera Scale=50% & Top-Right Position=(1288, 640), and apply Automatic Background Removal -> Blur
    cmd_ax_press("Video Properties Tab")
    time.sleep(0.3)
    set_clip_scale_and_pos(pid, target_scale=cam_scale, pos_x=cam_x, pos_y=cam_y)
    print(f"[Step 5a] Set Camera Overlay Scale={cam_scale}%, Top-Right Position=({cam_x}, {cam_y})")
    vid_nodes = collect_active_nodes(pid)
    auto_bg_cb = next(
        (n for n in vid_nodes if n["role"] == "AXCheckBox" and n["title"] == "Automatic Background Removal"),
        None
    )
    if not auto_bg_cb:
        cmd_ax_press("Add Video Filter")
        time.sleep(0.4)
        sheet_nodes = collect_active_nodes(pid)
        auto_item = next((n for n in sheet_nodes if n["role"] == "AXGroup" and n["desc"] == "Automatic" and n["center"]), None)
        add_btn = next((n for n in sheet_nodes if n["role"] == "AXButton" and n["title"] == "Add" and n["center"]), None)
        if auto_item and add_btn:
            mouse_click(auto_item["center"][0], auto_item["center"][1], count=1, focus_first=False)
            time.sleep(0.2)
            mouse_click(add_btn["center"][0], add_btn["center"][1], count=1, focus_first=False)
            time.sleep(0.45)
        vid_nodes = collect_active_nodes(pid)
        auto_bg_cb = next(
            (n for n in vid_nodes if n["role"] == "AXCheckBox" and n["title"] == "Automatic Background Removal"),
            None
        )

    if auto_bg_cb and auto_bg_cb["val"] in ("0", "0.0", "False") and auto_bg_cb["center"]:
        mouse_click(auto_bg_cb["center"][0], auto_bg_cb["center"][1], count=1, focus_first=False)
        time.sleep(0.2)

    bg_label = next((n for n in vid_nodes if n["role"] == "AXStaticText" and n["val"] == "Background:"), None)
    if bg_label and bg_label["center"]:
        by = bg_label["center"][1]
        bg_popup = next(
            (n for n in vid_nodes if n["role"] == "AXPopUpButton" and n["center"] and abs(n["center"][1] - by) < 12),
            None
        )
        if bg_popup and bg_popup["val"] != "Blur":
            mouse_click(bg_popup["center"][0], bg_popup["center"][1], count=1, focus_first=False)
            time.sleep(0.25)
            app = ax.AXUIElementCreateApplication(pid)
            find_and_press_ax(app, "Blur", max_depth=16, include_menubar=False, role_filter="AXMenuItem")
            cf.CFRelease(app)
            time.sleep(0.5)
    print("[Step 5] Enabled Automatic Background Removal -> Background: Blur")

    # Step 6: Verification summary
    final_nodes = collect_active_nodes(pid)
    final_clips = [n for n in final_nodes if n["role"] == "AXLayoutItem"]
    dur_txt = next((n["val"] for n in final_nodes if n["role"] == "AXStaticText" and n["val"].startswith("Duration:")), "")
    bg_popup_final = next((n["val"] for n in final_nodes if n["role"] == "AXPopUpButton" and n["val"] in ("Blur", "Clear")), "")
    print("=== [Step 6] Verification Summary ===")
    for fc in final_clips:
        print(f"  Clip '{fc['desc']}': pos={fc['pos']} size={fc['size']}")
    print(f"  Timeline {dur_txt}")
    print(f"  Background Removal Mode: {bg_popup_final}")
    if verify_shot:
        cmd_screenshot(verify_shot)


def add_post_args(p):
    p.add_argument("--wait", type=float, default=0.6, help="Wait seconds before post-inspect")
    p.add_argument("--ax", action="store_true", help="Dump AX tree after action")
    p.add_argument("--ax-depth", type=int, default=12, help="Max AX depth for --ax")
    p.add_argument("--ax-filter", default=None, help="Filter AX output by keyword")
    p.add_argument("--ax-bbox", default=None, help="Filter AX output by x1,y1,x2,y2 bounding box")
    p.add_argument("--shot", default=None, help="Save 1:1 logical screenshot to path after action")
    p.add_argument("--shot-rect", default=None, help="Optional x,y,w,h crop rect for --shot")


def cmd_probe(x1: float, y1: float, x2: float, y2: float, step: float = 15.0):
    pid = get_screenflow_pid()
    if not pid:
        print("ERROR: ScreenFlow not running")
        return
    app_elem = ax.AXUIElementCreateApplication(pid)
    y = y1
    while y <= y2:
        x = x1
        while x <= x2:
            out = ctypes.c_void_p()
            err = ax.AXUIElementCopyElementAtPosition(app_elem, ctypes.c_float(x), ctypes.c_float(y), ctypes.byref(out))
            if err == 0 and out.value:
                role = ax_get_str(out, "AXRole")
                title = ax_get_str(out, "AXTitle")
                desc = ax_get_str(out, "AXDescription")
                help_txt = ax_get_str(out, "AXHelp")
                val = ax_get_str(out, "AXValue")
                pos = ax_get_point(out)
                sz = ax_get_size(out)
                print(f"({x},{y}) -> [{role}] title={title} desc={desc} help={help_txt} val={val} pos={pos} sz={sz}")
                cf.CFRelease(out)
            x += step
        y += step
    cf.CFRelease(app_elem)


def main():
    parser = argparse.ArgumentParser(description="macOS Computer Use CLI for ScreenFlow in Antigravity")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_perm = sub.add_parser("check-permissions")
    p_perm.add_argument("--prompt", action="store_true", help="Request Screen Recording permission")
    add_post_args(p_perm)

    p_list = sub.add_parser("list-apps")
    add_post_args(p_list)

    p_act = sub.add_parser("activate")
    add_post_args(p_act)

    p_ax = sub.add_parser("ax-state")
    p_ax.add_argument("--filter", default=None, help="Filter lines by substring (matches title, desc, help, value, id)")
    p_ax.add_argument("--bbox", default=None, help="Filter by center point inside x1,y1,x2,y2")
    p_ax.add_argument("--depth", type=int, default=12, help="Max traversal depth")
    p_ax.add_argument("--head", type=int, default=None, help="Show only first N lines")
    p_ax.add_argument("--include-menubar", action="store_true", help="Include AXMenuBar in output")
    add_post_args(p_ax)

    p_probe = sub.add_parser("probe")
    p_probe.add_argument("x1", type=float)
    p_probe.add_argument("y1", type=float)
    p_probe.add_argument("x2", type=float)
    p_probe.add_argument("y2", type=float)
    p_probe.add_argument("--step", type=float, default=15.0)
    add_post_args(p_probe)

    p_press = sub.add_parser("ax-press")
    p_press.add_argument("keyword", help="Title, desc, help, or id of AX element to AXPress")
    add_post_args(p_press)

    p_shot = sub.add_parser("screenshot")
    p_shot.add_argument("out", help="Output PNG file path")
    p_shot.add_argument("--rect", default=None, help="Optional logical crop x,y,w,h")
    add_post_args(p_shot)

    for name in ("click", "double-click", "right-click", "move"):
        p = sub.add_parser(name)
        p.add_argument("x", type=float)
        p.add_argument("y", type=float)
        if name in ("click", "double-click"):
            p.add_argument("--shift", action="store_true", help="Hold Shift key during click (for additive selection)")
            p.add_argument("--cmd", action="store_true", help="Hold Command key during click (for additive selection)")
        add_post_args(p)

    p_drag = sub.add_parser("drag")
    p_drag.add_argument("x1", type=float)
    p_drag.add_argument("y1", type=float)
    p_drag.add_argument("x2", type=float)
    p_drag.add_argument("y2", type=float)
    p_drag.add_argument("--duration", type=float, default=0.6)
    add_post_args(p_drag)

    p_scroll = sub.add_parser("scroll")
    p_scroll.add_argument("x", type=float)
    p_scroll.add_argument("y", type=float)
    p_scroll.add_argument("dy", type=int, help="Scroll lines (negative = down, positive = up)")
    add_post_args(p_scroll)

    p_key = sub.add_parser("key")
    p_key.add_argument("combo", help="Key combo, e.g. cmd+a, return, escape, tab")
    add_post_args(p_key)

    p_type = sub.add_parser("type")
    p_type.add_argument("text", help="Text or numeric value to type via CGEvent Unicode injection")
    p_type.add_argument("--select-all", action="store_true", help="Send cmd+a before typing")
    p_type.add_argument("--enter", action="store_true", help="Send return after typing")
    add_post_args(p_type)

    p_paste = sub.add_parser("paste")
    p_paste.add_argument("text", help="UTF-8 string to copy and paste")
    p_paste.add_argument("--no-select", action="store_true", help="Do not send cmd+a before cmd+v")
    p_paste.add_argument("--enter", action="store_true", help="Send return after pasting")
    add_post_args(p_paste)

    p_ft = sub.add_parser("field-type")
    p_ft.add_argument("x", type=float, help="Field center X")
    p_ft.add_argument("y", type=float, help="Field center Y")
    p_ft.add_argument("text", help="Numeric/ASCII value to double-click and type key-by-key without cmd+a")
    p_ft.add_argument("--no-enter", action="store_true", help="Do not send return after typing")
    add_post_args(p_ft)

    p_polish = sub.add_parser("polish")
    p_polish.add_argument("--speed", type=int, default=115, help="Target clip speed percentage (default: 115)")
    p_polish.add_argument("--width", type=int, default=3456, help="Target canvas width (default: 3456)")
    p_polish.add_argument("--height", type=int, default=1944, help="Target canvas height (default: 1944)")
    p_polish.add_argument("--volume", type=int, default=190, help="Target camera audio volume percentage (default: 190)")
    p_polish.add_argument("--verify-shot", default=None, help="Path to save final verification screenshot")
    add_post_args(p_polish)

    args = parser.parse_args()

    if args.cmd == "check-permissions":
        cmd_check_permissions(prompt=args.prompt)
    elif args.cmd == "list-apps":
        cmd_list_apps()
    elif args.cmd == "activate":
        cmd_activate()
    elif args.cmd == "ax-state":
        cmd_ax_state(
            filter_text=args.filter, bbox_str=args.bbox,
            max_depth=args.depth, include_menubar=args.include_menubar, head=args.head
        )
    elif args.cmd == "probe":
        cmd_probe(args.x1, args.y1, args.x2, args.y2, step=args.step)
    elif args.cmd == "ax-press":
        cmd_ax_press(args.keyword)
    elif args.cmd == "screenshot":
        cmd_screenshot(args.out, rect_str=args.rect)
    elif args.cmd == "click":
        mouse_click(args.x, args.y, button="left", count=1, shift=args.shift, cmd=args.cmd)
    elif args.cmd == "double-click":
        mouse_click(args.x, args.y, button="left", count=2, shift=args.shift, cmd=args.cmd)
    elif args.cmd == "right-click":
        mouse_click(args.x, args.y, button="right", count=1)
    elif args.cmd == "move":
        mouse_move(args.x, args.y)
        print(f"Mouse moved to ({args.x}, {args.y}) -> actual cursor: {get_cursor_pos()}")
    elif args.cmd == "drag":
        mouse_drag(args.x1, args.y1, args.x2, args.y2, duration=args.duration)
    elif args.cmd == "scroll":
        mouse_scroll(args.x, args.y, args.dy)
    elif args.cmd == "key":
        send_key(args.combo)
    elif args.cmd == "type":
        type_unicode(args.text, select_all_first=args.select_all, press_enter=args.enter)
    elif args.cmd == "paste":
        paste_text(args.text, select_all_first=not args.no_select, press_enter=args.enter)
    elif args.cmd == "field-type":
        bring_to_front()
        time.sleep(0.2)
        type_keys_in_field(args.x, args.y, args.text, press_enter=not args.no_enter)
    elif args.cmd == "polish":
        run_polish_workflow(
            speed=args.speed, width=args.width, height=args.height,
            volume=args.volume, verify_shot=args.verify_shot
        )

    if args.ax or args.shot:
        if args.wait > 0:
            time.sleep(args.wait)
        if args.ax:
            cmd_ax_state(filter_text=args.ax_filter, bbox_str=args.ax_bbox, max_depth=args.ax_depth, head=getattr(args, 'head', None))
        if args.shot:
            cmd_screenshot(args.shot, rect_str=args.shot_rect)


if __name__ == "__main__":
    main()
