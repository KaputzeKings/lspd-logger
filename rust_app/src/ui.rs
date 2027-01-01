use crate::app::{LspdGovApp, MainTab};
use crate::config::{
    all_themes, bodycam_dir, format_hms, save_bodycam_gallery, save_config, theme_by_name,
    BodycamEntry, ThemePalette, CURRENT_VERSION,
};
use crate::discord::{format_gov_activities, format_gov_duration, format_gov_start_message};
use crate::grandkasten::{
    category_color, format_money_de, CATEGORIES, ORGAS, PROMPTER_TEMPLATES, TOW_ZONES,
};
use crate::recorder::{
    analyze_request_time, cut_video_clip_ffmpeg, open_video_at_offset, RecState,
};
use crate::win32::{clipboard_set_file_drop, clipboard_set_text, set_windows_autostart};
use chrono::Local;
use egui::{
    Align, Color32, CornerRadius, Frame, Layout, Margin, RichText, ScrollArea, Sense, Stroke,
    Vec2, ViewportBuilder, ViewportId,
};
use std::path::Path;
use std::time::{Duration, Instant};

pub fn apply_theme_visuals(ctx: &egui::Context, t: &ThemePalette) {
    let mut visuals = egui::Visuals::dark();
    visuals.window_fill = t.bg;
    visuals.panel_fill = t.bg;
    visuals.extreme_bg_color = t.surface;
    visuals.faint_bg_color = t.card_bg;
    visuals.override_text_color = Some(t.text);

    visuals.widgets.noninteractive.bg_fill = t.card_bg;
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0, t.border_subtle);
    visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0, t.text);
    visuals.widgets.noninteractive.corner_radius = CornerRadius::same(8);

    visuals.widgets.inactive.bg_fill = t.card_bg;
    visuals.widgets.inactive.weak_bg_fill = t.card_bg;
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0, t.border_subtle);
    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0, t.text);
    visuals.widgets.inactive.corner_radius = CornerRadius::same(8);

    visuals.widgets.hovered.bg_fill = t.card_hover;
    visuals.widgets.hovered.weak_bg_fill = t.card_hover;
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0, t.border);
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0, Color32::WHITE);
    visuals.widgets.hovered.corner_radius = CornerRadius::same(8);

    visuals.widgets.active.bg_fill = t.card_active_bg;
    visuals.widgets.active.bg_stroke = Stroke::new(1.5, t.accent);
    visuals.widgets.active.fg_stroke = Stroke::new(1.0, Color32::WHITE);
    visuals.widgets.active.corner_radius = CornerRadius::same(8);

    visuals.selection.bg_fill = t.accent.gamma_multiply(0.35);
    visuals.selection.stroke = Stroke::new(1.0, t.accent);
    ctx.set_visuals(visuals);
}

pub fn render_app(app: &mut LspdGovApp, ctx: &egui::Context) {
    if !app.font_applied {
        app.apply_selected_font(ctx);
    }

    let theme = theme_by_name(&app.cfg.calc_theme);
    apply_theme_visuals(ctx, theme);

    // Keep background hotkeys/timers alive at low overhead (10Hz when hidden, smooth when active)
    let repaint_ms = if app.main_visible
        || app.prompter_hud_visible
        || app.screenshot_overlay_visible
        || app.paste_active
        || app.toast.is_some()
    {
        33
    } else {
        100
    };
    ctx.request_repaint_after(Duration::from_millis(repaint_ms));

    // Close button on main window hides to tray instead of quitting!
    if ctx.input(|i| i.viewport().close_requested()) && !app.should_quit {
        ctx.send_viewport_cmd(egui::ViewportCommand::CancelClose);
        app.main_visible = false;
        ctx.send_viewport_cmd(egui::ViewportCommand::Visible(false));
    }

    // 1. Main F12 Window UI
    if app.main_visible {
        render_main_window(app, ctx, theme);
    }

    // 2. Secondary Native Always-On-Top Overlays
    render_rec_mini_hud(app, ctx);
    render_prompter_floating_hud(app, ctx, theme);
    render_screenshot_overlay(app, ctx, theme);
    render_paste_or_toast_hud(app, ctx);
}

fn render_main_window(app: &mut LspdGovApp, ctx: &egui::Context, t: &ThemePalette) {
    let is_gov = app.cfg.is_gov();
    if is_gov && matches!(app.active_tab, MainTab::Bussgeld | MainTab::Tow | MainTab::Prompter) {
        app.active_tab = MainTab::Bodycam;
    }

    egui::TopBottomPanel::top("top_header")
        .frame(
            Frame::new()
                .fill(t.surface)
                .inner_margin(Margin::symmetric(16, 10))
                .stroke(Stroke::new(1.0, t.border_subtle)),
        )
        .show(ctx, |ui| {
            ui.horizontal(|ui| {
                if is_gov {
                    ui.label(RichText::new("GOV").size(16.0).strong().color(t.accent));
                    ui.label(RichText::new("DIENST-ASSISTENT").size(13.0).color(t.text_muted));
                } else {
                    ui.label(RichText::new("GRANDKASTEN").size(16.0).strong().color(t.text));
                    ui.label(RichText::new("RUST EDITION").size(12.0).strong().color(t.accent));
                }
                ui.label(
                    RichText::new(format!("v{} · <2ms", CURRENT_VERSION))
                        .size(10.5)
                        .color(t.text_muted),
                );

                ui.add_space(12.0);

                // Tabs
                let mut tab_btn = |tab: MainTab, label: &str| {
                    let active = app.active_tab == tab;
                    let bg = if active { t.accent } else { t.card_bg };
                    let fg = if active { t.accent_text } else { t.text_muted };
                    let resp = ui.add(
                        egui::Button::new(RichText::new(label).size(12.5).strong().color(fg))
                            .fill(bg)
                            .corner_radius(CornerRadius::same(8))
                            .min_size(Vec2::new(0.0, 28.0)),
                    );
                    if resp.clicked() {
                        app.active_tab = tab;
                    }
                };

                if !is_gov {
                    tab_btn(MainTab::Bussgeld, "Bußgeld & Wanteds");
                    tab_btn(MainTab::Tow, "TOW Rechner");
                    tab_btn(MainTab::Prompter, "Teleprompter & Rechte");
                }
                tab_btn(MainTab::Bodycam, "Bodycam & Galerie");
                tab_btn(MainTab::Settings, "Einstellungen");

                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if ui
                        .add(
                            egui::Button::new(RichText::new("✕").strong().color(Color32::WHITE))
                                .fill(t.danger)
                                .corner_radius(CornerRadius::same(6))
                                .min_size(Vec2::new(26.0, 26.0)),
                        )
                        .on_hover_text("In Tray minimieren (F12 zum erneuten Öffnen)")
                        .clicked()
                    {
                        app.main_visible = false;
                        ctx.send_viewport_cmd(egui::ViewportCommand::Visible(false));
                    }

                    ui.label(RichText::new("[F12] Ausblenden").size(11.0).color(t.text_muted));

                    // Live Theme switcher
                    let mut chosen_theme = app.cfg.calc_theme.clone();
                    egui::ComboBox::from_id_salt("hdr_theme")
                        .width(175.0)
                        .selected_text(RichText::new(&chosen_theme).size(11.5))
                        .show_ui(ui, |ui| {
                            for th in all_themes() {
                                if ui.selectable_value(&mut chosen_theme, th.name.to_string(), th.name).clicked() {
                                    app.cfg.calc_theme = chosen_theme.clone();
                                    app.cfg.hud.theme = chosen_theme.clone();
                                    save_config(&app.cfg);
                                }
                            }
                        });
                });
            });
        });

    egui::CentralPanel::default()
        .frame(Frame::new().fill(t.bg).inner_margin(Margin::same(14)))
        .show(ctx, |ui| match app.active_tab {
            MainTab::Bussgeld => render_bussgeld_tab(app, ui, t),
            MainTab::Tow => render_tow_tab(app, ui, t),
            MainTab::Prompter => render_prompter_tab(app, ui, t),
            MainTab::Bodycam => render_bodycam_tab(app, ui, t),
            MainTab::Settings => render_settings_tab(app, ui, ctx, t),
        });
}

// =============================================================================
// TAB 1: BUßGELD & WANTEDS (1:1 GRANDKASTEN, ZERO-LAG RUST RENDER)
// =============================================================================

