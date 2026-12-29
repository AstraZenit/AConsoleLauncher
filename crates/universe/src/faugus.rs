//! Import the games already configured in Faugus Launcher: its `games.json` and `config.json` under the XDG homes.
//!
//! A Faugus game remembers its executable, Wine prefix, Proton build, launch arguments (environment and wrappers),
//! game arguments (including a `gamescope … -- %command% …` command line), MangoHud, GameMode, Wayland, SDL, WoW64,
//! pre/post commands, play time, hidden flag and sometimes its store ids. The importer copies all of that into a
//! Universe `Game`, parking Faugus's own fields under `[faugus]` so a later re-import can recognise it.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use serde::Serialize;
use serde_json::Value;

use crate::config::Config;
use crate::game::Game;
use crate::paths;
use crate::sessions::{self, Session};

pub fn games_json() -> PathBuf {
    paths::xdg("XDG_DATA_HOME", ".local/share").join("faugus-launcher/games.json")
}

pub fn config_json() -> PathBuf {
    paths::xdg("XDG_CONFIG_HOME", ".config").join("faugus-launcher/config.json")
}

fn data_dir() -> PathBuf {
    paths::xdg("XDG_DATA_HOME", ".local/share").join("faugus-launcher")
}

#[derive(Debug, Clone, Default)]
pub struct Defaults {
    pub prefix: String,
    pub runner: String,
    pub runtime: String,
}

fn read_json(path: &Path) -> Option<Value> {
    serde_json::from_str(&std::fs::read_to_string(path).ok()?).ok()
}

/// `config.json`: the defaults a game without its own runner or prefix inherits.
pub fn defaults_from(v: Option<&Value>) -> Defaults {
    let text = |key: &str| v.and_then(|v| v.get(key)).and_then(Value::as_str).unwrap_or("").trim().to_string();
    Defaults { prefix: text("default-prefix"), runner: text("default-runner"), runtime: text("default-runtime") }
}

pub fn read_defaults() -> Defaults {
    defaults_from(read_json(&config_json()).as_ref())
}

fn text(v: &Value, key: &str) -> String {
    match v.get(key) {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Null) | None => String::new(),
        Some(other) => other.to_string(),
    }
}

fn truthy(v: &Value, key: &str) -> bool {
    match v.get(key) {
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_i64().unwrap_or(0) != 0,
        Some(Value::String(s)) => !matches!(s.trim().to_ascii_lowercase().as_str(), "" | "false" | "0" | "no" | "off"),
        _ => false,
    }
}

fn number(v: &Value, key: &str) -> u64 {
    match v.get(key) {
        Some(Value::Number(n)) => n.as_u64().or_else(|| n.as_f64().map(|f| f.max(0.0) as u64)).unwrap_or(0),
        Some(Value::String(s)) => s.trim().parse().unwrap_or(0),
        _ => 0,
    }
}

/// The compatibility-tool folders Faugus and Universe both read: Steam's (native and Flatpak), UMU's and the system's.
fn compatibility_dirs() -> Vec<PathBuf> {
    let home = paths::home();
    let data = paths::xdg("XDG_DATA_HOME", ".local/share");
    let mut dirs = vec![
        data.join("Steam/compatibilitytools.d"),
        home.join(".local/share/Steam/compatibilitytools.d"),
        home.join(".var/app/com.valvesoftware.Steam/.local/share/Steam/compatibilitytools.d"),
        data.join("umu/compatibilitytools"),
    ];
    if let Ok(extra) = std::env::var("STEAM_EXTRA_COMPAT_TOOLS_PATHS") {
        dirs.extend(extra.split(':').filter(|p| !p.is_empty()).map(PathBuf::from));
    }
    let system = std::env::var("XDG_DATA_DIRS").unwrap_or_else(|_| "/usr/local/share:/usr/share".into());
    for base in system.split(':').filter(|p| !p.is_empty()) {
        dirs.push(PathBuf::from(base).join("steam/compatibilitytools.d"));
    }
    let mut seen = std::collections::BTreeSet::new();
    dirs.retain(|d| seen.insert(d.clone()));
    dirs
}

fn find_tool(name: &str, dirs: &[PathBuf]) -> Option<PathBuf> {
    dirs.iter().map(|d| d.join(name)).find(|p| p.is_dir())
}

