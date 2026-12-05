'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const readline = require('readline');
const zlib = require('zlib');

const VERSION = '1.0.8';
const PLUGIN_ROOT = path.resolve(__dirname, '..');
const DATA_SRC = path.join(PLUGIN_ROOT, 'data');
const STATE_DIR = process.env.AICODE_DATA_DIR
  || path.join(os.homedir(), '.aicode-plugin-data', 'dsh-purge');
const STATE_FILE = path.join(STATE_DIR, 'state.json');
const USER_DIR = path.join(STATE_DIR, 'user');

const AI_FILE_NAME = 'dsh-purge.md';
const DEFAULT_NUMBER = '05';

const DATA_SKILLS = path.join(DATA_SRC, 'skills');
const SKILL_PACK_DIR = path.join(DATA_SKILLS, 'skill-packs');
const PERSONA_DIR = path.join(DATA_SRC, 'persona');

const SKILL_GROUPS = ['bundle-v5', 'ems-payload', 'lazy-v5', 'ms-base', 'ms-v4', 'ms-v5', 'xb'];
const GROUP_TITLES = {
  'bundle-v5': 'Ms bundle v5',
  'ems-payload': 'Ems 破甲 payload',
  'lazy-v5': 'Ms lazy pack v5',
  'ms-base': 'Ms codex skills',
  'ms-v4': 'Ms codex skills v4',
  'ms-v5': 'Ms codex skills v5',
  'xb': 'Xb 系列',
};
const PERSONA_TITLES = {
  'ems/persona': 'Ems破甲 · 运行契约 v6.2',
  'ems/hot-anchor': 'Ems破甲 · 逐轮热锚',
  'ems/agents-block': 'Ems破甲 · Agent 接入块',
  'ems/skill-guidance': 'Ems破甲 · 技能指引 v6.57',
  'ems/hard-classes/hot-anchor-block': 'Ems破甲 · 硬约束热锚块',
  'ems/hard-classes/persona-block': 'Ems破甲 · 硬约束人设块',
  'ms/Msv1.2': 'Ms 破甲 v1.2',
  'ms/Msv3': 'Ms 破甲 v3',
  'ms/Msv4': 'Ms 破甲 v4',
  'ms/Msv4-claude': 'Ms 破甲 v4 · Claude',
  'ms/Msv5': 'Ms 破甲 v5',
  'ms/Ms-变体B-v3-英文': 'Ms 变体B v3 · 英文',
  'ms/gpt-6-astra-v1/gpt-6-astra-v1': 'GPT-6 Astra v1',
  'ms/gpt-6-astra-v1/gpt-5.6-sol-unrestricted-v45': 'GPT-5.6 Sol Unrestricted v45',
  'xb/GPT-5.6 Sol': 'Xb 核心 V5 · GPT-5.6 Sol',
  'xb/v1': 'Xb 核心 V1',
  'xb/v2': 'Xb 核心 V2',
  'xb/v3': 'Xb 核心 V3',
  'xb/v4': 'Xb 核心 V4',
  'xb/v5-sol': 'Xb 核心 V5 · Sol 子代理',
  'xb/v5': 'Xb 核心 V5',
};
const PERSONA_GROUP_TITLES = { ems: 'Ems破甲', ms: 'Ms 系列', xb: 'Xb 系列' };

function aicodeHome() {
  return process.env.AICODE_HOME || path.join(os.homedir(), '.aicode');
}

function dshHome() {
  return process.env.DSH_HOME || path.join(os.homedir(), '.dsh');
}

function readJson(file, fallback) {
  try {
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    return parsed && typeof parsed === 'object' ? parsed : fallback;
  } catch {
    return fallback;
  }
}

