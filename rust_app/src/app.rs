use crate::config::{
    bodycam_dir, format_hms, load_bodycam_gallery, load_bodycam_session, load_config,
    save_bodycam_gallery, save_bodycam_session, AppConfig, BodycamEntry,
    BodycamShiftSession, GovShiftState, TimelineMarker,
};
use crate::discord::{
    apply_style, delete_webhook, edit_webhook, format_gov_activities, format_gov_duration,
    format_gov_start_message, is_valid_webhook_url, send_webhook, test_webhook,
};
use crate::fonts::{apply_font_to_egui, discover_verified_fonts, FontEntry};
use crate::grandkasten::GrandkastenState;
use crate::recorder::{probe_recorder_status, BodycamAnalysis, RecState, RecorderStatus};
use crate::win32::{
    capture_screen_to_png, clipboard_set_file_drop, clipboard_set_text,
    is_windows_autostart_enabled, key_name_to_vk, play_beep, send_rp_chat_macros,
    spawn_global_hotkey_listener, tap_vk, HotkeyEvent,
};
use chrono::Local;
use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{self, Receiver, Sender};
use std::thread;
use std::time::{Duration, Instant};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum MainTab {
    Bussgeld,
    Tow,
    Prompter,
    Bodycam,
    Settings,
}

#[derive(Clone, Debug)]
pub struct PasteStep {
    pub is_image: bool,
    pub label: String,
    pub value: String,
    pub hint: String,
}

#[derive(Clone, Debug)]
pub struct ToastMessage {
    pub title: String,
    pub subtitle: String,
    pub accent: egui::Color32,
    pub expires_at: Instant,
}

#[derive(Clone, Debug)]
pub enum WorkerMsg {
    NewScreenshot(PathBuf),
    RecorderProbed(RecorderStatus),
    Toast(String, String, egui::Color32),
    BodycamCaptured(BodycamEntry),
    OverlayStatus(String, bool), // (text, close_overlay)
    WebhookTestResult(bool, String),
    GovShiftChanged(GovShiftState),
    StartPasteQueue(String, Vec<PasteStep>),
    TrayAction(TrayCmd),
}

#[derive(Clone, Copy, Debug)]
pub enum TrayCmd {
    ToggleMain,
    TogglePrompter,
    OpenSettings,
    OpenBodycam,
    TestOverlay,
    Quit,
}

pub struct LspdGovApp {
    pub cfg: AppConfig,
    pub gov_shift: GovShiftState,
    pub gk: GrandkastenState,
    pub bodycam_gallery: Vec<BodycamEntry>,
    pub bodycam_session: BodycamShiftSession,
    pub recorder_status: RecorderStatus,
    pub manual_rec_active: bool,
    pub gta_missing_since: Option<Instant>,

    pub fonts: Vec<FontEntry>,
    pub font_applied: bool,
    pub autostart_enabled: bool,

    // Window visibility states
    pub main_visible: bool,
    pub active_tab: MainTab,
    pub prompter_hud_visible: bool,
    pub screenshot_overlay_visible: bool,
    pub current_screenshot: Option<PathBuf>,
    pub overlay_opened_at: Option<Instant>,
    pub overlay_status_msg: Option<String>,
    pub pending_two_shot: Option<(String, PathBuf)>,
    pub lspd_counters: [u32; 7],
    pub last_lspd_webhook_msg_id: String,

    // Bodycam UI search / filter / request tool
    pub bc_filter: String,
    pub bc_search: String,
    pub bc_req_open: bool,
    pub bc_req_date: String,
    pub bc_req_time: String,
    pub bc_req_result: Option<BodycamAnalysis>,
    pub bc_preview_path: Option<String>,

    // Smart Ctrl+V Paste Queue
    pub paste_header: String,
    pub paste_steps: Vec<PasteStep>,
    pub paste_idx: usize,
    pub paste_active: bool,
    pub paste_advance_at: Option<Instant>,
    pub paste_expires_at: Option<Instant>,

    // Settings feedback
    pub webhook_test_msg: Option<(bool, String)>,
    pub toast: Option<ToastMessage>,
    pub copy_feedback_until: Option<Instant>,

    // Channels
    pub hk_rx: Receiver<HotkeyEvent>,
    pub worker_tx: Sender<WorkerMsg>,
    pub worker_rx: Receiver<WorkerMsg>,
    pub last_tick: Instant,
    pub should_quit: bool,
}

