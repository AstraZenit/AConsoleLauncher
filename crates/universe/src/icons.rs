//! The game's own icon, ready for the square cover: the highest-resolution icon in its executable's icon
//! resources or in a `.ico` beside it, enlarged to the square slot's size when it comes smaller.

use std::collections::BTreeMap;
use std::io::Cursor;
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};

use image::RgbaImage;

use crate::game::Game;

const RT_ICON: u32 = 3;
const RT_GROUP_ICON: u32 = 14;
const SUBDIR: u32 = 0x8000_0000;
const MAX_ICON: u32 = 16 * 1024 * 1024;
const MAX_GROUP: u32 = 64 * 1024;
const MAX_ICO_FILES: usize = 200;
const SQUARE_SIDE: u32 = 512;

type Result<T> = std::result::Result<T, crate::Error>;

/// The game's icon as RGBA: the largest icon the executable embeds or a `.ico` file near it holds, else the
/// icon its source (Faugus) saved; smaller icons are upscaled to the square slot's 512 pixels.
pub fn game_icon(game: &Game) -> Result<RgbaImage> {
    let mut best: Option<RgbaImage> = None;
    let exe = game.exe_path();
    if exe.is_file() {
        for ico in exe_icon_groups(&exe) {
            if let Some(img) = decode_ico(&ico) {
                keep_best(&mut best, img);
            }
        }
    }
    for path in ico_files(game) {
        if let Ok(bytes) = std::fs::read(&path) {
            if let Some(img) = decode_ico(&bytes) {
                keep_best(&mut best, img);
            }
        }
    }
    if best.is_none() {
        if let Some(path) = parked_icon(game) {
            if let Some(img) = image::ImageReader::open(path).ok().and_then(|r| r.with_guessed_format().ok()).and_then(|r| r.decode().ok()) {
                keep_best(&mut best, img.to_rgba8());
            }
        }
    }
    let img = best.ok_or_else(|| crate::Error::NotFound(format!("{}: no .ico icon found", game.title)))?;
    Ok(square_ready(img))
}

fn keep_best(best: &mut Option<RgbaImage>, img: RgbaImage) {
    let better = best
        .as_ref()
        .is_none_or(|b| (u64::from(img.width()) * u64::from(img.height()), img.width()) > (u64::from(b.width()) * u64::from(b.height()), b.width()));
    if better {
        *best = Some(img);
    }
}

fn square_ready(img: RgbaImage) -> RgbaImage {
    let (w, h) = img.dimensions();
    if w < SQUARE_SIDE || h < SQUARE_SIDE {
        image::imageops::resize(&img, SQUARE_SIDE, SQUARE_SIDE, image::imageops::FilterType::Lanczos3)
    } else {
        img
    }
}

fn parked_icon(game: &Game) -> Option<PathBuf> {
    let path = game.extra.get("faugus")?.get("icon")?.as_str()?.trim();
    (!path.is_empty()).then(|| crate::paths::expand(path)).filter(|p| p.is_file())
}

/// The `.ico` files in the program's folder and the game's folder (and one level below them), preferring the
/// names that go with the program; scanning stops at `MAX_ICO_FILES`.
fn ico_files(game: &Game) -> Vec<PathBuf> {
    let mut roots: Vec<PathBuf> = Vec::new();
    if let Some(dir) = game.exe_path().parent().filter(|p| p.is_dir()) {
        roots.push(dir.to_path_buf());
    }
    if !game.source.dir.is_empty() {
        let dir = crate::paths::expand(&game.source.dir);
        if dir.is_dir() && !roots.iter().any(|r| r == &dir) {
            roots.push(dir);
        }
    }
    let exe_stem = game.exe_path().file_stem().map(|s| s.to_string_lossy().to_ascii_lowercase()).unwrap_or_default();
    let mut files = Vec::new();
    let mut seen = std::collections::BTreeSet::new();
    for root in roots {
        collect_icos(&root, 0, &mut files, &mut seen);
        if files.len() >= MAX_ICO_FILES {
            break;
        }
    }
    files.sort_by_key(|p| {
        let stem = p.file_stem().map(|s| s.to_string_lossy().to_ascii_lowercase()).unwrap_or_default();
        (!exe_stem.is_empty() && stem == exe_stem, p.to_string_lossy().to_ascii_lowercase())
    });
    files
}

