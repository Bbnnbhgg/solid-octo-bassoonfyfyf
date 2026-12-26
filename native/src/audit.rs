use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
#[derive(Clone, Debug)]
struct Token {
    text: String,
    line: usize,
    string: bool,
}
fn lex(source: &str) -> (Vec<Token>, bool) {
    let bytes = source.as_bytes();
    let (mut i, mut line, mut valid) = (0, 1, true);
    let mut out = vec![];
    while i < bytes.len() {
        if bytes[i] == b'\n' {
            line += 1;
            i += 1;
            continue;
        }
        if bytes[i].is_ascii_whitespace() {
            i += 1;
            continue;
        }
        let comment = bytes[i..].starts_with(b"--");
        let start = if comment { i + 2 } else { i };
        let long = if bytes.get(start) == Some(&b'[') {
            let mut n = start + 1;
            while bytes.get(n) == Some(&b'=') {
                n += 1
            }
            if bytes.get(n) == Some(&b'[') {
                Some((n - start - 1, n + 1))
            } else {
                None
            }
        } else {
            None
        };
        if let Some((equals, body)) = long {
            let close = format!("]{}]", "=".repeat(equals));
            let rest = &source[body..];
            if let Some(end) = rest.find(&close) {
                if !comment {
                    out.push(Token {
                        text: rest[..end].to_owned(),
                        line,
                        string: true,
                    })
                }
                line += rest[..end].bytes().filter(|c| *c == b'\n').count();
                i = body + end + close.len()
            } else {
                valid = false;
                break;
            }
            continue;
        }
        if comment {
            while i < bytes.len() && bytes[i] != b'\n' {
                i += 1
            }
            continue;
        }
        if bytes[i] == b'\'' || bytes[i] == b'"' || bytes[i] == b'`' {
            let quote = bytes[i];
            let beginning = line;
            i += 1;
            let start = i;
            let mut closed = false;
            while i < bytes.len() {
                if bytes[i] == b'\\' {
                    i = (i + 2).min(bytes.len());
                    continue;
                }
                if bytes[i] == quote {
                    closed = true;
                    break;
                }
                if bytes[i] == b'\n' {
                    line += 1
                }
                i += 1
            }
            out.push(Token {
                text: source[start..i].to_owned(),
                line: beginning,
                string: true,
            });
            if closed {
                i += 1
            } else {
                valid = false
            }
            continue;
        }
        let start = i;
        if bytes[i].is_ascii_alphabetic() || bytes[i] == b'_' {
            i += 1;
            while i < bytes.len() && (bytes[i].is_ascii_alphanumeric() || bytes[i] == b'_') {
                i += 1
            }
        } else if bytes[i].is_ascii_digit() {
            i += 1;
            while i < bytes.len()
                && (bytes[i].is_ascii_alphanumeric() || matches!(bytes[i], b'.' | b'_'))
            {
                i += 1
            }
        } else {
            let c = source[i..].chars().next().unwrap();
            i += c.len_utf8();
            if i < bytes.len()
                && bytes[start].is_ascii()
                && bytes[i].is_ascii()
                && matches!(
                    &source[start..i + 1],
                    "==" | "~=" | "<=" | ">=" | "::" | "+=" | "-=" | "*=" | "/=" | ".."
                )
            {
                i += 1
            }
        }
        out.push(Token {
            text: source[start..i].to_owned(),
            line,
            string: false,
        });
    }
    (out, valid)
}
pub fn audit(source: &str, path: &str, context: &str) -> Value {
    if source.len() > 512 * 1024 {
        return json!({"ok":false,"error":"Code exceeds the 512 KiB audit limit"});
    }
    let (tokens, valid) = lex(source);
    let mut findings = vec![];
    let mut seen = BTreeSet::new();
    let mut covered = BTreeSet::<&str>::new();
    let mut add = |gate: &'static str, token: &Token, code: &str, message: &str, priority: &str| {
        covered.insert(gate);
        if seen.insert((gate, token.line, code.to_string())) {
            findings.push(json!({"gate":gate,"path":path,"line":token.line,"code":code,"message":message,"priority":priority}));
        }
    };
    let at = |i: usize| {
        tokens
            .get(i)
            .filter(|t| !t.string)
            .map(|t| t.text.as_str())
            .unwrap_or("")
    };
    if !valid {
        add(
            "G06",
            &Token {
                text: String::new(),
                line: 1,
                string: false,
            },
            "unterminated_literal",
            "Unterminated string or long comment; native Luau compilation is required.",
            "high",
        )
    }
    let rules = [
        (
            "InvokeClient",
            "G16",
            "Server invokes client synchronously; inspect trust and timeout boundaries.",
            "high",
        ),
        (
            "ProcessReceipt",
            "G18",
            "Review receipt ownership and durable idempotent grants.",
            "high",
        ),
        (
            "PurchaseGranted",
            "G19",
            "Verify durable successful grant before acknowledging receipt.",
            "high",
        ),
        (
            "SetAsync",
            "G20",
            "Review protected calls, retries, request budgets and stale sessions.",
            "high",
        ),
        (
            "UpdateAsync",
            "G20",
            "Review retryable transforms, yielding operations and repeated effects.",
            "high",
        ),
        (
            "IncrementAsync",
            "G20",
            "Review persistent write protection and retries.",
            "high",
        ),
        (
            "RemoveAsync",
            "G20",
            "Review persistent deletion authorization and recovery.",
            "high",
        ),
        (
            "GetAsync",
            "G24",
            "Review lifetime, cancellation and timeout strategy.",
            "medium",
        ),
        (
            "Connect",
            "G25",
            "Verify connection ownership and teardown.",
            "medium",
        ),
        (
            "ConnectParallel",
            "G28",
            "Verify Actor context, API thread safety and synchronization.",
            "high",
        ),
        (
            "desynchronize",
            "G28",
            "Verify parallel API thread safety.",
            "high",
        ),
        (
            "loadstring",
            "G29",
            "Dynamic source execution requires explicit trust review.",
            "high",
        ),
        (
            "LoadAsset",
            "G30",
            "Review external asset trust and inserted scripts.",
            "high",
        ),
        (
            "RequestAsync",
            "G31",
            "Review external HTTP trust, payloads and rate limits.",
            "medium",
        ),
        (
            "PostAsync",
            "G31",
            "Review external HTTP trust and secret handling.",
            "medium",
        ),
        (
            "setfenv",
            "G32",
            "Runtime environment mutation weakens analysis guarantees.",
            "high",
        ),
        (
            "getfenv",
            "G32",
            "Runtime environment access needs trust review.",
            "medium",
        ),
        (
            "Destroy",
            "G34",
            "Verify instance ownership and cleanup impact.",
            "medium",
        ),
        (
            "ClearAllChildren",
            "G34",
            "Review ownership before bulk destruction.",
            "high",
        ),
        (
            "SetNetworkOwner",
            "G35",
            "Verify authoritative network ownership decisions.",
            "high",
        ),
        (
            "FireAllClients",
            "G37",
            "Review recipient scope, payload size and replication frequency.",
            "medium",
        ),
    ];
    for (i, t) in tokens.iter().enumerate() {
        if t.string {
            continue;
        }
        let text = t.text.as_str();
        let member = i > 0 && matches!(at(i - 1), "." | ":");
        let call = at(i + 1) == "(";
        for (name, gate, message, priority) in rules {
            if text == name && (member || call) {
                add(gate, t, name, message, priority)
            }
        }
        if text == "any" && i > 0 && matches!(at(i - 1), ":" | "::") {
            add(
                "G33",
                t,
                "type_escape",
                "Explicit any weakens static type coverage.",
                "medium",
            )
        }
        if matches!(text, "wait" | "spawn" | "delay") && call && !member {
            add(
                "G36",
                t,
                "legacy_scheduler",
                "Review legacy scheduling; prefer owned task APIs.",
                "medium",
            )
        }
        if matches!(
            text,
            "Heartbeat" | "RenderStepped" | "PreRender" | "Stepped"
        ) && member
        {
            add(
                "G26",
                t,
                "frame_callback",
                "Profile callback work; cache scans and bound per-frame work.",
                "medium",
            )
        }
        if text == "while" && at(i + 1) == "true" {
            add(
                "G27",
                t,
                "unbounded_loop",
                "Verify scheduler yield, cancellation and an owned lifetime.",
                "medium",
            )
        }
        if matches!(text, "/" | "%") && matches!(at(i + 1), "0" | "0.0" | "0_0") {
            add(
                "G48",
                t,
                "zero_divisor",
                "Literal zero divisor; verify finite arithmetic.",
                "medium",
            )
        }
        if matches!(text, "+" | "-" | "*" | "/" | "%")
            && ((i > 0 && matches!(at(i - 1), "true" | "false" | "nil"))
                || matches!(at(i + 1), "true" | "false" | "nil"))
        {
            add(
                "G47",
                t,
                "literal_arithmetic",
                "Nonnumeric literal in numeric expression.",
                "medium",
            )
        }
        if text == "if" && matches!(at(i + 1), "true" | "false") && at(i + 2) == "then" {
            add(
                "G49",
                t,
                "constant_condition",
                "Literal condition; verify intended branch.",
                "medium",
            )
        }
        if at(i + 1) == "="
            && at(i + 2) == text
            && at(i + 3) != "."
            && at(i + 3) != "("
            && tokens.get(i + 3).map(|n| n.line != t.line).unwrap_or(true)
        {
            add(
                "G43",
                t,
                "self_assignment",
                "Assignment does not change this binding.",
                "medium",
            )
        }
        if text == "require" && call {
            let arg = tokens.get(i + 2);
            if arg
                .map(|a| {
                    !a.string
                        && a.text
                            .chars()
                            .next()
                            .map(|c| c.is_ascii_digit())
                            .unwrap_or(false)
                })
                .unwrap_or(false)
            {
                add(
                    "G29",
                    t,
                    "numeric_require",
                    "Numeric require is an external code trust boundary.",
                    "high",
                )
            }
        }
        if text == "WaitForChild" && call {
            let end = tokens
                .iter()
                .skip(i + 2)
                .take(30)
                .position(|n| n.text == ")");
            if let Some(end) = end {
                if !tokens[i + 2..i + 2 + end].iter().any(|n| n.text == ",") {
                    add(
                        "G24",
                        t,
                        "unbounded_wait",
                        "WaitForChild has no explicit timeout.",
                        "medium",
                    )
                }
            }
        }
        if context == "server" && matches!(text, "LocalPlayer" | "RenderStepped" | "PreRender") {
            add(
                "G17",
                t,
                "client_api_in_server",
                "Client-only API in a server-context source.",
                "high",
            )
        }
        if text == "OnServerEvent" && member {
            add(
                "G12",
                t,
                "remote_authority",
                "Trace sender identity, validation, authorization and server-derived effects.",
                "high",
            );
            add(
                "G14",
                t,
                "remote_validation",
                "Trace every remote argument through validation before effects.",
                "high",
            );
            add(
                "G15",
                t,
                "remote_rate",
                "Establish server-owned request budgets and rate limits.",
                "high",
            )
        }
    }
    let mut locals = BTreeMap::<String, (usize, bool)>::new();
    for (i, t) in tokens.iter().enumerate() {
        if t.string {
            continue;
        }
        if t.text == "local" && at(i + 1) != "function" && !at(i + 1).is_empty() {
            let name = at(i + 1).to_string();
            if let Some((line, _)) = locals.get(&name) {
                add(
                    "G39",
                    t,
                    "binding_review",
                    &format!("Binding already appears at line {line}; review scope and shadowing."),
                    "medium",
                )
            }
            locals.insert(name, (t.line, at(i + 2) == "=" && at(i + 3) == "nil"));
        }
        if let Some((_, true)) = locals.get(&t.text) {
            if matches!(at(i + 1), "." | ":" | "[") {
                add("G46",t,"possible_nil_receiver","Earlier nil binding is used as a receiver; verify intervening assignments and control flow.","high")
            }
        }
    }
    let first = Token {
        text: String::new(),
        line: 1,
        string: false,
    };
    add("G60",&first,"coverage_limit","Native candidate review does not yet reproduce the legacy structural flow and project dependency engine. No unexecuted gate is marked passed.","medium");
    drop(add);
    let checks = [
        "G06", "G12", "G14", "G15", "G16", "G17", "G18", "G19", "G20", "G24", "G25", "G26", "G27",
        "G28", "G29", "G30", "G31", "G32", "G33", "G34", "G35", "G36", "G37", "G39", "G43", "G46",
        "G47", "G48", "G49", "G60",
    ];
    let gates = (1..=60)
        .map(|n| {
            let id = format!("G{n:02}");
            let count = findings.iter().filter(|f| f["gate"] == id).count();
            let status = if count > 0 {
                "review"
            } else if checks.contains(&id.as_str()) {
                "no_candidate_observed"
            } else {
                "not_run"
            };
            json!({"id":id,"status":status,"findings":count})
        })
        .collect::<Vec<_>>();
    let high = findings.iter().filter(|f| f["priority"] == "high").count();
    let medium = findings.iter().filter(|f| f["priority"] == "medium").count();
    let low = findings.iter().filter(|f| f["priority"] == "low").count();
    let gates_triggered: Vec<&str> = covered.into_iter().collect();
    let status = if high > 0 {
        format!("FAIL ({high} high)")
    } else if medium + low > 0 {
        format!("WARN ({})", medium + low)
    } else {
        "PASS".into()
    };
    let line_count = source.lines().count().max(1);
    json!({
        "ok":true,
        "filename":path,
        "context":context,
        "gateCount":60,
        "engine":"native-candidate-review",
        "findings":findings,
        "gates":gates,
        "summary":{
            "status":status,
            "mode":context,
            "total":findings.len(),
            "high":high,
            "medium":medium,
            "low":low,
            "lines":line_count,
            "gates_triggered":gates_triggered,
            "complete":false
        },
        "coverage":{"legacyParity":false,"nativeLuauCompiler":false},
        "warning":"Review leads only; this is not proof of safety or a complete Luau analysis."
    })
}

