use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::path::Path;
use std::ptr;
use std::sync::mpsc::Sender;
use std::thread;
use std::time::Duration;

use windows_sys::Win32::Graphics::Gdi::{
    BitBlt, CreateCompatibleBitmap, CreateCompatibleDC, DeleteDC, DeleteObject, GetDC, GetDIBits,
    ReleaseDC, SelectObject, BITMAPINFO, BITMAPINFOHEADER, BI_RGB, DIB_RGB_COLORS, SRCCOPY,
};
use windows_sys::Win32::System::DataExchange::{
    CloseClipboard, EmptyClipboard, GetClipboardData, OpenClipboard, SetClipboardData,
};
use windows_sys::Win32::System::Diagnostics::Debug::Beep;
use windows_sys::Win32::System::Memory::{GlobalAlloc, GlobalLock, GlobalUnlock, GMEM_MOVEABLE, GMEM_ZEROINIT};
use windows_sys::Win32::System::Registry::{
    RegCloseKey, RegDeleteValueW, RegOpenKeyExW, RegQueryValueExW, RegSetValueExW, HKEY_CURRENT_USER,
    KEY_READ, KEY_WRITE, REG_SZ,
};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
    GetAsyncKeyState, SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP,
    VK_CONTROL, VK_DELETE, VK_END, VK_ESCAPE, VK_F10, VK_F12, VK_MENU, VK_RETURN, VK_V,
};
use windows_sys::Win32::UI::Shell::DROPFILES;
use windows_sys::Win32::UI::WindowsAndMessaging::{GetSystemMetrics, SM_CXSCREEN, SM_CYSCREEN};

const CF_UNICODETEXT: u32 = 13;
const CF_HDROP: u32 = 15;

fn to_wide_null(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
}

pub fn play_beep(enabled: bool, freq: u32, duration_ms: u32) {
    if !enabled {
        return;
    }
    thread::spawn(move || unsafe {
        Beep(freq, duration_ms);
    });
}

// =============================================================================
// NATIVE WIN32 CLIPBOARD (Unicode Text & CF_HDROP File for Discord Ctrl+V)
// =============================================================================

pub fn clipboard_set_text(text: &str) -> bool {
    let wide = to_wide_null(text);
    let byte_len = wide.len() * 2;
    unsafe {
        for _ in 0..10 {
            if OpenClipboard(ptr::null_mut()) != 0 {
                let mut ok = false;
                EmptyClipboard();
                let hmem = GlobalAlloc(GMEM_MOVEABLE, byte_len);
                if !hmem.is_null() {
                    let dst = GlobalLock(hmem) as *mut u16;
                    if !dst.is_null() {
                        ptr::copy_nonoverlapping(wide.as_ptr(), dst, wide.len());
                        GlobalUnlock(hmem);
                        if !SetClipboardData(CF_UNICODETEXT, hmem).is_null() {
                            ok = true;
                        }
                    }
                }
                CloseClipboard();
                if ok {
                    return true;
                }
            }
            thread::sleep(Duration::from_millis(25));
        }
    }
    false
}

pub fn clipboard_get_text() -> Option<String> {
    unsafe {
        if OpenClipboard(ptr::null_mut()) == 0 {
            return None;
        }
        let h = GetClipboardData(CF_UNICODETEXT);
        let mut out = None;
        if !h.is_null() {
            let p = GlobalLock(h) as *const u16;
            if !p.is_null() {
                let mut len = 0usize;
                while *p.add(len) != 0 && len < 1_000_000 {
                    len += 1;
                }
                let slice = std::slice::from_raw_parts(p, len);
                out = Some(String::from_utf16_lossy(slice));
                GlobalUnlock(h);
            }
        }
        CloseClipboard();
        out
    }
}