/// A Faugus runner name to Universe's runner and Proton path. Faugus's special labels become real folders where they
/// are installed; a `Default` or empty runner takes `config.json`'s `default-runner`.
fn resolve_runner(raw: &str, defaults: &Defaults, compat_dirs: &[PathBuf]) -> Option<(String, Option<String>)> {
    let trimmed = raw.trim();
    let name = if trimmed.is_empty() || trimmed == "Default" { defaults.runner.trim() } else { trimmed };
    if name == "Steam" || trimmed == "Steam" {
        return None;
    }
    if name == "Linux-Native" {
        return Some(("linux".into(), None));
    }
    let system = name == "Proton-CachyOS (System)";
    let latest = matches!(name, "Proton-GE Latest" | "DW-Proton Latest" | "Proton-CachyOS Latest" | "Proton-Wineland Latest");
    let expanded = paths::expand(name);
    let found = if system {
        find_tool("proton-cachyos-slr", compat_dirs)
    } else if expanded.is_dir() {
        Some(expanded.clone())
    } else if latest || !name.contains('/') {
        find_tool(name, compat_dirs)
    } else {
        None
    };
    let proton = match found {
        Some(p) => p.to_string_lossy().into_owned(),
        None => match name {
            "Proton-CachyOS (System)" => "proton-cachyos".into(),
            "Proton-GE Latest" => "GE-Proton".into(),
            "DW-Proton Latest" => "DW-Proton".into(),
            "Proton-CachyOS Latest" => "proton-cachyos".into(),
            "Proton-Wineland Latest" => "Proton-Wineland".into(),
            other => other.to_string(),
        },
    };
    Some(("proton".into(), (!proton.is_empty()).then_some(proton)))
}

fn is_env_word(w: &str) -> Option<(&str, &str)> {
    let (k, v) = w.split_once('=')?;
    if k.is_empty() || k.starts_with(|c: char| c.is_ascii_digit()) || !k.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
        return None;
    }
    Some((k, v))
}

fn put_env(launch: &mut crate::game::Launch, key: &str, value: &str) {
    if key == "WINEDLLOVERRIDES" {
        launch.dll_overrides.extend(crate::lutris::parse_dll_overrides(value));
    } else if key == "GAMEID" {
        if !value.trim().is_empty() {
            launch.umu_id = value.trim().to_string();
        }
    } else if key == "WINEPREFIX" {
        if !value.trim().is_empty() {
            launch.prefix = paths::expand(value.trim()).to_string_lossy().into_owned();
        }
    } else if key == "PROTONPATH" {
        if !value.trim().is_empty() {
            launch.proton = paths::expand(value.trim()).to_string_lossy().into_owned();
        }
    } else {
        launch.env.insert(key.to_string(), value.to_string());
    }
}

fn wrapper_words(launch: &crate::game::Launch) -> Vec<String> {
    if launch.wrapper.is_empty() {
        Vec::new()
    } else {
        shell_words::split(&launch.wrapper).unwrap_or_else(|_| vec![launch.wrapper.clone()])
    }
}

fn append_wrapper(launch: &mut crate::game::Launch, words: &[String]) {
    let mut all = wrapper_words(launch);
    all.extend(words.iter().cloned());
    launch.wrapper = shell_words::join(&all);
}

/// GameScope flags Faugus writes in `game_arguments`: what Universe has fields for becomes fields, the rest extra args.
fn parse_gamescope(tokens: &[String], launch: &mut crate::game::Launch) {
    launch.gamescope = Some(true);
    let mut i = 0;
    let mut size: Option<(u32, u32)> = None;
    let mut extra: Vec<String> = Vec::new();
    while i < tokens.len() {
        let t = tokens[i].as_str();
        if t == "--" {
            break;
        }
        let value = |i: usize| tokens.get(i + 1).map(String::as_str);
        match t {
            "-w" | "--nested-width" => {
                if let Some(w) = value(i).and_then(|s| s.parse::<u32>().ok()) {
                    size = Some((w, size.map(|s| s.1).unwrap_or(0)));
                }
                i += 2;
                continue;
            }
            "-h" | "--nested-height" => {
                if let Some(h) = value(i).and_then(|s| s.parse::<u32>().ok()) {
                    size = Some((size.map(|s| s.0).unwrap_or(0), h));
                }
                i += 2;
                continue;
            }
            "-r" | "--nested-refresh" => {
                if let Some(v) = value(i).filter(|s| s.parse::<u32>().is_ok_and(|n| n > 0)) {
                    launch.gamescope_refresh = v.to_string();
                }
                i += 2;
                continue;
            }
            "-S" | "--scaler" => {
                if let Some(v) = value(i).filter(|v| crate::gamescope::SCALERS.contains(v)) {
                    launch.gamescope_scaler = v.to_string();
                } else if let Some(v) = value(i) {
                    extra.extend([t.to_string(), v.to_string()]);
                }
                i += 2;
                continue;
            }
            "-F" | "--filter" => {
                if let Some(v) = value(i).filter(|v| crate::gamescope::FILTERS.contains(v)) {
                    launch.gamescope_filter = v.to_string();
                } else if let Some(v) = value(i) {
                    extra.extend([t.to_string(), v.to_string()]);
                }
                i += 2;
                continue;
            }
            "--sharpness" => {
                if let Some(v) = value(i).and_then(|s| s.parse::<u32>().ok()).filter(|n| *n <= crate::gamescope::SHARPNESS_MAX) {
                    launch.gamescope_sharpness = Some(v);
                } else if let Some(v) = value(i) {
                    extra.extend([t.to_string(), v.to_string()]);
                }
                i += 2;
                continue;
            }
            "--adaptive-sync" => {
                launch.gamescope_adaptive_sync = Some(crate::config::Toggle::On);
                i += 1;
                continue;
            }
            "-f" | "--fullscreen" => {
                i += 1;
                continue;
            }
            _ => {
                extra.push(t.to_string());
                if let Some(v) = value(i).filter(|v| !v.starts_with('-') && *v != "--") {
                    extra.push(v.to_string());
                    i += 2;
                } else {
                    i += 1;
                }
            }
        }
    }
    if let Some((w, h)) = size.filter(|(w, h)| *w > 0 && *h > 0) {
        launch.gamescope_resolution = format!("{w}x{h}");
    }
    if !extra.is_empty() {
        launch.gamescope_args = shell_words::join(&extra);
    }
}