fn extract_call_str(tokens: &[Token], start: usize) -> Option<String> {
    if tokens.get(start).map(|t| t.text.as_str()) != Some("(") {
        return None;
    }
    let inner = tokens.get(start + 1)?;
    if inner.string && inner.text.len() >= 2 {
        let trimmed = inner
            .text
            .trim_matches(|c| c == '"' || c == '\'' || c == '[' || c == ']');
        if !trimmed.is_empty() {
            return Some(trimmed.to_string());
        }
    }
    None
}

fn format_member_chain(tokens: &[Token], start: usize) -> String {
    let mut parts = vec![];
    let mut i = start;
    while let Some(t) = tokens.get(i) {
        if t.string {
            break;
        }
        if matches!(t.text.as_str(), "." | ":") {
            parts.push(t.text.clone());
            i += 1;
            continue;
        }
        if t.text
            .chars()
            .next()
            .map(|c| c.is_ascii_alphabetic() || c == '_')
            .unwrap_or(false)
        {
            parts.push(t.text.clone());
            if !tokens
                .get(i + 1)
                .map(|n| matches!(n.text.as_str(), "." | ":"))
                .unwrap_or(false)
            {
                break;
            }
            i += 1;
        } else {
            break;
        }
    }
    parts.concat()
}

fn detect_block_balance(tokens: &[Token]) -> Vec<Value> {
    let mut issues = vec![];
    let mut block_stack: Vec<(&str, usize)> = vec![];
    let mut paren_stack: Vec<(char, usize)> = vec![];
    for (i, t) in tokens.iter().enumerate() {
        if t.string {
            continue;
        }
        let s = t.text.as_str();
        let prev = if i > 0 && !tokens[i - 1].string {
            tokens[i - 1].text.as_str()
        } else {
            ""
        };
        let is_member = matches!(prev, "." | ":");
        if !is_member {
            match s {
                "function" | "if" | "repeat" => block_stack.push((s, t.line)),
                "for" | "while" => block_stack.push((s, t.line)),
                "end" => {
                    if let Some((kind, _)) = block_stack.pop() {
                        if kind == "repeat" {
                            issues.push(json!({"line":t.line,"kind":"syntax_mismatch","severity":"high","code":"repeat_ended_with_end","message":"'repeat' block closed with 'end' instead of 'until <condition>'."}));
                        }
                    } else {
                        issues.push(json!({"line":t.line,"kind":"syntax_extra_end","severity":"high","code":"unexpected_end","message":"Extra 'end' with no matching opening 'function', 'if', 'for', 'while', or 'do'."}));
                    }
                }
                "until" => {
                    if let Some((kind, open_line)) = block_stack.pop() {
                        if kind != "repeat" {
                            issues.push(json!({"line":t.line,"kind":"syntax_mismatch","severity":"high","code":"unexpected_until","message":format!("'until' closed '{kind}' opened on line {open_line}.") }));
                        }
                    } else {
                        issues.push(json!({"line":t.line,"kind":"syntax_extra_until","severity":"high","code":"unexpected_until","message":"'until' has no matching 'repeat'."}));
                    }
                }
                "(" | "[" | "{" => paren_stack.push((s.chars().next().unwrap_or('('), t.line)),
                ")" | "]" | "}" => {
                    let expect = match s {
                        ")" => '(',
                        "]" => '[',
                        _ => '{',
                    };
                    if let Some((open_c, open_line)) = paren_stack.pop() {
                        if open_c != expect {
                            issues.push(json!({"line":t.line,"kind":"delimiter_mismatch","severity":"high","code":"mismatched_delimiter","message":format!("Closing '{s}' does not match '{open_c}' opened on line {open_line}.") }));
                        }
                    } else {
                        issues.push(json!({"line":t.line,"kind":"delimiter_extra","severity":"high","code":"unexpected_closer","message":format!("Extra closing '{s}' with no matching opener.")}));
                    }
                }
                _ => {}
            }
        }
    }
    for (kind, line) in block_stack {
        issues.push(json!({"line":line,"kind":"unclosed_block","severity":"high","code":"missing_end","message":format!("Unclosed '{kind}' block starting at line {line} is missing 'end' (or 'until').")}));
    }
    for (ch, line) in paren_stack {
        issues.push(json!({"line":line,"kind":"unclosed_delimiter","severity":"high","code":"missing_delimiter","message":format!("Unclosed '{ch}' opened at line {line}.")}));
    }
    issues
}