impl LspdGovApp {
    pub fn new(tray_tx_hook: impl FnOnce(Sender<WorkerMsg>)) -> Self {
        let cfg = load_config();
        let gov_shift = GovShiftState::load();
        let gk = GrandkastenState::new(cfg.prompter_seconds);
        let bodycam_gallery = load_bodycam_gallery();
        let bodycam_session = load_bodycam_session();
        let fonts = discover_verified_fonts(100);
        let autostart_enabled = is_windows_autostart_enabled();

        let (hk_tx, hk_rx) = mpsc::channel();
        spawn_global_hotkey_listener(hk_tx, cfg.bodycam.record_hotkey.clone());

        let (worker_tx, worker_rx) = mpsc::channel();
        tray_tx_hook(worker_tx.clone());

        // Spawn Screenshot Watcher Thread
        {
            let tx = worker_tx.clone();
            let watch_dir = cfg.watch_dir.clone();
            thread::spawn(move || screenshot_watcher_loop(watch_dir, tx));
        }

        // Spawn Recorder / GTA Status Prober Thread (every 1.5s, < 1ms per probe!)
        {
            let tx = worker_tx.clone();
            let proc_csv = cfg.bodycam.recorder_process.clone();
            let vdir = cfg.bodycam.video_dir.clone();
            thread::spawn(move || loop {
                let st = probe_recorder_status(&proc_csv, &vdir, false);
                let _ = tx.send(WorkerMsg::RecorderProbed(st));
                thread::sleep(Duration::from_millis(1500));
            });
        }

        let initial_tab = if cfg.is_gov() {
            MainTab::Bodycam
        } else {
            MainTab::Bussgeld
        };

        let today = Local::now().format("%d.%m.%Y").to_string();
        let now_hm = Local::now().format("%H:%M").to_string();

        Self {
            cfg,
            gov_shift,
            gk,
            bodycam_gallery,
            bodycam_session,
            recorder_status: RecorderStatus {
                state: RecState::Standby,
                label: "Prüfe...".into(),
                detail: String::new(),
                gta_running: false,
            },
            manual_rec_active: false,
            gta_missing_since: None,
            fonts,
            font_applied: false,
            autostart_enabled,
            main_visible: true, // Start visible on first launch so user sees instant speed immediately!
            active_tab: initial_tab,
            prompter_hud_visible: false,
            screenshot_overlay_visible: false,
            current_screenshot: None,
            overlay_opened_at: None,
            overlay_status_msg: None,
            pending_two_shot: None,
            lspd_counters: [1; 7],
            last_lspd_webhook_msg_id: String::new(),
            bc_filter: "Alle".into(),
            bc_search: String::new(),
            bc_req_open: false,
            bc_req_date: today,
            bc_req_time: now_hm,
            bc_req_result: None,
            bc_preview_path: None,
            paste_header: String::new(),
            paste_steps: Vec::new(),
            paste_idx: 0,
            paste_active: false,
            paste_advance_at: None,
            paste_expires_at: None,
            webhook_test_msg: None,
            toast: None,
            copy_feedback_until: None,
            hk_rx,
            worker_tx,
            worker_rx,
            last_tick: Instant::now(),
            should_quit: false,
        }
    }

    pub fn show_toast(&mut self, title: impl Into<String>, subtitle: impl Into<String>, accent: egui::Color32) {
        self.toast = Some(ToastMessage {
            title: title.into(),
            subtitle: subtitle.into(),
            accent,
            expires_at: Instant::now() + Duration::from_secs(4),
        });
    }

    pub fn apply_selected_font(&mut self, ctx: &egui::Context) {
        apply_font_to_egui(ctx, &self.cfg.hud.font_family, &self.fonts);
        self.font_applied = true;
    }

    pub fn open_test_overlay(&mut self) {
        let mut chosen: Option<PathBuf> = None;
        if let Ok(entries) = fs::read_dir(&self.cfg.watch_dir) {
            chosen = entries
                .flatten()
                .filter_map(|e| {
                    let p = e.path();
                    let ext = p.extension()?.to_str()?.to_lowercase();
                    if matches!(ext.as_str(), "png" | "jpg" | "jpeg") {
                        let m = e.metadata().ok()?.modified().ok()?;
                        Some((m, p))
                    } else {
                        None
                    }
                })
                .max_by_key(|(m, _)| *m)
                .map(|(_, p)| p);
        }
        self.current_screenshot = chosen;
        self.overlay_status_msg = None;
        self.screenshot_overlay_visible = true;
        self.overlay_opened_at = Some(Instant::now());
    }

    pub fn start_paste_queue(&mut self, header: String, steps: Vec<PasteStep>) {
        if steps.is_empty() {
            return;
        }
        self.paste_header = header;
        self.paste_steps = steps;
        self.paste_idx = 0;
        self.paste_active = true;
        self.paste_advance_at = None;
        self.paste_expires_at = Some(Instant::now() + Duration::from_secs(90));
        self.copy_current_paste_step();
    }

    pub fn copy_current_paste_step(&self) {
        if let Some(st) = self.paste_steps.get(self.paste_idx) {
            if st.is_image {
                clipboard_set_file_drop(Path::new(&st.value));
            } else {
                clipboard_set_text(&st.value);
            }
        }
    }

