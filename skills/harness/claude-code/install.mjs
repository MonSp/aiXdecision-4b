// SPDX-License-Identifier: Apache-2.0
import { parseArgs } from "node:util";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, lstatSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const packageRoot = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const routes = JSON.parse(readFileSync(join(packageRoot, "harness/routes.json"), "utf8"));
const handoffEvent = "delivery.before_handoff";
const runtimeDirectory = ".claude/aixdecision";
const oldCommand = 'node "${CLAUDE_PROJECT_DIR}/.claude/aixdecision/runtime/harness/claude-code/hook.mjs"';
const command = 'node "${CLAUDE_PROJECT_DIR}/.claude/aixdecision/runtime-v2/harness/claude-code/hook.mjs"';
const stageFiles = ["harness/decision.mjs", "harness/routes.json", "harness/claude-code/hook.mjs",
  "harness/claude-code/evidence.mjs", "harness/claude-code/worktree.mjs", "harness/claude-code/receipts.mjs",
  "aix-completion-verification-claim/scripts/completion-gate.mjs"];
const previousSkillDocs = {
  "aix-code-navigation": [
    "08c60c48fb6cc937713150fb791a68091c973b6a911500f0dd78234abbdf8ff8",
    "2b342fc781d13bf6c6a44aa253c7583b213b05b898af3fc48ef056dbb5a5795a",
  ],
  "aix-code-predicate": [
    "729b86ce0f19dd8df3b24496cf0165621c5a7a62cefa78f254a9b5adb381714b",
    "597322235632a3b1e6b5fdbc714154fae4133a463e557efe63cdbb0d27cf03a9",
  ],
  "aix-completion-verification-claim": [
    "43ecaa553bcffd578618aa3ee5a03b533deb6c1911a1dd6396c495b727e79975",
    "835f8448537423c1aaee370426c2449a55bad1114f87ac8610425bbaab714477",
  ],
  "aix-current-output-retention": [
    "c415ac3463e48697073211742d43932e868ab9723930c01c92cf7e664755b0ce",
    "7fc1e0ad708cbbc8dfccc1be163dec4083257039d4e8d5bbdd2e002964983ee7",
  ],
  "aix-test-assertion-rule": [
    "c5609849f7fd9a992c49f6d864e76d62f00e677d6fc95a98440f9d77ce1828f1",
    "9b16f6ed90472855b551126cc6ede2f02427e8a6ef1e5c973a41d4ce7dabc259",
  ],
  "aix-tool-selection": [
    "cb44e0b05eb1251abe4b9d81f28d976b42887574fc8e4bef28bd17bbf0e4c9ac",
    "29fb13d2fc33656d6566215d9a0e325349aa230f1b524e23fb2630c8b2cf2d7c",
  ],
  "aixdecision-setup": [
    "56b4414d592724e6554385170d2073f9cd96bdcf0645f6131e9ea13c96e1497c",
    "bafbef5b16211e9776685a2d6da180ccb3fe2ed5e907a019f0524da0b75e2a39",
  ],
};
const previousDecisionScripts = {
  "aix-code-navigation": ["c8eee7be7735d14efcbcf639eb81590bbc88a278bf6db9b7674cba171ca77e5d", "ae457fda1afb72cd01f76ba7193305e3c1052a376f2aa650b1af1aa1735de167"],
  "aix-code-predicate": ["82b41dbc87ed6d637df349618e13d157fcdf6d5da6d08cb4d4fb151a71078e42", "319c8d46d26d0d5f839ef4a62c149fe1d63fce0abd8a6a42350ba9271c09dade"],
  "aix-completion-verification-claim": ["69a4a83712f45d308f193f1c54eacd9b3469768a66e9dacbdf88bbf8bcf28d53", "4cfd8dfaaa879879fe8d7a9c9ab68a068b1471ba1f4eb8600ec5e0155632b0d7"],
  "aix-current-output-retention": ["c193f82a07d058dc1b36dc0bf9fe49b6f8647e499d96ead332c248430e584ee8", "55f68959c4f9c0cc3c8965ae17539bafd80c73067903be6ce42f450b811947ff"],
  "aix-test-assertion-rule": ["c08b49d2c7c55f75727af13ddace1c9ce21d99bc365c7f68d74ba501153a1f66", "43210b883517712f7294e19ad5ca8c8f3b05126737afcb9e4615ccb4b945166a"],
  "aix-tool-selection": ["1a4cb2917540df6fc7d87996f84be47fba154e991766a9dd3798bda68fcb228b", "33baae3c75712f5e518a332ce9a3b2e2397212ade1c0390ec6ac521c1d9c8451"],
};