fn parse_runtime_error(runtime_error: &str, lines: &[&str]) -> Option<Value> {
    let trimmed = runtime_error.trim();
    if trimmed.is_empty() {
        return None;
    }
    let lower = trimmed.to_lowercase();
    // Match `:42:` or `line 42`
    let mut matched_line: Option<usize> = None;
    for chunk in trimmed.split(':') {
        let digits: String = chunk.chars().take_while(|c| c.is_ascii_digit()).collect();
        if !digits.is_empty() && digits.len() == chunk.trim().len() {
            if let Ok(n) = digits.parse::<usize>() {
                if n >= 1 && n <= lines.len().max(1) {
                    matched_line = Some(n);
                    break;
                }
            }
        }
    }
    if matched_line.is_none() {
        if let Some(pos) = lower.find("line ") {
            let digits: String = lower[pos + 5..].chars().take_while(|c| c.is_ascii_digit()).collect();
            if let Ok(n) = digits.parse::<usize>() {
                if n >= 1 {
                    matched_line = Some(n);
                }
            }
        }
    }
    let snippet = matched_line
        .and_then(|n| lines.get(n.saturating_sub(1)))
        .map(|s| s.trim().to_string())
        .unwrap_or_default();

    let (category, explanation, fix) = if lower.contains("attempt to index nil") {
        (
            "Nil Index Dereference",
            "An expression evaluated to nil before '.' or ':' indexing. Most commonly caused by FindFirstChild returning nil, Player.Character not yet spawned, or WaitForChild timing out.",
            "Guard the reference (`if not obj then return end`) or wait safely with `WaitForChild(name, 5)` and validate Humanoid/PrimaryPart before indexing.",
        )
    } else if lower.contains("infinite yield possible") {
        (
            "Infinite Yield on WaitForChild",
            "WaitForChild was called without a timeout on an instance that does not exist yet or was misspelled/server-only.",
            "Verify exact instance spelling & parent replication scope (ServerStorage never replicates to client) and pass an explicit timeout `:WaitForChild(\"Name\", 5)`.",
        )
    } else if lower.contains("is not a valid member") {
        (
            "Invalid Instance Member",
            "Code accessed `.ChildName` directly before replication or with an incorrect child/property name.",
            "Use `:FindFirstChild(\"Name\")` or `:WaitForChild(\"Name\", 5)` instead of raw dot indexing for dynamically created/replicated children.",
        )
    } else if lower.contains("attempt to call a nil value") {
        (
            "Nil Function / Method Call",
            "A module return value or method name resolved to nil (often caused by calling a ':' method with '.', wrong require path, or circular require returning partial table).",
            "Check `require(...)` target returns the table, ensure ':' vs '.' matches definition, and remove circular module requires.",
        )
    } else if lower.contains("exhausted allowed execution time") || lower.contains("script timeout") {
        (
            "Script Execution Timeout",
            "A tight `while` / `for` loop ran synchronously without yielding (`task.wait()`) or entered an infinite cycle.",
            "Insert explicit exit conditions, bound iterations, or yield with `task.wait()` inside long-running loops.",
        )
    } else if lower.contains("argument") && lower.contains("missing or nil") {
        (
            "Missing / Nil Argument",
            "A Roblox API received nil or mismatched argument type (frequently from an unvalidated RemoteEvent client payload).",
            "Validate argument existence and `typeof(arg)` before passing parameters into engine methods.",
        )
    } else {
        (
            "Runtime Exception",
            "Runtime error reported against this script.",
            "Inspect the offending line snippet, check variable types (`typeof`), nil guards, and server/client context.",
        )
    };
    Some(json!({
        "raw": trimmed,
        "category": category,
        "matchedLine": matched_line,
        "lineSnippet": snippet,
        "explanation": explanation,
        "recommendedFix": fix
    }))
}

