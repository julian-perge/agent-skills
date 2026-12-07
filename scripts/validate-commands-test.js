#!/usr/bin/env node

'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { afterEach, test } = require('node:test');

const VALIDATOR = path.join(__dirname, 'validate-commands.js');
const SKILL_LINT = path.join(__dirname, 'lib', 'skill-lint.js');
const MODEL_STARTS = ['spec', 'plan', 'build', 'review'];
const USER_ONLY = ['next', 'setup-workflow'];
const sandboxes = [];

function writeFile(root, relativePath, content) {
  const file = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, content);
}

function writeStage(root, stage, keys) {
  writeFile(
    root,
    path.join('skills', `cmd-${stage}`, 'SKILL.md'),
    ['---', ...keys, '---', '', `# ${stage}`, ''].join('\n'),
  );
}

function stageKeys(stage) {
  return [
    `name: cmd-${stage}`,
    `description: Runs ${stage}. Use when the user types /agent-skills:cmd-${stage}.`,
    ...(USER_ONLY.includes(stage) ? ['disable-model-invocation: true'] : []),
  ];
}

function makeSandbox() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'agent-skills-validate-commands-test-'));
  fs.mkdirSync(path.join(root, 'scripts', 'lib'), { recursive: true });
  fs.copyFileSync(VALIDATOR, path.join(root, 'scripts', 'validate-commands.js'));
  fs.copyFileSync(SKILL_LINT, path.join(root, 'scripts', 'lib', 'skill-lint.js'));
  for (const stage of [...MODEL_STARTS, ...USER_ONLY]) writeStage(root, stage, stageKeys(stage));
  writeFile(root, path.join('.claude-plugin', 'plugin.json'), JSON.stringify({ name: 'agent-skills', skills: './skills' }));
  sandboxes.push(root);
  return root;
}

function run(root) {
  return spawnSync(process.execPath, [path.join(root, 'scripts', 'validate-commands.js')], {
    cwd: root,
    encoding: 'utf8',
  });
}

function assertFails(root, pattern) {
  const result = run(root);
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stdout, pattern);
}

afterEach(() => {
  for (const root of sandboxes.splice(0)) {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('six stage skills with the right names and flags pass', () => {
  const result = run(makeSandbox());
  assert.equal(result.status, 0, result.stdout + result.stderr);
  assert.match(result.stdout, /6 stages checked — 0 error\(s\) — PASSED/);
});

for (const tree of ['.claude/commands/build.md', '.gemini/commands/build.toml', 'commands/build.toml', '.agents/skills/source-command-build/SKILL.md']) {
  test(`a copied command file at ${tree} fails`, () => {
    const root = makeSandbox();
    writeFile(root, tree, 'description = "Build"\n');
    assertFails(root, new RegExp(`${tree.replace(/\./g, '\\.')}: a copied command file`));
  });
}

test('an unrelated skill under .agents/skills passes', () => {
  const root = makeSandbox();
  writeFile(root, '.agents/skills/my-own/SKILL.md', '---\nname: my-own\n---\n');
  assert.equal(run(root).status, 0);
});

test('a missing stage skill fails', () => {
  const root = makeSandbox();
  fs.rmSync(path.join(root, 'skills', 'cmd-review'), { recursive: true });
  assertFails(root, /no stage skill at skills\/cmd-review\/SKILL\.md/);
});

test('a stage whose name is not its folder fails', () => {
  const root = makeSandbox();
  writeStage(root, 'plan', ['name: plan', 'description: Plans. Use when asked.']);
  assertFails(root, /name is 'plan', not 'cmd-plan'/);
});

for (const stage of MODEL_STARTS) {
  test(`${stage} with disable-model-invocation fails`, () => {
    const root = makeSandbox();
    writeStage(root, stage, [...stageKeys(stage), 'disable-model-invocation: true']);
    assertFails(root, new RegExp(`cmd-${stage}/SKILL\\.md: sets disable-model-invocation`));
  });
}

for (const stage of USER_ONLY) {
  test(`${stage} without disable-model-invocation fails`, () => {
    const root = makeSandbox();
    writeStage(root, stage, stageKeys(stage).filter(key => !key.startsWith('disable-model-invocation')));
    assertFails(root, new RegExp(`cmd-${stage}/SKILL\\.md: needs disable-model-invocation: true`));
  });
}

test('user-invocable: false fails, because a person could not type the stage', () => {
  const root = makeSandbox();
  writeStage(root, 'next', [...stageKeys('next'), 'user-invocable: false']);
  assertFails(root, /sets user-invocable: false/);
});

test('a stage skill with invalid YAML frontmatter fails', () => {
  const root = makeSandbox();
  writeStage(root, 'spec', ['name: cmd-spec', 'description: Spec: write one. Use when asked.']);
  assertFails(root, /skills\/cmd-spec\/SKILL\.md: /);
});

test('an unknown cmd- directory fails', () => {
  const root = makeSandbox();
  writeStage(root, 'ship', stageKeys('ship'));
  assertFails(root, /skills\/cmd-ship: not a stage this validator knows/);
});

test('a plugin manifest that still sets commands fails', () => {
  const root = makeSandbox();
  writeFile(root, path.join('.claude-plugin', 'plugin.json'), JSON.stringify({ name: 'agent-skills', commands: ['./.claude/commands'] }));
  assertFails(root, /plugin\.json: sets "commands"/);
});