function jsonFile(path) {
  const parsed = JSON.parse(readFileSync(path, "utf8"));
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error(`Expected an object in ${path}`);
  }
  return parsed;
}

function pathInProject(project, file) {
  if (typeof file !== "string" || !file || isAbsolute(file)) throw new Error("Expected a relative project path");
  const rel = relative(project, resolve(project, file));
  if (!rel || isAbsolute(rel) || rel === ".." || rel.startsWith(".." + sep)) throw new Error("Path is outside the project");
  return rel;
}

function ensureProjectWrite(project, path) {
  let existing = path;
  while (!existsSync(existing)) existing = dirname(existing);
  const rel = relative(project, realpathSync(existing));
  if (isAbsolute(rel) || rel === ".." || rel.startsWith(".." + sep)) throw new Error(`Output path leaves the project: ${path}`);
  if (existsSync(path) && lstatSync(path).isSymbolicLink()) throw new Error(`Refusing to replace a symbolic link: ${path}`);
}

function loadBindings(project, file) {
  const config = jsonFile(file);
  if (!Array.isArray(config.bindings) || config.bindings.length === 0) throw new Error("Specify at least one binding");
  const seen = new Set();
  const exactName = tool => typeof tool === "string" && /^[A-Za-z][A-Za-z0-9_-]+$/.test(tool);
  const register = tool => {
    if (!exactName(tool)) throw new Error("Provide an exact Claude Code tool name");
    if (seen.has(tool)) throw new Error("Multiple roles assigned to the same tool: " + tool);
    seen.add(tool);
  };
  const bindings = config.bindings.map(row => {
    const { event, tool, verificationTool, requiredChecks, historyGoal, output, consumer, snapshot } = row;
    if (!Object.hasOwn(routes, event)) throw new Error(`Unknown event ${event}`);
    if (snapshot !== undefined) throw new Error("Update legacy snapshot bindings to use native tool evidence");
    register(tool);
    if (event === handoffEvent) {
      register(verificationTool);
      if (consumer !== undefined) throw new Error("The handoff tool consumes its approval directly");
      if (requiredChecks !== undefined && (!Array.isArray(requiredChecks) || requiredChecks.length === 0 ||
          requiredChecks.length > 32 || new Set(requiredChecks).size !== requiredChecks.length ||
          requiredChecks.some(check => typeof check !== "string" || !/^[A-Za-z0-9_.:-]+$/.test(check)))) {
        throw new Error("requiredChecks must be a non-empty list of unique check names");
      }
    } else {
      if (verificationTool !== undefined) throw new Error("verificationTool is reserved for completion verification");
      if (requiredChecks !== undefined) throw new Error("requiredChecks is reserved for completion verification");
    }
    if (historyGoal !== undefined && (typeof historyGoal !== "string" || !historyGoal.trim() ||
        historyGoal.includes("\n") || historyGoal.length > 128)) throw new Error("historyGoal must be a short line prefix");
    if (output !== undefined && (!output || !Object.hasOwn(routes[event].fields, output.field) ||
        !Array.isArray(output.path) || output.path.length > 8 ||
        output.path.some(key => typeof key !== "string" || !/^[A-Za-z0-9_-]+$/.test(key)))) {
      throw new Error("output must specify a decision field and a tool_response property path");
    }
    const consumerPath = consumer === undefined ? undefined : pathInProject(project, consumer);
    if (consumerPath !== undefined && !consumerPath.endsWith(".mjs")) throw new Error("Use a Node .mjs consumer");
    return {
      event, tool, verificationTool,
      ...(requiredChecks !== undefined ? { requiredChecks } : {}),
      historyGoal, output, consumer: consumerPath,
    };
  });
  return { schema: 2, bindings };
}

