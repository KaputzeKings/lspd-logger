use chrono::{DateTime, Local};
use egui::Color32;
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};

pub const CURRENT_VERSION: &str = "2.0.0-rust";

#[derive(Clone, Debug)]
pub struct ThemePalette {
    pub name: &'static str,
    pub bg: Color32,
    pub surface: Color32,
    pub card_bg: Color32,
    pub card_hover: Color32,
    pub border: Color32,
    pub border_subtle: Color32,
    pub accent: Color32,
    pub accent_text: Color32,
    pub card_active_bg: Color32,
    pub card_active_border: Color32,
    pub text: Color32,
    pub text_muted: Color32,
    pub money: Color32,
    pub stars: Color32,
    pub danger: Color32,
}

const fn rgb(r: u8, g: u8, b: u8) -> Color32 {
    Color32::from_rgb(r, g, b)
}

pub fn all_themes() -> &'static [ThemePalette] {
    static THEMES: &[ThemePalette] = &[
        ThemePalette {
            name: "Ember Dark (Velvet Obsidian)",
            bg: rgb(0x14, 0x14, 0x16),
            surface: rgb(0x10, 0x10, 0x12),
            card_bg: rgb(0x17, 0x17, 0x1b),
            card_hover: rgb(0x20, 0x20, 0x26),
            border: rgb(0x2b, 0x2b, 0x33),
            border_subtle: rgb(0x22, 0x22, 0x28),
            accent: rgb(0x4b, 0xd4, 0xa3),
            accent_text: rgb(0x0c, 0x0c, 0x0e),
            card_active_bg: rgb(0x12, 0x23, 0x1c),
            card_active_border: rgb(0x4b, 0xd4, 0xa3),
            text: rgb(0xf4, 0xf4, 0xf5),
            text_muted: rgb(0x8b, 0x8b, 0x98),
            money: rgb(0x4b, 0xd4, 0xa3),
            stars: rgb(0xf7, 0xbd, 0x2e),
            danger: rgb(0xef, 0x44, 0x44),
        },
        ThemePalette {
            name: "Schwarz-Grau-Weiß (Monochrome)",
            bg: rgb(0x12, 0x12, 0x14),
            surface: rgb(0x0e, 0x0e, 0x10),
            card_bg: rgb(0x17, 0x17, 0x1a),
            card_hover: rgb(0x22, 0x22, 0x27),
            border: rgb(0x32, 0x32, 0x3a),
            border_subtle: rgb(0x23, 0x23, 0x29),
            accent: rgb(0xe4, 0xe4, 0xe7),
            accent_text: rgb(0x09, 0x09, 0x0b),
            card_active_bg: rgb(0x1f, 0x1f, 0x26),
            card_active_border: rgb(0xff, 0xff, 0xff),
            text: rgb(0xff, 0xff, 0xff),
            text_muted: rgb(0x88, 0x88, 0x94),
            money: rgb(0x4b, 0xd4, 0xa3),
            stars: rgb(0xf7, 0xbd, 0x2e),
            danger: rgb(0xef, 0x44, 0x44),
        },
        ThemePalette {
            name: "Grandkasten Cyberpunk",
            bg: rgb(0x0f, 0x11, 0x1a),
            surface: rgb(0x14, 0x17, 0x24),
            card_bg: rgb(0x1e, 0x20, 0x2f),
            card_hover: rgb(0x26, 0x29, 0x3c),
            border: rgb(0x00, 0xd2, 0xff),
            border_subtle: rgb(0x2e, 0x33, 0x4a),
            accent: rgb(0x3b, 0x82, 0xf6),
            accent_text: rgb(0xff, 0xff, 0xff),
            card_active_bg: rgb(0x24, 0x25, 0x3e),
            card_active_border: rgb(0x8b, 0x5c, 0xf6),
            text: rgb(0xe2, 0xe8, 0xf0),
            text_muted: rgb(0x88, 0x92, 0xb0),
            money: rgb(0x22, 0xc5, 0x5e),
            stars: rgb(0xff, 0xcc, 0x00),
            danger: rgb(0xef, 0x44, 0x44),
        },
        ThemePalette {
            name: "Schwarz-Lila (Standard)",
            bg: rgb(0x0a, 0x06, 0x14),
            surface: rgb(0x13, 0x0d, 0x22),
            card_bg: rgb(0x19, 0x12, 0x2c),
            card_hover: rgb(0x22, 0x16, 0x3b),
            border: rgb(0xa8, 0x55, 0xf7),
            border_subtle: rgb(0x2e, 0x17, 0x45),
            accent: rgb(0xa8, 0x55, 0xf7),
            accent_text: rgb(0xff, 0xff, 0xff),
            card_active_bg: rgb(0x24, 0x10, 0x38),
            card_active_border: rgb(0xc0, 0x84, 0xfc),
            text: rgb(0xf5, 0xf3, 0xff),
            text_muted: rgb(0xc4, 0xb5, 0xfd),
            money: rgb(0x4a, 0xde, 0x80),
            stars: rgb(0xff, 0xcc, 0x00),
            danger: rgb(0xef, 0x44, 0x44),
        },
        ThemePalette {
            name: "LSPD Cyber Blue",
            bg: rgb(0x06, 0x0b, 0x17),
            surface: rgb(0x0c, 0x15, 0x2a),
            card_bg: rgb(0x11, 0x1f, 0x3d),
            card_hover: rgb(0x17, 0x2b, 0x54),
            border: rgb(0x38, 0xbd, 0xf8),
            border_subtle: rgb(0x16, 0x28, 0x4a),
            accent: rgb(0x38, 0xbd, 0xf8),
            accent_text: rgb(0x00, 0x00, 0x00),
            card_active_bg: rgb(0x10, 0x23, 0x42),
            card_active_border: rgb(0x38, 0xbd, 0xf8),
            text: rgb(0xf0, 0xf9, 0xff),
            text_muted: rgb(0x7d, 0xd3, 0xfc),
            money: rgb(0x4a, 0xde, 0x80),
            stars: rgb(0xff, 0xcc, 0x00),
            danger: rgb(0xef, 0x44, 0x44),
        },
        ThemePalette {
            name: "Tactical Stealth Red",
            bg: rgb(0x0d, 0x06, 0x07),
            surface: rgb(0x17, 0x0a, 0x0c),
            card_bg: rgb(0x22, 0x0e, 0x11),
            card_hover: rgb(0x31, 0x14, 0x19),
            border: rgb(0xef, 0x44, 0x44),
            border_subtle: rgb(0x38, 0x10, 0x14),
            accent: rgb(0xef, 0x44, 0x44),
            accent_text: rgb(0xff, 0xff, 0xff),
            card_active_bg: rgb(0x2e, 0x0c, 0x10),
            card_active_border: rgb(0xf8, 0x71, 0x71),
            text: rgb(0xff, 0xff, 0xff),
            text_muted: rgb(0xfc, 0xa5, 0xa5),
            money: rgb(0x4a, 0xde, 0x80),
            stars: rgb(0xff, 0xcc, 0x00),
            danger: rgb(0xef, 0x44, 0x44),
        },
        ThemePalette {
            name: "Emerald Special Forces",
            bg: rgb(0x04, 0x0e, 0x08),
            surface: rgb(0x0a, 0x1c, 0x10),
            card_bg: rgb(0x0f, 0x28, 0x17),
            card_hover: rgb(0x16, 0x3a, 0x22),
            border: rgb(0x10, 0xb9, 0x81),
            border_subtle: rgb(0x12, 0x33, 0x1c),
            accent: rgb(0x10, 0xb9, 0x81),
            accent_text: rgb(0x00, 0x00, 0x00),
            card_active_bg: rgb(0x0d, 0x26, 0x15),
            card_active_border: rgb(0x34, 0xd3, 0x99),
            text: rgb(0xff, 0xff, 0xff),
            text_muted: rgb(0x6e, 0xe7, 0xb7),
            money: rgb(0x4a, 0xde, 0x80),
            stars: rgb(0xff, 0xcc, 0x00),
            danger: rgb(0xef, 0x44, 0x44),
        },
    ];
    THEMES
}

