use crate::config::{GovActivityEntry, LogStyle};
use std::collections::HashMap;
use std::fs;
use std::path::Path;

pub fn extract_id(raw: &str) -> String {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return String::new();
    }
    let mut best = String::new();
    let mut cur = String::new();
    for ch in trimmed.chars() {
        if ch.is_ascii_digit() {
            cur.push(ch);
        } else {
            if cur.len() >= 16 && cur.len() <= 22 {
                best = cur.clone();
            }
            cur.clear();
        }
    }
    if cur.len() >= 16 && cur.len() <= 22 {
        best = cur;
    }
    if best.is_empty() {
        trimmed.to_string()
    } else {
        best
    }
}

pub fn normalize_webhook_url(raw: &str) -> String {
    raw.trim()
        .split('?')
        .next()
        .unwrap_or("")
        .trim_end_matches('/')
        .to_string()
}

pub fn is_valid_webhook_url(raw: &str) -> bool {
    let clean = normalize_webhook_url(raw);
    (clean.starts_with("https://discord.com/api/webhooks/")
        || clean.starts_with("https://ptb.discord.com/api/webhooks/")
        || clean.starts_with("https://canary.discord.com/api/webhooks/")
        || clean.starts_with("https://discordapp.com/api/webhooks/"))
        && clean.len() > 60
}

pub fn apply_style(text: &str, style: &LogStyle) -> String {
    let mut out = text.to_string();
    if style.bold && style.italic {
        out = format!("***{}***", out);
    } else if style.bold {
        out = format!("**{}**", out);
    } else if style.italic {
        out = format!("*{}*", out);
    }
    if style.underline {
        out = format!("__{}__", out);
    }
    out
}

pub fn format_gov_duration(seconds: f64) -> String {
    let mins = (seconds.max(0.0) / 60.0).round() as u64;
    if mins < 1 {
        return "< 1 Min".into();
    }
    let h = mins / 60;
    let m = mins % 60;
    if h > 0 && m == 0 {
        format!("{} Std", h)
    } else if h > 0 {
        format!("{} Std {} Min", h, m)
    } else {
        format!("{} Min", m)
    }
}

pub fn format_gov_activities(entries: &[GovActivityEntry]) -> String {
    if entries.is_empty() {
        return "-".into();
    }
    let mut order: Vec<String> = Vec::new();
    let mut counts: HashMap<String, usize> = HashMap::new();
    for e in entries {
        let name = e.name.trim();
        if name.is_empty() {
            continue;
        }
        if !counts.contains_key(name) {
            order.push(name.to_string());
        }
        *counts.entry(name.to_string()).or_insert(0) += 1;
    }
    if order.is_empty() {
        return "-".into();
    }
    order
        .into_iter()
        .map(|name| {
            let c = counts[&name];
            if c > 1 {
                format!("{} ({}x)", name, c)
            } else {
                name
            }
        })
        .collect::<Vec<_>>()
        .join(", ")
}

pub fn format_gov_start_message(
    date_str: &str,
    start_time_str: &str,
    end_time_str: &str,
    duration_str: &str,
    activities_str: &str,
    style: &LogStyle,
) -> String {
    let heading = apply_style("START", style);
    let acts = if activities_str.trim().is_empty() {
        "-"
    } else {
        activities_str.trim()
    };
    format!(
        "{}\nDatum: {}\nDienstbeginn: {}\nDienstende: {}\nGesamtzeit: {}\nAktivitäten: {}",
        heading, date_str, start_time_str, end_time_str, duration_str, acts
    )
}

// =============================================================================
// OFFICIAL DISCORD WEBHOOK API (100% ToS-compliant, zero user token!)
// =============================================================================

pub fn test_webhook(webhook_url: &str) -> Result<String, String> {
    let clean = normalize_webhook_url(webhook_url);
    if !is_valid_webhook_url(&clean) {
        return Err("Ungültige Webhook-URL (erwartet https://discord.com/api/webhooks/...)".into());
    }
    let resp = ureq::get(&clean)
        .call()
        .map_err(|e| format!("Webhook nicht erreichbar: {}", e))?;
    let val: serde_json::Value = resp
        .into_json()
        .map_err(|e| format!("Antwort ungültig: {}", e))?;
    let name = val["name"].as_str().unwrap_or("Discord Webhook");
    let ch = val["channel_id"].as_str().unwrap_or("-");
    Ok(format!("Verbunden: {} (Kanal-ID {})", name, ch))
}