fn collect_icos(dir: &Path, depth: u8, out: &mut Vec<PathBuf>, seen: &mut std::collections::BTreeSet<PathBuf>) {
    if out.len() >= MAX_ICO_FILES {
        return;
    }
    let Ok(rd) = std::fs::read_dir(dir) else { return };
    let mut entries: Vec<_> = rd.flatten().collect();
    entries.sort_by_key(|e| e.file_name());
    // Files of this folder before subfolders, so a shallow icon is not pushed past the cap by a tree.
    let (mut files, dirs): (Vec<_>, Vec<_>) = entries.into_iter().partition(|e| e.path().is_file());
    files.extend(dirs);
    for entry in files {
        if out.len() >= MAX_ICO_FILES {
            return;
        }
        let path = entry.path();
        let Ok(meta) = std::fs::symlink_metadata(&path) else { continue };
        if meta.is_file() && path.extension().and_then(|s| s.to_str()).is_some_and(|e| e.eq_ignore_ascii_case("ico")) {
            if seen.insert(path.clone()) {
                out.push(path);
            }
        } else if meta.is_dir() && depth == 0 {
            collect_icos(&path, depth + 1, out, seen);
        }
    }
}

pub(crate) fn decode_ico(bytes: &[u8]) -> Option<RgbaImage> {
    let decoder = image::codecs::ico::IcoDecoder::new(Cursor::new(bytes)).ok()?;
    let img = image::DynamicImage::from_decoder(decoder).ok()?;
    Some(img.to_rgba8())
}

fn u16_at(b: &[u8], at: usize) -> Option<u16> {
    Some(u16::from_le_bytes(b.get(at..at + 2)?.try_into().ok()?))
}

fn u32_at(b: &[u8], at: usize) -> Option<u32> {
    Some(u32::from_le_bytes(b.get(at..at + 4)?.try_into().ok()?))
}

struct Reader {
    file: std::fs::File,
    len: u64,
}

impl Reader {
    fn open(path: &Path) -> Option<Self> {
        let file = std::fs::File::open(path).ok()?;
        let len = file.metadata().ok()?.len();
        Some(Reader { file, len })
    }

    fn at(&self, offset: u64, n: u64) -> Option<Vec<u8>> {
        if offset.checked_add(n)? > self.len {
            return None;
        }
        let mut b = vec![0; n as usize];
        self.file.read_exact_at(&mut b, offset).ok()?;
        Some(b)
    }
}

