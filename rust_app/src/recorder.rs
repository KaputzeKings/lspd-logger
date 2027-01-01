use chrono::{Local, NaiveDateTime, TimeZone};
use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use windows_sys::Win32::Foundation::{CloseHandle, INVALID_HANDLE_VALUE};
use windows_sys::Win32::System::Diagnostics::ToolHelp::{
    CreateToolhelp32Snapshot, Process32FirstW, Process32NextW, PROCESSENTRY32W, TH32CS_SNAPPROCESS,
};

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum RecState {
    Recording,
    Standby,
    Stopped,
}

#[derive(Clone, Debug)]
pub struct RecorderStatus {
    pub state: RecState,
    pub label: String,
    pub detail: String,
    pub gta_running: bool,
}

pub fn running_processes_lower() -> HashSet<String> {
    let mut set = HashSet::new();
    unsafe {
        let snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if snap == INVALID_HANDLE_VALUE {
            return set;
        }
        let mut entry: PROCESSENTRY32W = std::mem::zeroed();
        entry.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
        if Process32FirstW(snap, &mut entry) != 0 {
            loop {
                let len = entry
                    .szExeFile
                    .iter()
                    .position(|&c| c == 0)
                    .unwrap_or(entry.szExeFile.len());
                let name = String::from_utf16_lossy(&entry.szExeFile[..len]).to_lowercase();
                set.insert(name);
                if Process32NextW(snap, &mut entry) == 0 {
                    break;
                }
            }
        }
        CloseHandle(snap);
    }
    set
}

pub fn is_gta_running_in(procs: &HashSet<String>) -> bool {
    const GTA_EXES: &[&str] = &[
        "gta5.exe",
        "ragemp_v.exe",
        "ragemp_game_ui.exe",
        "fivem.exe",
        "fivem_gtaProcess.exe",
        "grandrp.exe",
    ];
    GTA_EXES
        .iter()
        .any(|exe| procs.contains(&exe.to_lowercase()))
        || procs.iter().any(|p| p.starts_with("fivem_b"))
}

pub fn probe_recorder_status(
    recorder_process_csv: &str,
    video_dir: &str,
    manual_recording_active: bool,
) -> RecorderStatus {
    let procs = running_processes_lower();
    let gta = is_gta_running_in(&procs);

    let targets: Vec<String> = recorder_process_csv
        .split(',')
        .map(|s| s.trim().to_lowercase())
        .filter(|s| !s.is_empty())
        .collect();

    let proc_running = if targets.is_empty() {
        procs.contains("medal.exe") || procs.contains("obs64.exe")
    } else {
        targets.iter().any(|t| procs.contains(t))
    };

    if !proc_running {
        return RecorderStatus {
            state: RecState::Stopped,
            label: "Aufnahme AUS!".into(),
            detail: "Medal / OBS nicht gestartet".into(),
            gta_running: gta,
        };
    }

    // If user synced recording hotkey (e.g. END for Medal Lange Aufzeichnung)
    if manual_recording_active {
        return RecorderStatus {
            state: RecState::Recording,
            label: "MEDAL REC".into(),
            detail: "Aktive Dienst-Aufnahme läuft".into(),
            gta_running: gta,
        };
    }

    // Check OBS active recording log
    if procs.contains("obs64.exe") && check_obs_recording_log() {
        return RecorderStatus {
            state: RecState::Recording,
            label: "OBS REC".into(),
            detail: "OBS zeichnet aktiv auf".into(),
            gta_running: gta,
        };
    }

    // Check actively growing MP4/MKV in video_dir (distinguishes real full recording vs Medal 15m clip buffer!)
    if !video_dir.trim().is_empty() && has_recently_written_video(Path::new(video_dir)) {
        return RecorderStatus {
            state: RecState::Recording,
            label: "REC AKTIV".into(),
            detail: "Aktive Videodatei wird geschrieben".into(),
            gta_running: gta,
        };
    }

    RecorderStatus {
        state: RecState::Standby,
        label: "Medal bereit".into(),
        detail: "Programm läuft (Standby – keine Vollaufnahme aktiv)".into(),
        gta_running: gta,
    }
}

