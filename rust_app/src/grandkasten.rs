use chrono::Local;
use egui::Color32;
use serde::Deserialize;
use std::collections::{BTreeMap, HashMap};

const GRANDKASTEN_JSON: &str = include_str!("../../grandkasten_db.json");

#[derive(Clone, Debug, Deserialize)]
pub struct RawOffense {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub fine: u64,
    #[serde(default)]
    pub wanteds: u32,
    #[serde(default, rename = "mandatoryWanteds")]
    pub mandatory_wanteds: u32,
    #[serde(default, rename = "voluntaryWanteds")]
    pub voluntary_wanteds: u32,
    #[serde(default, rename = "voluntaryFine")]
    pub voluntary_fine: u64,
    #[serde(default)]
    pub info: String,
}

#[derive(Clone, Debug)]
pub struct Offense {
    pub key: String,
    pub category: String,
    pub category_lower: String,
    pub id: String,
    pub name: String,
    pub fine: u64,
    pub base_wanteds: u32,
    pub voluntary_wanteds: u32,
    pub voluntary_fine: u64,
    pub info: String,
    pub info_lower: String,
    pub search_blob: String,
}

pub const CATEGORIES: &[(&str, Color32)] = &[
    ("Alle", Color32::from_rgb(0xa1, 0xa1, 0xaa)),
    ("StVO", Color32::from_rgb(0xf7, 0xbd, 0x2e)),
    ("StGB Integrität", Color32::from_rgb(0x4b, 0xd4, 0xa3)),
    ("StGB Wirtschaft", Color32::from_rgb(0x5e, 0xa2, 0xef)),
    ("StGB Beamte", Color32::from_rgb(0xa8, 0x7f, 0xfb)),
    ("WaffG", Color32::from_rgb(0xef, 0x44, 0x44)),
    ("BtMG", Color32::from_rgb(0xec, 0x5b, 0xa3)),
    ("Sperrzonen", Color32::from_rgb(0xfb, 0x92, 0x3c)),
    ("BDG", Color32::from_rgb(0x2d, 0xd4, 0xbf)),
];

pub fn category_color(cat: &str) -> Color32 {
    let cl = cat.to_lowercase();
    if cl.contains("stvo") {
        Color32::from_rgb(0xf7, 0xbd, 0x2e)
    } else if cl.contains("integrit") {
        Color32::from_rgb(0x4b, 0xd4, 0xa3)
    } else if cl.contains("wirtschaft") {
        Color32::from_rgb(0x5e, 0xa2, 0xef)
    } else if cl.contains("beamte") {
        Color32::from_rgb(0xa8, 0x7f, 0xfb)
    } else if cl.contains("waff") {
        Color32::from_rgb(0xef, 0x44, 0x44)
    } else if cl.contains("btmg") || cl.contains("bet") {
        Color32::from_rgb(0xec, 0x5b, 0xa3)
    } else if cl.contains("sperr") || cl.contains("kapital") {
        Color32::from_rgb(0xfb, 0x92, 0x3c)
    } else if cl.contains("bdg") || cl.contains("stpo") {
        Color32::from_rgb(0x2d, 0xd4, 0xbf)
    } else {
        Color32::from_rgb(0xa1, 0xa1, 0xaa)
    }
}