/// Every `RT_GROUP_ICON` resource of a PE executable rebuilt as a `.ico` file: its group directory with each
/// referenced `RT_ICON` blob, so the decoder can pick the best one and unpack both PNG and DIB entries.
fn exe_icon_groups(path: &Path) -> Vec<Vec<u8>> {
    let Some(r) = Reader::open(path) else { return vec![] };
    let Some(dos) = r.at(0, 64) else { return vec![] };
    if &dos[..2] != b"MZ" {
        return vec![];
    }
    let Some(pe) = u32_at(&dos, 0x3c).map(u64::from) else { return vec![] };
    let Some(coff) = r.at(pe, 24) else { return vec![] };
    if &coff[..4] != b"PE\0\0" {
        return vec![];
    }
    let (Some(sections), Some(opt_size)) = (u16_at(&coff, 6).map(u64::from), u16_at(&coff, 20).map(u64::from)) else { return vec![] };
    let Some(opt) = r.at(pe + 24, opt_size) else { return vec![] };
    let dirs = if u16_at(&opt, 0) == Some(0x20b) { 112 } else { 96 };
    let Some(rsrc_rva) = u32_at(&opt, dirs + 16).filter(|&rva| rva != 0) else { return vec![] };
    let Some(table) = r.at(pe + 24 + opt_size, sections.min(96) * 40) else { return vec![] };
    let offset_of = |rva: u32| -> Option<u64> {
        table.as_chunks::<40>().0.iter().find_map(|s| {
            let (vaddr, size, raw) = (u32_at(s, 12)?, u32_at(s, 16)?, u32_at(s, 20)?);
            (vaddr <= rva && rva - vaddr < size).then(|| u64::from(raw) + u64::from(rva - vaddr))
        })
    };
    let Some(base) = offset_of(rsrc_rva) else { return vec![] };
    let entries = |dir: u32| -> Vec<(u32, u32)> {
        let Some(head) = r.at(base + u64::from(dir), 16) else { return vec![] };
        let (Some(named), Some(ids)) = (u16_at(&head, 12), u16_at(&head, 14)) else { return vec![] };
        let count = (named as usize + ids as usize).min(4096);
        let Some(list) = r.at(base + u64::from(dir) + 16, (count * 8) as u64) else { return vec![] };
        list.as_chunks::<8>()
            .0
            .iter()
            .filter_map(|e| {
                let name = u32_at(e, 0)?;
                let offset = u32_at(e, 4)?;
                (name & SUBDIR == 0).then_some((name, offset))
            })
            .collect()
    };
    let leaf_bytes = |dir: u32, cap: u32| -> Option<Vec<u8>> {
        let leaf = entries(dir & !SUBDIR).into_iter().find(|(_, o)| o & SUBDIR == 0)?.1;
        let head = r.at(base + u64::from(leaf), 16)?;
        let (rva, size) = (u32_at(&head, 0)?, u32_at(&head, 4)?);
        r.at(offset_of(rva)?, u64::from(size.min(cap)))
    };

    let mut icons: BTreeMap<u32, Vec<u8>> = BTreeMap::new();
    if let Some((_, type_dir)) = entries(0).into_iter().find(|(id, off)| *id == RT_ICON && off & SUBDIR != 0) {
        for (icon_id, off) in entries(type_dir & !SUBDIR) {
            if off & SUBDIR == 0 {
                continue;
            }
            if let Some(blob) = leaf_bytes(off, MAX_ICON) {
                icons.entry(icon_id).or_insert(blob);
            }
        }
    }
    let mut groups = Vec::new();
    let Some((_, group_type)) = entries(0).into_iter().find(|(id, off)| *id == RT_GROUP_ICON && off & SUBDIR != 0) else { return vec![] };
    for (_, off) in entries(group_type & !SUBDIR) {
        if off & SUBDIR == 0 {
            continue;
        }
        let Some(group) = leaf_bytes(off, MAX_GROUP) else { continue };
        if let Some(ico) = build_ico(&group, &icons) {
            groups.push(ico);
        }
    }
    groups
}

/// A `GRPICONDIR` with its `RT_ICON` blobs as a `.ico` file: each group entry's 2-byte icon id is replaced by
/// the blob's offset in the file.
fn build_ico(group: &[u8], icons: &BTreeMap<u32, Vec<u8>>) -> Option<Vec<u8>> {
    if u16_at(group, 0) != Some(0) || u16_at(group, 2) != Some(1) {
        return None;
    }
    let count = usize::from(u16_at(group, 4)?);
    let mut parts: Vec<([u8; 8], &[u8])> = Vec::new();
    for i in 0..count {
        let at = 6 + i.checked_mul(14)?;
        let icon_id = u32::from(u16_at(group, at + 12)?);
        let Some(blob) = icons.get(&icon_id) else { continue };
        let mut header = [0u8; 8];
        header.copy_from_slice(&group[at..at + 8]);
        parts.push((header, blob));
    }
    if parts.is_empty() {
        return None;
    }
    let mut ico = Vec::new();
    ico.extend_from_slice(&0u16.to_le_bytes());
    ico.extend_from_slice(&1u16.to_le_bytes());
    ico.extend_from_slice(&(parts.len() as u16).to_le_bytes());
    let mut offset = 6u32 + 16 * parts.len() as u32;
    for (header, blob) in &parts {
        ico.extend_from_slice(header);
        ico.extend_from_slice(&(blob.len() as u32).to_le_bytes());
        ico.extend_from_slice(&offset.to_le_bytes());
        offset = offset.checked_add(blob.len() as u32)?;
    }
    for (_, blob) in parts {
        ico.extend_from_slice(blob);
    }
    Some(ico)
}