/// Copies a PNG/JPG file path as CF_HDROP so pressing Ctrl+V in Discord attaches the original file!
pub fn clipboard_set_file_drop(path: &Path) -> bool {
    let abs = std::fs::canonicalize(path).unwrap_or_else(|_| path.to_path_buf());
    // Strip extended \\?\ prefix so Discord/Explorer accept the path cleanly
    let clean_str = abs
        .to_string_lossy()
        .trim_start_matches(r"\\?\")
        .to_string();
    let mut wide: Vec<u16> = OsStr::new(&clean_str).encode_wide().collect();
    wide.push(0); // null terminate path
    wide.push(0); // double-null terminate list

    let header_size = std::mem::size_of::<DROPFILES>();
    let total_bytes = header_size + wide.len() * 2;

    unsafe {
        for _ in 0..10 {
            if OpenClipboard(ptr::null_mut()) != 0 {
                let mut ok = false;
                EmptyClipboard();
                let hmem = GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, total_bytes);
                if !hmem.is_null() {
                    let base = GlobalLock(hmem) as *mut u8;
                    if !base.is_null() {
                        let df = base as *mut DROPFILES;
                        (*df).pFiles = header_size as u32;
                        (*df).fWide = 1;
                        let dst = base.add(header_size) as *mut u16;
                        ptr::copy_nonoverlapping(wide.as_ptr(), dst, wide.len());
                        GlobalUnlock(hmem);
                        if !SetClipboardData(CF_HDROP, hmem).is_null() {
                            ok = true;
                        }
                    }
                }
                CloseClipboard();
                if ok {
                    return true;
                }
            }
            thread::sleep(Duration::from_millis(25));
        }
    }
    false
}

// =============================================================================
// NATIVE WIN32 SCREENSHOT CAPTURE (BitBlt -> PNG, ~15ms, zero external deps)
// =============================================================================

pub fn capture_screen_to_png(dest: &Path) -> Result<(), String> {
    unsafe {
        let w = GetSystemMetrics(SM_CXSCREEN);
        let h = GetSystemMetrics(SM_CYSCREEN);
        if w <= 0 || h <= 0 {
            return Err("Ungültige Bildschirmauflösung".into());
        }

        let hdc_screen = GetDC(ptr::null_mut());
        if hdc_screen.is_null() {
            return Err("GetDC fehlgeschlagen".into());
        }
        let hdc_mem = CreateCompatibleDC(hdc_screen);
        let hbmp = CreateCompatibleBitmap(hdc_screen, w, h);
        let old = SelectObject(hdc_mem, hbmp);

        let blt_ok = BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, 0, 0, SRCCOPY);

        let mut bmi: BITMAPINFO = std::mem::zeroed();
        bmi.bmiHeader.biSize = std::mem::size_of::<BITMAPINFOHEADER>() as u32;
        bmi.bmiHeader.biWidth = w;
        bmi.bmiHeader.biHeight = -h; // top-down DIB
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        bmi.bmiHeader.biCompression = BI_RGB;

        let mut buf = vec![0u8; (w as usize) * (h as usize) * 4];
        let lines = if blt_ok != 0 {
            GetDIBits(
                hdc_mem,
                hbmp,
                0,
                h as u32,
                buf.as_mut_ptr() as *mut _,
                &mut bmi,
                DIB_RGB_COLORS,
            )
        } else {
            0
        };

        SelectObject(hdc_mem, old);
        DeleteObject(hbmp);
        DeleteDC(hdc_mem);
        ReleaseDC(ptr::null_mut(), hdc_screen);

        if lines == 0 {
            return Err("BitBlt/GetDIBits fehlgeschlagen".into());
        }

        // Convert BGRA -> RGBA in place
        for px in buf.chunks_exact_mut(4) {
            px.swap(0, 2);
            px[3] = 255;
        }

        let img = image::RgbaImage::from_raw(w as u32, h as u32, buf)
            .ok_or_else(|| "Bildpuffer-Konvertierung fehlgeschlagen".to_string())?;
        img.save(dest).map_err(|e| format!("PNG speichern: {}", e))?;
        Ok(())
    }
}

// =============================================================================
// NATIVE WIN32 SENDINPUT (RP Chat Macros with T -> Ctrl+V -> Enter)
// =============================================================================

fn send_vk(vk: u16, key_up: bool) {
    unsafe {
        let mut inp: INPUT = std::mem::zeroed();
        inp.r#type = INPUT_KEYBOARD;
        inp.Anonymous = INPUT_0 {
            ki: KEYBDINPUT {
                wVk: vk,
                wScan: 0,
                dwFlags: if key_up { KEYEVENTF_KEYUP } else { 0 },
                time: 0,
                dwExtraInfo: 0,
            },
        };
        SendInput(1, &inp, std::mem::size_of::<INPUT>() as i32);
    }
}