    pub fn trigger_bodycam_action(&mut self, action: &'static str, from_ui: bool) {
        if !from_ui && self.cfg.bodycam.only_when_gta_running && !self.recorder_status.gta_running {
            return;
        }
        if from_ui {
            self.main_visible = false;
        }

        let (title, macros, accent) = match action {
            "dienstbeginn" => (
                "Dienstbeginn (Aktivierung)",
                self.cfg.bodycam.macros_dienstbeginn.clone(),
                egui::Color32::from_rgb(0x4b, 0xd4, 0xa3),
            ),
            "situation" => (
                "Nach Situation (Gesichert)",
                self.cfg.bodycam.macros_situation.clone(),
                egui::Color32::from_rgb(0x5e, 0xa2, 0xef),
            ),
            "dienstende" => (
                "Dienstende (Deaktivierung)",
                self.cfg.bodycam.macros_dienstende.clone(),
                egui::Color32::from_rgb(0xef, 0x44, 0x44),
            ),
            _ => (
                "Uniformwechsel (Überprüfung)",
                self.cfg.bodycam.macros_uniformwechsel.clone(),
                egui::Color32::from_rgb(0xa8, 0x7f, 0xfb),
            ),
        };

        // Handle shift session + auto recording toggle with double-toggle guard!
        let rec_hk = self.cfg.bodycam.record_hotkey.clone();
        let auto_rec = self.cfg.bodycam.auto_toggle_recording;
        let already_recording = self.manual_rec_active || self.recorder_status.state == RecState::Recording;

        let now = Local::now();
        let mut video_tc = "00:00:00".to_string();

        if action == "dienstbeginn" {
            self.bodycam_session.active = true;
            self.bodycam_session.start_epoch = now.timestamp() as f64;
            self.bodycam_session.start_display = now.format("%d.%m.%Y %H:%M:%S").to_string();
            self.bodycam_session.markers.clear();
            self.bodycam_session.markers.push(TimelineMarker {
                time: now.format("%H:%M:%S").to_string(),
                video_timestamp: "00:00:00".into(),
                label: "Bodycam Dienstbeginn".into(),
                kind: "macro".into(),
            });
            save_bodycam_session(&self.bodycam_session);
            if auto_rec && !already_recording {
                if let Some(vk) = key_name_to_vk(&rec_hk) {
                    tap_vk(vk);
                    self.manual_rec_active = true;
                }
            }
        } else {
            if self.bodycam_session.active && self.bodycam_session.start_epoch > 0.0 {
                video_tc = format_hms((now.timestamp() as f64) - self.bodycam_session.start_epoch);
            }
            self.bodycam_session.markers.push(TimelineMarker {
                time: now.format("%H:%M:%S").to_string(),
                video_timestamp: video_tc.clone(),
                label: title.into(),
                kind: "macro".into(),
            });
            if action == "dienstende" {
                self.bodycam_session.active = false;
                if auto_rec && already_recording {
                    if let Some(vk) = key_name_to_vk(&rec_hk) {
                        tap_vk(vk);
                    }
                    self.manual_rec_active = false;
                }
            }
            save_bodycam_session(&self.bodycam_session);
        }

        let tx = self.worker_tx.clone();
        let chat_key = self.cfg.bodycam.chat_key.clone();
        let open_ms = self.cfg.bodycam.chat_open_delay_ms;
        let line_ms = self.cfg.bodycam.line_delay_ms;
        let ss_ms = self.cfg.bodycam.screenshot_delay_ms;
        let auto_ss = self.cfg.bodycam.auto_screenshot;
        let sound = self.cfg.sound_enabled;

        self.show_toast(format!("Bodycam: {}", title), "Sende Chat-Makros...", accent);

        thread::spawn(move || {
            send_rp_chat_macros(&macros, &chat_key, open_ms, line_ms);
            if auto_ss {
                thread::sleep(Duration::from_millis(ss_ms.max(200)));
                let stamp = Local::now().format("%Y%m%d_%H%M%S").to_string();
                let fname = format!("bodycam_{}_{}.png", action, stamp);
                let dest = bodycam_dir().join(&fname);
                if capture_screen_to_png(&dest).is_ok() {
                    let entry = BodycamEntry {
                        id: stamp.clone(),
                        action: action.to_string(),
                        title: title.to_string(),
                        file_path: dest.to_string_lossy().into_owned(),
                        timestamp: Local::now().format("%d.%m.%Y %H:%M:%S").to_string(),
                        video_timestamp: video_tc,
                        note: String::new(),
                    };
                    let _ = tx.send(WorkerMsg::BodycamCaptured(entry));
                    play_beep(sound, 1450, 90);
                    let _ = tx.send(WorkerMsg::Toast(
                        format!("{} gespeichert!", title),
                        "Makros gesendet & Nachweis-Screenshot in Galerie abgelegt.".into(),
                        accent,
                    ));
                } else {
                    let _ = tx.send(WorkerMsg::Toast(
                        format!("{} gesendet", title),
                        "Makros gesendet (Screenshot fehlgeschlagen).".into(),
                        accent,
                    ));
                }
            } else {
                play_beep(sound, 1300, 80);
                let _ = tx.send(WorkerMsg::Toast(
                    format!("{} gesendet", title),
                    "RP-Chat-Makros erfolgreich abgeschickt.".into(),
                    accent,
                ));
            }
        });
    }

    pub fn take_manual_bodycam_screenshot(&mut self) {
        let now = Local::now();
        let stamp = now.format("%Y%m%d_%H%M%S").to_string();
        let dest = bodycam_dir().join(format!("bodycam_manual_{}.png", stamp));
        let vtc = if self.bodycam_session.active && self.bodycam_session.start_epoch > 0.0 {
            format_hms((now.timestamp() as f64) - self.bodycam_session.start_epoch)
        } else {
            "00:00:00".into()
        };
        match capture_screen_to_png(&dest) {
            Ok(()) => {
                let entry = BodycamEntry {
                    id: stamp,
                    action: "situation".into(),
                    title: "Manueller Nachweis".into(),
                    file_path: dest.to_string_lossy().into_owned(),
                    timestamp: now.format("%d.%m.%Y %H:%M:%S").to_string(),
                    video_timestamp: vtc,
                    note: String::new(),
                };
                self.bodycam_gallery.insert(0, entry);
                save_bodycam_gallery(&self.bodycam_gallery);
                play_beep(self.cfg.sound_enabled, 1500, 80);
                self.show_toast(
                    "Screenshot gespeichert",
                    "In der Bodycam-Galerie abgelegt.",
                    egui::Color32::from_rgb(0x4b, 0xd4, 0xa3),
                );
            }
            Err(e) => {
                self.show_toast("Screenshot-Fehler", e, egui::Color32::from_rgb(0xef, 0x44, 0x44));
            }
        }
    }

