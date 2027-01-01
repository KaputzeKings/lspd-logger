#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod app;
mod config;
mod discord;
mod fonts;
mod grandkasten;
mod recorder;
mod ui;
mod win32;

use app::{LspdGovApp, TrayCmd, WorkerMsg};
use eframe::egui;
use std::sync::mpsc::Sender;
use tray_icon::menu::{Menu, MenuEvent, MenuItem, PredefinedMenuItem};
use tray_icon::{Icon, TrayIcon, TrayIconBuilder};

fn build_tray_icon(is_gov: bool) -> Option<Icon> {
    let w = 32u32;
    let h = 32u32;
    let mut rgba = vec![0u8; (w * h * 4) as usize];
    let (bg_r, bg_g, bg_b) = if is_gov { (16, 46, 35) } else { (22, 30, 56) };
    let (bd_r, bd_g, bd_b) = if is_gov { (75, 212, 163) } else { (59, 130, 246) };

    for y in 0..h {
        for x in 0..w {
            let idx = ((y * w + x) * 4) as usize;
            let border = x < 2 || x >= w - 2 || y < 2 || y >= h - 2;
            let center_dot = (x as i32 - 16).pow(2) + (y as i32 - 16).pow(2) <= 36;
            if border || center_dot {
                rgba[idx] = bd_r;
                rgba[idx + 1] = bd_g;
                rgba[idx + 2] = bd_b;
                rgba[idx + 3] = 255;
            } else {
                rgba[idx] = bg_r;
                rgba[idx + 1] = bg_g;
                rgba[idx + 2] = bg_b;
                rgba[idx + 3] = 255;
            }
        }
    }
    Icon::from_rgba(rgba, w, h).ok()
}

struct AppHost {
    app: LspdGovApp,
    _tray: Option<TrayIcon>,
}

impl eframe::App for AppHost {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.app.process_events_and_timers(ctx);
        ui::render_app(&mut self.app, ctx);
    }
}

fn main() -> eframe::Result<()> {
    let cfg_boot = config::load_config();
    let is_gov = cfg_boot.is_gov();

    let mut tray_holder: Option<TrayIcon> = None;

    let app = LspdGovApp::new(|tx: Sender<WorkerMsg>| {
        let menu = Menu::new();
        let m_open = MenuItem::new(
            if is_gov {
                "Bodycam & Galerie öffnen (F12)"
            } else {
                "Grandkasten Rechner öffnen (F12)"
            },
            true,
            None,
        );
        let m_prompter = MenuItem::new("Teleprompter & Rechte (F10)", !is_gov, None);
        let m_bodycam = MenuItem::new("Bodycam-Galerie öffnen (ALT+G)", true, None);
        let m_test = MenuItem::new("Test-Overlay öffnen", true, None);
        let m_settings = MenuItem::new("Einstellungen", true, None);
        let m_quit = MenuItem::new("Beenden", true, None);

        let id_open = m_open.id().clone();
        let id_prompter = m_prompter.id().clone();
        let id_bodycam = m_bodycam.id().clone();
        let id_test = m_test.id().clone();
        let id_settings = m_settings.id().clone();
        let id_quit = m_quit.id().clone();

        let _ = menu.append(&m_open);
        if !is_gov {
            let _ = menu.append(&m_prompter);
        }
        let _ = menu.append(&m_bodycam);
        let _ = menu.append(&m_test);
        let _ = menu.append(&m_settings);
        let _ = menu.append(&PredefinedMenuItem::separator());
        let _ = menu.append(&m_quit);

        if let Some(icon) = build_tray_icon(is_gov) {
            tray_holder = TrayIconBuilder::new()
                .with_menu(Box::new(menu))
                .with_tooltip(format!(
                    "{} Log Assistent v{} (Rust)",
                    if is_gov { "GOV" } else { "LSPD" },
                    config::CURRENT_VERSION
                ))
                .with_icon(icon)
                .build()
                .ok();
        }

        std::thread::spawn(move || {
            let rx = MenuEvent::receiver();
            while let Ok(ev) = rx.recv() {
                if ev.id == id_open {
                    let _ = tx.send(WorkerMsg::TrayAction(TrayCmd::ToggleMain));
                } else if ev.id == id_prompter {
                    let _ = tx.send(WorkerMsg::TrayAction(TrayCmd::TogglePrompter));
                } else if ev.id == id_bodycam {
                    let _ = tx.send(WorkerMsg::TrayAction(TrayCmd::OpenBodycam));
                } else if ev.id == id_test {
                    let _ = tx.send(WorkerMsg::TrayAction(TrayCmd::TestOverlay));
                } else if ev.id == id_settings {
                    let _ = tx.send(WorkerMsg::TrayAction(TrayCmd::OpenSettings));
                } else if ev.id == id_quit {
                    let _ = tx.send(WorkerMsg::TrayAction(TrayCmd::Quit));
                }
            }
        });
    });

    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_title(if is_gov {
                "GOV Dienst-Assistent (Rust)"
            } else {
                "LSPD Grandkasten & Dienst-Assistent (Rust)"
            })
            .with_inner_size([1240.0, 760.0])
            .with_min_inner_size([780.0, 520.0])
            .with_always_on_top(),
        ..Default::default()
    };

    eframe::run_native(
        "LSPD_GOV_Assistent_Rust",
        options,
        Box::new(move |cc| {
            egui_extras::install_image_loaders(&cc.egui_ctx);
            Ok(Box::new(AppHost {
                app,
                _tray: tray_holder,
            }))
        }),
    )
}