fn render_bussgeld_tab(app: &mut LspdGovApp, ui: &mut egui::Ui, t: &ThemePalette) {
    let total_w = ui.available_width();
    let left_w = (total_w * 0.62).max(460.0);
    let right_w = (total_w - left_w - 14.0).max(290.0);

    ui.horizontal_top(|ui| {
        // LEFT: Search + Category Pills + Offense Card Grid
        ui.allocate_ui_with_layout(
            Vec2::new(left_w, ui.available_height()),
            Layout::top_down(Align::LEFT),
            |ui| {
                // Search bar
                ui.horizontal(|ui| {
                    let resp = ui.add_sized(
                        Vec2::new(left_w - 44.0, 32.0),
                        egui::TextEdit::singleline(&mut app.gk.search_query)
                            .hint_text("Straftat, Paragraph oder Stichwort suchen (z. B. Mord, Flucht, §4)..."),
                    );
                    if resp.changed() {}
                    if ui
                        .add_sized(Vec2::new(32.0, 32.0), egui::Button::new("✕"))
                        .clicked()
                    {
                        app.gk.search_query.clear();
                    }
                });

                ui.add_space(6.0);

                // Category Pills
                ui.horizontal_wrapped(|ui| {
                    ui.spacing_mut().item_spacing = Vec2::new(6.0, 6.0);
                    for &(cat_name, dot_col) in CATEGORIES {
                        let active = app.gk.current_category == cat_name;
                        let bg = if active { t.accent } else { t.card_bg };
                        let fg = if active { t.accent_text } else { t.text_muted };
                        let resp = ui.add(
                            egui::Button::new(
                                RichText::new(format!("● {}", cat_name))
                                    .size(11.5)
                                    .strong()
                                    .color(if active { fg } else { dot_col }),
                            )
                            .fill(bg)
                            .stroke(Stroke::new(1.0, if active { t.accent } else { t.border_subtle }))
                            .corner_radius(CornerRadius::same(14)),
                        );
                        if resp.clicked() {
                            app.gk.current_category = cat_name.to_string();
                        }
                    }
                });

                ui.add_space(8.0);

                // Filtered Offenses Grid (2 or 3 columns depending on width)
                let indices = app.gk.filtered_indices();
                let cols = if left_w >= 760.0 {
                    3
                } else if left_w >= 480.0 {
                    2
                } else {
                    1
                };
                let card_w = ((left_w - 18.0 - (cols as f32 - 1.0) * 8.0) / cols as f32).max(200.0);

                let mut changed = false;
                let mut toggle_key: Option<String> = None;
                let mut set_vol: Option<(String, u32)> = None;
                let mut toggle_star: Option<String> = None;

                ScrollArea::vertical()
                    .id_salt("offenses_scroll")
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        if indices.is_empty() {
                            ui.add_space(30.0);
                            ui.centered_and_justified(|ui| {
                                ui.label(
                                    RichText::new("Keine passenden Straftatbestände gefunden.")
                                        .size(13.5)
                                        .color(t.text_muted),
                                );
                            });
                            return;
                        }

                        egui::Grid::new("offenses_grid")
                            .num_columns(cols)
                            .spacing(Vec2::new(8.0, 8.0))
                            .show(ui, |ui| {
                                for (pos, &idx) in indices.iter().enumerate() {
                                    let item = &app.gk.offenses[idx];
                                    let is_sel = app.gk.selected.contains_key(&item.key);
                                    let vol_sel = *app.gk.selected.get(&item.key).unwrap_or(&0);
                                    let is_star = *app.gk.starred.get(&item.key).unwrap_or(&false);

                                    let bg = if is_sel { t.card_active_bg } else { t.card_bg };
                                    let border = if is_sel {
                                        Stroke::new(1.8, t.card_active_border)
                                    } else {
                                        Stroke::new(1.0, t.border_subtle)
                                    };

                                    let frame_resp = Frame::new()
                                        .fill(bg)
                                        .stroke(border)
                                        .corner_radius(CornerRadius::same(9))
                                        .inner_margin(Margin::same(9))
                                        .show(ui, |ui| {
                                            ui.set_width(card_w - 18.0);
                                            ui.set_min_height(74.0);

                                            // Row 1: Dot + Paragraph ID + Check + License Badge + Star
                                            ui.horizontal(|ui| {
                                                let dc = category_color(&item.category);
                                                ui.label(RichText::new("●").size(10.0).color(dc));
                                                ui.label(RichText::new(&item.id).size(12.5).strong().color(t.text));
                                                if is_sel {
                                                    ui.label(RichText::new("✓").size(12.5).strong().color(t.card_active_border));
                                                }
                                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                                    let star_col = if is_star {
                                                        Color32::from_rgb(0xea, 0xb3, 0x08)
                                                    } else {
                                                        Color32::from_rgb(0x47, 0x55, 0x69)
                                                    };
                                                    if ui
                                                        .add(
                                                            egui::Button::new(RichText::new("★").size(13.0).color(star_col))
                                                                .frame(false),
                                                        )
                                                        .clicked()
                                                    {
                                                        toggle_star = Some(item.key.clone());
                                                    }
                                                    if item.info_lower.contains("entziehen") {
                                                        let badge = if item.info_lower.contains("führerschein") {
                                                            "FS-Entzug"
                                                        } else {
                                                            "WS-Entzug"
                                                        };
                                                        Frame::new()
                                                            .fill(Color32::from_rgb(0x28, 0x12, 0x14))
                                                            .stroke(Stroke::new(1.0, Color32::from_rgb(0x5a, 0x1f, 0x22)))
                                                            .corner_radius(CornerRadius::same(4))
                                                            .inner_margin(Margin::symmetric(5, 1))
                                                            .show(ui, |ui| {
                                                                ui.label(RichText::new(badge).size(9.5).color(t.danger));
                                                            });
                                                    }
                                                });
                                            });

                                            // Row 2: Description
                                            ui.label(RichText::new(&item.name).size(11.5).color(t.text));

                                            ui.add_space(4.0);

                                            // Row 3: Stars / Voluntary buttons + Fine
                                            ui.horizontal(|ui| {
                                                if item.base_wanteds == 0 && item.voluntary_wanteds == 0 {
                                                    ui.label(RichText::new("-").size(11.5).color(t.text_muted));
                                                } else {
                                                    if item.base_wanteds > 0 {
                                                        ui.label(
                                                            RichText::new("★".repeat(item.base_wanteds as usize))
                                                                .size(12.5)
                                                                .color(t.stars),
                                                        );
                                                    }
                                                    if item.voluntary_wanteds > 0 {
                                                        ui.label(RichText::new("Grau:").size(10.0).color(t.text_muted));
                                                        for c in 0..=item.voluntary_wanteds {
                                                            let active_v = is_sel && vol_sel == c;
                                                            let b = ui.add(
                                                                egui::Button::new(
                                                                    RichText::new(c.to_string()).size(10.0).strong().color(
                                                                        if active_v { Color32::BLACK } else { t.text_muted },
                                                                    ),
                                                                )
                                                                .fill(if active_v { t.stars } else { t.surface })
                                                                .min_size(Vec2::new(19.0, 18.0))
                                                                .corner_radius(CornerRadius::same(4)),
                                                            );
                                                            if b.clicked() {
                                                                set_vol = Some((item.key.clone(), c));
                                                            }
                                                        }
                                                    }
                                                }

                                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                                    ui.label(
                                                        RichText::new(format_money_de(item.fine))
                                                            .size(12.5)
                                                            .strong()
                                                            .color(t.money),
                                                    );
                                                });
                                            });
                                        });

                                    let click_resp = frame_resp.response.interact(Sense::click());
                                    if click_resp.clicked() && set_vol.is_none() && toggle_star.is_none() {
                                        toggle_key = Some(item.key.clone());
                                    }

                                    if (pos + 1) % cols == 0 {
                                        ui.end_row();
                                    }
                                }
                            });
                    });

                if let Some(k) = toggle_star {
                    let cur = *app.gk.starred.get(&k).unwrap_or(&false);
                    app.gk.starred.insert(k, !cur);
                }
                if let Some((k, v)) = set_vol {
                    app.gk.selected.insert(k, v);
                    changed = true;
                } else if let Some(k) = toggle_key {
                    if app.gk.selected.contains_key(&k) {
                        app.gk.selected.remove(&k);
                    } else {
                        app.gk.selected.insert(k, 0);
                    }
                    changed = true;
                }
                if changed {
                    app.gk.recalculate();
                }
            },
        );

        ui.add_space(10.0);

        // RIGHT: Live Dashboard, Options & Aktenvermerk
        ui.allocate_ui_with_layout(
            Vec2::new(right_w, ui.available_height()),
            Layout::top_down(Align::LEFT),
            |ui| {
                ScrollArea::vertical().id_salt("calc_right_scroll").show(ui, |ui| {
                    // Box 1: Gesamtstrafe & Stars
                    Frame::new()
                        .fill(t.surface)
                        .stroke(Stroke::new(1.0, t.border_subtle))
                        .corner_radius(CornerRadius::same(10))
                        .inner_margin(Margin::same(12))
                        .show(ui, |ui| {
                            ui.set_width(right_w - 28.0);
                            ui.label(
                                RichText::new("GESAMTSTRAFE (HÖCHSTSTRAFE)")
                                    .size(10.5)
                                    .strong()
                                    .color(t.text_muted),
                            );
                            ui.add_space(4.0);
                            ui.label(
                                RichText::new(format_money_de(app.gk.result.total_fine))
                                    .size(30.0)
                                    .strong()
                                    .color(t.money),
                            );

                            // Big Star Row
                            ui.horizontal(|ui| {
                                let slots = app.gk.result.total_wanteds.max(5);
                                for i in 0..slots {
                                    let col = if i < app.gk.result.tat_wanteds {
                                        t.stars
                                    } else if i < app.gk.result.total_wanteds {
                                        Color32::from_rgb(0x94, 0xa3, 0xb8)
                                    } else {
                                        Color32::from_rgb(0x2a, 0x2a, 0x35)
                                    };
                                    ui.label(RichText::new("★").size(22.0).color(col));
                                }
                            });

                            let w_sub = if app.gk.result.sys_wanteds > 0 {
                                format!(
                                    "{} Wanteds ({} Tat + {} Sys)",
                                    app.gk.result.total_wanteds,
                                    app.gk.result.tat_wanteds,
                                    app.gk.result.sys_wanteds
                                )
                            } else {
                                format!("{} Wanteds", app.gk.result.tat_wanteds)
                            };
                            ui.label(RichText::new(w_sub).size(12.0).color(t.text_muted));

                            if !app.gk.result.warnings.is_empty() {
                                ui.add_space(6.0);
                                Frame::new()
                                    .fill(Color32::from_rgb(0x2b, 0x12, 0x14))
                                    .stroke(Stroke::new(1.0, t.danger))
                                    .corner_radius(CornerRadius::same(6))
                                    .inner_margin(Margin::same(7))
                                    .show(ui, |ui| {
                                        for w in &app.gk.result.warnings {
                                            ui.label(RichText::new(format!("⚠ {}", w)).size(11.5).strong().color(Color32::from_rgb(0xfc, 0xa5, 0xa5)));
                                        }
                                    });
                            }
                        });

                    ui.add_space(10.0);

                    // Box 2: Options & Metadata
                    Frame::new()
                        .fill(t.surface)
                        .stroke(Stroke::new(1.0, t.border_subtle))
                        .corner_radius(CornerRadius::same(10))
                        .inner_margin(Margin::same(12))
                        .show(ui, |ui| {
                            ui.set_width(right_w - 28.0);
                            ui.label(RichText::new("OPTIONEN & ZUSATZANGABEN").size(10.5).strong().color(t.text_muted));
                            ui.add_space(6.0);

                            let mut recalc = false;
                            ui.add_enabled_ui(app.gk.result.reue_allowed, |ui| {
                                if ui.checkbox(&mut app.gk.cb_reue, "Reue (StGB §35: -2 Wanteds, mind. 1)").changed() {
                                    recalc = true;
                                }
                            });
                            ui.add_enabled_ui(app.gk.result.has_stvo, |ui| {
                                if ui.checkbox(&mut app.gk.cb_repeat, "Wiederholungstäter (StVO §25 lit. 2: 2× Bußgeld)").changed() {
                                    recalc = true;
                                }
                            });
                            if ui.checkbox(&mut app.gk.cb_systemfehler, "Systemfehler vermerken").changed() {
                                recalc = true;
                            }

                            ui.add_space(6.0);
                            egui::Grid::new("opt_grid").num_columns(2).spacing(Vec2::new(8.0, 6.0)).show(ui, |ui| {
                                ui.label("Systemwanteds:");
                                if ui.add(egui::TextEdit::singleline(&mut app.gk.system_wanteds_str).desired_width(140.0).hint_text("0")).changed() {
                                    recalc = true;
                                }
                                ui.end_row();

                                ui.label("Orga:");
                                egui::ComboBox::from_id_salt("calc_orga")
                                    .width(140.0)
                                    .selected_text(&app.gk.orga)
                                    .show_ui(ui, |ui| {
                                        for &o in ORGAS {
                                            if ui.selectable_value(&mut app.gk.orga, o.to_string(), o).clicked() {
                                                recalc = true;
                                            }
                                        }
                                    });
                                ui.end_row();

                                ui.label("Beamter / TV:");
                                if ui.add(egui::TextEdit::singleline(&mut app.gk.officer_name).desired_width(140.0).hint_text("Name / Badge")).changed() {
                                    recalc = true;
                                }
                                ui.end_row();

                                ui.label("Kennzeichen:");
                                if ui.add(egui::TextEdit::singleline(&mut app.gk.plate).desired_width(140.0).hint_text("z. B. ABC-123")).changed() {
                                    recalc = true;
                                }
                                ui.end_row();
                            });

                            if recalc {
                                app.gk.recalculate();
                            }
                        });

                    ui.add_space(10.0);

                    // Box 3: Aktenvermerk
                    Frame::new()
                        .fill(t.surface)
                        .stroke(Stroke::new(1.0, t.border_subtle))
                        .corner_radius(CornerRadius::same(10))
                        .inner_margin(Margin::same(12))
                        .show(ui, |ui| {
                            ui.set_width(right_w - 28.0);
                            ui.label(RichText::new("AKTENVERMERK (1:1 GRANDKASTEN)").size(10.5).strong().color(t.text_muted));
                            ui.add_space(6.0);

                            let mut akte_disp = app.gk.result.aktenvermerk.clone();
                            ui.add(
                                egui::TextEdit::multiline(&mut akte_disp)
                                    .desired_rows(3)
                                    .desired_width(f32::INFINITY)
                                    .font(egui::TextStyle::Monospace)
                                    .interactive(false),
                            );

                            ui.add_space(8.0);
                            ui.horizontal(|ui| {
                                let copied = app
                                    .copy_feedback_until
                                    .map(|u| Instant::now() < u)
                                    .unwrap_or(false);
                                let copy_lbl = if copied { "✓ Kopiert!" } else { "Aktenvermerk kopieren" };
                                if ui
                                    .add(
                                        egui::Button::new(RichText::new(copy_lbl).strong().color(t.accent_text))
                                            .fill(t.accent)
                                            .min_size(Vec2::new(160.0, 32.0)),
                                    )
                                    .clicked()
                                    && !app.gk.result.aktenvermerk.is_empty()
                                {
                                    clipboard_set_text(&app.gk.result.aktenvermerk);
                                    app.copy_feedback_until = Some(Instant::now() + Duration::from_millis(1400));
                                }

                                if ui
                                    .add(
                                        egui::Button::new(RichText::new("Reset").strong().color(Color32::from_rgb(0xf8, 0x71, 0x71)))
                                            .fill(Color32::from_rgb(0x20, 0x11, 0x14))
                                            .stroke(Stroke::new(1.0, Color32::from_rgb(0x4a, 0x1d, 0x22)))
                                            .min_size(Vec2::new(80.0, 32.0)),
                                    )
                                    .clicked()
                                {
                                    app.gk.reset_calc();
                                }
                            });
                        });
                });
            },
        );
    });
}