fn check_obs_recording_log() -> bool {
    let appdata = std::env::var("APPDATA").unwrap_or_default();
    let log_dir = PathBuf::from(appdata).join("obs-studio").join("logs");
    let Ok(entries) = fs::read_dir(log_dir) else {
        return false;
    };
    let latest = entries
        .flatten()
        .filter_map(|e| {
            let meta = e.metadata().ok()?;
            let mtime = meta.modified().ok()?;
            Some((mtime, e.path()))
        })
        .max_by_key(|(m, _)| *m);
    let Some((_, path)) = latest else {
        return false;
    };
    let Ok(content) = fs::read_to_string(path) else {
        return false;
    };
    let start_pos = content.rfind("==== Recording Start ====");
    let stop_pos = content.rfind("==== Recording Stop ====");
    match (start_pos, stop_pos) {
        (Some(s), Some(e)) => s > e,
        (Some(_), None) => true,
        _ => false,
    }
}

fn has_recently_written_video(dir: &Path) -> bool {
    let Ok(entries) = fs::read_dir(dir) else {
        return false;
    };
    let now = std::time::SystemTime::now();
    for e in entries.flatten() {
        let p = e.path();
        let ext = p
            .extension()
            .and_then(|s| s.to_str())
            .unwrap_or("")
            .to_lowercase();
        if !matches!(ext.as_str(), "mp4" | "mkv" | "ts" | "flv") {
            continue;
        }
        if let Ok(meta) = e.metadata() {
            if let Ok(modified) = meta.modified() {
                if let Ok(age) = now.duration_since(modified) {
                    if age.as_secs() <= 12 && meta.len() > 100_000 {
                        return true;
                    }
                }
            }
        }
    }
    false
}

// =============================================================================
// BODYCAM-ANFORDERUNG (±3 MIN. TIMECODE + VLC/FFMPEG)
// =============================================================================

#[derive(Clone, Debug, Default)]
pub struct BodycamAnalysis {
    pub found: bool,
    pub video_path: String,
    pub skip_start_sec: i64,
    pub clip_end_sec: i64,
    pub skip_start_tc: String,
    pub clip_end_tc: String,
    pub summary: String,
}

pub fn format_sec_tc(sec: i64) -> String {
    let s = sec.max(0);
    format!("{:02}:{:02}:{:02}", s / 3600, (s % 3600) / 60, s % 60)
}