fn is_program(word: &str, name: &str) -> bool {
    word == name || Path::new(word).file_name().is_some_and(|n| n == name)
}

/// Leading `VAR=value` words become the environment (or a launch field), then a `gamescope`/`mangohud`/`gamemoderun`
/// invocation becomes the matching Universe setting, anything else the wrapper command.
fn apply_command_words(tokens: &[String], launch: &mut crate::game::Launch) {
    let mut i = 0;
    while i < tokens.len() {
        if let Some((k, v)) = is_env_word(&tokens[i]) {
            put_env(launch, k, v);
            i += 1;
        } else {
            break;
        }
    }
    let rest = &tokens[i.min(tokens.len())..];
    if rest.is_empty() {
        return;
    }
    let mut j = 0;
    let mut wrapper: Vec<String> = Vec::new();
    while j < rest.len() {
        let w = rest[j].as_str();
        if is_program(w, "gamescope") {
            let end = rest[j + 1..].iter().position(|t| t == "--").map(|p| j + 1 + p).unwrap_or(rest.len());
            parse_gamescope(&rest[j + 1..end], launch);
            j = if end < rest.len() { end + 1 } else { rest.len() };
        } else if is_program(w, "mangohud") {
            launch.mangohud = Some(true);
            j += 1;
        } else if is_program(w, "gamemoderun") {
            if !wrapper.iter().any(|x| is_program(x, "gamemoderun")) {
                wrapper.push("gamemoderun".into());
            }
            j += 1;
        } else {
            wrapper.push(rest[j].clone());
            j += 1;
        }
    }
    if !wrapper.is_empty() {
        append_wrapper(launch, &wrapper);
    }
}

fn parse_launch_arguments(raw: &str, launch: &mut crate::game::Launch) {
    for line in raw.lines().map(str::trim).filter(|l| !l.is_empty()) {
        let Ok(words) = shell_words::split(line) else {
            tracing::warn!("faugus: ignoring unreadable launch arguments: {line}");
            continue;
        };
        apply_command_words(&words, launch);
    }
}

fn parse_game_arguments(raw: &str, launch: &mut crate::game::Launch) {
    let raw = raw.trim();
    if raw.is_empty() {
        return;
    }
    let Ok(words) = shell_words::split(raw) else {
        tracing::warn!("faugus: ignoring unreadable game arguments: {raw}");
        return;
    };
    let Some(sep) = words.iter().position(|w| w == "%command%") else {
        launch.args.extend(words);
        return;
    };
    apply_command_words(&words[..sep], launch);
    for w in &words[sep + 1..] {
        if let Some((k, v)) = is_env_word(w) {
            put_env(launch, k, v);
        } else {
            launch.args.push(w.clone());
        }
    }
}

fn faugus_time(s: &str) -> String {
    if let Ok(d) = chrono::DateTime::parse_from_rfc3339(s) {
        return d.with_timezone(&chrono::Local).to_rfc3339();
    }
    chrono::NaiveDateTime::parse_from_str(s, "%Y-%m-%dT%H:%M:%S%.f")
        .ok()
        .and_then(|n| n.and_local_timezone(chrono::Local).single())
        .map(|d| d.to_rfc3339())
        .unwrap_or_default()
}

pub struct Imported {
    pub game: Game,
    pub playtime_s: u64,
    pub last_played: String,
    pub icon: String,
    pub cover: String,
    pub banner: String,
}