// =============================================================================
// TAB 2: TOW RECHNER (1:1 StVO §8)
// =============================================================================

fn render_tow_tab(app: &mut LspdGovApp, ui: &mut egui::Ui, t: &ThemePalette) {
    ui.vertical_centered(|ui| {
        ui.add_space(10.0);
        Frame::new()
            .fill(t.surface)
            .stroke(Stroke::new(1.0, t.border))
            .corner_radius(CornerRadius::same(12))
            .inner_margin(Margin::same(18))
            .show(ui, |ui| {
                ui.set_max_width(680.0);
                ui.label(RichText::new("TOW Rechner (StVO §8 Geschwindigkeitsrechner)").size(16.0).strong().color(t.accent));
                ui.add_space(12.0);

                egui::Grid::new("tow_grid").num_columns(4).spacing(Vec2::new(10.0, 10.0)).show(ui, |ui| {
                    ui.label("Kennzeichen:");
                    ui.add(egui::TextEdit::singleline(&mut app.gk.tow_plate).hint_text("ABC-123").desired_width(160.0));
                    ui.label("Ort:");
                    ui.add(egui::TextEdit::singleline(&mut app.gk.tow_location).hint_text("z. B. Market").desired_width(180.0));
                    ui.end_row();

                    ui.label("Zone:");
                    egui::ComboBox::from_id_salt("tow_zone")
                        .width(190.0)
                        .selected_text(TOW_ZONES[app.gk.tow_zone_idx].0)
                        .show_ui(ui, |ui| {
                            for (i, &(label, _)) in TOW_ZONES.iter().enumerate() {
                                ui.selectable_value(&mut app.gk.tow_zone_idx, i, label);
                            }
                        });
                    ui.label("Gefahren (km/h):");
                    ui.add(egui::TextEdit::singleline(&mut app.gk.tow_speed).hint_text("z. B. 240").desired_width(180.0));
                    ui.end_row();
                });

                ui.add_space(8.0);
                ui.checkbox(&mut app.gk.tow_repeat, RichText::new("Wiederholungstäter (StVO §25 lit. 2)").color(Color32::from_rgb(0xfb, 0x92, 0x3c)));
                ui.add_space(10.0);

                if ui
                    .add_sized(
                        Vec2::new(ui.available_width(), 36.0),
                        egui::Button::new(RichText::new("Berechnen").size(14.0).strong().color(Color32::WHITE))
                            .fill(Color32::from_rgb(0x25, 0x63, 0xeb)),
                    )
                    .clicked()
                {
                    app.gk.calculate_tow();
                }

                ui.add_space(12.0);
                Frame::new()
                    .fill(t.card_bg)
                    .stroke(Stroke::new(1.0, t.border_subtle))
                    .corner_radius(CornerRadius::same(8))
                    .inner_margin(Margin::same(12))
                    .show(ui, |ui| {
                        ui.label(RichText::new(&app.gk.tow_fine_text).size(15.0).strong().color(t.money));
                        ui.add_space(6.0);
                        ui.label(RichText::new("Generierte Akte:").size(11.5).color(t.text_muted));
                        let mut akte_disp = app.gk.tow_akte.clone();
                        ui.add(
                            egui::TextEdit::singleline(&mut akte_disp)
                                .desired_width(f32::INFINITY)
                                .font(egui::TextStyle::Monospace)
                                .interactive(false),
                        );
                    });

                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ui
                        .add(
                            egui::Button::new(RichText::new("Akte kopieren").strong().color(t.accent_text))
                                .fill(t.accent)
                                .min_size(Vec2::new(160.0, 32.0)),
                        )
                        .clicked()
                        && !app.gk.tow_akte.is_empty()
                    {
                        clipboard_set_text(&app.gk.tow_akte);
                        app.show_toast("TOW-Akte kopiert", app.gk.tow_akte.clone(), t.accent);
                    }
                    if ui
                        .add(egui::Button::new("Reset").min_size(Vec2::new(100.0, 32.0)))
                        .clicked()
                    {
                        app.gk.reset_tow();
                    }
                });
            });
    });
}