pub fn analyze_request_time(
    date_ddmmyyyy: &str,
    time_hhmm: &str,
    video_dir: &str,
    buffer_min: i64,
    active_shift_start_epoch: Option<f64>,
) -> BodycamAnalysis {
    let combined = format!("{} {}", date_ddmmyyyy.trim(), time_hhmm.trim());
    let parsed_naive = NaiveDateTime::parse_from_str(&combined, "%d.%m.%Y %H:%M")
        .or_else(|_| NaiveDateTime::parse_from_str(&combined, "%d.%m.%y %H:%M"))
        .or_else(|_| NaiveDateTime::parse_from_str(&combined, "%d.%m.%Y %H:%M:%S"));

    let Ok(naive) = parsed_naive else {
        return BodycamAnalysis {
            summary: "Ungültiges Datum/Uhrzeit-Format (erwartet z. B. 01.01.2027 und 18:30)".into(),
            ..Default::default()
        };
    };

    let Some(req_local) = Local.from_local_datetime(&naive).single() else {
        return BodycamAnalysis {
            summary: "Uhrzeit konnte nicht aufgelöst werden.".into(),
            ..Default::default()
        };
    };
    let req_epoch = req_local.timestamp();

    // Find best matching video in video_dir
    let mut best_video: Option<(i64, PathBuf, i64)> = None; // (diff, path, rec_start_epoch)
    if let Ok(entries) = fs::read_dir(video_dir) {
        for e in entries.flatten() {
            let p = e.path();
            let ext = p
                .extension()
                .and_then(|s| s.to_str())
                .unwrap_or("")
                .to_lowercase();
            if !matches!(ext.as_str(), "mp4" | "mkv" | "mov") {
                continue;
            }
            if let Ok(meta) = e.metadata() {
                let start_ep = meta
                    .created()
                    .or_else(|_| meta.modified())
                    .ok()
                    .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
                    .map(|d| d.as_secs() as i64)
                    .unwrap_or(0);
                if start_ep > 0 && start_ep <= req_epoch + 600 {
                    let diff = (req_epoch - start_ep).abs();
                    if diff < 12 * 3600 {
                        if best_video.as_ref().map(|b| diff < b.0).unwrap_or(true) {
                            best_video = Some((diff, p, start_ep));
                        }
                    }
                }
            }
        }
    }

    let (video_path, rec_start) = if let Some((_, p, st)) = best_video {
        (p.to_string_lossy().into_owned(), st)
    } else if let Some(sh_start) = active_shift_start_epoch {
        (String::new(), sh_start as i64)
    } else {
        return BodycamAnalysis {
            summary: "Kein passendes Video im Video-Ordner gefunden (Video-Ordner in Einstellungen prüfen).".into(),
            ..Default::default()
        };
    };

    let offset = (req_epoch - rec_start).max(0);
    let buf_sec = buffer_min.max(1) * 60;
    let skip_start = (offset - buf_sec).max(0);
    let clip_end = offset + buf_sec;

    BodycamAnalysis {
        found: true,
        video_path: video_path.clone(),
        skip_start_sec: skip_start,
        clip_end_sec: clip_end,
        skip_start_tc: format_sec_tc(skip_start),
        clip_end_tc: format_sec_tc(clip_end),
        summary: format!(
            "Zielzeitcode: {} – {} (±{} Min. um {})",
            format_sec_tc(skip_start),
            format_sec_tc(clip_end),
            buffer_min,
            format_sec_tc(offset)
        ),
    }
}

pub fn open_video_at_offset(video_path: &str, start_sec: i64) -> Result<(), String> {
    if video_path.is_empty() || !Path::new(video_path).exists() {
        return Err("Videodatei nicht gefunden.".into());
    }
    let vlc_candidates = [
        r"C:\Program Files\VideoLAN\VLC\vlc.exe",
        r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
    ];
    for vlc in vlc_candidates {
        if Path::new(vlc).exists() {
            Command::new(vlc)
                .arg(format!("--start-time={}", start_sec.max(0)))
                .arg(video_path)
                .spawn()
                .map_err(|e| e.to_string())?;
            return Ok(());
        }
    }
    // Fallback: open with default player
    Command::new("cmd")
        .args(["/C", "start", "", video_path])
        .spawn()
        .map_err(|e| e.to_string())?;
    Ok(())
}

pub fn cut_video_clip_ffmpeg(video_path: &str, start_sec: i64, end_sec: i64) -> Result<String, String> {
    if video_path.is_empty() || !Path::new(video_path).exists() {
        return Err("Videodatei nicht gefunden.".into());
    }
    let src = Path::new(video_path);
    let stem = src.file_stem().and_then(|s| s.to_str()).unwrap_or("clip");
    let out_dir = crate::config::bodycam_dir();
    let out_path = out_dir.join(format!(
        "{}_clip_{}_{}.mp4",
        stem,
        start_sec.max(0),
        end_sec.max(start_sec + 10)
    ));
    let status = Command::new("ffmpeg")
        .args([
            "-y",
            "-ss",
            &start_sec.max(0).to_string(),
            "-to",
            &end_sec.max(start_sec + 10).to_string(),
            "-i",
            video_path,
            "-c",
            "copy",
            &out_path.to_string_lossy(),
        ])
        .status()
        .map_err(|e| format!("FFmpeg nicht gefunden: {}", e))?;
    if status.success() {
        Ok(out_path.to_string_lossy().into_owned())
    } else {
        Err("FFmpeg Schnitt fehlgeschlagen.".into())
    }
}
