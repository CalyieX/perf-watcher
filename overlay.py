"""Short on-screen notice, top right: topmost, click-through, never takes focus.

Usage: pythonw overlay.py "Title" "Text" [seconds]

Plain Win32 via ctypes (no Tk: Tk activates its window when shown and steals focus
from a running game). OSD/tooltip window pattern: WS_POPUP with
WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_LAYERED,
shown with SW_SHOWNOACTIVATE.
"""
import ctypes
import sys
from ctypes import wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WS_POPUP = 0x80000000
WS_EX_TOPMOST, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW = 0x8, 0x20, 0x80
WS_EX_LAYERED, WS_EX_NOACTIVATE = 0x80000, 0x08000000
SW_SHOWNOACTIVATE = 4
WM_DESTROY, WM_PAINT, WM_TIMER, WM_MOUSEACTIVATE = 0x2, 0xF, 0x113, 0x21
MA_NOACTIVATE = 3
LWA_ALPHA = 0x2
DT_WORDBREAK, DT_NOPREFIX, DT_CALCRECT = 0x10, 0x800, 0x400
TRANSPARENT_BK = 1

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wt.HDC), ("fErase", wt.BOOL), ("rcPaint", wt.RECT),
                ("fRestore", wt.BOOL), ("fIncUpdate", wt.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU,
                                   wt.HINSTANCE, wt.LPVOID]
user32.CreateWindowExW.restype = wt.HWND
user32.BeginPaint.restype = wt.HDC
user32.DrawTextW.argtypes = [wt.HDC, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.RECT), wt.UINT]
gdi32.CreateFontW.restype = wt.HFONT
gdi32.CreateSolidBrush.restype = wt.HBRUSH
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
user32.FillRect.argtypes = [wt.HDC, ctypes.POINTER(wt.RECT), wt.HBRUSH]
# full 64-bit signatures: without them ctypes cuts handles to 32 bit
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wt.ATOM
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.BeginPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.UpdateWindow.argtypes = [wt.HWND]
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, wt.LPVOID]
user32.SetTimer.restype = ctypes.c_size_t
user32.DestroyWindow.argtypes = [wt.HWND]
user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.COLORREF, wt.BYTE, wt.DWORD]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = LRESULT
gdi32.SetBkMode.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SetTextColor.argtypes = [wt.HDC, wt.COLORREF]
gdi32.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wt.DWORD] * 8 + [wt.LPCWSTR]

titel = sys.argv[1] if len(sys.argv) > 1 else "perf-watcher"
text = sys.argv[2] if len(sys.argv) > 2 else ""
sekunden = float(sys.argv[3]) if len(sys.argv) > 3 else 6.0

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except OSError:
    pass
dpi = user32.GetDpiForSystem() if hasattr(user32, "GetDpiForSystem") else 96
s = dpi / 96.0


def rgb(r, g, b):
    return r | (g << 8) | (b << 16)


font_t = gdi32.CreateFontW(int(-17 * s), 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
font_b = gdi32.CreateFontW(int(-13 * s), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
pinsel_rand = gdi32.CreateSolidBrush(rgb(0x7a, 0x1f, 0x1f))
pinsel_bg = gdi32.CreateSolidBrush(rgb(0x1e, 0x1e, 0x1e))
PAD, RAND, BREITE = int(14 * s), max(2, int(2 * s)), int(440 * s)


def miss(hdc, font, txt, breite):
    gdi32.SelectObject(hdc, font)
    r = wt.RECT(0, 0, breite, 0)
    user32.DrawTextW(hdc, txt, -1, ctypes.byref(r), DT_WORDBREAK | DT_NOPREFIX | DT_CALCRECT)
    return r.bottom


@WNDPROC
def wndproc(hwnd, msg, wp, lp):
    if msg == WM_MOUSEACTIVATE:
        return MA_NOACTIVATE
    if msg == WM_PAINT:
        ps = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
        r = wt.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(r))
        user32.FillRect(hdc, ctypes.byref(r), pinsel_rand)
        innen = wt.RECT(RAND, RAND, r.right - RAND, r.bottom - RAND)
        user32.FillRect(hdc, ctypes.byref(innen), pinsel_bg)
        gdi32.SetBkMode(hdc, TRANSPARENT_BK)
        b = r.right - 2 * PAD
        gdi32.SelectObject(hdc, font_t)
        gdi32.SetTextColor(hdc, rgb(0xff, 0xb0, 0xb0))
        h1 = miss(hdc, font_t, titel, b)
        rt = wt.RECT(PAD, PAD, PAD + b, PAD + h1)
        user32.DrawTextW(hdc, titel, -1, ctypes.byref(rt), DT_WORDBREAK | DT_NOPREFIX)
        if text:
            gdi32.SelectObject(hdc, font_b)
            gdi32.SetTextColor(hdc, rgb(0xdd, 0xdd, 0xdd))
            rb = wt.RECT(PAD, PAD + h1 + int(4 * s), PAD + b, r.bottom - PAD)
            user32.DrawTextW(hdc, text, -1, ctypes.byref(rb), DT_WORDBREAK | DT_NOPREFIX)
        user32.EndPaint(hwnd, ctypes.byref(ps))
        return 0
    if msg == WM_TIMER:
        user32.DestroyWindow(hwnd)
        return 0
    if msg == WM_DESTROY:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wp, lp)


def main():
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW()
    wc.lpfnWndProc = wndproc
    wc.hInstance = hinst
    wc.lpszClassName = "PerfWatcherOverlay"
    user32.RegisterClassW(ctypes.byref(wc))

    hdc = user32.GetDC(None)
    innen_b = BREITE - 2 * PAD
    hoehe = PAD + miss(hdc, font_t, titel, innen_b)
    if text:
        hoehe += int(4 * s) + miss(hdc, font_b, text, innen_b)
    hoehe += PAD
    user32.ReleaseDC(None, hdc)

    x = user32.GetSystemMetrics(0) - BREITE - int(24 * s)
    hwnd = user32.CreateWindowExW(
        WS_EX_TOPMOST | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_LAYERED | WS_EX_NOACTIVATE,
        "PerfWatcherOverlay", titel, WS_POPUP, x, int(24 * s), BREITE, hoehe, None, None, hinst, None)
    user32.SetLayeredWindowAttributes(hwnd, 0, 235, LWA_ALPHA)
    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
    user32.UpdateWindow(hwnd)
    user32.SetTimer(hwnd, 1, int(sekunden * 1000), None)

    msg = wt.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


if __name__ == "__main__":
    main()