/// One Faugus game as a Universe game. `None` for entries Universe has nothing to launch (no path, or a Steam link).
pub fn convert(v: &Value, defaults: &Defaults, compat_dirs: &[PathBuf]) -> Option<Imported> {
    let title = text(v, "title").trim().to_string();
    let path = paths::expand(text(v, "path").trim());
    if title.is_empty() || path.as_os_str().is_empty() {
        return None;
    }
    let raw_runner = text(v, "runner");
    let (runner, proton) = resolve_runner(&raw_runner, defaults, compat_dirs)?;
    let mut g = Game::new(&title);
    g.hidden = truthy(v, "hidden");
    g.source.dir = path.parent().map(|p| p.to_string_lossy().into_owned()).unwrap_or_default();
    g.launch.exe = path.to_string_lossy().into_owned();
    g.launch.runner = runner.clone();

    let mut parked = toml::Table::new();
    for key in
        ["gameid", "title", "path", "prefix", "launch_arguments", "game_arguments", "pre_launch", "post_launch", "runner", "runtime", "icon", "cover", "gpu"]
    {
        let value = text(v, key);
        if !value.trim().is_empty() {
            parked.insert(key.into(), toml::Value::String(value));
        }
    }
    for key in ["playtime", "last_played", "gog_app", "epic_app", "steam_app", "addapp", "addapp_bat", "addapp_enabled"] {
        let value = text(v, key);
        if !value.trim().is_empty() {
            parked.insert(key.into(), toml::Value::String(value));
        }
    }
    if truthy(v, "lossless_enabled") {
        parked.insert("lossless_enabled".into(), toml::Value::Boolean(true));
        for key in ["lossless_multiplier", "lossless_flow", "lossless_present"] {
            let value = text(v, key);
            if !value.trim().is_empty() {
                parked.insert(format!("faugus_{key}"), toml::Value::String(value));
            }
        }
    }

    let prefix = {
        let own = text(v, "prefix").trim().to_string();
        if !own.is_empty() {
            paths::expand(&own)
        } else if !defaults.prefix.is_empty() {
            paths::expand(&defaults.prefix).join("default")
        } else {
            PathBuf::new()
        }
    };
    if runner == "linux" {
        g.platform = "linux".into();
        g.launch.arch.clear();
    } else {
        g.platform = "windows".into();
        g.launch.prefix = prefix.to_string_lossy().into_owned();
        g.launch.proton = proton.unwrap_or_default();
        g.launch.wayland = Some(truthy(v, "wayland"));
    }
    g.launch.mangohud = Some(truthy(v, "mangohud"));

    if runner != "linux" {
        // Faugus's runner sets this for every Proton game; without it Proton's launcher service is not configured and
        // some titles (Genshin Impact's driver) fail during start-up.
        g.launch.env.entry("UMU_CONTAINER_NSENTER".into()).or_insert_with(|| "1".into());
    }
    if truthy(v, "sdl_enabled") {
        g.launch.env.insert("PROTON_PREFER_SDL".into(), "1".into());
    }
    if truthy(v, "wow64") && runner != "linux" {
        g.launch.env.insert("PROTON_USE_WOW64".into(), "1".into());
    }
    let pre = text(v, "pre_launch");
    if !pre.trim().is_empty() {
        g.launch.pre_command = pre;
    }
    let post = text(v, "post_launch");
    if !post.trim().is_empty() {
        g.launch.post_command = post;
    }

    parse_launch_arguments(&text(v, "launch_arguments"), &mut g.launch);
    parse_game_arguments(&text(v, "game_arguments"), &mut g.launch);
    // Faugus's own switch puts GameMode outside the launch arguments.
    if truthy(v, "gamemode") && !wrapper_words(&g.launch).iter().any(|w| is_program(w, "gamemoderun")) {
        append_wrapper(&mut g.launch, &["gamemoderun".into()]);
    }
    // Environment entries for Proton's own switches become the launch fields Universe exposes.
    crate::lutris::lift_toggles(&mut g.launch);

    // A GOG game whose manifest is in or beside its folder becomes a GOG game, like a Lutris import.
    let gog_app = text(v, "gog_app").trim().to_string();
    if !gog_app.is_empty() {
        let exe_dir = path.parent().map(|p| p.to_path_buf()).unwrap_or_default();
        let stops: Vec<PathBuf> = [prefix].into_iter().filter(|p| !p.as_os_str().is_empty()).collect();
        if let Some((root, m)) = crate::lutris::find_gog_manifest(&exe_dir, &stops) {
            g.source.dir = root.to_string_lossy().into_owned();
            if m.game_id.is_empty() || gog_app == m.game_id || m.root_game_id == gog_app {
                g.source.kind = "gog".into();
                g.source.id = if gog_app.is_empty() { m.game_id.clone() } else { gog_app.clone() };
                g.source.build_id = m.build_id.clone();
            } else {
                parked.insert("gog_manifest".into(), toml::Value::String(m.game_id.clone()));
            }
        } else {
            parked.insert("gog_manifest".into(), toml::Value::String(gog_app.clone()));
        }
    }
    if let Ok(appid) = text(v, "steam_app").trim().parse::<u64>() {
        if appid > 0 {
            g.metadata.steam_appid = appid;
        }
    }
    g.extra.insert("faugus".into(), toml::Value::Table(parked));

    let gameid = text(v, "gameid");
    let data = data_dir();
    let cover = text(v, "cover").trim().to_string();
    let icon = text(v, "icon").trim().to_string();
    let banner = if gameid.is_empty() { String::new() } else { data.join(format!("banners/{gameid}.png")).to_string_lossy().into_owned() };
    let playtime_s = number(v, "playtime");
    let last_played = faugus_time(&text(v, "last_played"));
    Some(Imported { game: g, playtime_s, last_played, icon, cover, banner })
}

fn read_games(path: &Path) -> crate::Result<Vec<Value>> {
    let text = std::fs::read_to_string(path).map_err(|e| crate::Error::Io(format!("{}: {e}", path.display())))?;
    let v: Value = serde_json::from_str(&text).map_err(|e| crate::Error::Invalid(format!("{}: {e}", path.display())))?;
    v.as_array().cloned().ok_or_else(|| crate::Error::Invalid(format!("{}: the game list is not a JSON array", path.display())))
}