#[cfg(test)]
mod tests {
    use super::*;
    use image::{ImageFormat, Rgba};

    fn png(side: u32, color: [u8; 4]) -> Vec<u8> {
        let img = image::RgbaImage::from_pixel(side, side, Rgba(color));
        let mut bytes = Cursor::new(Vec::new());
        image::DynamicImage::ImageRgba8(img).write_to(&mut bytes, ImageFormat::Png).unwrap();
        bytes.into_inner()
    }

    fn ico(entries: &[(u32, u32, Vec<u8>)]) -> Vec<u8> {
        let mut out = Vec::new();
        out.extend_from_slice(&0u16.to_le_bytes());
        out.extend_from_slice(&1u16.to_le_bytes());
        out.extend_from_slice(&(entries.len() as u16).to_le_bytes());
        let mut offset = 6 + 16 * entries.len() as u32;
        for (side, bpp, data) in entries {
            let side = if *side == 256 { 0 } else { *side as u8 };
            out.push(side);
            out.push(side);
            out.push(0);
            out.push(0);
            out.extend_from_slice(&1u16.to_le_bytes());
            out.extend_from_slice(&(*bpp as u16).to_le_bytes());
            out.extend_from_slice(&(data.len() as u32).to_le_bytes());
            out.extend_from_slice(&offset.to_le_bytes());
            offset += data.len() as u32;
        }
        for (_, _, data) in entries {
            out.extend_from_slice(data);
        }
        out
    }

    fn put16(b: &mut Vec<u8>, v: u16) {
        b.extend_from_slice(&v.to_le_bytes());
    }

    fn put32(b: &mut Vec<u8>, v: u32) {
        b.extend_from_slice(&v.to_le_bytes());
    }

    /// A minimal PE32+ executable whose `.rsrc` holds one `RT_ICON` (PNG) and its `RT_GROUP_ICON`.
    fn pe_with_icon(path: &Path, side: u32) {
        let icon = png(side, [10, 20, 30, 255]);
        let mut group = Vec::new();
        put16(&mut group, 0);
        put16(&mut group, 1);
        put16(&mut group, 1);
        group.extend_from_slice(&[side as u8, side as u8, 0, 0]);
        put16(&mut group, 1);
        put16(&mut group, 32);
        put32(&mut group, icon.len() as u32);
        put16(&mut group, 1);

        // Resource section layout: root dir (one type per child), type dirs, name dirs, lang dirs, data entries, blobs.
        let mut rsrc = vec![0u8; 0x200];
        let mut at = 0x200u32;
        const RSRC_RVA: u32 = 0x1000;
        let rva = |off: u32| RSRC_RVA + off;
        // root: RT_ICON (3) -> dir 0x18, RT_GROUP_ICON (14) -> dir 0x40
        let write_dir = |b: &mut Vec<u8>, off: u32, ids: &[(u32, u32)]| {
            let o = off as usize;
            b[o + 12..o + 14].copy_from_slice(&0u16.to_le_bytes());
            b[o + 14..o + 16].copy_from_slice(&(ids.len() as u16).to_le_bytes());
            for (i, (id, sub)) in ids.iter().enumerate() {
                let e = o + 16 + i * 8;
                b[e..e + 4].copy_from_slice(&id.to_le_bytes());
                b[e + 4..e + 8].copy_from_slice(&sub.to_le_bytes());
            }
        };
        write_dir(&mut rsrc, 0, &[(RT_ICON, SUBDIR | 0x18), (RT_GROUP_ICON, SUBDIR | 0x40)]);
        write_dir(&mut rsrc, 0x18, &[(1, SUBDIR | 0x50)]);
        write_dir(&mut rsrc, 0x40, &[(1, SUBDIR | 0x80)]);
        write_dir(&mut rsrc, 0x50, &[(0x409, 0xb0)]);
        write_dir(&mut rsrc, 0x80, &[(0x409, 0xd0)]);
        let icon_at = at;
        rsrc.extend_from_slice(&icon);
        at += icon.len() as u32;
        let group_at = at;
        rsrc.extend_from_slice(&group);
        at += group.len() as u32;
        let data = |b: &mut Vec<u8>, off: usize, rva: u32, size: u32| {
            b[off..off + 4].copy_from_slice(&rva.to_le_bytes());
            b[off + 4..off + 8].copy_from_slice(&size.to_le_bytes());
        };
        data(&mut rsrc, 0xb0, rva(icon_at), icon.len() as u32);
        data(&mut rsrc, 0xd0, rva(group_at), group.len() as u32);
        rsrc.truncate(at as usize);

        let mut exe = vec![0u8; 0x200];
        exe[..2].copy_from_slice(b"MZ");
        exe[0x3c..0x40].copy_from_slice(&0x40u32.to_le_bytes());
        exe[0x40..0x44].copy_from_slice(b"PE\0\0");
        let coff = 0x44;
        exe[coff + 2..coff + 4].copy_from_slice(&1u16.to_le_bytes());
        let opt_size = 112 + 16 * 8;
        exe[coff + 16..coff + 18].copy_from_slice(&(opt_size as u16).to_le_bytes());
        let opt = coff + 20;
        exe[opt..opt + 2].copy_from_slice(&0x20bu16.to_le_bytes());
        exe[opt + 112 + 16..opt + 112 + 20].copy_from_slice(&RSRC_RVA.to_le_bytes());
        exe[opt + 112 + 20..opt + 112 + 24].copy_from_slice(&(rsrc.len() as u32).to_le_bytes());
        let section = opt + opt_size;
        exe[section..section + 5].copy_from_slice(b".rsrc");
        exe[section + 8..section + 12].copy_from_slice(&(rsrc.len() as u32).to_le_bytes());
        exe[section + 12..section + 16].copy_from_slice(&RSRC_RVA.to_le_bytes());
        exe[section + 16..section + 20].copy_from_slice(&(rsrc.len() as u32).to_le_bytes());
        exe[section + 20..section + 24].copy_from_slice(&0x200u32.to_le_bytes());
        exe.extend_from_slice(&rsrc);
        std::fs::write(path, exe).unwrap();
    }