/// Sends text + optional PNG/JPG files via Official Discord Webhook (`?wait=true`), returning message ID.
pub fn send_webhook(
    webhook_url: &str,
    content: &str,
    file_paths: &[&Path],
    thread_id: &str,
) -> Result<String, String> {
    let clean = normalize_webhook_url(webhook_url);
    if !is_valid_webhook_url(&clean) {
        return Err("Ungültige Webhook-URL".into());
    }
    let tid = extract_id(thread_id);
    let url = if tid.is_empty() {
        format!("{}?wait=true", clean)
    } else {
        format!("{}?wait=true&thread_id={}", clean, tid)
    };

    let existing_files: Vec<&Path> = file_paths.iter().copied().filter(|p| p.exists()).collect();

    if existing_files.is_empty() {
        let resp = ureq::post(&url)
            .send_json(serde_json::json!({ "content": content }))
            .map_err(|e| format!("Webhook-Fehler: {}", e))?;
        let val: serde_json::Value = resp.into_json().unwrap_or_default();
        return Ok(val["id"].as_str().unwrap_or("").to_string());
    }

    // Build RFC 2046 multipart/form-data payload natively (zero extra crates!)
    let boundary = "----LspdGovRustBoundary7MA4YWxkTrZu0gW";
    let mut body: Vec<u8> = Vec::new();

    let mut attachments = Vec::new();
    for (i, fp) in existing_files.iter().enumerate() {
        let fname = fp
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("screenshot.png");
        attachments.push(serde_json::json!({ "id": i, "filename": fname }));
    }

    let payload_json = serde_json::json!({
        "content": content,
        "attachments": attachments
    })
    .to_string();

    body.extend_from_slice(format!("--{}\r\n", boundary).as_bytes());
    body.extend_from_slice(b"Content-Disposition: form-data; name=\"payload_json\"\r\n");
    body.extend_from_slice(b"Content-Type: application/json\r\n\r\n");
    body.extend_from_slice(payload_json.as_bytes());
    body.extend_from_slice(b"\r\n");

    for (i, fp) in existing_files.iter().enumerate() {
        let fname = fp
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("screenshot.png");
        let bytes = fs::read(fp).map_err(|e| format!("Datei lesen fehlgeschlagen: {}", e))?;
        body.extend_from_slice(format!("--{}\r\n", boundary).as_bytes());
        body.extend_from_slice(
            format!(
                "Content-Disposition: form-data; name=\"files[{}]\"; filename=\"{}\"\r\n",
                i, fname
            )
            .as_bytes(),
        );
        body.extend_from_slice(b"Content-Type: image/png\r\n\r\n");
        body.extend_from_slice(&bytes);
        body.extend_from_slice(b"\r\n");
    }
    body.extend_from_slice(format!("--{}--\r\n", boundary).as_bytes());

    let resp = ureq::post(&url)
        .set(
            "Content-Type",
            &format!("multipart/form-data; boundary={}", boundary),
        )
        .send_bytes(&body)
        .map_err(|e| format!("Webhook-Upload Fehler: {}", e))?;

    let val: serde_json::Value = resp.into_json().unwrap_or_default();
    Ok(val["id"].as_str().unwrap_or("").to_string())
}

pub fn edit_webhook(
    webhook_url: &str,
    message_id: &str,
    new_content: &str,
    thread_id: &str,
) -> Result<(), String> {
    let clean = normalize_webhook_url(webhook_url);
    if !is_valid_webhook_url(&clean) || message_id.is_empty() {
        return Err("Ungültige Webhook-URL oder Message-ID".into());
    }
    let tid = extract_id(thread_id);
    let url = if tid.is_empty() {
        format!("{}/messages/{}", clean, message_id)
    } else {
        format!("{}/messages/{}?thread_id={}", clean, message_id, tid)
    };
    ureq::patch(&url)
        .send_json(serde_json::json!({ "content": new_content }))
        .map_err(|e| format!("Webhook-Edit Fehler: {}", e))?;
    Ok(())
}

pub fn delete_webhook(
    webhook_url: &str,
    message_id: &str,
    thread_id: &str,
) -> Result<(), String> {
    let clean = normalize_webhook_url(webhook_url);
    if !is_valid_webhook_url(&clean) || message_id.is_empty() {
        return Err("Ungültige Webhook-URL oder Message-ID".into());
    }
    let tid = extract_id(thread_id);
    let url = if tid.is_empty() {
        format!("{}/messages/{}", clean, message_id)
    } else {
        format!("{}/messages/{}?thread_id={}", clean, message_id, tid)
    };
    ureq::delete(&url)
        .call()
        .map_err(|e| format!("Webhook-Löschen Fehler: {}", e))?;
    Ok(())
}
