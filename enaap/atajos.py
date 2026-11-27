"""
Atajos globales de Windows para abrir la paleta de Enaap sin abrir el panel:

  * Ctrl+K  cuando estas en el escritorio o la barra de tareas (no se roba el Ctrl+K de
            Word, Outlook o el navegador: ahi la tecla sigue funcionando normal).
  * Ctrl+Alt+K  desde cualquier programa.
  * Ctrl+Alt+T  desde cualquier programa: con el texto copiado, pregunta si es una tarea o un caso.
  * Ctrl+Alt+L  desde cualquier programa: abre el copiloto de llamada (notas en vivo → caso).

Un hilo propio instala un gancho de teclado de bajo nivel (WH_KEYBOARD_LL) y registra
Ctrl+Alt+K con RegisterHotKey; ambos avisan a Qt con una señal. En otros sistemas no hace nada.
"""

from __future__ import annotations

import logging
import sys
import threading

from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)

CLASES_ESCRITORIO = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
VK_T, VK_L = 0x54, 0x4C
VK_K, VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN = 0x4B, 0x11, 0x12, 0x10, 0x5B, 0x5C
WM_KEYDOWN, WM_SYSKEYDOWN, WM_HOTKEY, WM_QUIT = 0x0100, 0x0104, 0x0312, 0x0012
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000


def clase_ventana_activa() -> str:
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    hwnd = u.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(hwnd, buf, 256)
    return buf.value


def es_escritorio(clase: str) -> bool:
    return clase in CLASES_ESCRITORIO


class AtajosGlobales(QObject):
    activado = Signal(str)          # "escritorio", "global" o "capturar"

    def __init__(self):
        super().__init__()
        self._hilo: threading.Thread | None = None
        self._id_hilo = 0
        self.ok_gancho = False
        self.ok_global = False
        self.ok_capturar = False
        self.ok_llamada = False

    def iniciar(self) -> None:
        if sys.platform != "win32" or self._hilo:
            return
        self._hilo = threading.Thread(target=self._bucle, name="enaap-atajos", daemon=True)
        self._hilo.start()

    def detener(self) -> None:
        if sys.platform == "win32" and self._id_hilo:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._id_hilo, WM_QUIT, 0, 0)

    # --------------------------------------------------------------- hilo de Windows
    def _bucle(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes
        except Exception:
            return
        u = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        self._id_hilo = k32.GetCurrentThreadId()

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        LRESULT = ctypes.c_ssize_t
        PROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        u.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u.CallNextHookEx.restype = LRESULT
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, PROC, wintypes.HINSTANCE, wintypes.DWORD]
        u.SetWindowsHookExW.restype = wintypes.HHOOK
        u.GetKeyState.restype = ctypes.c_short
        k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        k32.GetModuleHandleW.restype = wintypes.HMODULE         # 64 bits: sin esto el handle se recorta

        def pulsada(vk):
            return bool(u.GetKeyState(vk) & 0x8000)

        def gancho(n_code, w_param, l_param):
            try:
                if n_code == 0 and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if kb.vkCode == VK_K and pulsada(VK_CONTROL) and not pulsada(VK_MENU) \
                            and not pulsada(VK_SHIFT) and not (pulsada(VK_LWIN) or pulsada(VK_RWIN)):
                        if es_escritorio(clase_ventana_activa()):
                            self.activado.emit("escritorio")
                            return 1                  # el escritorio no hace nada con Ctrl+K: se consume
            except Exception:
                pass
            return u.CallNextHookEx(None, n_code, w_param, l_param)

        self._proc = PROC(gancho)                     # referencia viva: si se libera, Windows se cuelga
        h = u.SetWindowsHookExW(13, self._proc, k32.GetModuleHandleW(None), 0)   # WH_KEYBOARD_LL
        if not h:                                   # algunos Windows piden hMod nulo para ganchos LL
            h = u.SetWindowsHookExW(13, self._proc, None, 0)
        self.ok_gancho = bool(h)
        if not h:
            log.warning("No pude instalar el gancho de teclado (error %s)", k32.GetLastError())
        self.ok_global = bool(u.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_K))
        if not self.ok_global:
            log.info("Ctrl+Alt+K ya lo usa otro programa")
        self.ok_capturar = bool(u.RegisterHotKey(None, 2, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_T))
        if not self.ok_capturar:
            log.info("Ctrl+Alt+T ya lo usa otro programa")
        self.ok_llamada = bool(u.RegisterHotKey(None, 3, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_L))
        if not self.ok_llamada:
            log.info("Ctrl+Alt+L ya lo usa otro programa")
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam == 1:
                self.activado.emit("global")
            elif msg.message == WM_HOTKEY and msg.wParam == 2:
                self.activado.emit("capturar")
            elif msg.message == WM_HOTKEY and msg.wParam == 3:
                self.activado.emit("llamada")
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))
        if h:
            u.UnhookWindowsHookEx(h)
        if self.ok_global:
            u.UnregisterHotKey(None, 1)
        if self.ok_capturar:
            u.UnregisterHotKey(None, 2)
        if self.ok_llamada:
            u.UnregisterHotKey(None, 3)