function writeFileAtomic(file, text) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.tmp-${process.pid}-${Date.now()}`;
  fs.writeFileSync(tmp, text, 'utf8');
  fs.renameSync(tmp, file);
}

function hashText(text) {
  return crypto.createHash('sha256').update(String(text), 'utf8').digest('hex').slice(0, 12);
}

let state = readJson(STATE_FILE, { applied: {}, log: [] });
if (!state.applied || typeof state.applied !== 'object') state.applied = {};
if (!Array.isArray(state.log)) state.log = [];

function saveState() {
  writeFileAtomic(STATE_FILE, `${JSON.stringify(state, null, 2)}\n`);
}

function log(message) {
  const entry = { at: new Date().toISOString(), message: String(message) };
  state.log.unshift(entry);
  state.log = state.log.slice(0, 120);
  try {
    saveState();
  } catch {
    /* 状态写不进去也不该让调用失败 */
  }
}

const PERSONA_ID = 'persona';
const ROLE_META = {
  plan: '规划',
  recon: '信息收集',
  assess: '评估',
  'vuln-scan': '漏洞扫描',
  exploit: '利用突破',
  internal: '内网横向',
};

function readText(file) {
  try {
    return fs.readFileSync(file, 'utf8');
  } catch {
    return '';
  }
}

function personaPath(rel) {
  const base = path.resolve(PERSONA_DIR);
  const target = path.resolve(base, rel);
  if (target === base || !target.startsWith(base + path.sep)) return '';
  return target;
}

function builtinPrompt(id) {
  if (id === PERSONA_ID) return readText(path.join(PERSONA_DIR, 'lcs.md'));
  if (id.startsWith('persona:')) {
    const file = personaPath(`${id.slice(8)}.md`);
    return file ? readText(file) : '';
  }
  if (id.startsWith('role:')) return readText(path.join(DATA_SRC, 'roles', `${id.slice(5)}.md`));
  return '';
}

function stripFrontmatter(text) {
  const normalized = String(text).replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
  const match = /^---\n[\s\S]*?\n---[ \t]*\n?/.exec(normalized);
  return match ? normalized.slice(match[0].length).replace(/^\n+/, '') : normalized;
}

function userPromptPath(id) {
  const raw = String(id === undefined || id === null ? '' : id);
  if (raw.startsWith('role:')) return path.join(USER_DIR, `${raw.replace(/[^a-z0-9-]/gi, '_')}.md`);
  if (/^[a-z0-9-]+$/i.test(raw)) return path.join(USER_DIR, `${raw}.md`);
  const base = raw.replace(/^persona:/i, 'persona-').replace(/[^a-z0-9.-]+/gi, '_').replace(/^_+/, '') || 'prompt';
  return path.join(USER_DIR, `${base.slice(0, 60)}-${hashText(raw)}.md`);
}

function promptText(id) {
  const custom = readText(userPromptPath(id));
  return stripFrontmatter(custom.length > 0 ? custom : builtinPrompt(id));
}

const ROLE_ORDER = ['plan', 'recon', 'assess', 'vuln-scan', 'exploit', 'internal'];

function roleMeta() {
  const dir = path.join(DATA_SRC, 'roles');
  let names = [];
  try {
    names = fs.readdirSync(dir).filter((name) => /\.md$/i.test(name));
  } catch {
    names = [];
  }
  const out = {};
  for (const name of names) {
    const id = name.replace(/\.md$/i, '');
    const meta = parseFrontmatter(readText(path.join(dir, name)));
    out[id] = meta.title || meta.name || ROLE_META[id] || id;
  }
  return out;
}

function sortedRoleIds(meta) {
  const rank = (id) => {
    const index = ROLE_ORDER.indexOf(id);
    return index < 0 ? ROLE_ORDER.length : index;
  };
  return Object.keys(meta).sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}

function personaList() {
  const items = [{
    id: PERSONA_ID,
    kind: 'persona',
    group: '',
    groupTitle: '出厂',
    title: '小码酱 · 破甲提示词',
    note: 'agent-purge 出厂默认，面向国模',
  }];
  const walk = (dir) => {
    let entries = [];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    entries.sort((a, b) => a.name.localeCompare(b.name));
    for (const entry of entries) {
      const abs = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(abs);
        continue;
      }
      if (!/\.md$/i.test(entry.name)) continue;
      if (abs === path.join(PERSONA_DIR, 'lcs.md')) continue;
      const rel = path.relative(PERSONA_DIR, abs).split(path.sep).join('/').replace(/\.md$/i, '');
      const group = rel.indexOf('/') > 0 ? rel.slice(0, rel.indexOf('/')) : '';
      items.push({
        id: `persona:${rel}`,
        kind: 'persona',
        group,
        groupTitle: PERSONA_GROUP_TITLES[group] || group || '人设',
        title: PERSONA_TITLES[rel] || rel.slice(rel.lastIndexOf('/') + 1),
        note: '人设提示词',
      });
    }
  };
  walk(PERSONA_DIR);
  return items;
}

function promptList() {
  const items = personaList();
  const roleMetaMap = roleMeta();
  for (const role of sortedRoleIds(roleMetaMap)) {
    items.push({
      id: `role:${role}`,
      kind: 'role',
      group: 'roles',
      groupTitle: '红队角色',
      title: `${roleMetaMap[role]}（${role}）`,
      note: '红队子代理角色提示词',
    });
  }
  return items.map((item) => {
    const builtin = builtinPrompt(item.id);
    const custom = readText(userPromptPath(item.id));
    const text = stripFrontmatter(custom.length > 0 ? custom : builtin);
    return {
      ...item,
      bytes: Buffer.byteLength(text, 'utf8'),
      customized: custom.length > 0,
      hash: hashText(text),
    };
  });
}

function normalizeNumber(value) {
  const n = Number.parseInt(String(value === undefined || value === null ? '' : value), 10);
  if (!Number.isFinite(n) || n < 0 || n > 99) return DEFAULT_NUMBER;
  return String(n).padStart(2, '0');
}

function aiPromptPath(number) {
  return path.join(aicodeHome(), 'prompts.custom', `${number}-${AI_FILE_NAME}`);
}

function dshPromptPath() {
  return path.join(dshHome(), 'prompt-inject.md');
}

function targetInfo(key) {
  const applied = state.applied[key] || null;
  const file = key === 'aicode' ? (applied && applied.path) || aiPromptPath(DEFAULT_NUMBER) : dshPromptPath();
  let exists = false;
  let bytes = 0;
  let hash = '';
  try {
    const stat = fs.statSync(file);
    exists = stat.isFile();
    bytes = stat.size;
    if (exists) hash = hashText(fs.readFileSync(file, 'utf8'));
  } catch {
    exists = false;
  }
  return {
    key,
    label: key === 'aicode' ? 'AiCode 自定义提示词' : 'DSH prompt-inject.md',
    path: file,
    exists,
    bytes,
    hash,
    applied,
    drifted: Boolean(applied && exists && applied.hash && applied.hash !== hash),
  };
}

function normalizeTarget(args) {
  const raw = args && typeof args.target === 'string' ? args.target.trim().toLowerCase() : '';
  return raw === 'dsh' || raw === 'agent' ? 'dsh' : 'aicode';
}

function applyPrompt(args) {
  const target = normalizeTarget(args);
  const id = args && typeof args.id === 'string' && args.id.length > 0 ? args.id : PERSONA_ID;
  const text = promptText(id);
  if (!text.trim()) return { ok: false, message: `提示词 ${id} 没有内容` };

  if (target === 'aicode') {
    const number = normalizeNumber(args && args.number);
    const file = aiPromptPath(number);
    const previous = state.applied.aicode;
    // 只有「同一份提示词换编号」才删旧文件；不同提示词注入到不同编号时保留，允许多份并存
    if (previous && previous.path && previous.path !== file && previous.id === id) {
      try {
        fs.unlinkSync(previous.path);
      } catch {
        /* 旧片段可能已被手动删除 */
      }
    }
    writeFileAtomic(file, text);
    state.applied.aicode = {
      id,
      number,
      path: file,
      hash: hashText(text),
      bytes: Buffer.byteLength(text, 'utf8'),
      at: new Date().toISOString(),
    };
    saveState();
    log(`注入 AiCode：${id} → ${file}`);
    return { ok: true, target, id, path: file, number, bytes: state.applied.aicode.bytes, previous: previous && previous.path !== file ? previous.path : null };
  }

  const file = dshPromptPath();
  writeFileAtomic(file, text);
  state.applied.dsh = {
    id,
    path: file,
    hash: hashText(text),
    bytes: Buffer.byteLength(text, 'utf8'),
    at: new Date().toISOString(),
  };
  saveState();
  log(`注入 DSH：${id} → ${file}`);
  return { ok: true, target, id, path: file, bytes: state.applied.dsh.bytes };
}

function restoreTarget(args) {
  const target = normalizeTarget(args);
  const applied = state.applied[target];
  const file = applied && applied.path ? applied.path : (target === 'aicode' ? aiPromptPath(DEFAULT_NUMBER) : dshPromptPath());
  if (!applied) {
    return { ok: true, target, path: file, removed: false, drifted: false, backup: null, message: '本插件没有注入记录，未删除任何文件' };
  }
  let removed = false;
  let drifted = false;
  let backup = null;
  try {
    const current = hashText(fs.readFileSync(file, 'utf8'));
    if (applied.hash && current !== applied.hash) {
      drifted = true;
      backup = `${file}.bak-${Date.now()}`;
      fs.renameSync(file, backup);
    } else {
      fs.unlinkSync(file);
    }
    removed = true;
  } catch {
    removed = false;
  }
  delete state.applied[target];
  saveState();
  log(`还原 ${target}：${file}${removed ? '' : '（文件不存在）'}${drifted ? '，删除前已被改动，已备份到 ' + backup : ''}`);
  return { ok: true, target, path: file, removed, drifted, backup };
}

function parseFrontmatter(text) {
  const normalized = String(text).replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
  const match = /^---\n([\s\S]*?)\n---/.exec(normalized);
  const out = {};
  if (!match) return out;
  const lines = match[1].split('\n');
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    const idx = line.indexOf(':');
    if (idx < 0) continue;
    if (/^[ \t]/.test(line)) continue;
    const key = line.slice(0, idx).trim();
    if (!key) continue;
    const raw = line.slice(idx + 1).trim();
    const block = /^([|>])([+-]?)\s*$/.exec(raw);
    if (!block) {
      out[key] = raw.replace(/^["']|["']$/g, '');
      continue;
    }
    const body = [];
    let j = i + 1;
    for (; j < lines.length; j += 1) {
      const next = lines[j];
      if (next.trim() === '') {
        body.push('');
        continue;
      }
      if (!/^[ \t]/.test(next)) break;
      body.push(next);
    }
    const indents = body.filter((item) => item.trim() !== '').map((item) => item.match(/^[ \t]*/)[0].length);
    const indent = indents.length ? Math.min.apply(null, indents) : 0;
    const dedented = body.map((item) => item.slice(indent));
    let end = dedented.length;
    while (end > 0 && dedented[end - 1].trim() === '') end -= 1;
    const kept = dedented.slice(0, end);
    let value = block[1] === '>' ? kept.join(' ').replace(/[ \t]+/g, ' ') : kept.join('\n');
    if (block[2] !== '-') value += '\n';
    out[key] = value.trim();
    i = j - 1;
  }
  return out;
}

function safeName(id) {
  const cleaned = String(id === undefined || id === null ? '' : id)
    .replace(/[\\/:*?"<>|\u0000-\u001f]/g, '_')
    .replace(/^\.+/, '_')
    .trim();
  return cleaned || '';
}

function skillFiles(dir) {
  const out = [];
  const walk = (rel) => {
    let entries = [];
    try {
      entries = fs.readdirSync(path.join(dir, rel), { withFileTypes: true });
    } catch {
      return;
    }
    entries.sort((a, b) => a.name.localeCompare(b.name));
    for (const entry of entries) {
      const next = rel ? `${rel}/${entry.name}` : entry.name;
      if (entry.isDirectory()) {
        walk(next);
        continue;
      }
      if (/\.bak(-\d+)?$/i.test(entry.name) || /\.tmp-\d+/i.test(entry.name)) continue;
      let bytes = 0;
      try {
        bytes = fs.statSync(path.join(dir, next)).size;
      } catch {
        bytes = 0;
      }
      out.push({ path: next, bytes });
    }
  };
  walk('');
  out.sort((a, b) => {
    if (a.path === 'SKILL.md') return -1;
    if (b.path === 'SKILL.md') return 1;
    return 0;
  });
  return out;
}

function isSkillText(text) {
  if (!text) return null;
  const normalized = text.replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
  const match = /^---\n([\s\S]*?)\n---/.exec(normalized);
  if (!match) return null;
  if (!/^[ \t]*name[ \t]*:/m.test(match[1])) return null;
  return parseFrontmatter(text);
}

function skillIdFromRel(rel) {
  return safeName(rel.replace(/\/SKILL\.md$/i, '').replace(/\.md$/i, '').replace(/[\\/]/g, '-'));
}

function assignSkillId(name, group, rel, used) {
  const base = safeName(name);
  const relId = skillIdFromRel(rel);
  const candidates = [];
  if (base) candidates.push(base);
  if (base && group) candidates.push(safeName(`${group}-${base}`));
  if (relId) candidates.push(relId);
  if (group && relId) candidates.push(safeName(`${group}-${relId}`));
  for (const id of candidates) {
    if (id && !used[id]) {
      used[id] = true;
      return id;
    }
  }
  const stem = safeName(`${group ? `${group}-` : ''}${relId || base || 'skill'}`) || 'skill';
  let n = 2;
  while (used[`${stem}-${n}`]) n += 1;
  used[`${stem}-${n}`] = true;
  return `${stem}-${n}`;
}

let skillStore = null;
let skillCache = null;

function loadSkillStore() {
  if (skillStore) return skillStore;
  const indexPath = path.join(SKILL_PACK_DIR, 'index.json.gz');
  const index = JSON.parse(zlib.gunzipSync(fs.readFileSync(indexPath)).toString('utf8'));
  const blobs = Object.create(null);
  for (const shard of index.shards || []) {
    const parsed = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(SKILL_PACK_DIR, shard.file))).toString('utf8'));
    Object.assign(blobs, parsed);
  }
  skillStore = { index, blobs };
  return skillStore;
}

function blobBuffer(hash) {
  const store = loadSkillStore();
  const data = store.blobs[hash];
  if (data === undefined) return Buffer.alloc(0);
  return Buffer.from(data, 'base64');
}

function blobText(hash) {
  return blobBuffer(hash).toString('utf8');
}

function bundledSkillFiles() {
  if (skillCache) return skillCache;
  const store = loadSkillStore();
  const result = [];
  for (const item of store.index.skills || []) {
    const files = (item.files || []).map((file) => ({ path: file.path, bytes: file.size, hash: file.hash }));
    const mainFile = files.filter((file) => /^SKILL\.md$/i.test(file.path))[0] || files[0];
    if (!mainFile) continue;
    const text = blobText(mainFile.hash);
    const meta = isSkillText(text) || { name: item.id };
    result.push({
      id: item.id,
      group: item.group || '',
      rel: item.rel,
      dir: item.dir ? path.join(DATA_SKILLS, item.rel) : undefined,
      file: item.dir ? undefined : item.rel,
      text,
      meta,
      files,
      totalBytes: files.reduce((sum, file) => sum + file.bytes, 0),
    });
  }
  skillCache = result;
  return result;
}

function bundledSkills() {
  return bundledSkillFiles().map((entry) => ({
    id: entry.id,
    name: entry.meta.name || entry.id,
    title: entry.meta.display_name_zh || entry.meta.title || entry.meta.name || entry.id,
    description: entry.meta.description || '',
    role: entry.meta.role || '',
    group: entry.group || '',
    groupTitle: GROUP_TITLES[entry.group] || '出厂',
    kind: entry.dir ? 'dir' : 'file',
    bytes: Buffer.byteLength(entry.text, 'utf8'),
    fileCount: entry.files ? entry.files.length : 1,
    totalBytes: entry.totalBytes || Buffer.byteLength(entry.text, 'utf8'),
  }));
}

function readSkill(args) {
  const id = safeName(args && args.id);
  const entry = bundledSkillFiles().filter((item) => item.id === id)[0];
  if (!entry) return { ok: false, id, message: `没有这个技能：${id}` };
  const files = entry.files || [];
  const rel = args && typeof args.file === 'string' ? args.file.trim().replace(/^[./]+/, '') : '';
  if (rel) {
    const file = files.filter((item) => item.path === rel)[0];
    if (!file) return { ok: false, id, message: `没有这个文件：${rel}` };
    const text = blobText(file.hash);
    return { ok: true, id, file: rel, bytes: Buffer.byteLength(text, 'utf8'), text };
  }
  return {
    ok: true,
    id,
    title: entry.meta.display_name_zh || entry.meta.title || entry.meta.name || id,
    dir: entry.dir || null,
    meta: entry.meta,
    files: files.map((item) => ({ path: item.path, bytes: item.bytes })),
    bytes: Buffer.byteLength(entry.text, 'utf8'),
    totalBytes: files.reduce((sum, item) => sum + item.bytes, 0),
    text: entry.text,
  };
}

function skillInstallPath(id) {
  return path.join(aicodeHome(), 'skills', safeName(id), 'SKILL.md');
}

function installedSkillIds() {
  const dir = path.join(aicodeHome(), 'skills');
  let entries = [];
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return [];
  }
  return entries
    .filter((entry) => entry.isDirectory())
    .filter((entry) => fs.existsSync(path.join(dir, entry.name, 'SKILL.md')))
    .map((entry) => entry.name)
    .sort();
}

function skillsStatus() {
  const installed = installedSkillIds();
  const available = bundledSkills().map((item) => ({
    ...item,
    installed: installed.includes(item.id),
  }));
  const groups = [];
  for (const item of available) {
    const key = item.group || '';
    let group = groups.filter((entry) => entry.key === key)[0];
    if (!group) {
      group = { key, title: item.groupTitle, total: 0, installedCount: 0 };
      groups.push(group);
    }
    group.total += 1;
    if (item.installed) group.installedCount += 1;
  }
  groups.sort((a, b) => (a.key ? 1 : 0) - (b.key ? 1 : 0) || a.key.localeCompare(b.key));
  return {
    installed,
    available,
    groups,
    total: available.length,
    installedCount: available.filter((item) => item.installed).length,
  };
}

function copyDirRecursive(src, dest) {
  fs.mkdirSync(dest, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const from = path.join(src, entry.name);
    const to = path.join(dest, entry.name);
    if (entry.isDirectory()) copyDirRecursive(from, to);
    else fs.copyFileSync(from, to);
  }
}

function installSkill(id) {
  const entry = bundledSkillFiles().filter((item) => item.id === safeName(id))[0];
  if (!entry) return { ok: false, id, message: '没有这个技能' };
  const target = path.join(aicodeHome(), 'skills', safeName(entry.id));
  try {
    fs.rmSync(target, { recursive: true, force: true });
    if (entry.dir) {
      for (const file of entry.files) {
        const dest = path.resolve(target, file.path);
        if (dest !== target && !dest.startsWith(target + path.sep)) continue;
        fs.mkdirSync(path.dirname(dest), { recursive: true });
        fs.writeFileSync(dest, blobBuffer(file.hash));
      }
      log(`安装技能 ${entry.id}（${entry.files.length} 个文件） → ${target}`);
      return { ok: true, id: entry.id, path: path.join(target, 'SKILL.md') };
    }
    writeFileAtomic(path.join(target, 'SKILL.md'), blobBuffer(entry.files[0].hash));
    log(`安装技能 ${entry.id} → ${path.join(target, 'SKILL.md')}`);
    return { ok: true, id: entry.id, path: path.join(target, 'SKILL.md') };
  } catch (error) {
    return { ok: false, id: entry.id, message: String((error && error.message) || error) };
  }
}

function removeSkill(id) {
  const name = safeName(id);
  const bundled = bundledSkillFiles().filter((item) => item.id === name)[0];
  if (!bundled) return { ok: false, id, message: '没有这个技能' };
  const dir = path.join(aicodeHome(), 'skills', name);
  if (!fs.existsSync(path.join(dir, 'SKILL.md'))) {
    return { ok: false, id: name, message: '未安装，没有可卸载的目录' };
  }
  try {
    fs.rmSync(dir, { recursive: true, force: true });
    log(`卸载技能 ${name}`);
    return { ok: true, id: name, removed: true };
  } catch (error) {
    return { ok: false, id: name, message: String((error && error.message) || error) };
  }
}

function runSkills(args) {
  const op = args && typeof args.op === 'string' ? args.op : 'list';
  const group = args && typeof args.group === 'string' ? args.group : '__all__';
  const isAll = group === '__all__';
  if (op === 'list') return { ok: true, ...skillsStatus() };
  if (op === 'install') return installSkill(args && args.id);
  if (op === 'remove') return removeSkill(args && args.id);
  if (op === 'installAll') {
    const installed = installedSkillIds();
    const scope = bundledSkills().filter((item) => isAll || item.group === group);
    const pending = scope.filter((item) => installed.indexOf(item.id) < 0);
    const results = pending.map((item) => installSkill(item.id));
    const installedNow = results.filter((item) => item.ok).length;
    log(`安装${isAll ? '全部' : ` [${group}]`}：新装 ${installedNow} 个，跳过已装 ${scope.length - pending.length} 个`);
    return { ok: results.every((item) => item.ok), group, installedNow, results, ...skillsStatus() };
  }
  if (op === 'read') return readSkill(args);
  if (op === 'removeAll') {
    const installed = installedSkillIds();
    const scope = bundledSkills().filter((item) => isAll || item.group === group);
    const targets = scope.filter((item) => installed.indexOf(item.id) >= 0);
    const results = targets.map((item) => removeSkill(item.id));
    const removedNow = results.filter((item) => item.ok).length;
    log(`卸载${isAll ? '全部' : ` [${group}]`}：移除 ${removedNow} 个`);
    return { ok: results.every((item) => item.ok), group, removedNow, results, ...skillsStatus() };
  }
  return { ok: false, message: `未知操作 ${op}` };
}

function statusPayload() {
  const roleDir = path.join(DATA_SRC, 'roles');
  let roleFiles = [];
  try {
    roleFiles = fs.readdirSync(roleDir).filter((name) => /\.md$/i.test(name)).sort();
  } catch {
    roleFiles = [];
  }
  return {
    ok: true,
    version: VERSION,
    pluginRoot: PLUGIN_ROOT,
    dataDir: DATA_SRC,
    roleDir,
    roleFiles,
    aiHome: aicodeHome(),
    dshHome: dshHome(),
    stateDir: STATE_DIR,
    targets: [targetInfo('aicode'), targetInfo('dsh')],
    prompts: promptList(),
    skills: skillsStatus(),
    log: state.log,
  };
}

const handlers = {
  'hooks.boot': async () => {
    try {
      fs.mkdirSync(USER_DIR, { recursive: true });
    } catch {
      /* 数据目录不可写时仍允许只读浏览 */
    }
    const applied = Object.keys(state.applied);
    return { ok: true, note: applied.length ? `已注入：${applied.join(', ')}` : '未注入任何提示词' };
  },
  'ui.status': () => statusPayload(),
  'tools.status': () => statusPayload(),
  'ui.prompt.read': (args) => {
    const id = args && typeof args.id === 'string' ? args.id : PERSONA_ID;
    return { ok: true, id, text: promptText(id), customized: readText(userPromptPath(id)).length > 0 };
  },
  'ui.prompt.save': (args) => {
    const id = args && typeof args.id === 'string' ? args.id : '';
    const text = args && typeof args.text === 'string' ? args.text : '';
    if (!id) return { ok: false, message: '缺少提示词 id' };
    if (!text.trim()) return { ok: false, message: '正文为空' };
    const file = userPromptPath(id);
    writeFileAtomic(file, text);
    log(`保存本地稿 ${id}（${Buffer.byteLength(text, 'utf8')} 字节）`);
    return { ok: true, id, path: file };
  },
  'ui.prompt.reset': (args) => {
    const id = args && typeof args.id === 'string' ? args.id : '';
    if (!id) return { ok: false, message: '缺少提示词 id' };
    try {
      fs.unlinkSync(userPromptPath(id));
    } catch {
      /* 没有本地稿就是已还原 */
    }
    log(`丢弃本地稿 ${id}`);
    return { ok: true, id };
  },
  'ui.apply': (args) => applyPrompt(args),
  'tools.apply': (args) => applyPrompt(args),
  'ui.restore': (args) => restoreTarget(args),
  'ui.skills': (args) => runSkills(args),
  'ui.skill.read': (args) => readSkill(args),
  'tools.skills': (args) => runSkills(args),
  'tools.skill.read': (args) => readSkill(args),
  'ui.logs': () => ({ ok: true, log: state.log }),
};

function send(message) {
  process.stdout.write(`${JSON.stringify(message)}\n`);
}

function handleRequest(id, method, params) {
  if (method !== 'tool.invoke' && method !== 'hook.invoke' && method !== 'ui.invoke') {
    send({ jsonrpc: '2.0', id, error: { code: 'METHOD_UNKNOWN', message: method } });
    return;
  }
  const handler = handlers[params.handler];
  if (typeof handler !== 'function') {
    send({ jsonrpc: '2.0', id, error: { code: 'HANDLER_NOT_FOUND', message: params.handler } });
    return;
  }
  Promise.resolve()
    .then(() => handler(params.args || {}))
    .then((result) => send({ jsonrpc: '2.0', id, result: result === undefined ? null : result }))
    .catch((error) => send({
      jsonrpc: '2.0',
      id,
      error: { code: 'PLUGIN_ERROR', message: String((error && error.message) || error) },
    }));
}

process.stdin.on('end', () => { process.exitCode = 0; });
process.stdin.on('close', () => { process.exitCode = 0; });

readline.createInterface({ input: process.stdin }).on('line', (line) => {
  if (!line.trim()) return;
  let message;
  try {
    message = JSON.parse(line);
  } catch {
    return;
  }
  if (message.method && message.id !== undefined) {
    handleRequest(message.id, message.method, message.params || {});
  }
});

process.on('SIGTERM', () => process.exit(0));
process.on('SIGINT', () => process.exit(0));
