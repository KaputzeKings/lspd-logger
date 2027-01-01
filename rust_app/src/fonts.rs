use egui::{FontData, FontDefinitions, FontFamily};
use std::collections::BTreeMap;
use std::fs;
use std::path::PathBuf;
use std::sync::Arc;

const INTER_BYTES: &[u8] = include_bytes!("../../InterVariable.ttf");

const BLOCKED_KEYWORDS: &[&str] = &[
    "symbol", "wingding", "webding", "marlett", "mdl2", "fluent", "emoji",
    "hololens", "dingbat", "barcode", "braille", "math", "music", "bookshelf",
    "mt extra", "outlook", "blackadder", "chiller", "curlz", "edwardian",
    "freestyle", "french", "gigi", "harlow", "harrington", "jokerman",
    "kunstler", "magneto", "matura", "mistral", "niagara", "old english",
    "onyx", "palace", "papyrus", "parchment", "playbill", "pristina", "rage",
    "ravie", "script", "showcard", "snap", "stencil", "tempus", "viner",
    "vivaldi", "vladimir", "wide latin", "algerian", "bauhaus", "bradley",
    "broadway", "brush", "castellar", "colonna", "cooper", "forte", "informal",
    "kristen", "calligraphy", "handwriting", "corsiva", "gabriola", "ink free",
    "comic", "bangers", "luckiest", "nirmala", "ebrima", "gadugi", "leelawadee",
    "mingliu", "simsun", "simhei", "kaiti", "fangsong", "dengxian", "meiryo",
    "yu gothic", "yu mincho", "ms gothic", "ms mincho", "malgun", "gulim",
    "dotum", "batang", "gungsuh", "jhenghei", "yahei", "himalaya", "tai lue",
    "phagspa", "yi baiti", "uighur", "mongolian", "myanmar", "javanese",
    "mv boli", "sylfaen", "historic", "impact", "felix", "engravers", "copperplate",
    "bold", "italic", "oblique", "condensed", "light", "thin", "black",
];

const REQUIRED_CHARS: &[char] = &[
    'A', 'a', 'B', 'b', 'G', 'g', 'Z', 'z', '0', '1', '9', 'ä', 'ö', 'ü', 'Ä', 'Ö', 'Ü', 'ß', '§',
    ':', '-',
];

#[derive(Clone, Debug)]
pub struct FontEntry {
    pub name: String,
    pub path: Option<PathBuf>, // None = embedded InterVariable.ttf
}

pub fn discover_verified_fonts(max_count: usize) -> Vec<FontEntry> {
    let mut found: BTreeMap<String, PathBuf> = BTreeMap::new();

    let mut dirs = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(parent) = exe.parent() {
            dirs.push(parent.join("fonts"));
            dirs.push(parent.join("_internal").join("fonts"));
        }
    }
    dirs.push(PathBuf::from(r"C:\Users\theop\.gemini\antigravity\scratch\lspd-logger\fonts"));
    dirs.push(PathBuf::from(r"C:\Windows\Fonts"));

    for dir in dirs {
        if !dir.is_dir() {
            continue;
        }
        let Ok(entries) = fs::read_dir(&dir) else {
            continue;
        };
        for entry in entries.flatten() {
            let path = entry.path();
            let Some(ext) = path.extension().and_then(|e| e.to_str()) else {
                continue;
            };
            if !ext.eq_ignore_ascii_case("ttf") && !ext.eq_ignore_ascii_case("otf") {
                continue;
            }
            // Skip gigantic CJK multi-MB fonts for instant startup
            if let Ok(meta) = entry.metadata() {
                if meta.len() > 2_500_000 || meta.len() < 8_000 {
                    continue;
                }
            }
            let Ok(bytes) = fs::read(&path) else {
                continue;
            };
            let Ok(face) = ttf_parser::Face::parse(&bytes, 0) else {
                continue;
            };

            // Verify German umlauts & UI glyphs exist in cmap!
            if !REQUIRED_CHARS.iter().all(|&ch| face.glyph_index(ch).is_some()) {
                continue;
            }

            // Extract clean English/Unicode family name (Name ID 1)
            let family = extract_family_name(&face).unwrap_or_else(|| {
                path.file_stem()
                    .and_then(|s| s.to_str())
                    .unwrap_or("")
                    .replace("-Regular", "")
                    .replace('_', " ")
            });
            let fam_trim = family.trim().to_string();
            if fam_trim.is_empty() || fam_trim.eq_ignore_ascii_case("Inter") {
                continue;
            }
            let fl = fam_trim.to_lowercase();
            if BLOCKED_KEYWORDS.iter().any(|kw| fl.contains(kw)) {
                continue;
            }

            found.entry(fam_trim).or_insert(path);
        }
    }

    let mut list = Vec::with_capacity(max_count);
    list.push(FontEntry {
        name: "Inter".into(),
        path: None,
    });
    for (name, path) in found {
        if list.len() >= max_count {
            break;
        }
        list.push(FontEntry {
            name,
            path: Some(path),
        });
    }
    list
}

fn extract_family_name(face: &ttf_parser::Face<'_>) -> Option<String> {
    for name in face.names() {
        if name.name_id == ttf_parser::name_id::FAMILY && name.is_unicode() {
            if let Some(s) = name.to_string() {
                let s = s.trim();
                if !s.is_empty() {
                    return Some(s.to_string());
                }
            }
        }
    }
    None
}

pub fn apply_font_to_egui(ctx: &egui::Context, font_name: &str, catalog: &[FontEntry]) {
    let mut defs = FontDefinitions::default();

    // Always register embedded Inter as clean fallback
    defs.font_data.insert(
        "inter_embedded".into(),
        Arc::new(FontData::from_static(INTER_BYTES)),
    );

    let mut primary_key = "inter_embedded".to_string();

    if !font_name.eq_ignore_ascii_case("Inter") {
        if let Some(entry) = catalog.iter().find(|f| f.name.eq_ignore_ascii_case(font_name)) {
            if let Some(path) = &entry.path {
                if let Ok(bytes) = fs::read(path) {
                    let key = format!("custom_{}", entry.name);
                    defs.font_data
                        .insert(key.clone(), Arc::new(FontData::from_owned(bytes)));
                    primary_key = key;
                }
            }
        }
    }

    if let Some(prop) = defs.families.get_mut(&FontFamily::Proportional) {
        prop.insert(0, "inter_embedded".into());
        if primary_key != "inter_embedded" {
            prop.insert(0, primary_key.clone());
        }
    }
    if let Some(mono) = defs.families.get_mut(&FontFamily::Monospace) {
        mono.insert(0, "inter_embedded".into());
    }

    ctx.set_fonts(defs);
}
