#!/usr/bin/env node
// Pushes the agent defined in agent/ to the shared TrueForge instance.
// Creates it if missing, otherwise replaces its manifest with the repo version.
//
// Usage:  npm run agent:sync              (full agent)
//         npm run agent:sync -- --no-tools (before coldchain-tools is registered)
//         npm run agent:sync -- --no-memory (before a Zep memory provider is set up)
//         npm run agent:sync -- --dry-run  (print the payload, send nothing)
//
// Env (put in .env, never commit): TRUEFORGE_BASE_URL, TRUEFORGE_TOKEN, AGENT_MODEL

import { readFileSync, readdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const args = new Set(process.argv.slice(2));
const dryRun = args.has("--dry-run");
const noTools = args.has("--no-tools");
const noMemory = args.has("--no-memory");

const baseUrl = (process.env.TRUEFORGE_BASE_URL || "").replace(/\/+$/, "");
const token = process.env.TRUEFORGE_TOKEN || "";
const model = process.env.AGENT_MODEL || "";

function fail(msg) {
  console.error(`\n✖ ${msg}\n`);
  process.exit(1);
}

const read = (p) => readFileSync(join(root, p), "utf8").trim();

// Build the orchestrator instructions from the markdown files in agent/.
function buildInstructions() {
  const parts = [read("agent/orchestrator.md"), read("agent/safety-rules.md")];
  const subDir = join(root, "agent/subagents");
  const subs = readdirSync(subDir).filter((f) => f.endsWith(".md")).sort();
  parts.push(
    "# Sub-agents\n\nDelegate each of these jobs to its own sub-agent and use only its condensed result.",
    ...subs.map((f) => read(`agent/subagents/${f}`))
  );
  return parts.join("\n\n---\n\n");
}

const spec = JSON.parse(read("agent/manifests/coldchain-command.json"));
spec.manifest.instructions = buildInstructions();
if (!model && !dryRun) fail("Set AGENT_MODEL in .env (a model enabled in TrueForge Settings → Models, e.g. provider/model-name).");
spec.manifest.model.name = model || "<AGENT_MODEL>";
if (noTools) delete spec.manifest.mcp_servers;
if (noMemory) spec.manifest.config.memory = { enabled: false };

if (dryRun) {
  console.log(JSON.stringify(spec, null, 2));
  process.exit(0);
}

if (!baseUrl) fail("Set TRUEFORGE_BASE_URL in .env (the Railway URL, e.g. https://trueforge-xxxx.up.railway.app).");

const headers = { "Content-Type": "application/json" };
if (token) headers.Authorization = `Bearer ${token}`;

async function api(method, path, body) {
  const res = await fetch(`${baseUrl}/api/v1${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  if (res.status === 401) fail("401 Unauthorized: TRUEFORGE_TOKEN is missing or expired. Copy a fresh id_token (see docs/shared-trueforge-setup.md).");
  if (!res.ok) fail(`${method} ${path} → ${res.status}\n${text}`);
  return text ? JSON.parse(text) : null;
}

const listed = await api("GET", "/agents");
const agents = Array.isArray(listed) ? listed : listed?.data || listed?.items || listed?.agents || [];
const existing = agents.find((a) => a.name === spec.name);

if (existing) {
  const id = existing.id || existing.agent_id;
  await api("PUT", `/agents/${encodeURIComponent(id)}`, { description: spec.description, manifest: spec.manifest });
  console.log(`✔ Updated agent "${spec.name}" (${id})`);
} else {
  const created = await api("POST", "/agents", spec);
  const c = created?.data || created;
  console.log(`✔ Created agent "${spec.name}" (${c?.id || c?.agent_id || "new"})`);
}
if (noTools) console.log("  (sent without coldchain-tools: re-run without --no-tools once the connector is registered)");
if (noMemory) console.log("  (sent with memory off: re-run without --no-memory once Zep is set up in Settings → Memory)");