pub fn tap_vk(vk: u16) {
    send_vk(vk, false);
    thread::sleep(Duration::from_millis(25));
    send_vk(vk, true);
}

pub fn key_name_to_vk(name: &str) -> Option<u16> {
    let k = name.trim().to_lowercase();
    match k.as_str() {
        "end" | "ende" => Some(VK_END),
        "f1" => Some(0x70),
        "f2" => Some(0x71),
        "f3" => Some(0x72),
        "f4" => Some(0x73),
        "f5" => Some(0x74),
        "f6" => Some(0x75),
        "f7" => Some(0x76),
        "f8" => Some(0x77),
        "f9" => Some(0x78),
        "f10" => Some(VK_F10),
        "f11" => Some(0x7A),
        "f12" => Some(VK_F12),
        "insert" | "einfg" => Some(0x2D),
        "home" | "pos1" => Some(0x24),
        "pause" => Some(0x13),
        s if s.len() == 1 => {
            let b = s.as_bytes()[0].to_ascii_uppercase();
            if b.is_ascii_alphanumeric() {
                Some(b as u16)
            } else {
                None
            }
        }
        _ => None,
    }
}

pub fn send_rp_chat_macros(
    lines: &[String],
    chat_key: &str,
    chat_open_delay_ms: u64,
    line_delay_ms: u64,
) {
    let saved_clip = clipboard_get_text();
    let chat_vk = key_name_to_vk(chat_key).unwrap_or(b'T' as u16);

    // Wait briefly so the user's ALT key is released before typing into chat
    thread::sleep(Duration::from_millis(160));
    send_vk(VK_MENU, true);

    for (idx, line) in lines.iter().enumerate() {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        // 1. Open chat with T
        tap_vk(chat_vk);
        thread::sleep(Duration::from_millis(chat_open_delay_ms.max(80)));

        // 2. Paste via Ctrl+V (preserves German Umlauts ä/ö/ü/ß cleanly!)
        clipboard_set_text(trimmed);
        thread::sleep(Duration::from_millis(35));
        send_vk(VK_CONTROL, false);
        thread::sleep(Duration::from_millis(20));
        tap_vk(VK_V);
        thread::sleep(Duration::from_millis(25));
        send_vk(VK_CONTROL, true);
        thread::sleep(Duration::from_millis(45));

        // 3. Submit with Enter
        tap_vk(VK_RETURN);

        if idx + 1 < lines.len() {
            thread::sleep(Duration::from_millis(line_delay_ms.max(250)));
        }
    }

    if let Some(prev) = saved_clip {
        thread::sleep(Duration::from_millis(120));
        clipboard_set_text(&prev);
    }
}

// =============================================================================
// WINDOWS AUTOSTART (HKCU Run)
// =============================================================================

const RUN_SUBKEY: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
const RUN_VALUE: &str = "LSPD_GOV_Log_Assistent";

pub fn is_windows_autostart_enabled() -> bool {
    unsafe {
        let sub = to_wide_null(RUN_SUBKEY);
        let val = to_wide_null(RUN_VALUE);
        let mut hkey = ptr::null_mut();
        if RegOpenKeyExW(HKEY_CURRENT_USER, sub.as_ptr(), 0, KEY_READ, &mut hkey) != 0 {
            return false;
        }
        let mut size = 0u32;
        let exists =
            RegQueryValueExW(hkey, val.as_ptr(), ptr::null(), ptr::null_mut(), ptr::null_mut(), &mut size)
                == 0
                && size > 0;
        RegCloseKey(hkey);
        exists
    }
}

pub fn set_windows_autostart(enable: bool) -> bool {
    unsafe {
        let sub = to_wide_null(RUN_SUBKEY);
        let val = to_wide_null(RUN_VALUE);
        let mut hkey = ptr::null_mut();
        if RegOpenKeyExW(HKEY_CURRENT_USER, sub.as_ptr(), 0, KEY_WRITE, &mut hkey) != 0 {
            return false;
        }
        let res = if enable {
            let exe = std::env::current_exe()
                .ok()
                .map(|p| format!("\"{}\"", p.to_string_lossy()))
                .unwrap_or_default();
            let wide_exe = to_wide_null(&exe);
            RegSetValueExW(
                hkey,
                val.as_ptr(),
                0,
                REG_SZ,
                wide_exe.as_ptr() as *const u8,
                (wide_exe.len() * 2) as u32,
            ) == 0
        } else {
            let r = RegDeleteValueW(hkey, val.as_ptr());
            r == 0 || r == 2
        };
        RegCloseKey(hkey);
        res
    }
}