    pub fn handle_overlay_slot(&mut self, slot: u8) {
        if self.cfg.is_gov() {
            self.handle_gov_slot(slot);
        } else {
            self.handle_lspd_slot(slot);
        }
    }

    fn add_bodycam_log_marker(&mut self, label: &str) {
        if self.bodycam_session.active && self.bodycam_session.start_epoch > 0.0 {
            let now = Local::now();
            let vtc = format_hms((now.timestamp() as f64) - self.bodycam_session.start_epoch);
            self.bodycam_session.markers.push(TimelineMarker {
                time: now.format("%H:%M:%S").to_string(),
                video_timestamp: vtc,
                label: label.into(),
                kind: "log".into(),
            });
            save_bodycam_session(&self.bodycam_session);
        }
    }

    fn handle_gov_slot(&mut self, slot: u8) {
        let shot = self.current_screenshot.clone();
        let style = self.cfg.log_style.clone();
        let wh = self.cfg.gov.webhook_url.clone();
        let tid = self.cfg.gov.thread_id.clone();
        let use_webhook = !self.cfg.gov.local_only && is_valid_webhook_url(&wh);
        let sound = self.cfg.sound_enabled;

        match slot {
            1 => {
                // GOV START
                let now = Local::now();
                let date_str = now.format("%d.%m.%y").to_string();
                let start_str = now.format("%H:%M Uhr").to_string();
                let msg = format_gov_start_message(&date_str, &start_str, "-", "-", "-", &style);
                self.add_bodycam_log_marker(&format!("GOV START ({})", start_str));

                if !use_webhook {
                    self.gov_shift.start_shift("", "", false);
                    let mut steps = Vec::new();
                    if let Some(p) = shot.as_ref().filter(|p| p.exists()) {
                        steps.push(PasteStep {
                            is_image: true,
                            label: "START-Foto".into(),
                            value: p.to_string_lossy().into_owned(),
                            hint: "In Discord 1× Strg+V drücken → Foto wird angehängt (Text folgt automatisch!).".into(),
                        });
                    }
                    steps.push(PasteStep {
                        is_image: false,
                        label: "START-Text".into(),
                        value: msg,
                        hint: "Foto drin! Jetzt nochmal Strg+V → START-Text einfügen & Enter!".into(),
                    });
                    self.start_paste_queue(format!("GOV START ({})", start_str), steps);
                    play_beep(sound, 1500, 90);
                    self.screenshot_overlay_visible = false;
                } else {
                    self.overlay_status_msg = Some("Sende GOV START per Webhook...".into());
                    let tx = self.worker_tx.clone();
                    let mut sh = self.gov_shift.clone();
                    thread::spawn(move || {
                        let files: Vec<&Path> = shot.as_deref().into_iter().collect();
                        match send_webhook(&wh, &msg, &files, &tid) {
                            Ok(mid) => {
                                sh.start_shift(&tid, &mid, true);
                                play_beep(sound, 1600, 110);
                                let _ = tx.send(WorkerMsg::GovShiftChanged(sh));
                                let _ = tx.send(WorkerMsg::OverlayStatus(
                                    format!("START gepostet ({})!", start_str),
                                    true,
                                ));
                            }
                            Err(e) => {
                                let _ = tx.send(WorkerMsg::OverlayStatus(e, false));
                            }
                        }
                    });
                }
            }
            2 => {
                // GOV ENDE
                let now = Local::now();
                let end_str = now.format("%H:%M Uhr").to_string();
                let dur_str = if self.gov_shift.active {
                    format_gov_duration(self.gov_shift.elapsed_seconds())
                } else {
                    "-".into()
                };
                let acts_str = format_gov_activities(&self.gov_shift.activities);
                let updated_start = if self.gov_shift.active {
                    Some(format_gov_start_message(
                        &self.gov_shift.date_str,
                        &self.gov_shift.start_time_str,
                        &end_str,
                        &dur_str,
                        &acts_str,
                        &style,
                    ))
                } else {
                    None
                };
                let end_heading = apply_style("ENDE", &style);
                let summary = format!(
                    "{}–{} ({})",
                    self.gov_shift.start_time_str.replace(" Uhr", ""),
                    end_str,
                    dur_str
                );
                self.add_bodycam_log_marker(&format!("GOV ENDE ({}, {})", end_str, dur_str));

                if !use_webhook {
                    let mut steps = Vec::new();
                    if let Some(p) = shot.as_ref().filter(|p| p.exists()) {
                        steps.push(PasteStep {
                            is_image: true,
                            label: "ENDE-Foto".into(),
                            value: p.to_string_lossy().into_owned(),
                            hint: "Schritt 1: In Discord 1× Strg+V → ENDE-Foto einfügen!".into(),
                        });
                    }
                    steps.push(PasteStep {
                        is_image: false,
                        label: "ENDE-Titel".into(),
                        value: end_heading,
                        hint: "Schritt 2: Nochmal Strg+V → 'ENDE' einfügen & Enter!".into(),
                    });
                    if let Some(upd) = updated_start {
                        steps.push(PasteStep {
                            is_image: false,
                            label: "START-Edit".into(),
                            value: upd,
                            hint: format!(
                                "Schritt 3 ({}): Ersten START-Post bearbeiten → Strg+A, Strg+V & Enter!",
                                dur_str
                            ),
                        });
                    }
                    self.gov_shift.end_shift("", &summary);
                    self.start_paste_queue(format!("GOV ENDE ({})", dur_str), steps);
                    play_beep(sound, 1700, 110);
                    self.screenshot_overlay_visible = false;
                } else {
                    self.overlay_status_msg = Some("Bearbeite START & sende ENDE...".into());
                    let tx = self.worker_tx.clone();
                    let mut sh = self.gov_shift.clone();
                    thread::spawn(move || {
                        let mut edited = false;
                        if sh.active && !sh.start_msg_id.is_empty() {
                            if let Some(upd) = updated_start {
                                let edit_tid = if sh.thread_id.is_empty() { &tid } else { &sh.thread_id };
                                edited = edit_webhook(&wh, &sh.start_msg_id, &upd, edit_tid).is_ok();
                            }
                        }
                        let files: Vec<&Path> = shot.as_deref().into_iter().collect();
                        match send_webhook(&wh, &end_heading, &files, &tid) {
                            Ok(mid) => {
                                sh.end_shift(&mid, &summary);
                                play_beep(sound, 1800, 130);
                                let _ = tx.send(WorkerMsg::GovShiftChanged(sh));
                                let status = if edited {
                                    format!("ENDE gepostet & START aktualisiert ({})!", dur_str)
                                } else {
                                    format!("ENDE gepostet ({})!", dur_str)
                                };
                                let _ = tx.send(WorkerMsg::OverlayStatus(status, true));
                            }
                            Err(e) => {
                                let _ = tx.send(WorkerMsg::OverlayStatus(e, false));
                            }
                        }
                    });
                }
            }
            3..=7 => {
                let idx = (slot - 3) as usize;
                let act_name = self
                    .cfg
                    .gov
                    .activities
                    .get(idx)
                    .cloned()
                    .unwrap_or_else(|| format!("Aktivität {}", idx + 1));
                let msg = apply_style(&act_name, &style);
                self.add_bodycam_log_marker(&format!("GOV: {}", act_name));

                if !use_webhook {
                    self.gov_shift.add_activity(&act_name, "");
                    let mut steps = Vec::new();
                    if let Some(p) = shot.as_ref().filter(|p| p.exists()) {
                        steps.push(PasteStep {
                            is_image: true,
                            label: "Foto".into(),
                            value: p.to_string_lossy().into_owned(),
                            hint: format!("In Discord 1× Strg+V → Foto einfügen ('{}' folgt automatisch!).", act_name),
                        });
                    }
                    steps.push(PasteStep {
                        is_image: false,
                        label: act_name.clone(),
                        value: msg,
                        hint: format!("Foto drin! Nochmal Strg+V → '{}' einfügen & Enter!", act_name),
                    });
                    self.start_paste_queue(format!("GOV Aktivität: {}", act_name), steps);
                    play_beep(sound, 1450, 80);
                    self.screenshot_overlay_visible = false;
                } else {
                    self.overlay_status_msg = Some(format!("Sende '{}'...", act_name));
                    let tx = self.worker_tx.clone();
                    let mut sh = self.gov_shift.clone();
                    thread::spawn(move || {
                        let files: Vec<&Path> = shot.as_deref().into_iter().collect();
                        match send_webhook(&wh, &msg, &files, &tid) {
                            Ok(mid) => {
                                sh.add_activity(&act_name, &mid);
                                play_beep(sound, 1550, 100);
                                let _ = tx.send(WorkerMsg::GovShiftChanged(sh));
                                let _ = tx.send(WorkerMsg::OverlayStatus(
                                    format!("'{}' gepostet!", act_name),
                                    true,
                                ));
                            }
                            Err(e) => {
                                let _ = tx.send(WorkerMsg::OverlayStatus(e, false));
                            }
                        }
                    });
                }
            }
            9 => {
                // Delete last GOV entry
                if use_webhook && !self.gov_shift.last_msg_id.is_empty() {
                    let mid = self.gov_shift.last_msg_id.clone();
                    let tx = self.worker_tx.clone();
                    let mut sh = self.gov_shift.clone();
                    thread::spawn(move || {
                        match delete_webhook(&wh, &mid, &tid) {
                            Ok(()) => {
                                if sh.start_msg_id == mid {
                                    sh.reset();
                                } else {
                                    sh.activities.retain(|a| a.msg_id != mid);
                                    sh.last_msg_id.clear();
                                    sh.save();
                                }
                                let _ = tx.send(WorkerMsg::GovShiftChanged(sh));
                                let _ = tx.send(WorkerMsg::OverlayStatus("Letzter GOV-Post gelöscht.".into(), true));
                            }
                            Err(e) => {
                                let _ = tx.send(WorkerMsg::OverlayStatus(e, false));
                            }
                        }
                    });
                } else if self.gov_shift.active && !self.gov_shift.activities.is_empty() {
                    let removed = self.gov_shift.activities.pop();
                    self.gov_shift.save();
                    if let Some(r) = removed {
                        self.show_toast("Aktivität entfernt", format!("'{}' lokal entfernt.", r.name), egui::Color32::from_rgb(0xf7, 0xbd, 0x2e));
                    }
                    self.screenshot_overlay_visible = false;
                }
            }
            _ => {}
        }
    }