function renderSettings(existing, bindings) {
  const settings = structuredClone(existing);
  if (!settings.hooks && bindings.length === 0) return settings;
  settings.hooks ??= {};
  const before = "PreToolUse", after = "PostToolUse", failed = "PostToolUseFailure";
  for (const kind of [before, after, failed]) {
    const groups = settings.hooks[kind] ?? [];
    if (!Array.isArray(groups) || groups.some(group => !Array.isArray(group.hooks))) {
      throw new Error(`Cannot reconcile existing ${kind} hooks`);
    }
    const keep = groups.flatMap(group => {
      const hooks = group.hooks.filter(handler => handler.command !== command && handler.command !== oldCommand);
      if (hooks.length === group.hooks.length) return [group];
      return hooks.length ? [{ ...group, hooks }] : [];
    });
    const ours = [];
    const append = (tool, gate = false) => ours.push({ matcher: `^${tool}$`,
      hooks: [{ type: "command", command, timeout: 75, ...(gate ? { onFailure: "block" } : {}) }] });
    for (const row of bindings) {
      if (row.event === handoffEvent) {
        if (kind === before) append(row.tool, true);
        if (kind !== failed) append(row.verificationTool);
      } else {
        append(row.tool);
      }
    }
    if (keep.length || ours.length) settings.hooks[kind] = [...keep, ...ours];
    else delete settings.hooks[kind];
  }
  return settings;
}

function atomicWrite(path, value) {
  mkdirSync(dirname(path), { recursive: true });
  const tmp = path + `.new-${process.pid}`;
  const mode = existsSync(path) ? statSync(path).mode & 0o777 : 0o600;
  writeFileSync(tmp, value, { flag: "wx", mode });
  try {
    renameSync(tmp, path);
  } finally {
    rmSync(tmp, { force: true });
  }
}
const atomicJson = (path, value) => atomicWrite(path, JSON.stringify(value, null, 2) + "\n");

function ignoreRuntime(project, home) {
  const ignorePath = join(home, ".gitignore");
  ensureProjectWrite(project, ignorePath);
  const env = { ...process.env, GIT_OPTIONAL_LOCKS: "0" };
  for (const key of ["GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"]) delete env[key];
  const tracked = execFileSync("git", ["-C", project, "ls-files", "--cached", "-z", "--", runtimeDirectory + "/"],
    { encoding: "utf8", env, timeout: 3500, maxBuffer: 4 * 1024 * 1024 });

  const existing = existsSync(ignorePath) ? readFileSync(ignorePath, "utf8") : "";
  const lastRule = existing.split(/\r?\n/).map(line => line.trimEnd()).findLast(line => line && !line.startsWith("#"));
  if (lastRule !== "*") {
    const newline = existing.includes("\r\n") ? "\r\n" : "\n";
    const separator = existing && !existing.endsWith("\n") ? newline : "";
    atomicWrite(ignorePath, existing + separator + "# Local aiXdecision runtime artifacts" + newline + "*" + newline);
  }
  if (tracked.split("\0").some(path => path && path !== runtimeDirectory + "/.gitignore")) {
    throw new Error(`Git already tracks runtime files under ${runtimeDirectory}/. Remove those paths from the Git index before applying the installer.`);
  }
}