// =============================================================================
// TAB 3: TELEPROMPTER & RECHTE (F10 + 5-Minuten Anwalts-Timer)
// =============================================================================

fn render_prompter_tab(app: &mut LspdGovApp, ui: &mut egui::Ui, t: &ThemePalette) {
    let total_w = ui.available_width();
    let left_w = 310.0;
    let right_w = (total_w - left_w - 14.0).max(320.0);

    ui.horizontal_top(|ui| {
        // Left controls & Attorney Timer
        ui.allocate_ui_with_layout(Vec2::new(left_w, ui.available_height()), Layout::top_down(Align::LEFT), |ui| {
            Frame::new()
                .fill(t.surface)
                .stroke(Stroke::new(1.0, t.border_subtle))
                .corner_radius(CornerRadius::same(10))
                .inner_margin(Margin::same(12))
                .show(ui, |ui| {
                    ui.set_width(left_w - 24.0);
                    ui.label(RichText::new("BELEHRUNGS-VORLAGEN").size(10.5).strong().color(t.text_muted));
                    ui.add_space(6.0);

                    egui::ComboBox::from_id_salt("prompter_tpl")
                        .width(left_w - 30.0)
                        .selected_text(PROMPTER_TEMPLATES[app.gk.prompter_template_idx].0)
                        .show_ui(ui, |ui| {
                            for (i, &(name, _)) in PROMPTER_TEMPLATES.iter().enumerate() {
                                if ui.selectable_value(&mut app.gk.prompter_template_idx, i, name).clicked() {
                                    app.gk.prompter_step = 0;
                                }
                            }
                        });

                    ui.add_space(8.0);
                    let hud_lbl = if app.prompter_hud_visible {
                        "Schwebendes HUD schließen (F10)"
                    } else {
                        "Schwebendes HUD öffnen (F10)"
                    };
                    if ui
                        .add_sized(
                            Vec2::new(ui.available_width(), 32.0),
                            egui::Button::new(RichText::new(hud_lbl).strong().color(t.accent_text)).fill(t.accent),
                        )
                        .clicked()
                    {
                        app.prompter_hud_visible = !app.prompter_hud_visible;
                        if app.prompter_hud_visible {
                            app.gk.prompter_step = 0;
                            app.gk.prompter_autoplay = true;
                            app.gk.prompter_countdown = app.cfg.prompter_seconds.max(1) as f32;
                        }
                    }

                    ui.add_space(8.0);
                    ui.add(egui::Slider::new(&mut app.gk.prompter_font_size, 14.0..=30.0).text("Schriftgröße"));
                });

            ui.add_space(10.0);

            // 5-Minute Attorney Timer
            Frame::new()
                .fill(t.surface)
                .stroke(Stroke::new(1.0, t.border_subtle))
                .corner_radius(CornerRadius::same(10))
                .inner_margin(Margin::same(12))
                .show(ui, |ui| {
                    ui.set_width(left_w - 24.0);
                    ui.label(RichText::new("ANWALTS-WARTEFRIST (5 MIN.)").size(10.5).strong().color(t.text_muted));
                    let secs = app.gk.attorney_seconds.ceil() as u32;
                    let m = secs / 60;
                    let s = secs % 60;
                    ui.label(
                        RichText::new(format!("{:02}:{:02}", m, s))
                            .size(32.0)
                            .strong()
                            .color(if secs <= 30 { t.danger } else { Color32::from_rgb(0x38, 0xbd, 0xf8) }),
                    );
                    ui.add(egui::ProgressBar::new(app.gk.attorney_seconds / 300.0).desired_height(8.0));
                    ui.add_space(6.0);
                    ui.horizontal(|ui| {
                        let lbl = if app.gk.attorney_running { "Pause" } else { "Start" };
                        if ui.button(lbl).clicked() {
                            app.gk.attorney_running = !app.gk.attorney_running;
                        }
                        if ui.button("Reset (5:00)").clicked() {
                            app.gk.attorney_running = false;
                            app.gk.attorney_seconds = 300.0;
                        }
                    });
                    ui.add_space(6.0);
                    if ui.button("Vermerk: Frist abgelaufen kopieren").clicked() {
                        let txt = format!(
                            "{} - Anwalt verlangt, 5-Minuten-Wartefrist ergebnislos verstrichen",
                            Local::now().format("%d.%m %H:%M")
                        );
                        clipboard_set_text(&txt);
                        app.show_toast("Vermerk kopiert", txt, t.accent);
                    }
                    if ui.button("Vermerk: Anwalt erschienen kopieren").clicked() {
                        let txt = format!(
                            "{} - Anwalt vor Ort erschienen - Akteneinsicht gewährt",
                            Local::now().format("%d.%m %H:%M")
                        );
                        clipboard_set_text(&txt);
                        app.show_toast("Vermerk kopiert", txt, t.accent);
                    }
                });
        });

        ui.add_space(12.0);

        // Right: Teleprompter sentences
        ui.allocate_ui_with_layout(Vec2::new(right_w, ui.available_height()), Layout::top_down(Align::LEFT), |ui| {
            Frame::new()
                .fill(t.surface)
                .stroke(Stroke::new(1.0, t.border_subtle))
                .corner_radius(CornerRadius::same(10))
                .inner_margin(Margin::same(14))
                .show(ui, |ui| {
                    let lines = app.gk.current_prompter_lines();
                    ui.horizontal(|ui| {
                        if ui.button("◀ Zurück").clicked() && app.gk.prompter_step > 0 {
                            app.gk.prompter_step -= 1;
                        }
                        if ui.button("Weiter ▶").clicked() && app.gk.prompter_step + 1 < lines.len() {
                            app.gk.prompter_step += 1;
                        }
                        let auto_lbl = if app.gk.prompter_autoplay {
                            format!("⏸ Auto ({:.0}s)", app.gk.prompter_countdown.ceil())
                        } else {
                            "▶ Autoplay".into()
                        };
                        if ui.button(auto_lbl).clicked() {
                            app.gk.prompter_autoplay = !app.gk.prompter_autoplay;
                            app.gk.prompter_countdown = app.cfg.prompter_seconds.max(1) as f32;
                        }
                        if ui.button("Alles kopieren").clicked() {
                            clipboard_set_text(&lines.join("\n"));
                            app.show_toast("Kopiert", "Komplette Belehrung kopiert.", t.accent);
                        }
                    });
                    ui.add_space(10.0);
                    ScrollArea::vertical().id_salt("prompter_lines").show(ui, |ui| {
                        for (i, &line) in lines.iter().enumerate() {
                            let active = i == app.gk.prompter_step;
                            let resp = Frame::new()
                                .fill(if active { t.card_active_bg } else { t.card_bg })
                                .stroke(Stroke::new(if active { 1.8 } else { 1.0 }, if active { t.accent } else { t.border_subtle }))
                                .corner_radius(CornerRadius::same(8))
                                .inner_margin(Margin::same(10))
                                .show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    ui.label(
                                        RichText::new(line)
                                            .size(if active { app.gk.prompter_font_size } else { app.gk.prompter_font_size * 0.8 })
                                            .color(if active { Color32::WHITE } else { t.text_muted }),
                                    );
                                })
                                .response
                                .interact(Sense::click());
                            if resp.clicked() {
                                app.gk.prompter_step = i;
                            }
                            ui.add_space(6.0);
                        }
                    });
                });
        });
    });
}

// =============================================================================
// TAB 4: BODYCAM & GALERIE (LSPD & GOV)
// =============================================================================