fn rebuild_improved_luau(
    source: &str,
    context: &str,
    fixes: &mut Vec<Value>,
) -> String {
    let lines: Vec<&str> = source.lines().collect();
    let mut out: Vec<String> = Vec::with_capacity(lines.len() + 6);
    let has_strict = lines
        .iter()
        .take(5)
        .any(|l| l.trim().starts_with("--!strict"));
    let mut strict_added = false;
    if !has_strict {
        out.push("--!strict".into());
        strict_added = true;
        fixes.push(json!({"line":1,"kind":"type_policy","detail":"Added `--!strict` directive at top of script for Luau static type safety."}));
    }

    let dangerous_client_args = [
        "dmg", "damage", "amount", "price", "cost", "coins", "cash", "gold", "gems", "points",
        "xp", "target", "targetchar", "item", "itemid", "winner", "health", "cframe", "pos",
    ];

    for (idx, raw_line) in lines.iter().enumerate() {
        let lineno = idx + 1;
        let trimmed = raw_line.trim();
        // Split inline comment cleanly so we don't rewrite inside comments
        let (code_part, comment_part) = if let Some(pos) = raw_line.find("--") {
            (&raw_line[..pos], Some(&raw_line[pos..]))
        } else {
            (*raw_line, None)
        };
        let mut rewritten = code_part.to_string();

        // Replace legacy `wait(` / `spawn(` / `delay(` outside `.wait(` / `task.wait(` / identifiers
        for legacy in ["wait", "spawn", "delay"] {
            let needle = format!("{legacy}(");
            if rewritten.contains(&needle) && !rewritten.contains(&format!("task.{legacy}(")) && !rewritten.contains(&format!(":{legacy}(")) && !rewritten.contains(&format!(".{legacy}(")) {
                let replacement = format!("task.{legacy}(");
                let mut rebuilt = String::new();
                let mut rem = rewritten.as_str();
                let mut replaced_any = false;
                while let Some(pos) = rem.find(&needle) {
                    let prev_ok = pos == 0
                        || !rem[..pos]
                            .chars()
                            .last()
                            .map(|c| c.is_ascii_alphanumeric() || c == '_' || c == '.' || c == ':')
                            .unwrap_or(false);
                    if prev_ok {
                        rebuilt.push_str(&rem[..pos]);
                        rebuilt.push_str(&replacement);
                        rem = &rem[pos + needle.len()..];
                        replaced_any = true;
                    } else {
                        rebuilt.push_str(&rem[..pos + 1]);
                        rem = &rem[pos + 1..];
                    }
                }
                if replaced_any {
                    rebuilt.push_str(rem);
                    rewritten = rebuilt;
                    fixes.push(json!({"line":lineno,"kind":"legacy_scheduler","detail":format!("Replaced legacy `{legacy}(...)` with `{replacement}...)`.")}));
                }
            }
        }

        // Bound WaitForChild("Name") -> WaitForChild("Name", 5)
        if let Some(w_pos) = rewritten.find(":WaitForChild(") {
            let after = &rewritten[w_pos + ":WaitForChild(".len()..];
            if let Some(close_pos) = after.find(')') {
                let args = &after[..close_pos];
                if !args.trim().is_empty() && !args.contains(',') {
                    let mut rebuilt = String::new();
                    rebuilt.push_str(&rewritten[..w_pos + ":WaitForChild(".len()]);
                    rebuilt.push_str(args);
                    rebuilt.push_str(", 5)");
                    rebuilt.push_str(&after[close_pos + 1..]);
                    rewritten = rebuilt;
                    fixes.push(json!({"line":lineno,"kind":"bounded_wait","detail":"Added explicit 5s timeout to unbounded `:WaitForChild(...)` call."}));
                }
            }
        }

        // Upgrade `game.Workspace` -> `workspace`
        if rewritten.contains("game.Workspace") {
            rewritten = rewritten.replace("game.Workspace", "workspace");
            fixes.push(json!({"line":lineno,"kind":"modern_api","detail":"Normalized `game.Workspace` to `workspace`."}));
        }

        // Flag literal `/ 0` or `% 0`
        if (rewritten.contains("/ 0") || rewritten.contains("/0")) && !trimmed.starts_with("--") {
            rewritten = format!("{rewritten} -- [FIX: guard zero divisor before dividing]");
            fixes.push(json!({"line":lineno,"kind":"zero_divisor","detail":"Flagged literal zero division for explicit denominator guard."}));
        }

        // Flag server-context LocalPlayer
        if context == "server" && rewritten.contains("Players.LocalPlayer") {
            out.push(format!("{rewritten} -- [SECURITY/BUG: Players.LocalPlayer is always nil on Server; use player parameter or RemoteEvent]"));
            fixes.push(json!({"line":lineno,"kind":"context_error","detail":"Annotated invalid `Players.LocalPlayer` usage in server script."}));
            continue;
        }

        if let Some(c) = comment_part {
            rewritten.push_str(c);
        }
        out.push(rewritten);

        // If line opens `OnServerEvent:Connect(function(player, ...)` and next 3 lines have no `typeof(` guard, inject guard
        if trimmed.contains("OnServerEvent:Connect(function(") {
            let next_block = lines
                .iter()
                .skip(idx + 1)
                .take(4)
                .copied()
                .collect::<Vec<_>>()
                .join("\n");
            if !next_block.contains("typeof(") && !next_block.contains("type(") {
                let indent: String = raw_line.chars().take_while(|c| c.is_whitespace()).collect();
                if let Some(arg_start) = trimmed.find("OnServerEvent:Connect(function(") {
                    let rest = &trimmed[arg_start + "OnServerEvent:Connect(function(".len()..];
                    if let Some(arg_end) = rest.find(')') {
                        let params: Vec<&str> = rest[..arg_end]
                            .split(',')
                            .map(|p| p.split(':').next().unwrap_or("").trim())
                            .filter(|p| !p.is_empty())
                            .collect();
                        let player_var = params.first().copied().unwrap_or("player");
                        out.push(format!(
                            "{indent}    if typeof({player_var}) ~= \"Instance\" or not {player_var}:IsA(\"Player\") then return end"
                        ));
                        let extra_params: Vec<&&str> = params.iter().skip(1).collect();
                        if !extra_params.is_empty() {
                            let suspicious: Vec<String> = extra_params
                                .iter()
                                .map(|p| p.to_lowercase())
                                .filter(|p| dangerous_client_args.iter().any(|d| p.contains(d)))
                                .collect();
                            if !suspicious.is_empty() {
                                out.push(format!(
                                    "{indent}    -- [SECURITY] Validate client arg(s) ({}) against server authority + range limits before applying effects.",
                                    suspicious.join(", ")
                                ));
                            } else {
                                out.push(format!(
                                    "{indent}    -- [SECURITY] Validate client payload typeof/finite bounds & per-player TokenBucket rate limit."
                                ));
                            }
                        }
                        fixes.push(json!({"line":lineno,"kind":"remote_hardening","detail":"Injected server `player:IsA(\"Player\")` guard and argument validation check inside `OnServerEvent`."}));
                    }
                }
            }
        }
    }
    let _ = strict_added;
    out.join("\n")
}