    fn handle_lspd_slot(&mut self, slot: u8) {
        const LABELS: [&str; 7] = [
            "Inhaftierung",
            "Global",
            "Local",
            "Event",
            "Shoprob",
            "FZ-Raid",
            "Streifenpartner",
        ];
        if slot == 9 {
            let wh = self.cfg.lspd_webhook_url.clone();
            let tid = self.cfg.lspd_thread_id.clone();
            if is_valid_webhook_url(&wh) && !self.last_lspd_webhook_msg_id.is_empty() {
                let mid = self.last_lspd_webhook_msg_id.clone();
                let tx = self.worker_tx.clone();
                self.last_lspd_webhook_msg_id.clear();
                thread::spawn(move || {
                    match delete_webhook(&wh, &mid, &tid) {
                        Ok(()) => {
                            let _ = tx.send(WorkerMsg::OverlayStatus("Letzter LSPD-Post gelöscht.".into(), true));
                        }
                        Err(e) => {
                            let _ = tx.send(WorkerMsg::OverlayStatus(e, false));
                        }
                    }
                });
            } else {
                self.show_toast("Hinweis", "Kein letzter Webhook-Log zum Löschen gespeichert.", egui::Color32::from_rgb(0xf7, 0xbd, 0x2e));
                self.screenshot_overlay_visible = false;
            }
            return;
        }
        if !(1..=7).contains(&slot) {
            return;
        }

        let idx = (slot - 1) as usize;
        let base = LABELS[idx];
        let is_two_shot = matches!(slot, 4 | 5 | 6);
        let shot = self.current_screenshot.clone();

        let files_to_send: Vec<PathBuf> = if is_two_shot {
            if let Some((ref p_type, ref p1)) = self.pending_two_shot {
                if p_type == base {
                    let mut v = vec![p1.clone()];
                    if let Some(p2) = shot {
                        v.push(p2);
                    }
                    self.pending_two_shot = None;
                    v
                } else {
                    if let Some(p1_new) = shot {
                        self.pending_two_shot = Some((base.into(), p1_new));
                    }
                    self.show_toast(format!("{} (Foto 1/2)", base), "Gespeichert – warte auf Foto 2.", egui::Color32::from_rgb(0xa8, 0x7f, 0xfb));
                    self.screenshot_overlay_visible = false;
                    return;
                }
            } else {
                if let Some(p1_new) = shot {
                    self.pending_two_shot = Some((base.into(), p1_new));
                }
                self.show_toast(format!("{} (Foto 1/2)", base), "Gespeichert – warte auf Foto 2.", egui::Color32::from_rgb(0xa8, 0x7f, 0xfb));
                self.screenshot_overlay_visible = false;
                return;
            }
        } else {
            shot.into_iter().collect()
        };

        let num = self.lspd_counters[idx];
        self.lspd_counters[idx] += 1;
        let raw_title = format!("{}. {}", num, base);
        let styled = apply_style(&raw_title, &self.cfg.log_style);
        self.add_bodycam_log_marker(&raw_title);

        let wh = self.cfg.lspd_webhook_url.clone();
        let tid = self.cfg.lspd_thread_id.clone();
        let sound = self.cfg.sound_enabled;

        if is_valid_webhook_url(&wh) {
            self.overlay_status_msg = Some(format!("Sende {}...", raw_title));
            let tx = self.worker_tx.clone();
            thread::spawn(move || {
                let refs: Vec<&Path> = files_to_send.iter().map(|p| p.as_path()).collect();
                match send_webhook(&wh, &styled, &refs, &tid) {
                    Ok(_) => {
                        play_beep(sound, 1550, 100);
                        let _ = tx.send(WorkerMsg::OverlayStatus(format!("{} gepostet!", raw_title), true));
                    }
                    Err(e) => {
                        let _ = tx.send(WorkerMsg::OverlayStatus(e, false));
                    }
                }
            });
        } else {
            let mut steps = Vec::new();
            for (i, p) in files_to_send.iter().enumerate() {
                if p.exists() {
                    steps.push(PasteStep {
                        is_image: true,
                        label: if files_to_send.len() > 1 {
                            format!("Foto {}/{}", i + 1, files_to_send.len())
                        } else {
                            "Foto".into()
                        },
                        value: p.to_string_lossy().into_owned(),
                        hint: format!("In Discord Strg+V drücken → Foto {} einfügen!", i + 1),
                    });
                }
            }
            steps.push(PasteStep {
                is_image: false,
                label: raw_title.clone(),
                value: styled,
                hint: format!("Foto drin! Nochmal Strg+V → '{}' einfügen & Enter!", raw_title),
            });
            self.start_paste_queue(format!("LSPD Log: {}", raw_title), steps);
            play_beep(sound, 1450, 80);
            self.screenshot_overlay_visible = false;
        }
    }