#[derive(Debug, Clone, Serialize, Default)]
pub struct Report {
    pub imported: Vec<String>,
    pub skipped: Vec<String>,
    pub updated: Vec<String>,
    pub hours_imported: BTreeMap<String, f64>,
    pub applied: bool,
}

/// Titles of Faugus's games that are not in the library yet: what `import` would add.
pub fn pending() -> crate::Result<Vec<String>> {
    let path = games_json();
    if !path.is_file() {
        return Err(crate::Error::NotFound(path.to_string_lossy().into_owned()));
    }
    let defaults = read_defaults();
    let dirs = compatibility_dirs();
    Ok(read_games(&path)?.iter().filter_map(|v| convert(v, &defaults, &dirs).map(|i| i.game)).filter(|g| !g.toml_path().exists()).map(|g| g.title).collect())
}

fn import_art(game: &Game, imp: &Imported) {
    let slots = [(&imp.cover, "box_front"), (&imp.banner, "banner"), (&imp.icon, "square")];
    for (source, slot) in slots {
        let source = source.trim();
        if source.is_empty() {
            continue;
        }
        let path = paths::expand(source);
        if path.is_file() {
            if let Err(e) = crate::media::set_slot(game, slot, &path) {
                tracing::warn!("faugus: {} art not imported: {e}", game.id);
            }
        }
    }
}

fn same_program(a: &str, b: &str) -> bool {
    if a.is_empty() || b.is_empty() {
        return false;
    }
    let (a, b) = (paths::expand(a), paths::expand(b));
    a == b || a.canonicalize().ok().zip(b.canonicalize().ok()).is_some_and(|(a, b)| a == b)
}

/// Whether a game already in the library is the same program as a Faugus game whose launch settings should replace it:
/// a previous Faugus import, a game added by hand, or a non-Steam shortcut Steam found by its title.
fn takes_over(existing: &Game, next: &Game) -> bool {
    if !same_program(&existing.launch.exe, &next.launch.exe) {
        return false;
    }
    if existing.extra.contains_key("faugus") {
        return true;
    }
    match existing.source.kind.as_str() {
        "" | "manual" => true,
        "steam" => !existing.source.dir.contains("steamapps"),
        _ => false,
    }
}

fn adopt(existing: &mut Game, next: &Game) {
    existing.launch = next.launch.clone();
    existing.platform = next.platform.clone();
    existing.source = next.source.clone();
    if next.metadata.steam_appid > 0 {
        existing.metadata.steam_appid = next.metadata.steam_appid;
    }
    existing.extra.remove("launch_import");
    existing.extra.insert("faugus".into(), next.extra["faugus"].clone());
}

/// Every Faugus game Universe can launch and whether it is already in the library, for the import picker.
pub fn candidates() -> crate::Result<Vec<crate::lutris::Candidate>> {
    let path = games_json();
    if !path.is_file() {
        return Err(crate::Error::NotFound(path.to_string_lossy().into_owned()));
    }
    let entries = read_games(&path)?;
    let defaults = read_defaults();
    let dirs = compatibility_dirs();
    let mut out = Vec::new();
    for v in &entries {
        let Some(imp) = convert(v, &defaults, &dirs) else { continue };
        out.push(crate::lutris::Candidate { id: imp.game.id.clone(), title: imp.game.title.clone(), in_library: imp.game.toml_path().exists() });
    }
    out.sort_by_key(|a| a.title.to_lowercase());
    Ok(out)
}

pub fn import(config: &Config, apply: bool) -> crate::Result<Report> {
    import_with(config, apply, None, crate::lutris::ImportOptions::default())
}