fn render_bodycam_tab(app: &mut LspdGovApp, ui: &mut egui::Ui, t: &ThemePalette) {
    // Top Status & Quick Action Bar
    Frame::new()
        .fill(t.surface)
        .stroke(Stroke::new(1.0, t.border_subtle))
        .corner_radius(CornerRadius::same(10))
        .inner_margin(Margin::same(10))
        .show(ui, |ui| {
            ui.horizontal_wrapped(|ui| {
                // Bodycam Session Pill
                let (bc_lbl, bc_col) = if app.bodycam_session.active {
                    let elap = format_hms((Local::now().timestamp() as f64) - app.bodycam_session.start_epoch);
                    (format!("● BODYCAM AKTIV ({})", elap), Color32::from_rgb(0x4b, 0xd4, 0xa3))
                } else {
                    ("● BODYCAM INAKTIV".into(), t.text_muted)
                };
                ui.label(RichText::new(bc_lbl).strong().size(12.0).color(bc_col));
                ui.separator();

                // Recorder Status Pill
                let rec_col = match app.recorder_status.state {
                    RecState::Recording => Color32::from_rgb(0x4b, 0xd4, 0xa3),
                    RecState::Standby => Color32::from_rgb(0xf7, 0xbd, 0x2e),
                    RecState::Stopped => t.danger,
                };
                ui.label(RichText::new(format!("● {}", app.recorder_status.label)).strong().size(12.0).color(rec_col));

                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if ui.button("Ordner öffnen").clicked() {
                        let _ = std::process::Command::new("explorer").arg(bodycam_dir()).spawn();
                    }
                    if ui.button("Manueller Screenshot").clicked() {
                        app.take_manual_bodycam_screenshot();
                    }
                    if ui.button("Schicht-Timeline kopieren").clicked() {
                        let txt: String = app
                            .bodycam_session
                            .markers
                            .iter()
                            .map(|m| format!("[Video {} | {}] {}", m.video_timestamp, m.time, m.label))
                            .collect::<Vec<_>>()
                            .join("\n");
                        let out = if txt.is_empty() {
                            "Keine Timeline-Marker in aktueller Schicht.".into()
                        } else {
                            txt
                        };
                        clipboard_set_text(&out);
                        app.show_toast("Timeline kopiert", "Alle Zeitstempel in der Zwischenablage.", t.stars);
                    }
                    if ui
                        .add(
                            egui::Button::new(RichText::new("Bodycam-Anforderung (±3 Min.)").strong().color(t.stars))
                                .stroke(Stroke::new(1.0, t.stars)),
                        )
                        .clicked()
                    {
                        app.bc_req_open = !app.bc_req_open;
                    }
                });
            });
        });

    ui.add_space(8.0);

    // Collapsible Bodycam-Anforderung (±3 Min.) panel
    if app.bc_req_open {
        Frame::new()
            .fill(Color32::from_rgb(0x19, 0x16, 0x10))
            .stroke(Stroke::new(1.0, t.stars))
            .corner_radius(CornerRadius::same(10))
            .inner_margin(Margin::same(10))
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new("Bodycam-Anforderung prüfen:").strong().color(t.stars));
                    ui.label("Datum:");
                    ui.add(egui::TextEdit::singleline(&mut app.bc_req_date).desired_width(95.0));
                    ui.label("Uhrzeit:");
                    ui.add(egui::TextEdit::singleline(&mut app.bc_req_time).desired_width(65.0));
                    if ui.button("Zeitcode berechnen (±3 Min.)").clicked() {
                        let sh = if app.bodycam_session.active {
                            Some(app.bodycam_session.start_epoch)
                        } else {
                            None
                        };
                        app.bc_req_result = Some(analyze_request_time(
                            &app.bc_req_date,
                            &app.bc_req_time,
                            &app.cfg.bodycam.video_dir,
                            app.cfg.bodycam.request_buffer_minutes,
                            sh,
                        ));
                    }
                });
                if let Some(res) = app.bc_req_result.clone() {
                    ui.add_space(4.0);
                    ui.label(RichText::new(&res.summary).strong().color(if res.found { t.money } else { t.danger }));
                    if res.found && !res.video_path.is_empty() {
                        ui.horizontal(|ui| {
                            if ui.button(format!("▶ In VLC ab {} öffnen", res.skip_start_tc)).clicked() {
                                if let Err(e) = open_video_at_offset(&res.video_path, res.skip_start_sec) {
                                    app.show_toast("VLC-Fehler", e, t.danger);
                                }
                            }
                            if ui.button("✂ FFmpeg Clip schneiden (±3 Min.)").clicked() {
                                match cut_video_clip_ffmpeg(&res.video_path, res.skip_start_sec, res.clip_end_sec) {
                                    Ok(out) => app.show_toast("Clip geschnitten!", out, t.money),
                                    Err(e) => app.show_toast("FFmpeg-Fehler", e, t.danger),
                                }
                            }
                        });
                    }
                }
            });
        ui.add_space(8.0);
    }

    // 4 Bodycam Action Cards
    let cards = [
        ("dienstbeginn", "Dienstbeginn", "ALT + 1", Color32::from_rgb(0x4b, 0xd4, 0xa3), &app.cfg.bodycam.macros_dienstbeginn[0]),
        ("situation", "Situation gesichert", "ALT + 2", Color32::from_rgb(0x5e, 0xa2, 0xef), &app.cfg.bodycam.macros_situation[0]),
        ("dienstende", "Dienstende", "ALT + 3", Color32::from_rgb(0xef, 0x44, 0x44), &app.cfg.bodycam.macros_dienstende[0]),
        ("uniformwechsel", "Uniformwechsel", "ALT + 4", Color32::from_rgb(0xa8, 0x7f, 0xfb), &app.cfg.bodycam.macros_uniformwechsel[0]),
    ];
    let mut trigger_act: Option<&'static str> = None;
    ui.columns(4, |cols| {
        for (i, &(ak, title, hk, col, preview)) in cards.iter().enumerate() {
            Frame::new()
                .fill(t.card_bg)
                .stroke(Stroke::new(1.0, t.border_subtle))
                .corner_radius(CornerRadius::same(10))
                .inner_margin(Margin::same(10))
                .show(&mut cols[i], |ui| {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("●").color(col));
                        ui.label(RichText::new(title).strong().size(12.5));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            ui.label(RichText::new(hk).size(10.0).color(t.text_muted));
                        });
                    });
                    let short: String = preview.chars().take(54).collect();
                    ui.label(RichText::new(format!("{}...", short)).size(10.5).color(t.text_muted));
                    ui.add_space(6.0);
                    if ui
                        .add_sized(
                            Vec2::new(ui.available_width(), 26.0),
                            egui::Button::new(RichText::new("Ausführen + Screenshot").size(11.0).strong().color(col))
                                .stroke(Stroke::new(1.0, col)),
                        )
                        .clicked()
                    {
                        trigger_act = Some(ak);
                    }
                });
        }
    });
    if let Some(ak) = trigger_act {
        app.trigger_bodycam_action(ak, true);
    }

    ui.add_space(6.0);

    // 24/7-Shop Bodycam Info Bar
    Frame::new()
        .fill(t.surface)
        .stroke(Stroke::new(1.0, t.border_subtle))
        .corner_radius(CornerRadius::same(8))
        .inner_margin(Margin::symmetric(10, 6))
        .show(ui, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("24/7-Shop Bodycam (Selbstzahler):").strong().size(11.0).color(t.stars));
                ui.label(RichText::new("Westen die nicht verdecken:").size(11.0).color(t.text_muted));
                ui.label(RichText::new("Männlich: 1, 2, 4, 6").strong().size(11.0).color(t.money));
                ui.label(RichText::new("|").color(t.text_muted));
                ui.label(RichText::new("Weiblich: 1, 2").strong().size(11.0).color(Color32::from_rgb(0xec, 0x5b, 0xa3)));
            });
        });

    ui.add_space(8.0);

    // Gallery Filter & Search
    ui.horizontal(|ui| {
        for &(key, label) in &[
            ("Alle", "Alle"),
            ("dienstbeginn", "Dienstbeginn"),
            ("situation", "Situation"),
            ("dienstende", "Dienstende"),
            ("uniformwechsel", "Uniformwechsel"),
        ] {
            let act = app.bc_filter == key;
            if ui
                .add(
                    egui::Button::new(RichText::new(label).size(11.5).strong().color(if act { t.accent_text } else { t.text_muted }))
                        .fill(if act { t.accent } else { t.card_bg }),
                )
                .clicked()
            {
                app.bc_filter = key.into();
            }
        }
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.add(egui::TextEdit::singleline(&mut app.bc_search).desired_width(220.0).hint_text("Galerie durchsuchen..."));
        });
    });

    ui.add_space(8.0);

    // Gallery Grid
    let mut delete_id: Option<String> = None;
    let q = app.bc_search.trim().to_lowercase();
    let matching: Vec<BodycamEntry> = app
        .bodycam_gallery
        .iter()
        .filter(|e| {
            (app.bc_filter == "Alle" || e.action == app.bc_filter)
                && (q.is_empty()
                    || e.title.to_lowercase().contains(&q)
                    || e.timestamp.to_lowercase().contains(&q))
        })
        .cloned()
        .collect();

    ScrollArea::vertical().id_salt("bc_gallery_scroll").auto_shrink([false, false]).show(ui, |ui| {
        if matching.is_empty() {
            ui.add_space(36.0);
            ui.vertical_centered(|ui| {
                ui.label(RichText::new("Keine Bodycam-Screenshots vorhanden").size(14.0).strong());
                ui.label(
                    RichText::new("Drücke ingame ALT + 1 bei Dienstbeginn oder ALT + 2 nach einer Situation.")
                        .size(12.0)
                        .color(t.text_muted),
                );
            });
            return;
        }
        let cols = ((ui.available_width() / 270.0) as usize).clamp(2, 4);
        egui::Grid::new("bc_grid").num_columns(cols).spacing(Vec2::new(10.0, 10.0)).show(ui, |ui| {
            for (i, entry) in matching.iter().enumerate() {
                Frame::new()
                    .fill(t.card_bg)
                    .stroke(Stroke::new(1.0, t.border_subtle))
                    .corner_radius(CornerRadius::same(10))
                    .inner_margin(Margin::same(8))
                    .show(ui, |ui| {
                        ui.set_width(250.0);
                        let uri = format!("file://{}", entry.file_path.replace('\\', "/"));
                        ui.add(
                            egui::Image::new(uri)
                                .max_size(Vec2::new(244.0, 132.0))
                                .corner_radius(CornerRadius::same(6)),
                        );
                        ui.add_space(4.0);
                        ui.label(RichText::new(&entry.title).strong().size(12.0));
                        ui.label(
                            RichText::new(format!("{} · Video {}", entry.timestamp, entry.video_timestamp))
                                .size(10.5)
                                .color(t.text_muted),
                        );
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            if ui.button("Bild kopieren").clicked() {
                                clipboard_set_file_drop(Path::new(&entry.file_path));
                                app.show_toast("Bild kopiert", "Mit Strg+V direkt in Discord einfügen!", t.accent);
                            }
                            if ui.button("Öffnen").clicked() {
                                let _ = std::process::Command::new("cmd")
                                    .args(["/C", "start", "", &entry.file_path])
                                    .spawn();
                            }
                            if ui.button(RichText::new("🗑").color(t.danger)).clicked() {
                                delete_id = Some(entry.id.clone());
                            }
                        });
                    });
                if (i + 1) % cols == 0 {
                    ui.end_row();
                }
            }
        });
    });

    if let Some(did) = delete_id {
        if let Some(pos) = app.bodycam_gallery.iter().position(|e| e.id == did) {
            let removed = app.bodycam_gallery.remove(pos);
            let _ = std::fs::remove_file(&removed.file_path);
            save_bodycam_gallery(&app.bodycam_gallery);
        }
    }
}