export function configureProject({ projectDirectory, bindingFile, apply = false, remove = false }) {
  const project = realpathSync(projectDirectory);
  const settingsPath = join(project, ".claude/settings.json");
  const home = join(project, runtimeDirectory);
  const runtime = join(home, "runtime-v2");
  const configPath = join(runtime, "bindings.json");
  const existing = existsSync(settingsPath) ? jsonFile(settingsPath) : {};
  const config = remove ? { schema: 2, bindings: [] } : loadBindings(project, bindingFile);
  const settings = renderSettings(existing, config.bindings);
  const skills = [...new Set(config.bindings.map(row => routes[row.event].skill))];
  const plan = { project, mode: remove ? "remove" : apply ? "apply" : "plan",
    bindings: config.bindings, skills, settings };
  if (!apply && !remove) return plan;
  ensureProjectWrite(project, settingsPath);
  if (remove) {
    if (JSON.stringify(existing) !== JSON.stringify(settings)) atomicJson(settingsPath, settings);
    return plan;
  }

  if (existsSync(configPath) && jsonFile(configPath).schema !== 2) {
    throw new Error(`Unrecognized config at ${configPath}`);
  }
  ensureProjectWrite(project, configPath);
  for (const row of config.bindings) {
    if (!row.consumer) continue;
    const path = realpathSync(join(project, row.consumer));
    pathInProject(project, relative(project, path));
    if (!statSync(path).isFile()) throw new Error("Consumer must be a file");
  }
  for (const file of stageFiles) {
    const dest = join(runtime, file);
    ensureProjectWrite(project, dest);
    if (existsSync(dest) && !readFileSync(dest).equals(readFileSync(join(packageRoot, file)))) {
      throw new Error(`Installed runtime file differs at ${dest}`);
    }
  }
  const updates = [];
  for (const skill of ["aixdecision-setup", ...skills]) {
    const dest = join(project, ".claude/skills", skill);
    ensureProjectWrite(project, dest);
    if (existsSync(dest)) {
      const doc = join(dest, "SKILL.md");
      ensureProjectWrite(project, doc);
      const old = readFileSync(doc);
      const next = readFileSync(join(packageRoot, skill, "SKILL.md"));
      if (!old.equals(next)) {
        if (!previousSkillDocs[skill]?.includes(createHash("sha256").update(old).digest("hex"))) {
          throw new Error(`Existing skill differs at ${dest}`);
        }
        updates.push([doc, next]);
      }
      for (const file of ["scripts/decide.py", "scripts/completion-gate.mjs"]) {
        const target = join(dest, file);
        const source = join(packageRoot, skill, file);
        if (!existsSync(target) || !existsSync(source)) continue;
        ensureProjectWrite(project, target);
        const existing = readFileSync(target, "utf8");
        const current = readFileSync(source, "utf8");
        if (existing === current) continue;
        const previous = file === "scripts/decide.py" &&
          previousDecisionScripts[skill]?.includes(createHash("sha256").update(existing).digest("hex"));
        if (previous || existing === current.replaceAll("aiXdecision-261115", "aiXdecision-261114")) {
          updates.push([target, current]);
        }
      }
    }
  }
  ignoreRuntime(project, home);
  for (const file of stageFiles) {
    const dest = join(runtime, file);
    mkdirSync(dirname(dest), { recursive: true });
    if (!existsSync(dest)) cpSync(join(packageRoot, file), dest, { errorOnExist: true, force: false });
  }
  for (const skill of ["aixdecision-setup", ...skills]) {
    const dest = join(project, ".claude/skills", skill);
    if (!existsSync(dest)) cpSync(join(packageRoot, skill), dest, { recursive: true, errorOnExist: true, force: false });
  }
  for (const [path, value] of updates) atomicWrite(path, value);
  atomicJson(configPath, config);
  if (JSON.stringify(existing) !== JSON.stringify(settings)) atomicJson(settingsPath, settings);
  return plan;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const { values } = parseArgs({
      options: { project: { type: "string", default: "." }, bindings: { type: "string" },
        apply: { type: "boolean" }, remove: { type: "boolean" } },
    });
    if ((!values.remove && !values.bindings) || (values.remove && (values.apply || values.bindings))) {
      throw new Error("Use --project DIR --bindings FILE [--apply], or --project DIR --remove");
    }
    console.log(JSON.stringify(configureProject({
      projectDirectory: values.project, bindingFile: values.bindings,
      apply: values.apply, remove: values.remove,
    }), null, 2));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
