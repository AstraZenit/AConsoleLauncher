// Universe OpenCode plugin.
//
// Replaces the Claude Code hooks:
// - after write/edit/patch, format the touched file (tools/fmt --files);
// - before a session goes idle, lint only the sections its changes touch;
// - worktrees live under .opencode/worktrees and seed .dev from the main checkout.
//
// One plain file in .opencode/plugins/ cannot resolve @opencode/plugin, so
// only Node builtins are imported.
import { execFile } from 'node:child_process';
import { access, chmod, copyFile, link, mkdir, readdir, readFile, stat, unlink, utimes, writeFile } from 'node:fs/promises';
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path';

const FORMAT_TIMEOUT = 120_000;
const LINT_TIMEOUT = 300_000;

function run(command, args, options = {}) {
    return new Promise((done) => {
        execFile(
            command,
            args,
            {
                cwd: options.cwd,
                env: options.env,
                signal: options.signal,
                timeout: options.timeout,
                maxBuffer: 32 * 1024 * 1024,
            },
            (error, stdout, stderr) => {
                done({
                    ok: !error,
                    missing: error?.code === 'ENOENT',
                    stdout: stdout ?? '',
                    stderr: stderr ?? '',
                    error,
                });
            },
        );
    });
}

// `nix develop` carries the formatters and linters; a machine without nix
// skips the hook instead of failing every edit.
async function dev(cwd, args, timeout) {
    const result = await run('nix', ['develop', '--quiet', '--command', ...args], { cwd, timeout });
    if (result.missing) return { skipped: true, ok: true, output: '' };
    return { skipped: false, ok: result.ok, output: `${result.stderr}${result.stdout}`.trim() };
}

async function git(cwd, args) {
    const result = await run('git', ['-C', cwd, ...args]);
    return result.ok ? result.stdout.trim() : null;
}

async function gitRoot(cwd) {
    return git(cwd, ['rev-parse', '--show-toplevel']);
}

async function exists(path) {
    try {
        await access(path);
        return true;
    } catch {
        return false;
    }
}

async function isFile(path) {
    try {
        return (await stat(path)).isFile();
    } catch {
        return false;
    }
}

async function isDirectory(path) {
    try {
        return (await stat(path)).isDirectory();
    } catch {
        return false;
    }
}

function appendResultText(event, text) {
    const content = event.result?.content;
    let next;
    if (typeof content === 'string') next = `${content}\n\n${text}`;
    else if (Array.isArray(content)) next = [...content, { type: 'text', text }];
    else next = [{ type: 'text', text }];
    event.result = { ...event.result, content: next };
}

function touchedPaths(event) {
    const input = event.input ?? {};
    if (event.tool === 'write' || event.tool === 'edit') {
        return typeof input.path === 'string' ? [input.path] : [];
    }
    if (event.tool === 'patch' && typeof input.patchText === 'string') {
        const paths = [];
        for (const match of input.patchText.matchAll(/^\*\*\* (?:Add|Update|Move to) File: (.+)$/gm)) {
            paths.push(match[1].trim());
        }
        return paths;
    }
    return [];
}

async function formatTouched(event, directory) {
    if (event.status !== 'completed') return;
    const errors = [];
    const seen = new Set();
    for (const raw of touchedPaths(event)) {
        const path = isAbsolute(raw) ? raw : resolve(directory, raw);
        if (seen.has(path) || !(await isFile(path))) continue;
        seen.add(path);
        const root = await gitRoot(dirname(path));
        if (!root) continue;
        const rel = relative(root, path);
        if (!rel || rel.startsWith('..') || isAbsolute(rel)) continue;
        const posixRel = rel.split(sep).join('/');
        const ignored = await run('git', ['-C', root, 'check-ignore', '-q', posixRel]);
        if (ignored.ok) continue;
        const result = await dev(root, ['tools/fmt', '--files', posixRel], FORMAT_TIMEOUT);
        if (result.skipped || result.ok) continue;
        errors.push(`format hook (${posixRel}):\n${result.output}`);
    }
    if (errors.length > 0) appendResultText(event, errors.join('\n\n'));
}

