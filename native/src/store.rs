use serde_json::{json, Value};
use std::path::Path;
pub fn read(path: &Path) -> Value {
    std::fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or(json!({}))
}
pub fn atomic(path: &Path, data: &Value) -> Result<(), String> {
    let temporary = path.with_extension("json.tmp");
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    std::fs::write(
        &temporary,
        serde_json::to_vec_pretty(data).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())?;
    std::fs::rename(temporary, path).map_err(|e| e.to_string())
}
pub fn memory(root: &Path, action: &str, params: &Value) -> Result<Value, String> {
    let path = root.join("project_memory.json");
    let mut data = read(&path);
    if !data["records"].is_array() {
        data = json!({"schema":1,"revision":0,"records":[]})
    }
    let project = params["project"].as_str().unwrap_or("default");
    if action == "memory_write" {
        let key = params["key"].as_str().unwrap_or("");
        let value = params["value"].as_str().unwrap_or("").trim();
        let kind = params["kind"].as_str().unwrap_or("decision");
        if key.is_empty()
            || key.len() > 80
            || !key
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || "._-".contains(c))
        {
            return Err("Memory key must contain 1–80 letters, digits, '.', '_' or '-'".into());
        }
        if value.is_empty() || value.chars().count() > 3000 {
            return Err("Memory value must contain 1–3000 characters".into());
        }
        if ![
            "project", "style", "asset", "decision", "failure", "progress",
        ]
        .contains(&kind)
        {
            return Err("Invalid memory kind".into());
        }
        let lower = value.to_lowercase();
        if [
            "api_key",
            "api key",
            "password",
            "bearer ",
            "sk-",
            "private key",
            "access_token",
        ]
        .iter()
        .any(|s| lower.contains(s))
        {
            return Err("Potential secret in project memory; store design facts only".into());
        }
        let revision = data["revision"].as_u64().unwrap_or(0) + 1;
        data["revision"] = json!(revision);
        for record in data["records"].as_array_mut().unwrap() {
            if record["project"]
                .as_str()
                .unwrap_or("default")
                .eq_ignore_ascii_case(project)
                && record["key"] == key
                && record["kind"] == kind
                && record["state"] != "superseded"
            {
                record["state"] = json!("superseded")
            }
        }
        let state = if params["state"] == "proposed" {
            "proposed"
        } else {
            "observed"
        };
        let record = json!({"id":format!("mem-{revision}"),"project":project,"kind":kind,"key":key,"value":value,"state":state,"revision":revision,"utc":format!("{} Unix seconds",std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs())});
        data["records"].as_array_mut().unwrap().push(record.clone());
        atomic(&path, &data)?;
        return Ok(record);
    }
    if action == "memory_delete" {
        let id = params["id"].as_str().ok_or("Memory id required")?;
        let records = data["records"].as_array_mut().unwrap();
        let before = records.len();
        records.retain(|r| r["id"] != id);
        if records.len() == before {
            return Err("Memory entry not found".into());
        }
        atomic(&path, &data)?;
        return Ok(json!({"deleted":id}));
    }
    let query = params["query"].as_str().unwrap_or("").to_lowercase();
    let filter_project = params["project"].as_str();
    let mut records: Vec<Value> = data["records"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|r| {
            r["state"] != "superseded"
                && filter_project
                    .map(|p| {
                        r["project"]
                            .as_str()
                            .unwrap_or("default")
                            .eq_ignore_ascii_case(p)
                    })
                    .unwrap_or(true)
                && query
                    .split_whitespace()
                    .all(|word| r.to_string().to_lowercase().contains(word))
        })
        .cloned()
        .collect();
    records.sort_by_key(|r| std::cmp::Reverse(r["revision"].as_u64().unwrap_or(0)));
    records.truncate(params["limit"].as_u64().unwrap_or(12).clamp(1, 50) as usize);
    Ok(json!(records))
}