// =============================================================================
// TAB 5: EINSTELLUNGEN (LSPD / GOV, Webhook, Lokal-Modus, Fonts, Bodycam)
// =============================================================================

fn render_settings_tab(app: &mut LspdGovApp, ui: &mut egui::Ui, ctx: &egui::Context, t: &ThemePalette) {
    ScrollArea::vertical().id_salt("settings_scroll").auto_shrink([false, false]).show(ui, |ui| {
        let mut dirty = false;

        // Card 1: Organisations-Modus
        Frame::new()
            .fill(t.surface)
            .stroke(Stroke::new(1.0, t.border_subtle))
            .corner_radius(CornerRadius::same(10))
            .inner_margin(Margin::same(12))
            .show(ui, |ui| {
                ui.label(RichText::new("Organisations-Modus (LSPD / GOV)").strong().size(13.0));
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if ui
                        .selectable_label(!app.cfg.is_gov(), RichText::new("LSPD – Polizei (Bußgeld, TOW, Rechte & Bodycam)").strong())
                        .clicked()
                    {
                        app.cfg.org_mode = "LSPD".into();
                        dirty = true;
                    }
                    if ui
                        .selectable_label(app.cfg.is_gov(), RichText::new("GOV – Regierung (Schicht-Logs START/ENDE & Bodycam, ohne Strafenkatalog)").strong())
                        .clicked()
                    {
                        app.cfg.org_mode = "GOV".into();
                        app.prompter_hud_visible = false;
                        dirty = true;
                    }
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.label("Reisepass / Badge-ID:");
                    if ui.add(egui::TextEdit::singleline(&mut app.cfg.user_badge).desired_width(140.0)).changed() {
                        dirty = true;
                    }
                    ui.label("Screenshot-Ordner:");
                    if ui.add(egui::TextEdit::singleline(&mut app.cfg.watch_dir).desired_width(340.0)).changed() {
                        dirty = true;
                    }
                    if ui.button("Ordner...").clicked() {
                        if let Some(folder) = rfd::FileDialog::new().pick_folder() {
                            app.cfg.watch_dir = folder.to_string_lossy().into_owned();
                            dirty = true;
                        }
                    }
                });
            });

        ui.add_space(10.0);

        // Card 2: GOV / LSPD Discord & Smart Strg+V Lokal-Modus
        Frame::new()
            .fill(t.surface)
            .stroke(Stroke::new(1.0, t.border_subtle))
            .corner_radius(CornerRadius::same(10))
            .inner_margin(Margin::same(12))
            .show(ui, |ui| {
                ui.label(RichText::new("Discord Versand & Sicherer Lokal-Modus (0 % Bann-Risiko)").strong().size(13.0));
                ui.add_space(6.0);

                if app.cfg.is_gov() {
                    if ui
                        .checkbox(
                            &mut app.cfg.gov.local_only,
                            "Sicherer Lokal-Modus (Smart Strg+V Auto-Queue: 1× Strg+V Foto → 2× Strg+V Text, 0 % Bann-Risiko)",
                        )
                        .changed()
                    {
                        dirty = true;
                    }
                    ui.add_space(6.0);
                    egui::Grid::new("gov_wh_grid").num_columns(2).spacing(Vec2::new(8.0, 6.0)).show(ui, |ui| {
                        ui.label("Offizielle GOV Webhook-URL (Optional):");
                        if ui
                            .add(
                                egui::TextEdit::singleline(&mut app.cfg.gov.webhook_url)
                                    .desired_width(480.0)
                                    .hint_text("https://discord.com/api/webhooks/..."),
                            )
                            .changed()
                        {
                            dirty = true;
                        }
                        ui.end_row();

                        ui.label("GOV Thread-ID / Link (für Forum-Webhooks):");
                        if ui
                            .add(egui::TextEdit::singleline(&mut app.cfg.gov.thread_id).desired_width(480.0))
                            .changed()
                        {
                            dirty = true;
                        }
                        ui.end_row();
                    });

                    ui.add_space(8.0);
                    ui.label(RichText::new("GOV Schicht-Aktivitäten [3]–[7]:").strong().size(11.5).color(t.text_muted));
                    ui.horizontal_wrapped(|ui| {
                        for i in 0..5 {
                            if let Some(act) = app.cfg.gov.activities.get_mut(i) {
                                ui.label(format!("[{}]", i + 3));
                                if ui.add(egui::TextEdit::singleline(act).desired_width(120.0)).changed() {
                                    dirty = true;
                                }
                            }
                        }
                    });

                    ui.add_space(6.0);
                    ui.horizontal(|ui| {
                        if ui.button("Aktiven GOV-Schichttext kopieren").clicked() {
                            let dur = format_gov_duration(app.gov_shift.elapsed_seconds());
                            let acts = format_gov_activities(&app.gov_shift.activities);
                            let txt = format_gov_start_message(
                                &app.gov_shift.date_str,
                                &app.gov_shift.start_time_str,
                                &Local::now().format("%H:%M Uhr").to_string(),
                                &dur,
                                &acts,
                                &app.cfg.log_style,
                            );
                            clipboard_set_text(&txt);
                            app.show_toast("GOV-Text kopiert", txt, t.accent);
                        }
                        if ui.button("Aktive GOV-Schicht zurücksetzen").clicked() {
                            app.gov_shift.reset();
                            app.show_toast("Zurückgesetzt", "GOV-Schichtstatus zurückgesetzt.", t.stars);
                        }
                    });
                } else {
                    egui::Grid::new("lspd_wh_grid").num_columns(2).spacing(Vec2::new(8.0, 6.0)).show(ui, |ui| {
                        ui.label("Offizielle LSPD Webhook-URL (Optional):");
                        if ui
                            .add(
                                egui::TextEdit::singleline(&mut app.cfg.lspd_webhook_url)
                                    .desired_width(480.0)
                                    .hint_text("Leer lassen für Smart Strg+V Auto-Queue"),
                            )
                            .changed()
                        {
                            dirty = true;
                        }
                        ui.end_row();
                        ui.label("LSPD Thread-ID / Link (Optional):");
                        if ui
                            .add(egui::TextEdit::singleline(&mut app.cfg.lspd_thread_id).desired_width(480.0))
                            .changed()
                        {
                            dirty = true;
                        }
                        ui.end_row();
                    });
                }

                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if ui.button("🔍 Webhook testen").clicked() {
                        app.test_configured_webhook();
                    }
                    if ui.button("Test-Overlay anzeigen").clicked() {
                        app.open_test_overlay();
                    }
                    if let Some((ok, ref msg)) = app.webhook_test_msg {
                        ui.label(RichText::new(msg).color(if ok { t.money } else { t.danger }));
                    }
                });
            });

        ui.add_space(10.0);

        // Card 3: Design, Verifizierte Schriftarten & System
        Frame::new()
            .fill(t.surface)
            .stroke(Stroke::new(1.0, t.border_subtle))
            .corner_radius(CornerRadius::same(10))
            .inner_margin(Margin::same(12))
            .show(ui, |ui| {
                ui.label(
                    RichText::new(format!(
                        "Design, Schriftarten ({} geprüft) & System",
                        app.fonts.len()
                    ))
                    .strong()
                    .size(13.0),
                );
                ui.add_space(6.0);

                ui.horizontal(|ui| {
                    ui.label("Schriftart:");
                    let mut chosen_font = app.cfg.hud.font_family.clone();
                    let mut apply_new_font = false;
                    egui::ComboBox::from_id_salt("font_combo")
                        .width(240.0)
                        .selected_text(&chosen_font)
                        .show_ui(ui, |ui| {
                            for f in &app.fonts {
                                if ui.selectable_value(&mut chosen_font, f.name.clone(), &f.name).clicked() {
                                    apply_new_font = true;
                                }
                            }
                        });
                    if apply_new_font {
                        app.cfg.hud.font_family = chosen_font;
                        app.apply_selected_font(ctx);
                        dirty = true;
                    }
                    ui.label(
                        RichText::new("Live-Vorschau: START 17:00 Uhr · Schleuse & Übung äöüß §")
                            .color(t.accent),
                    );
                });

                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if ui.checkbox(&mut app.cfg.sound_enabled, "Signalton (Piep-Sound)").changed() {
                        dirty = true;
                    }
                    if ui.checkbox(&mut app.autostart_enabled, "Mit Windows starten").changed() {
                        set_windows_autostart(app.autostart_enabled);
                    }
                    if ui
                        .checkbox(
                            &mut app.cfg.bodycam.only_when_gta_running,
                            "REC-HUD & Bodycam-Hotkeys nur bei offenem GrandRP / GTA V",
                        )
                        .changed()
                    {
                        dirty = true;
                    }
                });

                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.label("Aufnahme-Taste (Medal/OBS):");
                    if ui.add(egui::TextEdit::singleline(&mut app.cfg.bodycam.record_hotkey).desired_width(80.0)).changed() {
                        dirty = true;
                    }
                    ui.label("Video-Ordner:");
                    if ui.add(egui::TextEdit::singleline(&mut app.cfg.bodycam.video_dir).desired_width(300.0)).changed() {
                        dirty = true;
                    }
                    if ui.button("Ordner...").clicked() {
                        if let Some(folder) = rfd::FileDialog::new().pick_folder() {
                            app.cfg.bodycam.video_dir = folder.to_string_lossy().into_owned();
                            dirty = true;
                        }
                    }
                });

                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.label("Discord Text-Stil:");
                    if ui.checkbox(&mut app.cfg.log_style.bold, "Fett").changed() {
                        dirty = true;
                    }
                    if ui.checkbox(&mut app.cfg.log_style.underline, "Unterstrichen").changed() {
                        dirty = true;
                    }
                    if ui.checkbox(&mut app.cfg.log_style.italic, "Kursiv").changed() {
                        dirty = true;
                    }
                });
            });

        if dirty {
            save_config(&app.cfg);
        }
    });
}

