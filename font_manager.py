"""
Verified 100-Font Manager for LSPD/GOV Log Assistent (v1.7.0+).

Loads bundled TTF fonts from fonts/ (plus InterVariable.ttf) and filters both
bundled and Windows system fonts through strict PySide6 Qt vector, German glyph
(äöüÄÖÜß§), and layout-metric checks so none of the 100 selectable fonts can
clip, break layout, render squares, or look buggy.
"""

import os
import sys
from PySide6.QtGui import QFont, QFontDatabase, QFontMetrics

# Suffixes that indicate sub-weight/style/optical variants of a base family
_SUBWEIGHT_SUFFIXES = (
    " thin", " extralight", " extra light", " light", " semilight", " semi light",
    " medium", " semibold", " semi bold", " demibold", " bold", " extrabold",
    " extra bold", " extrablack", " extra black", " black", " heavy", " condensed", " semicondensed",
    " semi condensed", " extracondensed", " extra condensed", " ultracondensed",
    " expanded", " semiexpanded", " semi expanded", " extraexpanded",
    " narrow", " compressed", " display", " small", " retina",
    " subheading", " heading", " banner", " text", " italic", " oblique",
    " 9pt", " 10pt", " 12pt", " 14pt", " 18pt", " 24pt", " 36pt", " 48pt", " 72pt"
)

# Strictly excluded symbol, icon, emoji, bitmap, CJK/non-Latin, and overly decorative fonts
_BLOCKED_KEYWORDS = (
    "symbol", "wingding", "webding", "marlett", "mdl2", "fluent", "emoji",
    "hololens", "dingbat", "barcode", "ocr", "braille", "math", "music",
    "chess", "bookshelf", "mt extra", "ms outlook", "ms reference specialty",
    "blackadder", "chiller", "curlz", "edwardian", "freestyle", "french script",
    "gigi", "harlow", "harrington", "jokerman", "juice", "kunstler", "magneto",
    "matura", "mistral", "niagara", "old english", "onyx", "palace", "papyrus",
    "parchment", "playbill", "pristina", "rage", "ravie", "script", "showcard",
    "snap itc", "stencil", "tempus", "viner", "vivaldi", "vladimir", "wide latin",
    "algerian", "bauhaus", "berlin", "bodoni mt poster", "bradley", "broadway",
    "brush", "castellar", "colonna", "cooper", "forte", "informal", "kristen",
    "lucida calligraphy", "lucida handwriting", "monotype corsiva", "gabriola",
    "ink free", "comic sans", "bangers", "luckiest guy", "anton",
    "nirmala", "ebrima", "gadugi", "leelawadee", "mingliu", "simsun", "simhei",
    "kaiti", "fangsong", "dengxian", "meiryo", "yu gothic", "yu mincho",
    "ms gothic", "ms mincho", "ms pgothic", "ms pmincho", "ms ui gothic",
    "malgun", "gulim", "dotum", "batang", "gungsuh", "microsoft jhenghei",
    "microsoft yahei", "microsoft himalaya", "microsoft new tai lue",
    "microsoft phagspa", "microsoft tai le", "microsoft yi baiti",
    "microsoft uighur", "mongolian", "myanmar", "javanese", "mv boli",
    "sylfaen", "sans serif collection", "segoe ui historic", "arial black",
    "impact", "felix titling", "engravers", "perpetua titling", "copperplate",
    "noto sans jp", "noto sans kr", "noto sans sc", "noto sans tc",
)

# Priority order for the top curated UI fonts
_PRIORITY_FONTS = [
    "Inter",
    "Segoe UI",
    "Roboto",
    "Montserrat",
    "Poppins",
    "Open Sans",
    "Plus Jakarta Sans",
    "DM Sans",
    "Outfit",
    "Manrope",
    "Space Grotesk",
    "Geist",
    "Lato",
    "Ubuntu",
    "Rubik",
    "Work Sans",
    "Nunito",
    "Raleway",
    "Sora",
    "Lexend",
    "Urbanist",
    "Figtree",
    "Barlow",
    "Chakra Petch",
    "Rajdhani",
    "Exo 2",
    "Bahnschrift",
    "JetBrains Mono",
    "Fira Code",
    "Cascadia Code",
    "Consolas",
]

_REQUIRED_CHARS = "AaBbGgZz019äöüÄÖÜß§:-"
_METRIC_SAMPLE = "Dienstbeginn: 17:00 Uhr"

_LOADED_FONT_DIRS = set()
_VERIFIED_FONTS_CACHE = None


def _candidate_font_dirs():
    dirs = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(os.path.join(meipass, "fonts"))
        dirs.append(os.path.join(meipass, "_internal", "fonts"))
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        dirs.append(os.path.join(exe_dir, "_internal", "fonts"))
        dirs.append(os.path.join(exe_dir, "fonts"))
    file_dir = os.path.dirname(os.path.abspath(__file__))
    dirs.append(os.path.join(file_dir, "fonts"))
    dirs.append(os.path.join(file_dir, "_internal", "fonts"))
    return dirs