    #[test]
    fn an_ico_file_yields_its_largest_picture() {
        let bytes = ico(&[(16, 32, png(16, [1, 2, 3, 255])), (128, 32, png(128, [9, 8, 7, 255]))]);
        let img = decode_ico(&bytes).unwrap();
        assert_eq!((img.width(), img.height()), (128, 128));
        assert_eq!(img.get_pixel(0, 0).0, [9, 8, 7, 255]);
    }

    #[test]
    fn a_programs_embedded_icon_is_read_and_enlarged_for_the_square_slot() {
        let env = crate::paths::test_env();
        let exe = env.path().join("Game/Game.exe");
        std::fs::create_dir_all(exe.parent().unwrap()).unwrap();
        pe_with_icon(&exe, 256);
        let mut game = Game::new("Game");
        game.launch.exe = exe.to_string_lossy().into();
        let img = game_icon(&game).unwrap();
        assert_eq!((img.width(), img.height()), (512, 512), "the 256px icon becomes the square slot's 512");
        assert_eq!(img.get_pixel(0, 0).0, [10, 20, 30, 255]);
    }

    #[test]
    fn an_ico_beside_the_program_wins_over_a_smaller_embedded_icon() {
        let env = crate::paths::test_env();
        let exe = env.path().join("Game/Game.exe");
        std::fs::create_dir_all(exe.parent().unwrap()).unwrap();
        pe_with_icon(&exe, 64);
        let big = ico(&[(256, 32, png(256, [4, 5, 6, 255]))]);
        std::fs::write(exe.parent().unwrap().join("Game.ico"), big).unwrap();
        let mut game = Game::new("Game");
        game.launch.exe = exe.to_string_lossy().into();
        let img = game_icon(&game).unwrap();
        assert_eq!((img.width(), img.height()), (512, 512));
        assert_eq!(img.get_pixel(0, 0).0, [4, 5, 6, 255]);
    }
}