// =============================================================================
// OVERLAY 1: LIVE ● REC MINI-HUD (Always-On-Top, Click-Through, GTA-Only)
// =============================================================================

fn render_rec_mini_hud(app: &mut LspdGovApp, ctx: &egui::Context) {
    if app.cfg.bodycam.rec_hud_mode == "off" {
        return;
    }
    if app.cfg.bodycam.only_when_gta_running && !app.recorder_status.gta_running {
        return;
    }
    if app.cfg.bodycam.rec_hud_mode == "active_only"
        && !app.bodycam_session.active
        && app.recorder_status.state != RecState::Recording
    {
        return;
    }

    let (dot_col, text) = if app.recorder_status.state == RecState::Recording || app.bodycam_session.active {
        let elap = if app.bodycam_session.active && app.bodycam_session.start_epoch > 0.0 {
            format_hms((Local::now().timestamp() as f64) - app.bodycam_session.start_epoch)
        } else {
            "LIVE".into()
        };
        (
            Color32::from_rgb(0x4b, 0xd4, 0xa3),
            format!("● {} {} · ALT+1", app.recorder_status.label, elap),
        )
    } else if app.recorder_status.state == RecState::Stopped {
        (Color32::from_rgb(0xef, 0x44, 0x44), "● AUFNAHME AUS! · ALT+1".into())
    } else {
        (Color32::from_rgb(0x8b, 0x8b, 0x98), "● BODYCAM AUS · ALT+1".into())
    };

    ctx.show_viewport_immediate(
        ViewportId::from_hash_of("rec_mini_hud"),
        ViewportBuilder::default()
            .with_title("REC HUD")
            .with_position([18.0, 18.0])
            .with_inner_size([250.0, 34.0])
            .with_decorations(false)
            .with_transparent(true)
            .with_always_on_top()
            .with_mouse_passthrough(true)
            .with_taskbar(false),
        |ctx, _class| {
            egui::CentralPanel::default()
                .frame(Frame::new().fill(Color32::TRANSPARENT))
                .show(ctx, |ui| {
                    Frame::new()
                        .fill(Color32::from_rgba_unmultiplied(14, 14, 18, 228))
                        .stroke(Stroke::new(1.2, dot_col))
                        .corner_radius(CornerRadius::same(14))
                        .inner_margin(Margin::symmetric(12, 6))
                        .show(ui, |ui| {
                            ui.label(RichText::new(&text).size(11.5).strong().color(dot_col));
                        });
                });
        },
    );
}

// =============================================================================
// OVERLAY 2: F10 FLOATING TELEPROMPTER HUD
// =============================================================================

fn render_prompter_floating_hud(app: &mut LspdGovApp, ctx: &egui::Context, t: &ThemePalette) {
    if !app.prompter_hud_visible || app.cfg.is_gov() {
        return;
    }

    let lines = app.gk.current_prompter_lines();
    let step = app.gk.prompter_step.min(lines.len().saturating_sub(1));
    let cur_line = lines.get(step).copied().unwrap_or("");
    let total = lines.len();
    let cd = app.gk.prompter_countdown.ceil() as u32;

    let mut close_now = false;
    let mut prev_step = false;
    let mut next_step = false;

    ctx.show_viewport_immediate(
        ViewportId::from_hash_of("prompter_hud"),
        ViewportBuilder::default()
            .with_title("Teleprompter HUD")
            .with_position([520.0, 42.0])
            .with_inner_size([680.0, 128.0])
            .with_decorations(false)
            .with_transparent(true)
            .with_always_on_top()
            .with_taskbar(false),
        |ctx, _class| {
            egui::CentralPanel::default()
                .frame(Frame::new().fill(Color32::TRANSPARENT))
                .show(ctx, |ui| {
                    Frame::new()
                        .fill(Color32::from_rgba_unmultiplied(14, 14, 20, 240))
                        .stroke(Stroke::new(1.5, t.accent))
                        .corner_radius(CornerRadius::same(12))
                        .inner_margin(Margin::same(14))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.label(
                                    RichText::new(format!("RECHTE ({}/{}) · Auto {}s", step + 1, total, cd))
                                        .size(11.0)
                                        .strong()
                                        .color(t.accent),
                                );
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    if ui.button("✕").clicked() {
                                        close_now = true;
                                    }
                                    if ui.button("▶").clicked() {
                                        next_step = true;
                                    }
                                    if ui.button("◀").clicked() {
                                        prev_step = true;
                                    }
                                });
                            });
                            ui.add_space(6.0);
                            ui.label(RichText::new(cur_line).size(18.0).strong().color(Color32::WHITE));
                        });
                });
        },
    );

    if close_now {
        app.prompter_hud_visible = false;
        app.gk.prompter_autoplay = false;
    }
    if prev_step && app.gk.prompter_step > 0 {
        app.gk.prompter_step -= 1;
        app.gk.prompter_countdown = app.cfg.prompter_seconds.max(1) as f32;
    }
    if next_step && app.gk.prompter_step + 1 < total {
        app.gk.prompter_step += 1;
        app.gk.prompter_countdown = app.cfg.prompter_seconds.max(1) as f32;
    }
}

// =============================================================================
// OVERLAY 3: INGAME SCREENSHOT-LOG OVERLAY (GOV & LSPD)
// =============================================================================