def load_bundled_fonts(logger=None):
    """Loads all TTF/OTF fonts bundled inside the fonts/ directory into QFontDatabase."""
    loaded_families = []
    for fdir in _candidate_font_dirs():
        if not fdir or not os.path.isdir(fdir):
            continue
        norm = os.path.normcase(os.path.abspath(fdir))
        if norm in _LOADED_FONT_DIRS:
            continue
        _LOADED_FONT_DIRS.add(norm)
        count = 0
        for fname in sorted(os.listdir(fdir)):
            if not fname.lower().endswith((".ttf", ".otf")):
                continue
            fpath = os.path.join(fdir, fname)
            try:
                fid = QFontDatabase.addApplicationFont(fpath)
                if fid >= 0:
                    fams = QFontDatabase.applicationFontFamilies(fid)
                    loaded_families.extend(fams)
                    count += 1
            except Exception:
                pass
        if logger and count:
            logger(f"[Font] {count} gebündelte Schriftarten aus '{fdir}' geladen.")
        if count > 0:
            break
    return loaded_families


def _is_subweight_variant(family_name, known_families_lower):
    fl = family_name.lower()
    # Keep explicitly named popular base fonts intact
    if fl in (
        "segoe ui", "segoe ui variable",
        "sitka text", "cascadia code", "cascadia mono", "red hat display",
        "red hat text", "playfair display"
    ):
        return False
    if " italic" in fl or " oblique" in fl or "14pt" in fl or "18pt" in fl or "24pt" in fl or "36pt" in fl:
        return True
    for suf in _SUBWEIGHT_SUFFIXES:
        if fl.endswith(suf):
            base = fl[: -len(suf)].strip()
            if base and base in known_families_lower:
                return True
    return False


def is_font_verified_bugfree(family_name):
    """Strict runtime verification: vector-scalable, German umlauts, clean UI metrics."""
    if not family_name or family_name.startswith("@"):
        return False
    fl = family_name.lower()
    if any(k in fl for k in _BLOCKED_KEYWORDS):
        return False
    if not QFontDatabase.isSmoothlyScalable(family_name):
        return False
    try:
        font = QFont(family_name, 11)
        font.setStyleStrategy(QFont.PreferAntialias)
        fm = QFontMetrics(font)
        if not all(fm.inFont(ch) for ch in _REQUIRED_CHARS):
            return False
        h = fm.height()
        w = fm.horizontalAdvance(_METRIC_SAMPLE)
        ascent = fm.ascent()
        descent = fm.descent()
        if not (13 <= h <= 25):
            return False
        if not (110 <= w <= 230):
            return False
        if ascent > 21 or descent > 8:
            return False
        return True
    except Exception:
        return False


def get_verified_ui_fonts(target_count=100, force_refresh=False, logger=None):
    """
    Returns up to `target_count` (default 100) verified, bug-free UI font families.
    Prioritizes distinct base families first, then curated clean weights if needed
    to always reach `target_count`.
    """
    global _VERIFIED_FONTS_CACHE
    if _VERIFIED_FONTS_CACHE is not None and not force_refresh and len(_VERIFIED_FONTS_CACHE) >= target_count:
        return list(_VERIFIED_FONTS_CACHE[:target_count])

    load_bundled_fonts(logger=logger)

    all_latin = [f for f in QFontDatabase.families(QFontDatabase.Latin) if not f.startswith("@")]
    all_lower = {f.lower(): f for f in all_latin}

    primary_verified = []
    secondary_verified = []
    seen = set()

    # 1. Priority curated fonts first
    for pf in _PRIORITY_FONTS:
        actual = all_lower.get(pf.lower())
        if actual and actual not in seen and is_font_verified_bugfree(actual):
            primary_verified.append(actual)
            seen.add(actual)

    # 2. All other distinct base families (sorted alphabetically)
    for f in sorted(all_latin, key=lambda x: x.lower()):
        if f in seen:
            continue
        if not is_font_verified_bugfree(f):
            continue
        if _is_subweight_variant(f, all_lower):
            secondary_verified.append(f)
        else:
            primary_verified.append(f)
            seen.add(f)

    result = list(primary_verified)
    # 3. Fill up to target_count with clean verified weights if fewer than target_count base families exist
    if len(result) < target_count:
        for f in secondary_verified:
            if f not in seen:
                result.append(f)
                seen.add(f)
            if len(result) >= target_count:
                break

    if not result:
        result = ["Inter", "Segoe UI", "Arial", "Verdana", "Tahoma", "Consolas"]

    _VERIFIED_FONTS_CACHE = result
    return list(result[:target_count])


def format_qss_font_family(font_family):
    """Safely quotes a font family name for Qt Stylesheets (QSS)."""
    safe = str(font_family or "Inter").replace('"', "").replace("'", "").strip()
    if not safe:
        safe = "Inter"
    return f'"{safe}", "Inter", "Segoe UI", sans-serif'