function lintSections(changed) {
    const matches = (pattern) => changed.some((file) => pattern.test(file));
    const sections = [];
    if (matches(/^(crates\/|Cargo\.(toml|lock)$|rustfmt\.toml$|clippy\.toml$)/)) sections.push('rust');
    if (matches(/(\.pyi?$|^(conftest\.py|pyproject\.toml)$|^(modules|sources)\/[^/]+\/bin\/|^tools\/)/)) sections.push('python');
    if (matches(/(\.(pyi?|qml|[mc]?js|ts|json|nix)$|^(extension|site|\.opencode)\/|^(tools\/fmt|biome\.json|opencode\.json)$)/)) sections.push('fmt');
    if (matches(/(\.([mc]?js|ts|json)$|^(extension|site|\.opencode)\/|^biome\.json$)/)) sections.push('js');
    if (matches(/^(tools\/|\.githooks\/)/)) sections.push('shell');
    if (matches(/^\.github\//)) sections.push('actions');
    return sections;
}

async function treeObject(root) {
    const gitDir = await git(root, ['rev-parse', '--absolute-git-dir']);
    if (!gitDir) return null;
    const index = join(gitDir, `opencode-check-index-${process.pid}-${Date.now()}-${Math.random().toString(16).slice(2)}`);
    const env = { ...process.env, GIT_INDEX_FILE: index };
    try {
        const added = await run('git', ['-C', root, 'add', '-A', '.'], { env });
        if (!added.ok) return null;
        const written = await run('git', ['-C', root, 'write-tree'], { env });
        return written.ok ? written.stdout.trim() : null;
    } finally {
        await unlink(index).catch(() => {});
    }
}

const reportedFailures = new Map();
const checking = new Set();

async function checkIdle(ctx, event) {
    if (event.background?.length > 0) return;
    const sessionID = event.sessionID;
    if (checking.has(sessionID)) return;
    checking.add(sessionID);
    try {
        let directory = ctx.location.directory;
        try {
            const session = await ctx.session.get({ sessionID });
            directory = session?.location?.directory ?? directory;
        } catch {}
        const root = await gitRoot(directory);
        if (!root) return;

        const base =
            (await git(root, ['merge-base', 'HEAD', 'main', 'origin/main'])) ??
            (await git(root, ['merge-base', 'HEAD', 'main'])) ??
            (await git(root, ['rev-parse', 'HEAD']));
        if (!base) return;

        const changed = new Set();
        const diff = await run('git', ['-C', root, 'diff', '--name-only', base]);
        for (const line of diff.stdout.split('\n')) if (line) changed.add(line);
        const status = await run('git', ['-C', root, 'status', '--porcelain', '--untracked-files=all']);
        for (const line of status.stdout.split('\n')) if (line.length > 3) changed.add(line.slice(3));
        if (changed.size === 0) return;

        const tree = await treeObject(root);
        const gitDir = await git(root, ['rev-parse', '--absolute-git-dir']);
        const stamp = gitDir ? join(gitDir, 'opencode-check-ok') : null;
        if (tree && stamp) {
            const previous = await readFile(stamp, 'utf8').catch(() => '');
            if (previous.trim() === tree) {
                reportedFailures.delete(sessionID);
                return;
            }
        }

        const sections = lintSections([...changed]);
        if (sections.length === 0) {
            if (tree && stamp) await writeFile(stamp, `${tree}\n`).catch(() => {});
            reportedFailures.delete(sessionID);
            return;
        }

        const result = await dev(root, ['tools/lint', ...sections], LINT_TIMEOUT);
        if (result.skipped) return;
        if (result.ok) {
            if (tree && stamp) await writeFile(stamp, `${tree}\n`).catch(() => {});
            reportedFailures.delete(sessionID);
            return;
        }
        if (tree && reportedFailures.get(sessionID) === tree) return;
        if (tree) reportedFailures.set(sessionID, tree);
        const lines = result.output.split('\n');
        const tail = lines.slice(-80).join('\n');
        const text = `checks failed (tools/lint ${sections.join(' ')}):\n${tail}`;
        await ctx.session.synthetic({ sessionID, text, description: 'lint check' });
    } catch (error) {
        console.error('[universe] idle check failed:', error);
    } finally {
        checking.delete(sessionID);
    }
}

async function mainCheckout(sourceDirectory) {
    const common = await git(sourceDirectory, ['rev-parse', '--path-format=absolute', '--git-common-dir']);
    if (!common) throw new Error(`not a git checkout: ${sourceDirectory}`);
    return dirname(common);
}

function isBlob(rel) {
    const parts = rel.split('/');
    const name = parts[parts.length - 1];
    if (name.startsWith('.')) return false;
    if (parts[0] === 'journal') return parts.length >= 2;
    if (parts[0] === 'data' && parts[1] === 'games' && parts.length >= 4) {
        return parts[3] === 'journal' || parts[3] === 'media' || parts[3] === 'screenshots';
    }
    return false;
}

async function copyPreserve(source, dest) {
    await copyFile(source, dest);
    const info = await stat(source);
    await chmod(dest, info.mode).catch(() => {});
    await utimes(dest, info.atime, info.mtime).catch(() => {});
}

async function walkFiles(dir, callback) {
    const entries = await readdir(dir, { withFileTypes: true });
    for (const entry of entries) {
        const path = join(dir, entry.name);
        if (entry.isDirectory()) await walkFiles(path, callback);
        else if (entry.isFile()) await callback(path);
    }
}

async function seedDev(main, worktree) {
    const source = join(main, '.dev');
    if (!(await isDirectory(source))) return;
    for (const top of ['data', 'journal', 'state', 'cache']) {
        const topSource = join(source, top);
        if (!(await isDirectory(topSource))) continue;
        await walkFiles(topSource, async (file) => {
            const rel = [top, ...relative(topSource, file).split(sep)].join('/');
            const dest = join(worktree, '.dev', top, ...relative(topSource, file).split(sep));
            await mkdir(dirname(dest), { recursive: true });
            if (isBlob(rel)) {
                await unlink(dest).catch(() => {});
                try {
                    await link(file, dest);
                } catch {
                    await copyPreserve(file, dest);
                }
            } else {
                await copyPreserve(file, dest);
            }
        });
    }
}

const worktreeStrategy = {
    id: 'universe',
    async create(input) {
        const main = await mainCheckout(input.sourceDirectory);
        const name = basename(input.directory || 'worktree');
        const dir = join(main, '.opencode', 'worktrees', name);
        if (await exists(join(dir, '.git'))) return { directory: dir };
        await mkdir(dirname(dir), { recursive: true });
        const added = await run('git', ['-C', main, 'worktree', 'add', '-b', `worktree-${name}`, dir, input.branch || 'HEAD']);
        if (!added.ok) throw new Error(`${added.stderr}${added.stdout}`.trim() || `git worktree add failed for ${dir}`);
        await seedDev(main, dir);
        return { directory: dir };
    },
    async remove(input) {
        const dir = input.directory;
        if (!(await exists(dir))) return;
        const main = await mainCheckout(dir);
        // Removal is always forced, as the Claude hook did; keep the branch
        // name first so it can be deleted once the worktree is gone.
        const branch = await git(dir, ['rev-parse', '--abbrev-ref', 'HEAD']);
        const removed = await run('git', ['-C', main, 'worktree', 'remove', '--force', dir]);
        if (!removed.ok && (await exists(dir))) throw new Error(`${removed.stderr}${removed.stdout}`.trim() || `git worktree remove failed for ${dir}`);
        if (branch && branch !== 'HEAD' && branch !== 'main' && branch !== 'master') {
            await run('git', ['-C', main, 'branch', '-D', branch]);
        }
    },
    async list(sourceDirectory) {
        const main = await mainCheckout(sourceDirectory);
        const entries = [{ directory: main, type: 'root' }];
        const base = join(main, '.opencode', 'worktrees');
        if (!(await isDirectory(base))) return entries;
        for (const entry of await readdir(base, { withFileTypes: true })) {
            if (!entry.isDirectory()) continue;
            const dir = join(base, entry.name);
            if (await exists(join(dir, '.git'))) entries.push({ directory: dir, type: 'worktree' });
        }
        return entries;
    },
};

export default {
    id: 'universe',

    async setup(ctx) {
        await ctx.tool.hook('execute.after', async (event) => {
            if (event.tool !== 'write' && event.tool !== 'edit' && event.tool !== 'patch') return;
            try {
                await formatTouched(event, ctx.location.directory);
            } catch (error) {
                console.error('[universe] format hook failed:', error);
            }
        });
        await ctx.session.hook('experimental.idle', (event) => checkIdle(ctx, event));
        await ctx.worktree.transform((editor) => {
            editor.add(worktreeStrategy);
        });
    },
};