// =============================================================================
// GLOBAL HOTKEY POLLER THREAD (Zero-lag, works reliably over GTA V / FiveM)
// =============================================================================

#[derive(Clone, Debug)]
pub enum HotkeyEvent {
    ToggleMainF12,
    TogglePrompterF10,
    OpenBodycamGallery,
    BodycamAction(&'static str),
    RecordHotkeyPressed,
    OverlayDigit(u8), // 1..=9
    OverlayEsc,
    OverlayDelete,
    CtrlVPressed,
}

fn is_down(vk: i32) -> bool {
    unsafe { (GetAsyncKeyState(vk) as u16 & 0x8000) != 0 }
}

pub fn spawn_global_hotkey_listener(tx: Sender<HotkeyEvent>, record_hotkey: String) {
    let rec_vk = key_name_to_vk(&record_hotkey).map(|v| v as i32);

    thread::spawn(move || {
        let mut prev_f12 = false;
        let mut prev_f10 = false;
        let mut prev_esc = false;
        let mut prev_del = false;
        let mut prev_v = false;
        let mut prev_g = false;
        let mut prev_rec = false;
        let mut prev_digits = [false; 9];

        loop {
            let alt = is_down(VK_MENU as i32);
            let ctrl = is_down(VK_CONTROL as i32);

            let f12 = is_down(VK_F12 as i32);
            if f12 && !prev_f12 && !alt && !ctrl {
                let _ = tx.send(HotkeyEvent::ToggleMainF12);
            }
            prev_f12 = f12;

            let f10 = is_down(VK_F10 as i32);
            if f10 && !prev_f10 && !alt && !ctrl {
                let _ = tx.send(HotkeyEvent::TogglePrompterF10);
            }
            prev_f10 = f10;

            let esc = is_down(VK_ESCAPE as i32);
            if esc && !prev_esc {
                let _ = tx.send(HotkeyEvent::OverlayEsc);
            }
            prev_esc = esc;

            let del = is_down(VK_DELETE as i32);
            if del && !prev_del && !alt && !ctrl {
                let _ = tx.send(HotkeyEvent::OverlayDelete);
            }
            prev_del = del;

            let g = is_down(b'G' as i32);
            if g && !prev_g && alt && !ctrl {
                let _ = tx.send(HotkeyEvent::OpenBodycamGallery);
            }
            prev_g = g;

            let v = is_down(VK_V as i32);
            if v && !prev_v && ctrl && !alt {
                let _ = tx.send(HotkeyEvent::CtrlVPressed);
            }
            prev_v = v;

            if let Some(rvk) = rec_vk {
                let r = is_down(rvk);
                if r && !prev_rec {
                    let _ = tx.send(HotkeyEvent::RecordHotkeyPressed);
                }
                prev_rec = r;
            }

            for d in 1u8..=9u8 {
                let vk = (b'0' + d) as i32;
                let down = is_down(vk);
                let idx = (d - 1) as usize;
                if down && !prev_digits[idx] {
                    if alt && !ctrl {
                        match d {
                            1 => {
                                let _ = tx.send(HotkeyEvent::BodycamAction("dienstbeginn"));
                            }
                            2 => {
                                let _ = tx.send(HotkeyEvent::BodycamAction("situation"));
                            }
                            3 => {
                                let _ = tx.send(HotkeyEvent::BodycamAction("dienstende"));
                            }
                            4 => {
                                let _ = tx.send(HotkeyEvent::BodycamAction("uniformwechsel"));
                            }
                            _ => {}
                        }
                    } else if !alt && !ctrl {
                        let _ = tx.send(HotkeyEvent::OverlayDigit(d));
                    }
                }
                prev_digits[idx] = down;
            }

            thread::sleep(Duration::from_millis(16));
        }
    });
}
