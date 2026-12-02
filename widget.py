"""Windows 10 transparent desktop widget for Lunar Nine Dots."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw

from lunar_logic import SEASON_PALETTES, LunarStageInfo, SeasonRule, get_lunar_stage
from renderer import SizePreset, WallpaperMode, compute_canvas_size, render_nine_dots, to_premultiplied_bgra

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"
VBS_LAUNCHER = APP_DIR / "启动小组件.vbs"
STARTUP_DIR = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
STARTUP_VBS = STARTUP_DIR / "LunarNineDots.vbs"
MUTEX_NAME = "Local\\LunarNineDotsDesktopWidget_v1"

LayerMode = Literal["desktop", "bottom", "topmost"]

# Win32 constants
WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

GWL_EXSTYLE = -20
GWLP_HWNDPARENT = -8

SW_SHOWNOACTIVATE = 4
HWND_BOTTOM = wt.HWND(1)
HWND_TOPMOST = wt.HWND(-1)
HWND_NOTOPMOST = wt.HWND(-2)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
DIB_RGB_COLORS = 0

WM_DESTROY = 0x0002
WM_SIZE = 0x0005
WM_WINDOWPOSCHANGING = 0x0046
WM_NCHITTEST = 0x0084
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MOUSEMOVE = 0x0200
WM_RBUTTONUP = 0x0205
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_TIMECHANGE = 0x001E
WM_POWERBROADCAST = 0x0218
WM_DPICHANGED = 0x02E0
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 1
WM_NULL = 0x0000

HTCLIENT = 1
PBT_APMRESUMEAUTOMATIC = 0x0012
SPI_GETWORKAREA = 0x0030

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

MF_STRING = 0x00000000
MF_GRAYED = 0x00000001
MF_CHECKED = 0x00000008
MF_POPUP = 0x00000010
MF_SEPARATOR = 0x00000800
TPM_RIGHTBUTTON = 0x0002
TPM_BOTTOMALIGN = 0x0020

IDC_ARROW = 32512
ERROR_ALREADY_EXISTS = 183
TIMER_CHECK_DATE = 1

# Menu command IDs
CMD_SIZE_SMALL = 1001
CMD_SIZE_MEDIUM = 1002
CMD_SIZE_LARGE = 1003
CMD_WP_AUTO = 1011
CMD_WP_DARK = 1012
CMD_WP_LIGHT = 1013
CMD_SEASON_SOLAR = 1021
CMD_SEASON_GREGORIAN = 1022
CMD_LAYER_DESKTOP = 1031
CMD_LAYER_BOTTOM = 1032
CMD_LAYER_TOPMOST = 1033
CMD_TOGGLE_LOCK = 1041
CMD_POS_BOTTOM_RIGHT = 1042
CMD_CENTER_RESET = 1043
CMD_TOGGLE_STARTUP = 1044
CMD_REFRESH = 1045
CMD_EXIT = 1099

LRESULT = ctypes.c_ssize_t
LONG_PTR = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wt.DWORD * 3),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


class WINDOWPOS(ctypes.Structure):
    _fields_ = [
        ("hwnd", wt.HWND),
        ("hwndInsertAfter", wt.HWND),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("cx", ctypes.c_int),
        ("cy", ctypes.c_int),
        ("flags", wt.UINT),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wt.BOOL),
        ("xHotspot", wt.DWORD),
        ("yHotspot", wt.DWORD),
        ("hbmMask", wt.HBITMAP),
        ("hbmColor", wt.HBITMAP),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hWnd", wt.HWND),
        ("uID", wt.UINT),
        ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT),
        ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD),
        ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256),
        ("uVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64),
        ("dwInfoFlags", wt.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wt.HICON),
    ]


def _setup_win32_signatures() -> None:
    user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.RegisterClassW.restype = wt.ATOM
    user32.CreateWindowExW.argtypes = [
        wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
    ]
    user32.CreateWindowExW.restype = wt.HWND
    user32.UpdateLayeredWindow.argtypes = [
        wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
        wt.HDC, ctypes.POINTER(wt.POINT), wt.COLORREF,
        ctypes.POINTER(BLENDFUNCTION), wt.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wt.BOOL
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wt.BOOL
    user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
    user32.SetWindowPos.restype = wt.BOOL
    user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = LONG_PTR
    user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, LONG_PTR]
    user32.SetWindowLongPtrW.restype = LONG_PTR
    user32.GetDC.argtypes = [wt.HWND]
    user32.GetDC.restype = wt.HDC
    user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
    user32.GetCursorPos.restype = wt.BOOL
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowRect.restype = wt.BOOL
    user32.GetShellWindow.argtypes = []
    user32.GetShellWindow.restype = wt.HWND
    user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
    user32.FindWindowW.restype = wt.HWND
    user32.LoadCursorW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
    user32.LoadCursorW.restype = wt.HANDLE
    user32.SetCapture.argtypes = [wt.HWND]
    user32.SetCapture.restype = wt.HWND
    user32.ReleaseCapture.argtypes = []
    user32.ReleaseCapture.restype = wt.BOOL
    user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
    user32.SetTimer.restype = ctypes.c_size_t
    user32.CreatePopupMenu.argtypes = []
    user32.CreatePopupMenu.restype = wt.HMENU
    user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
    user32.AppendMenuW.restype = wt.BOOL
    user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.LPVOID]
    user32.TrackPopupMenu.restype = wt.BOOL
    user32.DestroyMenu.argtypes = [wt.HMENU]
    user32.DestroyMenu.restype = wt.BOOL
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.SetForegroundWindow.restype = wt.BOOL
    user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.PostMessageW.restype = wt.BOOL
    user32.CreateIconIndirect.argtypes = [ctypes.POINTER(ICONINFO)]
    user32.CreateIconIndirect.restype = wt.HICON
    user32.DestroyIcon.argtypes = [wt.HICON]
    user32.DestroyIcon.restype = wt.BOOL
    user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
    user32.SystemParametersInfoW.restype = wt.BOOL
    user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
    user32.GetMessageW.restype = wt.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
    user32.TranslateMessage.restype = wt.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.PostQuitMessage.restype = None
    user32.DestroyWindow.argtypes = [wt.HWND]
    user32.DestroyWindow.restype = wt.BOOL

    gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
    gdi32.CreateCompatibleDC.restype = wt.HDC
    gdi32.DeleteDC.argtypes = [wt.HDC]
    gdi32.DeleteDC.restype = wt.BOOL
    gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    gdi32.SelectObject.restype = wt.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
    gdi32.DeleteObject.restype = wt.BOOL
    gdi32.CreateDIBSection.argtypes = [
        wt.HDC, ctypes.POINTER(BITMAPINFO), wt.UINT,
        ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD,
    ]
    gdi32.CreateDIBSection.restype = wt.HBITMAP
    gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wt.UINT, wt.UINT, ctypes.c_void_p]
    gdi32.CreateBitmap.restype = wt.HBITMAP

    kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wt.HMODULE
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    kernel32.CreateMutexW.restype = wt.HANDLE
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.CloseHandle.restype = wt.BOOL

    shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    shell32.Shell_NotifyIconW.restype = wt.BOOL


def _enable_dpi_awareness() -> None:
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def _get_dpi_scale(hwnd: wt.HWND | None = None) -> float:
    try:
        if hwnd and hasattr(user32, "GetDpiForWindow"):
            user32.GetDpiForWindow.argtypes = [wt.HWND]
            user32.GetDpiForWindow.restype = wt.UINT
            dpi = user32.GetDpiForWindow(hwnd)
            if dpi:
                return dpi / 96.0
    except Exception:
        pass
    hdc = user32.GetDC(None)
    try:
        gdi32.GetDeviceCaps.argtypes = [wt.HDC, ctypes.c_int]
        gdi32.GetDeviceCaps.restype = ctypes.c_int
        dpi = gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
        return (dpi / 96.0) if dpi else 1.0
    finally:
        user32.ReleaseDC(None, hdc)


@dataclass
class WidgetConfig:
    x: int | None = None
    y: int | None = None
    size: SizePreset = "small"
    wallpaper_mode: WallpaperMode = "auto"
    season_rule: SeasonRule = "solar_term"
    layer_mode: LayerMode = "topmost"
    locked: bool = True

    @classmethod
    def load(cls) -> "WidgetConfig":
        if CONFIG_PATH.exists():
            try:
                raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                return cls(
                    x=raw.get("x"),
                    y=raw.get("y"),
                    size=raw.get("size", "small") if raw.get("size") in ("small", "medium", "large") else "small",
                    wallpaper_mode=(
                        raw.get("wallpaper_mode", "auto")
                        if raw.get("wallpaper_mode") in ("auto", "dark", "light")
                        else "auto"
                    ),
                    season_rule=(
                        raw.get("season_rule", "solar_term")
                        if raw.get("season_rule") in ("solar_term", "gregorian")
                        else "solar_term"
                    ),
                    layer_mode=(
                        raw.get("layer_mode", "topmost")
                        if raw.get("layer_mode") in ("desktop", "bottom", "topmost")
                        else "topmost"
                    ),
                    locked=bool(raw.get("locked", True)),
                )
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        CONFIG_PATH.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


def _create_dib_from_rgba(img: Image.Image) -> tuple[wt.HBITMAP, int, int]:
    w, h = img.size
    data = to_premultiplied_bgra(img)

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = w
    bmi.bmiHeader.biHeight = -h  # top-down DIB
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = DIB_RGB_COLORS

    bits = ctypes.c_void_p()
    screen_dc = user32.GetDC(None)
    try:
        hbmp = gdi32.CreateDIBSection(screen_dc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
    finally:
        user32.ReleaseDC(None, screen_dc)

    if not hbmp:
        raise ctypes.WinError(ctypes.get_last_error())
    ctypes.memmove(bits, data, len(data))
    return hbmp, w, h


def _create_tray_icon(rgb: tuple[int, int, int]) -> wt.HICON:
    """Create a 32x32 single-dot tray icon in the current season color."""
    size = 32
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    r, g, b = rgb
    # Soft outer halo + crisp seasonal dot.
    draw.ellipse([2, 2, size - 2, size - 2], fill=(r, g, b, 75))
    draw.ellipse([7, 7, size - 7, size - 7], fill=(r, g, b, 255))

    hbmp_color, _, _ = _create_dib_from_rgba(img)
    hbmp_mask = gdi32.CreateBitmap(size, size, 1, 1, None)
    try:
        ii = ICONINFO()
        ii.fIcon = True
        ii.xHotspot = 0
        ii.yHotspot = 0
        ii.hbmMask = hbmp_mask
        ii.hbmColor = hbmp_color
        return user32.CreateIconIndirect(ctypes.byref(ii))
    finally:
        gdi32.DeleteObject(hbmp_color)
        gdi32.DeleteObject(hbmp_mask)


def _is_startup_enabled() -> bool:
    return STARTUP_VBS.exists()


def _toggle_startup() -> bool:
    if STARTUP_VBS.exists():
        STARTUP_VBS.unlink(missing_ok=True)
        return False
    STARTUP_DIR.mkdir(parents=True, exist_ok=True)
    # Write a lightweight VBS launcher pointing to widget.py with pythonw.exe.
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)
    target = APP_DIR / "widget.py"
    vbs = (
        'Set WshShell = CreateObject("WScript.Shell")\n'
        f'WshShell.Run """{pythonw}"" ""{target}""", 0, False\n'
    )
    STARTUP_VBS.write_text(vbs, encoding="utf-8")
    return True


def _get_work_area() -> tuple[int, int, int, int]:
    rect = wt.RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
    return rect.left, rect.top, rect.right, rect.bottom


def _hmenu_id(hmenu: wt.HMENU) -> int:
    return ctypes.cast(hmenu, ctypes.c_void_p).value or 0


class LunarNineDotsWidget:
    """Manages the layered desktop window, tray icon, drag interactions, and daily refresh."""

    def __init__(self) -> None:
        self.cfg = WidgetConfig.load()
        self.hwnd: wt.HWND | None = None
        self.tray_icon: wt.HICON | None = None
        self.tray_added = False
        self.dpi_scale = 1.0
        self.stage_info: LunarStageInfo = get_lunar_stage(season_rule=self.cfg.season_rule)
        self.last_date: date = self.stage_info.solar_date

        self._dragging = False
        self._drag_offset_x = 0
        self._drag_offset_y = 0
        self._wndproc_ref = WNDPROC(self._wnd_proc)

    def run(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        class_name = "LunarNineDotsWidgetClass"

        wc = WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.hCursor = user32.LoadCursorW(None, ctypes.cast(IDC_ARROW, wt.LPCWSTR))
        wc.lpszClassName = class_name
        user32.RegisterClassW(ctypes.byref(wc))

        self.dpi_scale = _get_dpi_scale(None)
        w, h = compute_canvas_size(self.cfg.size, self.dpi_scale)
        if self.cfg.x is None or self.cfg.y is None:
            self.cfg.x, self.cfg.y = self._bottom_right_position(w, h)
            self.cfg.save()
        else:
            self.cfg.x, self.cfg.y = self._clamp_position(self.cfg.x, self.cfg.y, w, h)

        ex_style = WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        if self.cfg.locked:
            ex_style |= WS_EX_TRANSPARENT

        self.hwnd = user32.CreateWindowExW(
            ex_style,
            class_name,
            "农历九段",
            WS_POPUP,
            self.cfg.x,
            self.cfg.y,
            w,
            h,
            None,
            None,
            hinst,
            None,
        )
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())

        self.dpi_scale = _get_dpi_scale(self.hwnd)
        self._apply_layer_mode()
        self._render_and_update(force_reposition=True)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        self._sync_tray_icon(add=True)
        user32.SetTimer(self.hwnd, TIMER_CHECK_DATE, 30_000, None)

        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _bottom_right_position(self, w: int, h: int) -> tuple[int, int]:
        left, top, right, bottom = _get_work_area()
        margin_x = round(8 * self.dpi_scale)
        margin_y = round(4 * self.dpi_scale)
        x = max(left, right - w - margin_x)
        y = max(top, bottom - h - margin_y)
        return x, y

    def _top_center_position(self, w: int, h: int) -> tuple[int, int]:
        left, top, right, bottom = _get_work_area()
        x = left + (right - left - w) // 2
        y = top + int((bottom - top) * 0.14)
        return x, y

    def _clamp_position(self, x: int, y: int, w: int, h: int) -> tuple[int, int]:
        left, top, right, bottom = _get_work_area()
        cx = max(left, min(x, right - w))
        cy = max(top, min(y, bottom - h))
        return cx, cy

    def _apply_layer_mode(self) -> None:
        if not self.hwnd:
            return
        if self.cfg.layer_mode == "desktop":
            shell_hwnd = user32.GetShellWindow() or user32.FindWindowW("Progman", None)
            if shell_hwnd:
                user32.SetWindowLongPtrW(self.hwnd, GWLP_HWNDPARENT, shell_hwnd)
            user32.SetWindowPos(
                self.hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
        elif self.cfg.layer_mode == "bottom":
            user32.SetWindowLongPtrW(self.hwnd, GWLP_HWNDPARENT, 0)
            user32.SetWindowPos(
                self.hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
            user32.SetWindowPos(
                self.hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
        else:
            user32.SetWindowLongPtrW(self.hwnd, GWLP_HWNDPARENT, 0)
            user32.SetWindowPos(
                self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )

    def _apply_lock_style(self) -> None:
        if not self.hwnd:
            return
        ex_style = user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        if self.cfg.locked:
            ex_style |= WS_EX_TRANSPARENT
        else:
            ex_style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, ex_style)
        user32.SetWindowPos(
            self.hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED | 0x0004
        )

    def _refresh_stage(self) -> None:
        self.stage_info = get_lunar_stage(season_rule=self.cfg.season_rule)
        self.last_date = self.stage_info.solar_date
        self._render_and_update()
        self._sync_tray_icon(add=False)

    def _render_and_update(self, force_reposition: bool = False) -> None:
        if not self.hwnd:
            return
        img = render_nine_dots(
            self.stage_info.stage,
            self.stage_info.season,
            size_preset=self.cfg.size,
            wallpaper_mode=self.cfg.wallpaper_mode,
            dpi_scale=self.dpi_scale,
            clickable_strip=not self.cfg.locked,
        )
        hbmp, w, h = _create_dib_from_rgba(img)
        if force_reposition or self.cfg.x is None or self.cfg.y is None:
            x, y = self._clamp_position(self.cfg.x or 0, self.cfg.y or 0, w, h)
            self.cfg.x, self.cfg.y = x, y
        else:
            x, y = self.cfg.x, self.cfg.y

        screen_dc = user32.GetDC(None)
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        old_bmp = gdi32.SelectObject(mem_dc, hbmp)
        try:
            pt_dst = wt.POINT(x, y)
            sz = wt.SIZE(w, h)
            pt_src = wt.POINT(0, 0)
            blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
            user32.UpdateLayeredWindow(
                self.hwnd,
                screen_dc,
                ctypes.byref(pt_dst),
                ctypes.byref(sz),
                mem_dc,
                ctypes.byref(pt_src),
                0,
                ctypes.byref(blend),
                ULW_ALPHA,
            )
        finally:
            gdi32.SelectObject(mem_dc, old_bmp)
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(None, screen_dc)

    def _sync_tray_icon(self, add: bool) -> None:
        if not self.hwnd:
            return
        palette = SEASON_PALETTES[self.stage_info.season]
        new_icon = _create_tray_icon(palette.color_rgb)
        tip = (
            f"农历九段 · {self.stage_info.lunar_month_zh}{self.stage_info.lunar_day_zh}"
            f" · 第 {self.stage_info.stage}/9 段 · {self.stage_info.season_zh}"
        )
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = new_icon
        nid.szTip = tip[:127]

        cmd = NIM_ADD if add or not self.tray_added else NIM_MODIFY
        shell32.Shell_NotifyIconW(cmd, ctypes.byref(nid))
        self.tray_added = True
        if self.tray_icon:
            user32.DestroyIcon(self.tray_icon)
        self.tray_icon = new_icon

    def _remove_tray_icon(self) -> None:
        if self.tray_added and self.hwnd:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
            self.tray_added = False
        if self.tray_icon:
            user32.DestroyIcon(self.tray_icon)
            self.tray_icon = None

    def _show_context_menu(self) -> None:
        if not self.hwnd:
            return
        menu = user32.CreatePopupMenu()
        size_menu = user32.CreatePopupMenu()
        wp_menu = user32.CreatePopupMenu()
        season_menu = user32.CreatePopupMenu()
        layer_menu = user32.CreatePopupMenu()

        info = self.stage_info
        status_text = (
            f"农历{info.lunar_month_zh}{info.lunar_day_zh}（{info.lunar_month_days}天）"
            f"· 第 {info.stage}/9 段 · {info.season_zh}（{info.solar_term}）"
        )
        user32.AppendMenuW(menu, MF_STRING | MF_GRAYED, 0, status_text)
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)

        for label, cmd, val in [
            ("小（低调）", CMD_SIZE_SMALL, "small"),
            ("中", CMD_SIZE_MEDIUM, "medium"),
            ("大", CMD_SIZE_LARGE, "large"),
        ]:
            flags = MF_STRING | (MF_CHECKED if self.cfg.size == val else 0)
            user32.AppendMenuW(size_menu, flags, cmd, label)
        user32.AppendMenuW(menu, MF_POPUP, _hmenu_id(size_menu), "圆点尺寸")

        for label, cmd, val in [
            ("自适应壁纸", CMD_WP_AUTO, "auto"),
            ("深色壁纸", CMD_WP_DARK, "dark"),
            ("浅色壁纸", CMD_WP_LIGHT, "light"),
        ]:
            flags = MF_STRING | (MF_CHECKED if self.cfg.wallpaper_mode == val else 0)
            user32.AppendMenuW(wp_menu, flags, cmd, label)
        user32.AppendMenuW(menu, MF_POPUP, _hmenu_id(wp_menu), "壁纸适配")

        for label, cmd, val in [
            ("传统节气（立春/立夏/立秋/立冬）", CMD_SEASON_SOLAR, "solar_term"),
            ("公历月份（3-5/6-8/9-11/12-2）", CMD_SEASON_GREGORIAN, "gregorian"),
        ]:
            flags = MF_STRING | (MF_CHECKED if self.cfg.season_rule == val else 0)
            user32.AppendMenuW(season_menu, flags, cmd, label)
        user32.AppendMenuW(menu, MF_POPUP, _hmenu_id(season_menu), "四季切换依据")

        for label, cmd, val in [
            ("始终置顶（随时可见）", CMD_LAYER_TOPMOST, "topmost"),
            ("嵌入桌面", CMD_LAYER_DESKTOP, "desktop"),
            ("普通底层", CMD_LAYER_BOTTOM, "bottom"),
        ]:
            flags = MF_STRING | (MF_CHECKED if self.cfg.layer_mode == val else 0)
            user32.AppendMenuW(layer_menu, flags, cmd, label)
        user32.AppendMenuW(menu, MF_POPUP, _hmenu_id(layer_menu), "窗口层级")

        user32.AppendMenuW(
            menu, MF_STRING | (MF_CHECKED if self.cfg.locked else 0), CMD_TOGGLE_LOCK, "锁定位置（鼠标穿透）"
        )
        user32.AppendMenuW(menu, MF_STRING, CMD_POS_BOTTOM_RIGHT, "移到右下角")
        user32.AppendMenuW(menu, MF_STRING, CMD_CENTER_RESET, "移到上方居中")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(
            menu, MF_STRING | (MF_CHECKED if _is_startup_enabled() else 0), CMD_TOGGLE_STARTUP, "开机自动启动"
        )
        user32.AppendMenuW(menu, MF_STRING, CMD_REFRESH, "立即刷新")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, CMD_EXIT, "退出")

        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self.hwnd)
        user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_BOTTOMALIGN, pt.x, pt.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)

    def _handle_command(self, cmd: int) -> None:
        if cmd in (CMD_SIZE_SMALL, CMD_SIZE_MEDIUM, CMD_SIZE_LARGE):
            mapping = {CMD_SIZE_SMALL: "small", CMD_SIZE_MEDIUM: "medium", CMD_SIZE_LARGE: "large"}
            self.cfg.size = mapping[cmd]  # type: ignore[assignment]
            self.cfg.save()
            self._render_and_update(force_reposition=True)
        elif cmd in (CMD_WP_AUTO, CMD_WP_DARK, CMD_WP_LIGHT):
            mapping = {CMD_WP_AUTO: "auto", CMD_WP_DARK: "dark", CMD_WP_LIGHT: "light"}
            self.cfg.wallpaper_mode = mapping[cmd]  # type: ignore[assignment]
            self.cfg.save()
            self._render_and_update()
        elif cmd in (CMD_SEASON_SOLAR, CMD_SEASON_GREGORIAN):
            self.cfg.season_rule = "solar_term" if cmd == CMD_SEASON_SOLAR else "gregorian"
            self.cfg.save()
            self._refresh_stage()
        elif cmd in (CMD_LAYER_DESKTOP, CMD_LAYER_BOTTOM, CMD_LAYER_TOPMOST):
            mapping = {CMD_LAYER_DESKTOP: "desktop", CMD_LAYER_BOTTOM: "bottom", CMD_LAYER_TOPMOST: "topmost"}
            self.cfg.layer_mode = mapping[cmd]  # type: ignore[assignment]
            self.cfg.save()
            self._apply_layer_mode()
        elif cmd == CMD_TOGGLE_LOCK:
            self.cfg.locked = not self.cfg.locked
            self.cfg.save()
            self._apply_lock_style()
            self._render_and_update()
        elif cmd == CMD_POS_BOTTOM_RIGHT:
            w, h = compute_canvas_size(self.cfg.size, self.dpi_scale)
            self.cfg.x, self.cfg.y = self._bottom_right_position(w, h)
            self.cfg.save()
            self._render_and_update(force_reposition=True)
        elif cmd == CMD_CENTER_RESET:
            w, h = compute_canvas_size(self.cfg.size, self.dpi_scale)
            self.cfg.x, self.cfg.y = self._top_center_position(w, h)
            self.cfg.save()
            self._render_and_update(force_reposition=True)
        elif cmd == CMD_TOGGLE_STARTUP:
            _toggle_startup()
        elif cmd == CMD_REFRESH:
            self._refresh_stage()
        elif cmd == CMD_EXIT:
            user32.DestroyWindow(self.hwnd)

    def _wnd_proc(self, hwnd: wt.HWND, msg: int, wparam: int, lparam: int) -> int:
        if msg == WM_LBUTTONDOWN and not self.cfg.locked:
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            rect = wt.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            self._dragging = True
            self._drag_offset_x = pt.x - rect.left
            self._drag_offset_y = pt.y - rect.top
            user32.SetCapture(hwnd)
            return 0

        if msg == WM_MOUSEMOVE and self._dragging:
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            w, h = compute_canvas_size(self.cfg.size, self.dpi_scale)
            nx, ny = self._clamp_position(pt.x - self._drag_offset_x, pt.y - self._drag_offset_y, w, h)
            self.cfg.x, self.cfg.y = nx, ny
            user32.SetWindowPos(hwnd, 0, nx, ny, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | 0x0004)
            return 0

        if msg == WM_LBUTTONUP and self._dragging:
            self._dragging = False
            user32.ReleaseCapture()
            self.cfg.save()
            return 0

        if msg == WM_RBUTTONUP and not self.cfg.locked:
            self._show_context_menu()
            return 0

        if msg == WM_TRAYICON:
            if (lparam & 0xFFFF) == WM_RBUTTONUP or (lparam & 0xFFFF) == WM_LBUTTONUP:
                self._show_context_menu()
            return 0

        if msg == WM_COMMAND:
            self._handle_command(wparam & 0xFFFF)
            return 0

        if msg == WM_WINDOWPOSCHANGING and self.cfg.layer_mode in ("desktop", "bottom"):
            wp = ctypes.cast(lparam, ctypes.POINTER(WINDOWPOS)).contents
            wp.hwndInsertAfter = HWND_BOTTOM
            return 0

        if msg == WM_TIMER and wparam == TIMER_CHECK_DATE:
            today = date.today()
            if today != self.last_date:
                self._refresh_stage()
            elif self.cfg.layer_mode == "topmost":
                user32.SetWindowPos(
                    hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
                )
            return 0

        if msg == WM_TIMECHANGE or (msg == WM_POWERBROADCAST and wparam == PBT_APMRESUMEAUTOMATIC):
            self._refresh_stage()
            return 0

        if msg == WM_DPICHANGED:
            new_dpi = wparam & 0xFFFF
            if new_dpi:
                self.dpi_scale = new_dpi / 96.0
                self._render_and_update(force_reposition=True)
            return 0

        if msg == WM_DESTROY:
            self._remove_tray_icon()
            user32.PostQuitMessage(0)
            return 0

        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def main() -> None:
    _setup_win32_signatures()
    _enable_dpi_awareness()

    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        if mutex:
            kernel32.CloseHandle(mutex)
        return

    widget = LunarNineDotsWidget()
    widget.run()


if __name__ == "__main__":
    main()