pub fn normalize_search(s: &str) -> String {
    let mut out = s.to_lowercase();
    for (from, to) in [
        ("ä", "a"),
        ("ö", "o"),
        ("ü", "u"),
        ("ß", "s"),
        ("ae", "a"),
        ("oe", "o"),
        ("ue", "u"),
        ("ss", "s"),
        ("§", " "),
        ("/", " "),
        ("-", " "),
        (".", " "),
        (",", " "),
    ] {
        out = out.replace(from, to);
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn load_embedded_offenses() -> Vec<Offense> {
    let parsed: BTreeMap<String, Vec<RawOffense>> =
        serde_json::from_str(GRANDKASTEN_JSON).unwrap_or_default();
    let mut list = Vec::with_capacity(140);
    for (cat, items) in parsed {
        let cat_lower = cat.to_lowercase();
        for raw in items {
            let base_w = if raw.wanteds > 0 {
                raw.wanteds
            } else {
                raw.mandatory_wanteds
            };
            let key = format!("{}|{}", raw.id, raw.name);
            let search_blob = normalize_search(&format!("{} {} {} {}", raw.id, raw.name, raw.info, cat));
            list.push(Offense {
                key,
                category: cat.clone(),
                category_lower: cat_lower.clone(),
                id: raw.id,
                name: raw.name,
                fine: raw.fine,
                base_wanteds: base_w,
                voluntary_wanteds: raw.voluntary_wanteds,
                voluntary_fine: raw.voluntary_fine,
                info_lower: raw.info.to_lowercase(),
                info: raw.info,
                search_blob,
            });
        }
    }
    list
}

pub fn format_money_de(amount: u64) -> String {
    let s = amount.to_string();
    let bytes = s.as_bytes();
    let mut out = String::with_capacity(s.len() + s.len() / 3 + 1);
    out.push('$');
    for (i, &b) in bytes.iter().enumerate() {
        if i > 0 && (bytes.len() - i) % 3 == 0 {
            out.push('.');
        }
        out.push(b as char);
    }
    out
}

#[derive(Clone, Debug, Default)]
pub struct CalcResult {
    pub total_fine: u64,
    pub tat_wanteds: u32,
    pub sys_wanteds: u32,
    pub total_wanteds: u32,
    pub has_stvo: bool,
    pub reue_allowed: bool,
    pub warnings: Vec<String>,
    pub aktenvermerk: String,
}

#[derive(Clone, Debug)]
pub struct GrandkastenState {
    pub offenses: Vec<Offense>,
    pub selected: HashMap<String, u32>, // key -> voluntary count
    pub starred: HashMap<String, bool>,
    pub current_category: String,
    pub search_query: String,
    pub officer_name: String,
    pub orga: String,
    pub plate: String,
    pub system_wanteds_str: String,
    pub cb_reue: bool,
    pub cb_repeat: bool,
    pub cb_systemfehler: bool,
    pub result: CalcResult,
    // TOW state
    pub tow_plate: String,
    pub tow_location: String,
    pub tow_zone_idx: usize,
    pub tow_speed: String,
    pub tow_repeat: bool,
    pub tow_fine_text: String,
    pub tow_akte: String,
    // Prompter state
    pub prompter_template_idx: usize,
    pub prompter_step: usize,
    pub prompter_font_size: f32,
    pub prompter_autoplay: bool,
    pub prompter_countdown: f32,
    pub attorney_seconds: f32,
    pub attorney_running: bool,
}

pub const TOW_ZONES: &[(&str, i32)] = &[
    ("Innerorts (150 km/h)", 150),
    ("Verkehrsberuhigte Bereiche (50 km/h)", 50),
    ("Außerorts (200 km/h)", 200),
    ("Highway (350 km/h)", 350),
    ("Freeway (300 km/h)", 300),
];

pub const ORGAS: &[&str] = &["- Orga -", "LSPD", "SAHP", "FIB", "USSS", "NG", "GOV"];

pub const PROMPTER_TEMPLATES: &[(&str, &[&str])] = &[
    (
        "Miranda-Warnung (Standard)",
        &[
            "Sie haben das Recht zu schweigen, alles was Sie sagen kann und wird gegen Sie verwendet werden.",
            "Ab 2 Wanteds haben Sie das Recht auf einen staatlich anerkannten Anwalt, den Sie selbst benennen müssen.",
            "Wenn kein Anwalt verfügbar ist, wird Ihnen ein Pflichtverteidiger gestellt.",
            "Die Judikative übernimmt der Exekutivbeamte.",
            "Wenn ein Anwalt hinzugezogen wird, kann es länger als 25 Minuten dauern.",
            "Haben Sie ihre Rechte verstanden?",
        ],
    ),
    (
        "Miranda-Warnung (Wiederholung)",
        &[
            "Ich wiederhole Ihre Rechte ein zweites und letztes Mal:",
            "Sie haben das Recht zu schweigen, alles was Sie sagen kann und wird gegen Sie verwendet werden.",
            "Ab 2 Wanteds haben Sie das Recht auf einen staatlich anerkannten Anwalt, den Sie selbst benennen müssen.",
            "Wenn kein Anwalt verfügbar ist, wird Ihnen ein Pflichtverteidiger gestellt.",
            "Die Judikative übernimmt der Exekutivbeamte.",
            "Wenn ein Anwalt hinzugezogen wird, kann es länger als 25 Minuten dauern.",
            "Haben Sie Ihre Rechte nun verstanden?",
        ],
    ),
    (
        "Allgemeine Verkehrskontrolle",
        &[
            "Guten Tag, Los Santos Police Department.",
            "Grund für das Anhalten Ihres Fahrzeugs ist eine allgemeine Verkehrskontrolle.",
            "Bitte schalten Sie den Motor ab und lassen Sie die Hände am Lenkrad.",
            "Händigen Sie mir bitte Führerschein und Fahrzeugpapiere aus.",
        ],
    ),
    (
        "Durchsuchungsbelehrung (§ Dienstvorschrift)",
        &[
            "Sie werden nun gemäß der geltenden Dienstvorschriften nach Waffen, Munition und Betäubungsmitteln durchsucht.",
            "Leisten Sie keinen Widerstand und verhalten Sie sich ruhig.",
            "Jeder Fluchtversuch oder Widerstand wird als schwere Straftat geahndet.",
        ],
    ),
    (
        "Platzverweis & Sperrzone (§ BDG)",
        &[
            "Sie befinden sich im Bereich eines laufenden polizeilichen Einsatzes.",
            "Ich erteile Ihnen hiermit einen formellen Platzverweis.",
            "Entfernen Sie sich unverzüglich um mindestens 50 Meter von diesem Bereich.",
            "Sollten Sie der Aufforderung nicht nachkommen, wird unmittelbarer Zwang angewendet und Sie werden inhaftiert.",
        ],
    ),
    (
        "Blutentnahme & Drogentest",
        &[
            "Aufgrund des Verdachts auf das Führen eines Kraftfahrzeugs unter berauschenden Mitteln ordne ich eine Blutentnahme an.",
            "Eine Verweigerung zieht den sofortigen Führerscheinentzug sowie ein Strafverfahren nach sich.",
        ],
    ),
    (
        "Reue-Aufklärung (§35 StGB)",
        &[
            "Gemäß §35 des Strafgesetzbuches haben Sie die Möglichkeit, Reue zu zeigen und umfassend zu kooperieren.",
            "Bei ehrlicher Reue und Geständnis kann Ihre Strafe um bis zu 2 Wanteds gemildert werden.",
        ],
    ),
];

impl GrandkastenState {
    pub fn new(prompter_seconds: u32) -> Self {
        let mut s = Self {
            offenses: load_embedded_offenses(),
            selected: HashMap::new(),
            starred: HashMap::new(),
            current_category: "Alle".into(),
            search_query: String::new(),
            officer_name: String::new(),
            orga: "- Orga -".into(),
            plate: String::new(),
            system_wanteds_str: String::new(),
            cb_reue: false,
            cb_repeat: false,
            cb_systemfehler: false,
            result: CalcResult::default(),
            tow_plate: String::new(),
            tow_location: String::new(),
            tow_zone_idx: 0,
            tow_speed: String::new(),
            tow_repeat: false,
            tow_fine_text: "Bußgeld: $0".into(),
            tow_akte: String::new(),
            prompter_template_idx: 0,
            prompter_step: 0,
            prompter_font_size: 20.0,
            prompter_autoplay: false,
            prompter_countdown: prompter_seconds.max(1) as f32,
            attorney_seconds: 300.0,
            attorney_running: false,
        };
        s.recalculate();
        s
    }

    pub fn filtered_indices(&self) -> Vec<usize> {
        let q_norm = normalize_search(self.search_query.trim());
        let words: Vec<&str> = q_norm.split_whitespace().collect();
        let is_searching = !words.is_empty();
        let cur_cat = self.current_category.to_lowercase();

        let mut out = Vec::with_capacity(self.offenses.len());
        for (i, item) in self.offenses.iter().enumerate() {
            if !is_searching && self.current_category != "Alle" {
                let ok = if cur_cat.contains("integrität") {
                    item.category_lower.contains("integrität")
                } else if cur_cat.contains("wirtschaft") {
                    item.category_lower.contains("wirtschaft")
                } else if cur_cat.contains("beamte") {
                    item.category_lower.contains("beamten")
                } else {
                    item.category_lower.contains(&cur_cat)
                };
                if !ok {
                    continue;
                }
            }
            if is_searching && !words.iter().all(|w| item.search_blob.contains(w)) {
                continue;
            }
            out.push(i);
        }
        // Starred items float nicely to the top if not searching
        out.sort_by_key(|&i| !*self.starred.get(&self.offenses[i].key).unwrap_or(&false));
        out
    }

    pub fn recalculate(&mut self) {
        let mut most_severe: Option<(&Offense, u32)> = None;
        let mut offense_ids: Vec<String> = Vec::new();
        let mut warn_waffe = false;
        let mut warn_fahrer = false;

        for item in &self.offenses {
            if let Some(&vol) = self.selected.get(&item.key) {
                offense_ids.push(item.id.clone());
                if item.info_lower.contains("waffenschein") {
                    warn_waffe = true;
                }
                if item.info_lower.contains("führerschein") {
                    warn_fahrer = true;
                }
                let replace = match most_severe {
                    None => true,
                    Some((prev, _)) => {
                        item.base_wanteds > prev.base_wanteds
                            || (item.base_wanteds == prev.base_wanteds && item.fine > prev.fine)
                    }
                };
                if replace {
                    most_severe = Some((item, vol));
                }
            }
        }

        let (mut max_fine, max_wanteds) = if let Some((ms, vol)) = most_severe {
            (
                ms.fine + (vol as u64) * ms.voluntary_fine,
                ms.base_wanteds + vol,
            )
        } else {
            (0, 0)
        };

        let has_stvo = offense_ids.iter().any(|id| id.starts_with("StVO"));
        if !has_stvo {
            self.cb_repeat = false;
        }
        if self.cb_repeat && has_stvo {
            max_fine *= 2;
        }

        let prevents_reue = offense_ids.iter().any(|id| {
            matches!(
                id.as_str(),
                "StGB §25" | "§6 StPO" | "StPO §6" | "StGB §4.1" | "StGB §27"
            )
        });
        if prevents_reue {
            self.cb_reue = false;
        }

        let mut tat_wanteds = max_wanteds;
        if self.cb_reue && tat_wanteds > 0 {
            tat_wanteds = tat_wanteds.saturating_sub(2).max(1);
        }

        let sys_wanteds: u32 = self.system_wanteds_str.trim().parse().unwrap_or(0);
        let total_wanteds = tat_wanteds + sys_wanteds;

        let mut warnings = Vec::new();
        if warn_fahrer {
            warnings.push("Führerschein muss entzogen werden!".to_string());
        }
        if warn_waffe {
            warnings.push("Waffenschein muss entzogen werden!".to_string());
        }

        // Build 1:1 Grandkasten Aktenvermerk
        let plate = self.plate.trim();
        let officer = self.officer_name.trim();
        let orga = if self.orga == "- Orga -" {
            ""
        } else {
            self.orga.as_str()
        };

        let akte = if offense_ids.is_empty()
            && sys_wanteds == 0
            && officer.is_empty()
            && plate.is_empty()
            && !self.cb_systemfehler
        {
            String::new()
        } else {
            let now = Local::now().format("%d.%m %H:%M").to_string();
            let mut parts: Vec<String> = offense_ids;
            if self.cb_reue {
                parts.push("StGB §35".into());
            }
            if self.cb_repeat && has_stvo {
                parts.push("StVO §25 lit. 2".into());
            }
            if sys_wanteds > 0 {
                parts.push(format!("{} Systemwanteds", sys_wanteds));
            }
            if self.cb_systemfehler {
                parts.push("Systemfehler".into());
            }
            let crimes = if parts.is_empty() {
                "...".to_string()
            } else {
                parts.join(" + ")
            };
            let mut s = format!("{} - {}", now, crimes);
            if !officer.is_empty() {
                if !orga.is_empty() {
                    s.push_str(&format!(" @{} {}", orga, officer));
                } else if officer.starts_with('@') {
                    s.push_str(&format!(" {}", officer));
                } else {
                    s.push_str(&format!(" @{}", officer));
                }
            }
            if !plate.is_empty() {
                s.push_str(&format!(" - {}", plate));
            }
            s
        };

        self.result = CalcResult {
            total_fine: max_fine,
            tat_wanteds,
            sys_wanteds,
            total_wanteds,
            has_stvo,
            reue_allowed: !prevents_reue,
            warnings,
            aktenvermerk: akte,
        };
    }

    pub fn reset_calc(&mut self) {
        self.selected.clear();
        self.search_query.clear();
        self.officer_name.clear();
        self.plate.clear();
        self.system_wanteds_str.clear();
        self.cb_reue = false;
        self.cb_repeat = false;
        self.cb_systemfehler = false;
        self.recalculate();
    }

    pub fn calculate_tow(&mut self) {
        let (_, zone_limit) = TOW_ZONES[self.tow_zone_idx.min(TOW_ZONES.len() - 1)];
        let speed: i32 = self.tow_speed.trim().parse().unwrap_or(0);
        let diff = speed - zone_limit;

        let (mut fine, mut para, mut desc) = if diff < 10 {
            (0u64, String::from("-"), String::from("Keine Ordnungswidrigkeit"))
        } else if diff <= 40 {
            (5000, String::from("StVO §8"), String::from("StVO §8 - 10 bis 40 km/h"))
        } else if diff <= 60 {
            (10000, String::from("StVO §8"), String::from("StVO §8 - 41 bis 60 km/h • Abschleppberechtigt"))
        } else if diff <= 100 {
            (15000, String::from("StVO §8"), String::from("StVO §8 - 61 bis 100 km/h • Abschleppberechtigt"))
        } else {
            (20000, String::from("StVO §8"), String::from("StVO §8 - ab 101 km/h • Abschleppberechtigt"))
        };

        if diff >= 10 && self.tow_repeat {
            fine *= 2;
            para.push_str(" + StVO §25 lit. 2");
            desc.push_str(" (Wiederholungstäter)");
        }

        self.tow_fine_text = format!("Bußgeld: {} ({})", format_money_de(fine), desc);

        if diff < 10 {
            self.tow_akte.clear();
        } else {
            let now = Local::now().format("%d.%m %H:%M").to_string();
            let loc = self.tow_location.trim();
            let plate = self.tow_plate.trim();
            let mut akte = format!("{} - {}", now, para);
            if !loc.is_empty() {
                akte.push_str(&format!(" @{}", loc));
            }
            if !plate.is_empty() {
                akte.push_str(&format!(" - {}", plate));
            }
            self.tow_akte = akte;
        }
    }

    pub fn reset_tow(&mut self) {
        self.tow_plate.clear();
        self.tow_location.clear();
        self.tow_speed.clear();
        self.tow_repeat = false;
        self.tow_zone_idx = 0;
        self.tow_fine_text = "Bußgeld: $0".into();
        self.tow_akte.clear();
    }

    pub fn current_prompter_lines(&self) -> &'static [&'static str] {
        PROMPTER_TEMPLATES[self.prompter_template_idx.min(PROMPTER_TEMPLATES.len() - 1)].1
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_embedded_db_and_speed() {
        let t0 = std::time::Instant::now();
        let mut gk = GrandkastenState::new(3);
        let load_us = t0.elapsed().as_micros();
        assert!(gk.offenses.len() >= 80, "Expected 80+ offenses, got {}", gk.offenses.len());

        // Search benchmark
        let t1 = std::time::Instant::now();
        gk.search_query = "flucht".into();
        let hits = gk.filtered_indices();
        let search_us = t1.elapsed().as_micros();
        assert!(!hits.is_empty());
        println!("Grandkasten DB load: {} us, Search: {} us ({} offenses)", load_us, search_us, gk.offenses.len());

        // Select an StVO offense + Wiederholungstaeter -> 2x fine
        let stvo = gk.offenses.iter().find(|o| o.id.starts_with("StVO") && o.fine > 0).unwrap().clone();
        gk.selected.insert(stvo.key.clone(), 0);
        gk.recalculate();
        assert_eq!(gk.result.total_fine, stvo.fine);
        gk.cb_repeat = true;
        gk.recalculate();
        assert_eq!(gk.result.total_fine, stvo.fine * 2);
        assert!(gk.result.aktenvermerk.contains("StVO §25 lit. 2"));

        // TOW test: Innerorts 150, driven 215 -> diff 65 -> $15.000
        gk.tow_zone_idx = 0;
        gk.tow_speed = "215".into();
        gk.tow_location = "Market".into();
        gk.tow_plate = "LSPD-1".into();
        gk.calculate_tow();
        assert!(gk.tow_fine_text.contains("$15.000"));
        assert!(gk.tow_akte.contains("StVO §8 @Market - LSPD-1"));
    }
}
