#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');
const { frontmatterYamlErrors, parseFrontmatter } = require(path.join(__dirname, 'lib', 'skill-lint.js'));

const ROOT = path.resolve(__dirname, '..');

const MODEL_STARTS = new Set(['spec', 'plan', 'build', 'review']);
const USER_ONLY = new Set(['next', 'setup-workflow']);
const STAGES = [...MODEL_STARTS, ...USER_ONLY].sort();

const COPIED_TREES = ['.claude/commands', '.gemini/commands', 'commands'];
const COPIED_SKILL_PREFIX = path.join('.agents', 'skills');

function filesUnder(relDir) {
  const dir = path.join(ROOT, relDir);
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { recursive: true })
    .filter(entry => fs.statSync(path.join(dir, entry)).isFile())
    .map(entry => path.join(relDir, entry).split(path.sep).join('/'));
}

function copiedFiles() {
  const copies = COPIED_TREES.flatMap(filesUnder);
  const agentSkills = path.join(ROOT, COPIED_SKILL_PREFIX);
  if (fs.existsSync(agentSkills)) {
    for (const dir of fs.readdirSync(agentSkills).filter(name => name.startsWith('source-command-'))) {
      copies.push(...filesUnder(path.join(COPIED_SKILL_PREFIX, dir)));
    }
  }
  return copies;
}

function stageProblems(stage) {
  const rel = `skills/cmd-${stage}/SKILL.md`;
  const file = path.join(ROOT, rel);
  if (!fs.existsSync(file)) return [`no stage skill at ${rel}`];
  const content = fs.readFileSync(file, 'utf8');
  const yamlErrors = frontmatterYamlErrors(content);
  if (yamlErrors.length) return yamlErrors.map(message => `${rel}: ${message}`);
  const fm = parseFrontmatter(content) ?? {};
  const problems = [];
  if (fm.name !== stage) problems.push(`${rel}: name is '${fm.name}', not '${stage}', so Claude Code would not offer /agent-skills:${stage}`);
  if (!fm.description) problems.push(`${rel}: no description`);
  const modelOff = String(fm['disable-model-invocation']) === 'true';
  if (MODEL_STARTS.has(stage) && modelOff) problems.push(`${rel}: sets disable-model-invocation, so the Skill tool cannot start /agent-skills:${stage}`);
  if (USER_ONLY.has(stage) && !modelOff) problems.push(`${rel}: needs disable-model-invocation: true, so only a person starts /agent-skills:${stage}`);
  if (String(fm['user-invocable']) === 'false') problems.push(`${rel}: sets user-invocable: false, so a person cannot type /agent-skills:${stage}`);
  return problems;
}

function manifestProblems() {
  const file = path.join(ROOT, '.claude-plugin', 'plugin.json');
  if (!fs.existsSync(file)) return [];
  const manifest = JSON.parse(fs.readFileSync(file, 'utf8'));
  return Object.hasOwn(manifest, 'commands')
    ? ['.claude-plugin/plugin.json: sets "commands", but the stages live in skills/cmd-<stage>/SKILL.md']
    : [];
}

function main() {
  const problems = [];

  console.log('Checking that no copied command tree exists...');
  for (const copy of copiedFiles()) problems.push(`${copy}: a copied command file; the stage lives in skills/cmd-<stage>/SKILL.md`);

  console.log('Checking the stage skills...');
  for (const stage of STAGES) {
    const found = stageProblems(stage);
    console.log(`  ${found.length ? '✗' : '✓'}  ${stage}`);
    problems.push(...found);
  }

  const skillsDir = path.join(ROOT, 'skills');
  const stray = fs.existsSync(skillsDir)
    ? fs.readdirSync(skillsDir).filter(dir => dir.startsWith('cmd-') && !STAGES.includes(dir.slice(4)))
    : [];
  for (const dir of stray) problems.push(`skills/${dir}: not a stage this validator knows; add it to STAGES`);

  problems.push(...manifestProblems());

  for (const problem of problems) console.log(`  ✗  ${problem}`);
  const status = problems.length ? 'FAILED' : 'PASSED';
  console.log(`\n${STAGES.length} stages checked — ${problems.length} error(s) — ${status}`);
  if (problems.length) process.exit(1);
}

main();