pub fn theme_by_name(name: &str) -> &'static ThemePalette {
    all_themes()
        .iter()
        .find(|t| t.name == name)
        .unwrap_or(&all_themes()[0])
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct LogStyle {
    pub bold: bool,
    pub underline: bool,
    pub italic: bool,
}

impl Default for LogStyle {
    fn default() -> Self {
        Self {
            bold: false,
            underline: false,
            italic: false,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct GovConfig {
    pub user_badge: String,
    pub thread_id: String,
    pub webhook_url: String,
    pub local_only: bool,
    pub activities: Vec<String>,
}

impl Default for GovConfig {
    fn default() -> Self {
        Self {
            user_badge: String::new(),
            thread_id: String::new(),
            webhook_url: String::new(),
            local_only: true,
            activities: vec![
                "Schleuse".into(),
                "Event".into(),
                "Schutzanfragen".into(),
                "Personenschutz".into(),
                "Bankenschutz".into(),
            ],
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct BodycamConfig {
    pub enabled: bool,
    pub chat_key: String,
    pub auto_screenshot: bool,
    pub chat_open_delay_ms: u64,
    pub line_delay_ms: u64,
    pub screenshot_delay_ms: u64,
    pub rec_hud_mode: String, // "always", "active_only", "off"
    pub only_when_gta_running: bool,
    pub remind_if_inactive: bool,
    pub record_hotkey: String,
    pub auto_toggle_recording: bool,
    pub recorder_preset: String,
    pub recorder_process: String,
    pub video_dir: String,
    pub request_buffer_minutes: i64,
    pub macros_dienstbeginn: Vec<String>,
    pub macros_situation: Vec<String>,
    pub macros_dienstende: Vec<String>,
    pub macros_uniformwechsel: Vec<String>,
}

impl Default for BodycamConfig {
    fn default() -> Self {
        let user_profile = std::env::var("USERPROFILE").unwrap_or_default();
        let default_vid = PathBuf::from(&user_profile)
            .join("Videos")
            .join("Medal")
            .join("Clips");
        Self {
            enabled: true,
            chat_key: "t".into(),
            auto_screenshot: true,
            chat_open_delay_ms: 180,
            line_delay_ms: 650,
            screenshot_delay_ms: 700,
            rec_hud_mode: "always".into(),
            only_when_gta_running: true,
            remind_if_inactive: true,
            record_hotkey: "end".into(),
            auto_toggle_recording: true,
            recorder_preset: "Medal (Full-Session)".into(),
            recorder_process: "Medal.exe, MedalEncoder.exe".into(),
            video_dir: default_vid.to_string_lossy().into_owned(),
            request_buffer_minutes: 3,
            macros_dienstbeginn: vec![
                "/me nimmt die Bodycam heraus, aktiviert sie und überprüft die rote Kontrollleuchte.".into(),
                "/do Die Bodycam zeichnet auf. Das Gehäuse ist wasserfest, stoßresistent und ballistisch geschützt.".into(),
            ],
            macros_situation: vec![
                "/me sichert die Bodycam-Aufnahmen und lädt sie auf die LSPD-Server hoch. Die Aufnahme läuft weiter.".into(),
                "/do Die Aufnahmen der Bodycam wurden gesichert und hochgeladen. Die Bodycam zeichnet weiterhin auf.".into(),
            ],
            macros_dienstende: vec![
                "/me sichert die Aufnahmen der Bodycam, lädt sie auf die Server der LSPD hoch und beendet die Aufnahme.".into(),
                "/do Die Aufnahmen der Bodycam wurden gesichert und hochgeladen. Die Bodycam wurde deaktiviert.".into(),
            ],
            macros_uniformwechsel: vec![
                "/me überprüft die Bodycam und stellt die ordnungsgemäße Funktion sicher.".into(),
            ],
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct HudConfig {
    pub theme: String,
    pub scale: f32,
    pub font_family: String,
    pub font_size: f32,
    pub opacity: f32,
    pub auto_close_sec: f32,
}

impl Default for HudConfig {
    fn default() -> Self {
        Self {
            theme: "Ember Dark (Velvet Obsidian)".into(),
            scale: 1.0,
            font_family: "Inter".into(),
            font_size: 13.0,
            opacity: 0.96,
            auto_close_sec: 25.0,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct AppConfig {
    pub org_mode: String, // "LSPD" or "GOV"
    pub user_badge: String,
    pub lspd_webhook_url: String,
    pub lspd_thread_id: String,
    pub watch_dir: String,
    pub sound_enabled: bool,
    pub prompter_seconds: u32,
    pub calc_scale: f32,
    pub calc_theme: String,
    pub log_style: LogStyle,
    pub gov: GovConfig,
    pub bodycam: BodycamConfig,
    pub hud: HudConfig,
}

impl Default for AppConfig {
    fn default() -> Self {
        Self {
            org_mode: "LSPD".into(),
            user_badge: "317108".into(),
            lspd_webhook_url: String::new(),
            lspd_thread_id: String::new(),
            watch_dir: default_watch_dir(),
            sound_enabled: true,
            prompter_seconds: 3,
            calc_scale: 0.82,
            calc_theme: "Ember Dark (Velvet Obsidian)".into(),
            log_style: LogStyle::default(),
            gov: GovConfig::default(),
            bodycam: BodycamConfig::default(),
            hud: HudConfig::default(),
        }
    }
}

impl AppConfig {
    pub fn is_gov(&self) -> bool {
        self.org_mode.eq_ignore_ascii_case("GOV")
    }
}

pub fn default_watch_dir() -> String {
    let home = std::env::var("USERPROFILE").unwrap_or_default();
    let p1 = PathBuf::from(&home)
        .join("Videos")
        .join("Medal")
        .join("Screenshots")
        .join("Grand Theft Auto V FiveM");
    if p1.exists() {
        return p1.to_string_lossy().into_owned();
    }
    let p2 = PathBuf::from(&home)
        .join("Videos")
        .join("Medal")
        .join("Screenshots");
    if p2.exists() {
        return p2.to_string_lossy().into_owned();
    }
    p1.to_string_lossy().into_owned()
}

pub fn base_dir() -> PathBuf {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
        .unwrap_or_else(|| PathBuf::from("."))
}

pub fn config_path() -> PathBuf {
    base_dir().join("config.json")
}

pub fn load_config() -> AppConfig {
    let path = config_path();
    if let Ok(raw) = fs::read_to_string(&path) {
        if let Ok(mut cfg) = serde_json::from_str::<AppConfig>(&raw) {
            while cfg.gov.activities.len() < 5 {
                let defaults = GovConfig::default().activities;
                let idx = cfg.gov.activities.len();
                cfg.gov.activities.push(
                    defaults
                        .get(idx)
                        .cloned()
                        .unwrap_or_else(|| format!("Aktivität {}", idx + 1)),
                );
            }
            return cfg;
        }
    }
    let cfg = AppConfig::default();
    save_config(&cfg);
    cfg
}

pub fn save_config(cfg: &AppConfig) {
    if let Ok(pretty) = serde_json::to_string_pretty(cfg) {
        let _ = fs::write(config_path(), pretty);
    }
}

// =============================================================================
// GOV SHIFT STATE (gov_shift_state.json)
// =============================================================================

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct GovActivityEntry {
    pub name: String,
    pub msg_id: String,
    pub time: String,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct GovShiftState {
    pub active: bool,
    pub start_msg_id: String,
    pub thread_id: String,
    pub via_webhook: bool,
    pub date_str: String,
    pub start_time_str: String,
    pub start_epoch: f64,
    pub activities: Vec<GovActivityEntry>,
    pub end_msg_id: String,
    pub last_msg_id: String,
    pub last_msg_title: String,
    pub last_ended_summary: String,
}

impl GovShiftState {
    pub fn file_path() -> PathBuf {
        base_dir().join("gov_shift_state.json")
    }

    pub fn load() -> Self {
        fs::read_to_string(Self::file_path())
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default()
    }

    pub fn save(&self) {
        if let Ok(s) = serde_json::to_string_pretty(self) {
            let _ = fs::write(Self::file_path(), s);
        }
    }

    pub fn start_shift(&mut self, thread_id: &str, start_msg_id: &str, via_webhook: bool) {
        let now: DateTime<Local> = Local::now();
        self.active = true;
        self.start_msg_id = start_msg_id.to_string();
        self.thread_id = thread_id.to_string();
        self.via_webhook = via_webhook;
        self.date_str = now.format("%d.%m.%y").to_string();
        self.start_time_str = now.format("%H:%M Uhr").to_string();
        self.start_epoch = now.timestamp() as f64;
        self.activities.clear();
        self.end_msg_id.clear();
        self.last_msg_id = start_msg_id.to_string();
        self.last_msg_title = "START".into();
        self.save();
    }

    pub fn add_activity(&mut self, name: &str, msg_id: &str) {
        let now: DateTime<Local> = Local::now();
        if self.active {
            self.activities.push(GovActivityEntry {
                name: name.trim().to_string(),
                msg_id: msg_id.to_string(),
                time: now.format("%H:%M").to_string(),
            });
        }
        if !msg_id.is_empty() {
            self.last_msg_id = msg_id.to_string();
            self.last_msg_title = name.trim().to_string();
        }
        self.save();
    }

    pub fn end_shift(&mut self, end_msg_id: &str, summary: &str) {
        self.active = false;
        self.end_msg_id = end_msg_id.to_string();
        if !end_msg_id.is_empty() {
            self.last_msg_id = end_msg_id.to_string();
            self.last_msg_title = "ENDE".into();
        }
        self.last_ended_summary = summary.to_string();
        self.save();
    }

    pub fn reset(&mut self) {
        self.active = false;
        self.start_msg_id.clear();
        self.activities.clear();
        self.last_msg_id.clear();
        self.last_msg_title.clear();
        self.save();
    }

    pub fn elapsed_seconds(&self) -> f64 {
        if !self.active || self.start_epoch <= 0.0 {
            return 0.0;
        }
        let now = Local::now().timestamp() as f64;
        (now - self.start_epoch).max(0.0)
    }
}

// =============================================================================
// BODYCAM GALLERY & SHIFT TIMELINE STORE
// =============================================================================

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BodycamEntry {
    pub id: String,
    pub action: String, // "dienstbeginn", "situation", "dienstende", "uniformwechsel"
    pub title: String,
    pub file_path: String,
    pub timestamp: String,
    pub video_timestamp: String,
    pub note: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct TimelineMarker {
    pub time: String,
    pub video_timestamp: String,
    pub label: String,
    pub kind: String,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct BodycamShiftSession {
    pub active: bool,
    pub start_epoch: f64,
    pub start_display: String,
    pub markers: Vec<TimelineMarker>,
}

pub fn bodycam_dir() -> PathBuf {
    let dir = base_dir().join("bodycam_screenshots");
    let _ = fs::create_dir_all(&dir);
    dir
}

pub fn load_bodycam_gallery() -> Vec<BodycamEntry> {
    let idx = bodycam_dir().join("gallery_index.json");
    let mut items: Vec<BodycamEntry> = fs::read_to_string(&idx)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    items.retain(|e| Path::new(&e.file_path).exists());
    items
}

pub fn save_bodycam_gallery(items: &[BodycamEntry]) {
    let idx = bodycam_dir().join("gallery_index.json");
    if let Ok(s) = serde_json::to_string_pretty(items) {
        let _ = fs::write(idx, s);
    }
}

pub fn load_bodycam_session() -> BodycamShiftSession {
    let p = base_dir().join("bodycam_session.json");
    let mut sess: BodycamShiftSession = fs::read_to_string(&p)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    // Stale > 10h cleanup (no 22h ghost timers!)
    if sess.active && sess.start_epoch > 0.0 {
        let now = Local::now().timestamp() as f64;
        if now - sess.start_epoch > 10.0 * 3600.0 {
            sess.active = false;
            save_bodycam_session(&sess);
        }
    }
    sess
}

pub fn save_bodycam_session(sess: &BodycamShiftSession) {
    let p = base_dir().join("bodycam_session.json");
    if let Ok(s) = serde_json::to_string_pretty(sess) {
        let _ = fs::write(p, s);
    }
}

pub fn format_hms(seconds: f64) -> String {
    let total = seconds.max(0.0) as u64;
    let h = total / 3600;
    let m = (total % 3600) / 60;
    let s = total % 60;
    format!("{:02}:{:02}:{:02}", h, m, s)
}