pub fn analyze(source: &str, path: &str, context: &str, runtime_error: &str) -> Value {
    if source.len() > 512 * 1024 {
        return json!({"ok":false,"error":"Code exceeds the 512 KiB analyzer limit"});
    }
    let base_audit = audit(source, path, context);
    let (tokens, lexical_ok) = lex(source);
    let lines: Vec<&str> = source.lines().collect();

    // 1. Structural & runtime error checks
    let mut runtime_errors = detect_block_balance(&tokens);
    if !lexical_ok {
        runtime_errors.insert(
            0,
            json!({"line":1,"kind":"lexical_error","severity":"high","code":"unterminated_literal","message":"Unterminated string literal or long comment blocks clean Luau execution."}),
        );
    }

    // 2. Security & Exploit scanner + 3. Dependency tracer
    let mut security_risks: Vec<Value> = vec![];
    let mut services: Vec<Value> = vec![];
    let mut requires: Vec<Value> = vec![];
    let mut remotes: Vec<Value> = vec![];
    let mut waits: Vec<Value> = vec![];
    let mut connections: usize = 0;
    let mut disconnects: usize = 0;
    let mut seen_deps = BTreeSet::<String>::new();

    for (i, t) in tokens.iter().enumerate() {
        if t.string {
            continue;
        }
        let s = t.text.as_str();
        let prev = if i > 0 && !tokens[i - 1].string {
            tokens[i - 1].text.as_str()
        } else {
            ""
        };
        let member = matches!(prev, "." | ":");

        if s == "GetService" && member {
            if let Some(svc) = extract_call_str(&tokens, i + 1) {
                if seen_deps.insert(format!("svc:{svc}")) {
                    services.push(json!({"name":svc,"line":t.line}));
                }
            }
        }
        if s == "require" && !member && tokens.get(i + 1).map(|n| n.text.as_str()) == Some("(") {
            let mut target = String::new();
            let mut depth = 0i32;
            for tok in tokens.iter().skip(i + 1).take(24) {
                if tok.text == "(" {
                    depth += 1;
                    if depth == 1 {
                        continue;
                    }
                } else if tok.text == ")" {
                    depth -= 1;
                    if depth <= 0 {
                        break;
                    }
                }
                target.push_str(&tok.text);
            }
            let numeric = tokens
                .get(i + 2)
                .map(|n| !n.string && n.text.chars().all(|c| c.is_ascii_digit()))
                .unwrap_or(false);
            let boundary_leak = context == "client"
                && (target.contains("ServerScriptService") || target.contains("ServerStorage"));
            if boundary_leak {
                runtime_errors.push(json!({"line":t.line,"kind":"boundary_error","severity":"high","code":"client_requires_server","message":format!("Client script attempts to require server-only container `{target}`.")}));
            }
            if numeric {
                security_risks.push(json!({"line":t.line,"severity":"critical","vector":"External Asset Require","message":format!("Numeric `require({target})` executes uninspected third-party ModuleScript bytecode at runtime.")}));
            }
            if !target.is_empty() && seen_deps.insert(format!("req:{target}:{}", t.line)) {
                requires.push(json!({"target":target,"line":t.line,"numeric":numeric,"boundaryLeak":boundary_leak}));
            }
        }
        if s == "WaitForChild" && member {
            if let Some(child) = extract_call_str(&tokens, i + 1) {
                let mut bounded = false;
                for tok in tokens.iter().skip(i + 2).take(24) {
                    if tok.text == ")" {
                        break;
                    }
                    if tok.text == "," {
                        bounded = true;
                        break;
                    }
                }
                waits.push(json!({"target":child,"line":t.line,"bounded":bounded}));
                if !bounded {
                    runtime_errors.push(json!({"line":t.line,"kind":"infinite_yield","severity":"medium","code":"unbounded_waitforchild","message":format!("`:WaitForChild(\"{child}\")` has no timeout and can yield indefinitely.")}));
                }
            }
        }
        if member
            && matches!(
                s,
                "OnServerEvent"
                    | "OnServerInvoke"
                    | "FireServer"
                    | "FireClient"
                    | "FireAllClients"
                    | "InvokeServer"
                    | "InvokeClient"
            )
        {
            let receiver = if i >= 2 {
                format_member_chain(&tokens, i.saturating_sub(2))
            } else {
                s.to_string()
            };
            let dir = match s {
                "OnServerEvent" | "OnServerInvoke" => "Server Handler",
                "FireServer" | "InvokeServer" => "Client -> Server",
                _ => "Server -> Client",
            };
            if seen_deps.insert(format!("rem:{receiver}:{s}:{}", t.line)) {
                remotes.push(json!({"name":receiver,"event":s,"direction":dir,"line":t.line}));
            }
            if matches!(s, "OnServerEvent" | "OnServerInvoke") {
                let snippet: String = lines
                    .iter()
                    .skip(t.line.saturating_sub(1))
                    .take(6)
                    .copied()
                    .collect::<Vec<_>>()
                    .join("\n");
                if !snippet.contains("typeof(") && !snippet.contains("type(") {
                    security_risks.push(json!({"line":t.line,"severity":"high","vector":"Unvalidated Remote Input","message":format!("`{s}` handler lacks `typeof()` validation; exploiters can pass spoofed types, NaN/Inf numbers, or nil.")}));
                }
                if !snippet.to_lowercase().contains("bucket")
                    && !snippet.to_lowercase().contains("cooldown")
                    && !snippet.to_lowercase().contains("debounce")
                {
                    security_risks.push(json!({"line":t.line,"severity":"medium","vector":"Remote Flood / No Rate Limit","message":format!("`{s}` shows no per-player TokenBucket/cooldown check against remote spam.")}));
                }
                if snippet.to_lowercase().contains("damage")
                    || snippet.to_lowercase().contains("price")
                    || snippet.to_lowercase().contains("coins")
                {
                    security_risks.push(json!({"line":t.line,"severity":"critical","vector":"Client Authority Spoofing","message":format!("`{s}` references damage/currency/price near remote handler — derive values strictly on the server.")}));
                }
            }
            if s == "InvokeClient" {
                security_risks.push(json!({"line":t.line,"severity":"high","vector":"Server Thread Hang (InvokeClient)","message":"`InvokeClient` lets a malicious client yield forever and stall server threads."}));
            }
        }
        if s == "Connect" && member {
            connections += 1;
        }
        if s == "Disconnect" && member {
            disconnects += 1;
        }
        if s == "loadstring" && !member {
            security_risks.push(json!({"line":t.line,"severity":"critical","vector":"Arbitrary Code Execution","message":"`loadstring()` weakens sandbox isolation and triggers backdoor/security rejections."}));
        }
        if s == "SetAsync" && member {
            security_risks.push(json!({"line":t.line,"severity":"medium","vector":"DataStore Race / Item Dupe","message":"`SetAsync()` can overwrite concurrent saves; prefer atomic `UpdateAsync()`."}));
        }
        if s == "LocalPlayer" && member && context == "server" {
            runtime_errors.push(json!({"line":t.line,"kind":"nil_client_api","severity":"high","code":"localplayer_on_server","message":"`Players.LocalPlayer` is always `nil` in Server Scripts and causes immediate nil-index crashes."}));
        }
    }

    if connections > 0 && disconnects == 0 && !source.contains("CleanupScope") && !source.contains("Destroying") {
        runtime_errors.push(json!({"line":1,"kind":"memory_leak","severity":"medium","code":"untracked_connections","message":format!("{connections} `.Connect(...)` listener(s) detected with no `:Disconnect()` or CleanupScope teardown.")}));
    }

    let parsed_runtime = parse_runtime_error(runtime_error, &lines);

    // 4. Root Cause synthesis
    let mut root_causes: Vec<Value> = vec![];
    if let Some(ref rt) = parsed_runtime {
        root_causes.push(json!({
            "priority": "critical",
            "title": format!("Reported Error: {}", rt["category"].as_str().unwrap_or("Runtime Error")),
            "line": rt["matchedLine"],
            "cause": rt["explanation"],
            "fix": rt["recommendedFix"]
        }));
    }
    for err in runtime_errors.iter().take(4) {
        root_causes.push(json!({
            "priority": err["severity"],
            "title": format!("Static Bug Detection: {}", err["code"].as_str().unwrap_or("bug")),
            "line": err["line"],
            "cause": err["message"],
            "fix": "Inspect the flagged line and apply explicit nil, boundary, or timeout guards."
        }));
    }
    for sec in security_risks.iter().take(4) {
        root_causes.push(json!({
            "priority": sec["severity"],
            "title": format!("Security Vector: {}", sec["vector"].as_str().unwrap_or("exploit")),
            "line": sec["line"],
            "cause": sec["message"],
            "fix": "Enforce server-side authority, `typeof`/Finite parameter checks, and per-player rate limits."
        }));
    }

    // 5. Auto-fix & Quality Scoring
    let mut fixes_applied: Vec<Value> = vec![];
    let improved_code = rebuild_improved_luau(source, context, &mut fixes_applied);
    let after_audit = audit(&improved_code, path, context);
    let before_count = base_audit["findings"].as_array().map(Vec::len).unwrap_or(0);
    let after_count = after_audit["findings"].as_array().map(Vec::len).unwrap_or(0);

    let penalty = (runtime_errors.len() * 14) + (security_risks.len() * 12) + (before_count * 4);
    let score = 100usize.saturating_sub(penalty.min(95));
    let grade = match score {
        90..=100 => "A",
        75..=89 => "B",
        55..=74 => "C",
        35..=54 => "D",
        _ => "F",
    };

    json!({
        "ok": true,
        "filename": path,
        "context": context,
        "qualityScore": score,
        "grade": grade,
        "parsedRuntimeError": parsed_runtime,
        "runtimeErrors": runtime_errors,
        "securityRisks": security_risks,
        "dependencies": {
            "services": services,
            "requires": requires,
            "remotes": remotes,
            "waitForChildren": waits,
            "connections": connections,
            "disconnects": disconnects
        },
        "rootCauses": root_causes,
        "fixesApplied": fixes_applied,
        "improvedCode": improved_code,
        "auditBefore": before_count,
        "auditAfter": after_count,
        "findings": base_audit["findings"]
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn skips_comments_and_literals() {
        let v = audit(
            "-- loadstring('bad')\nlocal text = 'InvokeClient(0 / 0)'",
            "Test.luau",
            "server",
        );
        assert!(!v["findings"]
            .as_array()
            .unwrap()
            .iter()
            .any(|f| f["gate"] == "G29" || f["gate"] == "G48"));
    }
    #[test]
    fn unicode_source_does_not_panic() {
        let result = audit(
            "local name = caf\u{00e9}\nlocal other = 1",
            "Unicode.luau",
            "shared",
        );
        assert_eq!(result["ok"], true);
    }
    #[test]
    fn detects_zero_divisor() {
        let v = audit("local x = 1 / 0", "Test.luau", "shared");
        assert!(v["findings"]
            .as_array()
            .unwrap()
            .iter()
            .any(|f| f["gate"] == "G48"));
        assert_eq!(v["summary"]["complete"], false);
    }
    #[test]
    fn analyze_detects_security_deps_and_improves_code() {
        let sample = "local ReplicatedStorage = game:GetService(\"ReplicatedStorage\")\nlocal Players = game:GetService(\"Players\")\nlocal Mod = require(ReplicatedStorage.Shared.Combat)\nlocal Hit = ReplicatedStorage:WaitForChild(\"HitRemote\")\nHit.OnServerEvent:Connect(function(player, targetChar, damage)\n    local me = Players.LocalPlayer\n    wait(0.1)\n    targetChar.Humanoid:TakeDamage(damage)\nend)\n";
        let res = analyze(
            sample,
            "CombatHandler.server.luau",
            "server",
            "CombatHandler.server.luau:6: attempt to index nil with 'Character'",
        );
        assert_eq!(res["ok"], true);
        assert!(!res["securityRisks"].as_array().unwrap().is_empty());
        assert!(!res["runtimeErrors"].as_array().unwrap().is_empty());
        assert_eq!(res["dependencies"]["services"].as_array().unwrap().len(), 2);
        assert_eq!(res["dependencies"]["requires"].as_array().unwrap().len(), 1);
        assert_eq!(res["dependencies"]["remotes"].as_array().unwrap().len(), 1);
        assert_eq!(res["parsedRuntimeError"]["matchedLine"], 6);
        let improved = res["improvedCode"].as_str().unwrap();
        assert!(improved.starts_with("--!strict"));
        assert!(improved.contains("WaitForChild(\"HitRemote\", 5)"));
        assert!(improved.contains("task.wait(0.1)"));
        assert!(improved.contains("not player:IsA(\"Player\")"));
    }
}