fn render_screenshot_overlay(app: &mut LspdGovApp, ctx: &egui::Context, t: &ThemePalette) {
    if !app.screenshot_overlay_visible {
        return;
    }

    let is_gov = app.cfg.is_gov();
    let mut clicked_slot: Option<u8> = None;
    let mut dismiss = false;

    ctx.show_viewport_immediate(
        ViewportId::from_hash_of("screenshot_log_overlay"),
        ViewportBuilder::default()
            .with_title("Log Overlay")
            .with_position([1460.0, 36.0])
            .with_inner_size([410.0, 560.0])
            .with_decorations(false)
            .with_transparent(true)
            .with_always_on_top()
            .with_taskbar(false),
        |ctx, _class| {
            egui::CentralPanel::default()
                .frame(Frame::new().fill(Color32::TRANSPARENT))
                .show(ctx, |ui| {
                    Frame::new()
                        .fill(t.bg)
                        .stroke(Stroke::new(1.5, t.border))
                        .corner_radius(CornerRadius::same(14))
                        .inner_margin(Margin::same(14))
                        .show(ui, |ui| {
                            // Header
                            ui.horizontal(|ui| {
                                if is_gov {
                                    ui.label(RichText::new("GOV").size(15.0).strong().color(t.accent));
                                    ui.label(RichText::new("Schicht-Assistent").size(13.0).color(t.text_muted));
                                } else {
                                    ui.label(RichText::new("LSPD").size(15.0).strong().color(Color32::WHITE));
                                    ui.label(RichText::new("Log Assistent").size(13.0).color(t.text_muted));
                                }
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.label(RichText::new(format!("#{}", app.cfg.user_badge)).size(11.0).color(t.text_muted));
                                });
                            });

                            ui.add_space(6.0);

                            // Status Box
                            Frame::new()
                                .fill(t.surface)
                                .stroke(Stroke::new(1.0, t.border_subtle))
                                .corner_radius(CornerRadius::same(8))
                                .inner_margin(Margin::same(8))
                                .show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    if is_gov {
                                        if app.gov_shift.active {
                                            ui.label(
                                                RichText::new(format!(
                                                    "Start: {} ({}) · Zeit: {}",
                                                    app.gov_shift.start_time_str,
                                                    app.gov_shift.date_str,
                                                    format_gov_duration(app.gov_shift.elapsed_seconds())
                                                ))
                                                .size(11.5)
                                                .strong(),
                                            );
                                            ui.label(
                                                RichText::new(format!(
                                                    "Aktivitäten: {}",
                                                    format_gov_activities(&app.gov_shift.activities)
                                                ))
                                                .size(11.0)
                                                .color(t.text_muted),
                                            );
                                        } else {
                                            ui.label(RichText::new("Keine aktive Schicht – [1] START drücken").size(11.5).color(t.accent));
                                        }
                                    } else {
                                        ui.label(RichText::new("Neuer Screenshot erkannt – Taste [1]–[7] wählen").size(11.5).color(t.text_muted));
                                    }
                                });

                            ui.add_space(8.0);

                            // Thumbnail
                            if let Some(ref p) = app.current_screenshot {
                                if p.exists() {
                                    let uri = format!("file://{}", p.to_string_lossy().replace('\\', "/"));
                                    ui.add(
                                        egui::Image::new(uri)
                                            .max_size(Vec2::new(380.0, 155.0))
                                            .corner_radius(CornerRadius::same(8)),
                                    );
                                    ui.add_space(8.0);
                                }
                            }

                            // 6 Grid Buttons + 7th Full Width
                            let btns: [(u8, String, Color32); 7] = if is_gov {
                                [
                                    (1, "[1] START (Schicht)".into(), Color32::from_rgb(0x4b, 0xd4, 0xa3)),
                                    (2, "[2] ENDE (Schicht)".into(), Color32::from_rgb(0xef, 0x44, 0x44)),
                                    (3, format!("[3] {}", app.cfg.gov.activities.get(0).map(String::as_str).unwrap_or("Schleuse")), Color32::from_rgb(0x5e, 0xa2, 0xef)),
                                    (4, format!("[4] {}", app.cfg.gov.activities.get(1).map(String::as_str).unwrap_or("Event")), Color32::from_rgb(0xa8, 0x7f, 0xfb)),
                                    (5, format!("[5] {}", app.cfg.gov.activities.get(2).map(String::as_str).unwrap_or("Schutzanfragen")), Color32::from_rgb(0xf7, 0xbd, 0x2e)),
                                    (6, format!("[6] {}", app.cfg.gov.activities.get(3).map(String::as_str).unwrap_or("Personenschutz")), Color32::from_rgb(0x2d, 0xd4, 0xbf)),
                                    (7, format!("[7] {}", app.cfg.gov.activities.get(4).map(String::as_str).unwrap_or("Bankenschutz")), Color32::from_rgb(0xec, 0x5b, 0xa3)),
                                ]
                            } else {
                                [
                                    (1, format!("[1] {}. Inhaftierung", app.lspd_counters[0]), Color32::from_rgb(0x4b, 0xd4, 0xa3)),
                                    (2, format!("[2] {}. Global", app.lspd_counters[1]), Color32::from_rgb(0xef, 0x44, 0x44)),
                                    (3, format!("[3] {}. Local", app.lspd_counters[2]), Color32::from_rgb(0x5e, 0xa2, 0xef)),
                                    (4, format!("[4] {}. Event", app.lspd_counters[3]), Color32::from_rgb(0xa8, 0x7f, 0xfb)),
                                    (5, format!("[5] {}. Shoprob", app.lspd_counters[4]), Color32::from_rgb(0xf7, 0xbd, 0x2e)),
                                    (6, format!("[6] {}. FZ-Raid", app.lspd_counters[5]), Color32::from_rgb(0x2d, 0xd4, 0xbf)),
                                    (7, format!("[7] {}. Streifenpartner", app.lspd_counters[6]), Color32::from_rgb(0xec, 0x5b, 0xa3)),
                                ]
                            };

                            egui::Grid::new("ov_btn_grid").num_columns(2).spacing(Vec2::new(6.0, 6.0)).show(ui, |ui| {
                                for (i, (slot, lbl, col)) in btns[..6].iter().enumerate() {
                                    let highlight = is_gov && ((*slot == 1 && !app.gov_shift.active) || (*slot == 2 && app.gov_shift.active));
                                    if ui
                                        .add_sized(
                                            Vec2::new(186.0, 32.0),
                                            egui::Button::new(RichText::new(format!("● {}", lbl)).size(11.5).strong().color(if highlight { Color32::WHITE } else { t.text }))
                                                .stroke(Stroke::new(if highlight { 1.6 } else { 1.0 }, if highlight { *col } else { t.border_subtle })),
                                        )
                                        .clicked()
                                    {
                                        clicked_slot = Some(*slot);
                                    }
                                    if i % 2 == 1 {
                                        ui.end_row();
                                    }
                                }
                            });

                            ui.add_space(6.0);
                            if ui
                                .add_sized(
                                    Vec2::new(ui.available_width(), 32.0),
                                    egui::Button::new(RichText::new(format!("● {}", btns[6].1)).size(11.5).strong()),
                                )
                                .clicked()
                            {
                                clicked_slot = Some(7);
                            }

                            ui.add_space(6.0);
                            if ui
                                .add_sized(
                                    Vec2::new(ui.available_width(), 30.0),
                                    egui::Button::new(RichText::new("[9] / [ENTF] Letzten Log löschen").size(11.5).color(Color32::from_rgb(0xf8, 0x71, 0x71)))
                                        .fill(Color32::from_rgb(0x1f, 0x11, 0x14)),
                                )
                                .clicked()
                            {
                                clicked_slot = Some(9);
                            }

                            ui.add_space(4.0);
                            if ui
                                .add_sized(
                                    Vec2::new(ui.available_width(), 28.0),
                                    egui::Button::new(RichText::new("[ESC] Verwerfen").size(11.5).color(t.text_muted)),
                                )
                                .clicked()
                            {
                                dismiss = true;
                            }

                            if let Some(ref st) = app.overlay_status_msg {
                                ui.add_space(4.0);
                                ui.label(RichText::new(st).size(11.5).strong().color(t.accent));
                            }
                        });
                });
        },
    );

    if let Some(s) = clicked_slot {
        app.handle_overlay_slot(s);
    }
    if dismiss {
        app.screenshot_overlay_visible = false;
    }
}

// =============================================================================
// OVERLAY 4: SMART STRG+V AUTO-QUEUE PASTE PILL & TOASTS
// =============================================================================

fn render_paste_or_toast_hud(app: &mut LspdGovApp, ctx: &egui::Context) {
    let show_paste = !app.paste_steps.is_empty();
    let show_toast = !show_paste && app.toast.is_some();
    if !show_paste && !show_toast {
        return;
    }

    let mut select_step: Option<usize> = None;
    let mut close_pill = false;

    let h = if show_paste { 108.0 } else { 64.0 };
    ctx.show_viewport_immediate(
        ViewportId::from_hash_of("paste_toast_pill"),
        ViewportBuilder::default()
            .with_title("Status Pill")
            .with_position([680.0, 22.0])
            .with_inner_size([520.0, h])
            .with_decorations(false)
            .with_transparent(true)
            .with_always_on_top()
            .with_taskbar(false),
        |ctx, _class| {
            egui::CentralPanel::default()
                .frame(Frame::new().fill(Color32::TRANSPARENT))
                .show(ctx, |ui| {
                    if show_paste {
                        let mint = Color32::from_rgb(0x4b, 0xd4, 0xa3);
                        Frame::new()
                            .fill(Color32::from_rgba_unmultiplied(16, 16, 20, 245))
                            .stroke(Stroke::new(1.5, mint))
                            .corner_radius(CornerRadius::same(12))
                            .inner_margin(Margin::same(12))
                            .show(ui, |ui| {
                                ui.horizontal(|ui| {
                                    ui.label(RichText::new("●").color(mint));
                                    ui.label(RichText::new(&app.paste_header).strong().size(12.5).color(Color32::WHITE));
                                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                        if ui.button("✕").clicked() {
                                            close_pill = true;
                                        }
                                        let badge = if app.paste_active {
                                            format!("Schritt {}/{} · Strg+V", app.paste_idx + 1, app.paste_steps.len())
                                        } else {
                                            "FERTIG ✓".into()
                                        };
                                        ui.label(RichText::new(badge).size(11.0).strong().color(mint));
                                    });
                                });
                                let hint = if app.paste_active {
                                    app.paste_steps
                                        .get(app.paste_idx)
                                        .map(|s| s.hint.as_str())
                                        .unwrap_or("")
                                } else {
                                    "Alles eingefügt! Nur noch in Discord absenden (Enter)."
                                };
                                ui.label(RichText::new(hint).size(11.5).color(Color32::from_rgb(0xd4, 0xd4, 0xd8)));
                                ui.add_space(4.0);
                                ui.horizontal(|ui| {
                                    for (i, st) in app.paste_steps.iter().enumerate() {
                                        let cur = app.paste_active && i == app.paste_idx;
                                        if ui
                                            .add(
                                                egui::Button::new(
                                                    RichText::new(format!("{}. {}", i + 1, st.label))
                                                        .size(10.5)
                                                        .strong()
                                                        .color(if cur { mint } else { Color32::from_rgb(0xa1, 0xa1, 0xaa) }),
                                                )
                                                .stroke(Stroke::new(1.0, if cur { mint } else { Color32::from_rgb(0x2a, 0x2a, 0x36) })),
                                            )
                                            .clicked()
                                        {
                                            select_step = Some(i);
                                        }
                                    }
                                });
                            });
                    } else if let Some(ref toast) = app.toast {
                        Frame::new()
                            .fill(Color32::from_rgba_unmultiplied(16, 16, 20, 240))
                            .stroke(Stroke::new(1.5, toast.accent))
                            .corner_radius(CornerRadius::same(12))
                            .inner_margin(Margin::symmetric(14, 10))
                            .show(ui, |ui| {
                                ui.horizontal(|ui| {
                                    ui.label(RichText::new("●").color(toast.accent));
                                    ui.vertical(|ui| {
                                        ui.label(RichText::new(&toast.title).strong().size(12.5).color(Color32::WHITE));
                                        ui.label(RichText::new(&toast.subtitle).size(11.0).color(Color32::from_rgb(0xa1, 0xa1, 0xaa)));
                                    });
                                });
                            });
                    }
                });
        },
    );

    if close_pill {
        app.paste_steps.clear();
        app.paste_active = false;
        app.paste_expires_at = None;
    }
    if let Some(idx) = select_step {
        app.paste_idx = idx;
        app.paste_active = true;
        app.paste_advance_at = None;
        app.paste_expires_at = Some(Instant::now() + Duration::from_secs(90));
        app.copy_current_paste_step();
    }
}