pub fn import_with(config: &Config, apply: bool, ids: Option<&[String]>, opts: crate::lutris::ImportOptions) -> crate::Result<Report> {
    let path = games_json();
    if !path.is_file() {
        return Err(crate::Error::NotFound(path.to_string_lossy().into_owned()));
    }
    let entries = read_games(&path)?;
    let defaults = read_defaults();
    let dirs = compatibility_dirs();
    let mut report = Report { applied: apply, ..Default::default() };
    for v in &entries {
        let Some(mut imp) = convert(v, &defaults, &dirs) else { continue };
        if ids.is_some_and(|list| !list.is_empty() && !list.contains(&imp.game.id)) {
            continue;
        }
        if !opts.launch {
            crate::lutris::strip_launch(&mut imp.game.launch);
        }
        let toml_path = imp.game.toml_path();
        let mut is_new = !toml_path.exists();
        let mut game = imp.game.clone();
        let mut updated_config = false;
        if !is_new {
            match Game::load(&toml_path) {
                Ok(existing) => {
                    if opts.launch && takes_over(&existing, &imp.game) {
                        let before = existing.clone();
                        let mut adopted = existing;
                        adopt(&mut adopted, &imp.game);
                        if adopted != before {
                            game = adopted;
                            updated_config = true;
                        } else {
                            game = before;
                        }
                    } else {
                        game = existing;
                    }
                }
                Err(_) => is_new = true,
            }
        }
        if is_new {
            report.imported.push(game.id.clone());
            if !apply {
                continue;
            }
            game.save()?;
            if opts.artwork {
                import_art(&game, &imp);
            }
        } else if updated_config {
            report.imported.push(game.id.clone());
            report.updated.push(game.id.clone());
            if !apply {
                continue;
            }
            game.save()?;
        } else {
            report.skipped.push(game.id.clone());
            if !apply {
                continue;
            }
        }
        crate::recording::import_existing(&game, &config.recordings_root())?;
        let sessions = sessions::read(&game.sessions_path())?;
        if opts.playtime && !sessions.iter().any(|s| s.source == "import-faugus") && imp.playtime_s > 0 {
            let covered: u64 = sessions.iter().filter(|s| s.source == "import-recording").map(|s| s.duration_s).sum();
            let remainder = imp.playtime_s.saturating_sub(covered);
            sessions::append(
                &game.sessions_path(),
                &Session {
                    session: "faugus".into(),
                    game: game.id.clone(),
                    started_at: String::new(),
                    ended_at: imp.last_played.clone(),
                    duration_s: remainder,
                    source: "import-faugus".into(),
                    ..Default::default()
                },
            )?;
            report.hours_imported.insert(game.id.clone(), (remainder as f64 / 36.0).round() / 100.0);
            if !is_new && !report.updated.contains(&game.id) {
                report.updated.push(game.id.clone());
            }
        }
    }
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn compat(dirs: &[&str]) -> (tempfile::TempDir, Vec<PathBuf>) {
        let d = tempfile::tempdir().unwrap();
        for name in dirs {
            std::fs::create_dir_all(d.path().join(name)).unwrap();
        }
        let dirs = vec![d.path().to_path_buf()];
        (d, dirs)
    }

    #[test]
    fn convert_keeps_faugus_launch_settings() {
        let (root, dirs) = compat(&["GE-Proton11-10-x86_64", "banners"]);
        let exe = root.path().join("Game/Game.exe");
        std::fs::create_dir_all(exe.parent().unwrap()).unwrap();
        std::fs::write(&exe, "").unwrap();
        let v = json!({
            "gameid": "game", "title": "Game", "path": exe, "prefix": root.path().join("Faugus/game"),
            "launch_arguments": "PROTON_ENABLE_WAYLAND=0\nWINEDLLOVERRIDES=\"d3d11.dll=n,b;amd_ags_x64.dll=n,b\"\nmako-launch\ntaskset -c 0-7",
            "game_arguments": "gamescope -w 1600 -h 900 -W 1920 -H 1080 -f --backend wayland --force-grab-cursor -- %command% ENABLE_VKBASALT=1 MAKO_PROFILE=\"4x FG\"",
            "mangohud": true, "gamemode": true, "sdl_enabled": true, "wayland": true, "wow64": true,
            "runner": "GE-Proton11-10-x86_64", "pre_launch": "echo before", "post_launch": "echo after",
            "playtime": 7200, "last_played": "2026-12-27T20:36:53.991689", "hidden": true,
            "gog_app": "", "steam_app": "12345", "gpu": "0000:03:00.0",
            "lossless_enabled": true, "lossless_multiplier": 2,
        });
        let imp = convert(&v, &Defaults::default(), &dirs).expect("a configured game");
        let g = imp.game;
        assert_eq!((g.id.as_str(), g.title.as_str(), g.platform.as_str(), g.hidden), ("game", "Game", "windows", true));
        assert_eq!(g.launch.runner, "proton");
        assert_eq!(g.launch.proton, dirs[0].join("GE-Proton11-10-x86_64").to_string_lossy());
        assert!(g.launch.prefix.ends_with("Faugus/game"));
        assert_eq!(g.launch.wayland, Some(false), "PROTON_ENABLE_WAYLAND=0 in launch arguments wins over wayland=true");
        assert_eq!(g.launch.mangohud, Some(true));
        assert_eq!(g.launch.dll_overrides, BTreeMap::from([("d3d11".to_string(), "n,b".to_string()), ("amd_ags_x64".to_string(), "n,b".to_string())]));
        assert_eq!(g.launch.vkbasalt, Some(true), "ENABLE_VKBASALT becomes the launch check");
        assert!(!g.launch.env.contains_key("ENABLE_VKBASALT"), "the raw variable is not kept");
        assert_eq!(g.launch.mako, Some(true));
        assert_eq!(g.launch.mako_profile, "4x FG");
        assert!(!g.launch.env.contains_key("MAKO_PROFILE"));
        assert!(!g.launch.wrapper.contains("mako-launch"), "mako-launch becomes the Mako check, not a wrapper: {}", g.launch.wrapper);
        assert_eq!(g.launch.env["UMU_CONTAINER_NSENTER"], "1", "Faugus's Proton launcher service setting is kept");
        assert_eq!(g.launch.env["PROTON_PREFER_SDL"], "1");
        assert_eq!(g.launch.env["PROTON_USE_WOW64"], "1");
        assert!(!g.launch.env.contains_key("PROTON_ENABLE_WAYLAND"), "the switch moved to launch.wayland");
        assert!(g.launch.wrapper.contains("taskset -c 0-7") && g.launch.wrapper.contains("gamemoderun"), "{}", g.launch.wrapper);
        assert_eq!(g.launch.pre_command, "echo before");
        assert_eq!(g.launch.post_command, "echo after");
        assert_eq!(g.launch.gamescope, Some(true));
        assert_eq!(g.launch.gamescope_resolution, "1600x900");
        let extra = shell_words::split(&g.launch.gamescope_args).unwrap();
        assert!(extra.contains(&"-W".to_string()) && extra.contains(&"1920".to_string()));
        assert!(extra.contains(&"--backend".to_string()) && extra.contains(&"wayland".to_string()));
        assert!(extra.contains(&"--force-grab-cursor".to_string()));
        assert!(g.launch.args.is_empty());
        assert_eq!(g.metadata.steam_appid, 12345);
        assert_eq!(g.source.kind, "manual");
        assert_eq!(g.source.dir, exe.parent().unwrap().to_string_lossy());
        assert_eq!(imp.playtime_s, 7200);
        assert!(imp.last_played.contains("T20:36:53"));
        assert_eq!(g.extra["faugus"]["gameid"].as_str(), Some("game"));
        assert_eq!(g.extra["faugus"]["gpu"].as_str(), Some("0000:03:00.0"));
        assert_eq!(g.extra["faugus"]["lossless_enabled"].as_bool(), Some(true));
        let text = toml::to_string_pretty(&g).unwrap();
        assert!(text.contains("[faugus]"));
    }

    #[test]
    fn a_linux_native_runs_as_linux_and_a_default_takes_the_config_defaults() {
        let (root, dirs) = compat(&["DW-Proton Latest"]);
        let exe = root.path().join("native");
        std::fs::write(&exe, "").unwrap();
        let native = json!({"gameid": "n", "title": "Native", "path": exe, "runner": "Linux-Native", "game_arguments": "-fullscreen", "mangohud": ""});
        let g = convert(&native, &Defaults::default(), &dirs).unwrap().game;
        assert_eq!((g.launch.runner.as_str(), g.platform.as_str(), g.launch.arch.as_str()), ("linux", "linux", ""));
        assert_eq!(g.launch.args, ["-fullscreen"]);
        assert_eq!(g.launch.mangohud, Some(false));
        assert!(g.launch.proton.is_empty() && g.launch.prefix.is_empty());

        let defaulted = json!({"gameid": "d", "title": "Defaulted", "path": exe, "runner": "Default"});
        let defaults = Defaults { prefix: root.path().join("Faugus").to_string_lossy().into(), runner: "DW-Proton Latest".into(), runtime: String::new() };
        let g = convert(&defaulted, &defaults, &dirs).unwrap().game;
        assert_eq!(g.launch.proton, dirs[0].join("DW-Proton Latest").to_string_lossy());
        assert!(g.launch.prefix.ends_with("Faugus/default"));
        assert_eq!(g.launch.runner, "proton");
    }

    #[test]
    fn a_steam_link_or_an_entry_without_a_program_is_not_imported() {
        let (root, dirs) = compat(&[]);
        let exe = root.path().join("x.exe");
        assert!(convert(&json!({"title": "Steam", "path": exe, "runner": "Steam"}), &Defaults::default(), &dirs).is_none());
        assert!(convert(&json!({"title": "", "path": exe, "runner": "Linux-Native"}), &Defaults::default(), &dirs).is_none());
        assert!(convert(&json!({"title": "No path", "path": "", "runner": "Linux-Native"}), &Defaults::default(), &dirs).is_none());
    }

    #[test]
    fn a_gog_manifest_beside_or_above_the_exe_makes_it_a_gog_game() {
        let (root, dirs) = compat(&[]);
        let game = root.path().join("GOG Games/Dishonored");
        let exe = game.join("Binaries/Win32/Dishonored.exe");
        std::fs::create_dir_all(exe.parent().unwrap()).unwrap();
        std::fs::write(&exe, "").unwrap();
        std::fs::write(game.join("goggame-1701063787.info"), r#"{"buildId":"5","gameId":"1701063787","rootGameId":"1701063787","name":"Dishonored"}"#).unwrap();
        let v = json!({"gameid": "dish", "title": "Dishonored", "path": exe, "prefix": root.path().join("Faugus/dish"), "runner": "Linux-Native", "gog_app": "1701063787"});
        let g = convert(&v, &Defaults::default(), &dirs).unwrap().game;
        assert_eq!((g.source.kind.as_str(), g.source.id.as_str(), g.source.build_id.as_str()), ("gog", "1701063787", "5"));
        assert_eq!(g.source.dir, game.to_string_lossy());
    }

    #[test]
    fn import_copies_games_hours_and_skips_existing_ones() {
        let env = crate::paths::test_env();
        let faugus = env.path().join("home/.local/share/faugus-launcher");
        std::fs::create_dir_all(&faugus).unwrap();
        let config_dir = env.path().join("home/.config/faugus-launcher");
        std::fs::create_dir_all(&config_dir).unwrap();
        std::fs::write(config_dir.join("config.json"), r#"{"default-prefix": "/tmp/Faugus", "default-runner": "Linux-Native"}"#).unwrap();
        let exe = env.path().join("games/Configured/configured.exe");
        std::fs::create_dir_all(exe.parent().unwrap()).unwrap();
        std::fs::write(&exe, "").unwrap();
        let games = json!([{
            "gameid": "configured", "title": "Configured", "path": exe, "prefix": env.path().join("Faugus/configured"),
            "runner": "Linux-Native", "game_arguments": "--windowed", "playtime": 5400, "last_played": "2026-12-27T20:36:53.991689"
        }]);
        std::fs::write(faugus.join("games.json"), serde_json::to_string(&games).unwrap()).unwrap();
        let config = Config::default();
        let dry = import(&config, false).unwrap();
        assert_eq!(dry.imported, ["configured"]);
        assert!(!crate::paths::game_dir("configured").join("game.toml").exists(), "a dry run writes nothing");
        assert_eq!(pending().unwrap(), ["Configured"]);
        let applied = import(&config, true).unwrap();
        assert_eq!((applied.imported.clone(), applied.hours_imported.get("configured").copied()), (vec!["configured".to_string()], Some(1.5)));
        let saved = Game::load(&crate::paths::game_dir("configured").join("game.toml")).unwrap();
        assert_eq!(saved.launch.args, ["--windowed"]);
        assert_eq!(saved.extra["faugus"]["gameid"].as_str(), Some("configured"));
        assert!(pending().unwrap().is_empty(), "already in the library");
        let again = import(&config, true).unwrap();
        assert!(again.imported.is_empty() && again.skipped == ["configured"] && again.updated.is_empty());
        let rows = sessions::read(&saved.sessions_path()).unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!((rows[0].source.as_str(), rows[0].duration_s), ("import-faugus", 5400));
    }

    #[test]
    fn an_existing_game_with_the_same_program_takes_the_faugus_launch_settings() {
        let env = crate::paths::test_env();
        let faugus = env.path().join("home/.local/share/faugus-launcher");
        std::fs::create_dir_all(&faugus).unwrap();
        let exe = env.path().join("games/Genshin/GenshinImpact.exe");
        std::fs::create_dir_all(exe.parent().unwrap()).unwrap();
        std::fs::write(&exe, "").unwrap();
        let games = json!([{
            "gameid": "genshin-impact", "title": "Genshin Impact", "path": exe,
            "prefix": env.path().join("Faugus/genshin-impact"), "runner": "Linux-Native",
            "game_arguments": "gamescope -w 1600 -h 900 -- %command% ENABLE_VKBASALT=1",
            "mangohud": true, "gamemode": true, "wayland": "", "playtime": 3600
        }]);
        std::fs::write(faugus.join("games.json"), serde_json::to_string(&games).unwrap()).unwrap();
        let mut existing = Game::new("Genshin Impact");
        existing.source.kind = "steam".into();
        existing.source.id = "2564690383".into();
        existing.source.dir = "/usr/bin".into();
        existing.launch.exe = exe.to_string_lossy().into();
        existing.launch.runner = "proton".into();
        existing.launch.args = vec!["--game".into(), "genshin-impact".into()];
        existing.launch.store = "steam".into();
        existing.launch.umu_id = "umu-2564690383".into();
        existing.extra.insert("launch_import".into(), toml::Value::Table(toml::Table::new()));
        existing.save().unwrap();
        let config = Config::default();
        let dry = import(&config, false).unwrap();
        assert_eq!((dry.imported.clone(), dry.updated.clone()), (vec!["genshin-impact".to_string()], vec!["genshin-impact".to_string()]));
        assert_eq!(Game::load(&existing.toml_path()).unwrap().launch.store, "steam", "a dry run leaves the file");
        let applied = import(&config, true).unwrap();
        assert_eq!((applied.imported.clone(), applied.updated.clone()), (vec!["genshin-impact".to_string()], vec!["genshin-impact".to_string()]));
        let saved = Game::load(&existing.toml_path()).unwrap();
        assert_eq!((saved.source.kind.as_str(), saved.source.id.as_str()), ("manual", ""));
        assert_eq!(saved.launch.store, "", "the Steam shortcut's store is gone");
        assert!(saved.launch.args.is_empty());
        assert_eq!(saved.launch.gamescope_resolution, "1600x900");
        assert_eq!(saved.launch.vkbasalt, Some(true));
        assert!(saved.launch.wrapper.contains("gamemoderun"));
        assert!(saved.extra.contains_key("faugus") && !saved.extra.contains_key("launch_import"));
        assert_eq!(sessions::read(&saved.sessions_path()).unwrap().len(), 1);
        let again = import(&config, true).unwrap();
        assert!(again.imported.is_empty() && again.updated.is_empty() && again.skipped == ["genshin-impact"]);
    }
}