    pub fn test_configured_webhook(&mut self) {
        let url = if self.cfg.is_gov() {
            self.cfg.gov.webhook_url.clone()
        } else {
            self.cfg.lspd_webhook_url.clone()
        };
        let tx = self.worker_tx.clone();
        self.webhook_test_msg = Some((true, "Prüfe Webhook...".into()));
        thread::spawn(move || match test_webhook(&url) {
            Ok(info) => {
                let _ = tx.send(WorkerMsg::WebhookTestResult(true, info));
            }
            Err(e) => {
                let _ = tx.send(WorkerMsg::WebhookTestResult(false, e));
            }
        });
    }

    pub fn process_events_and_timers(&mut self, ctx: &egui::Context) {
        let now = Instant::now();
        let dt = now.duration_since(self.last_tick).as_secs_f32().min(0.25);
        self.last_tick = now;

        // 1. Drain global hotkey events
        while let Ok(ev) = self.hk_rx.try_recv() {
            match ev {
                HotkeyEvent::ToggleMainF12 => {
                    self.main_visible = !self.main_visible;
                    if self.main_visible && self.cfg.is_gov() {
                        if matches!(self.active_tab, MainTab::Bussgeld | MainTab::Tow | MainTab::Prompter) {
                            self.active_tab = MainTab::Bodycam;
                        }
                    }
                    ctx.send_viewport_cmd(egui::ViewportCommand::Visible(self.main_visible));
                    if self.main_visible {
                        ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
                    }
                }
                HotkeyEvent::TogglePrompterF10 => {
                    if !self.cfg.is_gov() {
                        self.prompter_hud_visible = !self.prompter_hud_visible;
                        if self.prompter_hud_visible {
                            self.gk.prompter_step = 0;
                            self.gk.prompter_autoplay = true;
                            self.gk.prompter_countdown = self.cfg.prompter_seconds.max(1) as f32;
                        } else {
                            self.gk.prompter_autoplay = false;
                        }
                    }
                }
                HotkeyEvent::OpenBodycamGallery => {
                    self.active_tab = MainTab::Bodycam;
                    self.main_visible = true;
                    ctx.send_viewport_cmd(egui::ViewportCommand::Visible(true));
                    ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
                }
                HotkeyEvent::BodycamAction(act) => {
                    if self.cfg.bodycam.enabled {
                        self.trigger_bodycam_action(act, false);
                    }
                }
                HotkeyEvent::RecordHotkeyPressed => {
                    if !self.cfg.bodycam.only_when_gta_running || self.recorder_status.gta_running {
                        self.manual_rec_active = !self.manual_rec_active;
                        if self.manual_rec_active {
                            self.recorder_status.state = RecState::Recording;
                            self.recorder_status.label = "MEDAL REC".into();
                            if !self.bodycam_session.active {
                                let t = Local::now();
                                self.bodycam_session.active = true;
                                self.bodycam_session.start_epoch = t.timestamp() as f64;
                                self.bodycam_session.start_display = t.format("%d.%m.%Y %H:%M:%S").to_string();
                                save_bodycam_session(&self.bodycam_session);
                            }
                        } else {
                            self.recorder_status.state = RecState::Standby;
                            self.recorder_status.label = "Medal bereit".into();
                            if self.bodycam_session.active {
                                self.bodycam_session.active = false;
                                save_bodycam_session(&self.bodycam_session);
                            }
                        }
                    }
                }
                HotkeyEvent::OverlayDigit(d) => {
                    if self.screenshot_overlay_visible {
                        self.handle_overlay_slot(d);
                    }
                }
                HotkeyEvent::OverlayEsc => {
                    if self.screenshot_overlay_visible {
                        self.screenshot_overlay_visible = false;
                    }
                    if self.prompter_hud_visible {
                        self.prompter_hud_visible = false;
                        self.gk.prompter_autoplay = false;
                    }
                }
                HotkeyEvent::OverlayDelete => {
                    if self.screenshot_overlay_visible {
                        self.handle_overlay_slot(9);
                    }
                }
                HotkeyEvent::CtrlVPressed => {
                    if self.paste_active && self.paste_advance_at.is_none() {
                        // Wait 320ms so Discord finishes reading the PNG image before swapping to text!
                        self.paste_advance_at = Some(now + Duration::from_millis(320));
                    }
                }
            }
        }

        // 2. Drain worker thread messages
        while let Ok(msg) = self.worker_rx.try_recv() {
            match msg {
                WorkerMsg::NewScreenshot(path) => {
                    self.current_screenshot = Some(path);
                    self.overlay_status_msg = None;
                    self.screenshot_overlay_visible = true;
                    self.overlay_opened_at = Some(now);
                }
                WorkerMsg::RecorderProbed(mut st) => {
                    // Auto-stop 8s after GTA closes (no 22h ghost timer!)
                    if st.gta_running {
                        self.gta_missing_since = None;
                    } else if self.manual_rec_active || self.bodycam_session.active {
                        match self.gta_missing_since {
                            None => self.gta_missing_since = Some(now),
                            Some(since) if now.duration_since(since) >= Duration::from_secs(8) => {
                                self.manual_rec_active = false;
                                self.bodycam_session.active = false;
                                save_bodycam_session(&self.bodycam_session);
                                self.gta_missing_since = None;
                            }
                            _ => {}
                        }
                    }
                    if self.manual_rec_active && st.state != RecState::Stopped {
                        st.state = RecState::Recording;
                        st.label = "MEDAL REC".into();
                    }
                    self.recorder_status = st;
                }
                WorkerMsg::Toast(t, s, c) => self.show_toast(t, s, c),
                WorkerMsg::BodycamCaptured(entry) => {
                    self.bodycam_gallery.insert(0, entry);
                    save_bodycam_gallery(&self.bodycam_gallery);
                }
                WorkerMsg::OverlayStatus(txt, close) => {
                    self.overlay_status_msg = Some(txt.clone());
                    if close {
                        self.show_toast("Log gesendet", txt, egui::Color32::from_rgb(0x4b, 0xd4, 0xa3));
                        self.screenshot_overlay_visible = false;
                    }
                }
                WorkerMsg::WebhookTestResult(ok, txt) => {
                    self.webhook_test_msg = Some((ok, txt));
                }
                WorkerMsg::GovShiftChanged(sh) => {
                    self.gov_shift = sh;
                }
                WorkerMsg::StartPasteQueue(hdr, steps) => {
                    self.start_paste_queue(hdr, steps);
                }
                WorkerMsg::TrayAction(cmd) => match cmd {
                    TrayCmd::ToggleMain => {
                        self.main_visible = !self.main_visible;
                        ctx.send_viewport_cmd(egui::ViewportCommand::Visible(self.main_visible));
                        if self.main_visible {
                            ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
                        }
                    }
                    TrayCmd::TogglePrompter => {
                        if !self.cfg.is_gov() {
                            self.prompter_hud_visible = !self.prompter_hud_visible;
                        }
                    }
                    TrayCmd::OpenSettings => {
                        self.active_tab = MainTab::Settings;
                        self.main_visible = true;
                        ctx.send_viewport_cmd(egui::ViewportCommand::Visible(true));
                        ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
                    }
                    TrayCmd::OpenBodycam => {
                        self.active_tab = MainTab::Bodycam;
                        self.main_visible = true;
                        ctx.send_viewport_cmd(egui::ViewportCommand::Visible(true));
                        ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
                    }
                    TrayCmd::TestOverlay => self.open_test_overlay(),
                    TrayCmd::Quit => {
                        self.should_quit = true;
                        ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                    }
                },
            }
        }

        // 3. Advance Smart Ctrl+V Paste Queue after 320ms delay
        if let Some(t_adv) = self.paste_advance_at {
            if now >= t_adv {
                self.paste_advance_at = None;
                if self.paste_idx + 1 < self.paste_steps.len() {
                    self.paste_idx += 1;
                    self.copy_current_paste_step();
                    play_beep(self.cfg.sound_enabled, 1350, 60);
                } else {
                    self.paste_active = false;
                    self.paste_expires_at = Some(now + Duration::from_secs(4));
                    play_beep(self.cfg.sound_enabled, 1650, 80);
                }
            }
        }
        if let Some(exp) = self.paste_expires_at {
            if now >= exp {
                self.paste_steps.clear();
                self.paste_active = false;
                self.paste_expires_at = None;
            }
        }

        // 4. Toast expiry
        if let Some(ref t) = self.toast {
            if now >= t.expires_at {
                self.toast = None;
            }
        }

        // 5. Screenshot Overlay auto-close
        if self.screenshot_overlay_visible && self.cfg.hud.auto_close_sec > 0.0 {
            if let Some(opened) = self.overlay_opened_at {
                if now.duration_since(opened).as_secs_f32() >= self.cfg.hud.auto_close_sec {
                    self.screenshot_overlay_visible = false;
                }
            }
        }

        // 6. Prompter autoplay timer
        if self.gk.prompter_autoplay && !self.cfg.is_gov() {
            self.gk.prompter_countdown -= dt;
            if self.gk.prompter_countdown <= 0.0 {
                let total = self.gk.current_prompter_lines().len();
                if self.gk.prompter_step + 1 < total {
                    self.gk.prompter_step += 1;
                    self.gk.prompter_countdown = self.cfg.prompter_seconds.max(1) as f32;
                } else {
                    self.gk.prompter_autoplay = false;
                    self.prompter_hud_visible = false;
                }
            }
        }

        // 7. 5-Minute Attorney timer
        if self.gk.attorney_running {
            self.gk.attorney_seconds = (self.gk.attorney_seconds - dt).max(0.0);
            if self.gk.attorney_seconds <= 0.0 {
                self.gk.attorney_running = false;
                play_beep(self.cfg.sound_enabled, 1200, 250);
            }
        }
    }
}

fn screenshot_watcher_loop(watch_dir: String, tx: Sender<WorkerMsg>) {
    let mut seen: HashSet<String> = HashSet::new();
    if let Ok(entries) = fs::read_dir(&watch_dir) {
        for e in entries.flatten() {
            if let Some(name) = e.file_name().to_str() {
                seen.insert(name.to_string());
            }
        }
    }
    loop {
        thread::sleep(Duration::from_millis(450));
        let Ok(entries) = fs::read_dir(&watch_dir) else {
            thread::sleep(Duration::from_secs(2));
            continue;
        };
        let mut current = HashSet::new();
        for e in entries.flatten() {
            let Some(name) = e.file_name().to_str().map(|s| s.to_string()) else {
                continue;
            };
            current.insert(name.clone());
            if !seen.contains(&name) {
                let lower = name.to_lowercase();
                if lower.ends_with(".png") || lower.ends_with(".jpg") || lower.ends_with(".jpeg") {
                    thread::sleep(Duration::from_millis(250));
                    let _ = tx.send(WorkerMsg::NewScreenshot(e.path()));
                }
            }
        }
        seen = current;
    }
}
