# Shared TrueForge Setup (Railway + GitHub)

```
GitHub repo (source of truth)
  agent/manifests/coldchain-command.json + agent/*.md + scripts/sync-agent.mjs
        │  npm run agent:sync
        ▼
Railway project
  ├── trueforge        (UI + API, built from TrueForge's Dockerfile)
  ├── Postgres, Redis  (created by TrueForge's Railway config)
  └── coldchain-tools  (our mock MCP tools, built from our Dockerfile — added later)
        ▲
  Both laptops open the same TrueForge URL in a browser and log in with Okta
```

**One person (the admin) does steps 1–4 once.** The other teammate only needs step 5.
Nobody needs Docker installed locally: Railway builds the images in the cloud.

> ⚠️ Never share the Railway URL before step 2 is done. Without login, anyone who
> reaches the URL is an admin of your TrueForge.

---

## 1. Okta: login for TrueForge (admin, ~20 min)

TrueForge needs an OIDC provider that puts a groups claim in the ID token.
Its docs cover **Okta** and **Microsoft Entra ID**. We use Okta's free developer account.

1. Sign up for a free Okta developer (Integrator) account.
2. **Applications → Create App Integration → OIDC → Web Application.**
   - Grant type: Authorization Code
   - Sign-in redirect URI: `https://<your-trueforge-domain>/api/v1/auth/callback`
     (fill in after step 2.4, when Railway gives you the domain)
   - Assignments: both teammates
   - Note the **Client ID** and **Client secret**.
3. **Directory → Groups → Add group** `admin`. Add the admin teammate (or both).
4. **Security → API → Authorization Servers → default**:
   - Scopes: add `groups`
   - Claims: add `groups` → include in **ID Token**, value type Groups, filter "Matches regex" `.*`
   - Note the **Issuer URL**, e.g. `https://dev-123456.okta.com/oauth2/default`

## 2. Railway: deploy TrueForge (admin, ~20 min)

Needs Node 22.14+, pnpm and the Railway CLI. Clone TrueForge **outside** this repo
(e.g. `E:\trueforge`).

```powershell
npm i -g pnpm @railway/cli
git clone https://github.com/truefoundry/trueforge.git E:\trueforge
cd E:\trueforge
pnpm install
railway login
railway init --name trueforge
railway config plan
railway config apply
railway domain
```

1. `railway config apply` creates three services: `trueforge`, Postgres, Redis.
   `DATABASE_URL`, `REDIS_URL` and `PUBLIC_BASE_URL` are wired automatically.
2. Check Railway's pricing page for your plan before deploying; costs are not covered in TrueForge's docs.
3. In the Railway dashboard → `trueforge` service → **Variables**, add:

   | Variable | Value |
   |---|---|
   | `OIDC_ISSUER_URL` | Issuer URL from step 1.4 |
   | `OIDC_CLIENT_ID` | from step 1.2 |
   | `OIDC_CLIENT_SECRET` | from step 1.2 |
   | `OIDC_ALLOWED_EMAILS` | `you@example.com,teammate@example.com` |
   | `OIDC_ADMIN_ROLE_VALUE` | `admin` (the default; keep unless you named the group differently) |

   All of `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` must be set together or startup fails.
4. Copy the domain from `railway domain` into the Okta redirect URI (step 1.2). Redeploy.
5. Open the URL, log in with Okta, and check you can see **Settings** (admin).

## 3. TrueForge settings (admin, ~10 min)

- **Settings → Models:** add your model provider key; enable the model you'll put in `AGENT_MODEL`.
- **Settings → Sandbox providers → Daytona:** paste a Daytona API key with scopes
  `write:sandboxes`, `write:snapshots`, `manage:secrets`.
  This creates the `trueforge-sandbox-env` environment the manifest uses.

## 4. Mock tools on Railway (admin, once the tools exist, ~4–5 Dec)

TrueForge runs in the cloud, so it cannot reach `localhost` on a laptop.

1. Add a `coldchain-tools` service to the same Railway project, deployed from this GitHub repo
   (a `Dockerfile` for `mcp-tools/` will be added when the tools are built).
2. Set `MCP_TOOLS_TOKEN` on that service to a long random string.
3. In TrueForge **Settings → Connectors → Add MCP Server**:
   - Name: **`coldchain-tools`** (must match the manifest exactly)
   - URL: the tools service's Railway URL
   - Auth: Header → `Authorization: Bearer <MCP_TOOLS_TOKEN>`

Until then, sync the agent with `--no-tools`.

## 5. Sync the agent (both teammates)

1. Copy `.env.example` to `.env` and set `TRUEFORGE_BASE_URL` and `AGENT_MODEL`.
2. Get your `TRUEFORGE_TOKEN`: log in to TrueForge in the browser →
   DevTools (F12) → Application → Cookies → copy the value of `id_token`.
   It expires quickly; when sync prints 401, copy a fresh one.
3. Run:

```powershell
npm run agent:sync -- --no-tools
```

(drop `--no-tools` once step 4 is done). Use `-- --dry-run` to see the payload without sending it.

**Memory needs Zep.** TrueForge's only memory provider is Zep: create an API key at Zep Cloud,
then Settings → Memory → Zep → paste key → Save. Until then add `--no-memory`:

```powershell
npm run agent:sync -- --no-tools --no-memory
```

## Daily workflow

1. Change the agent in the repo (`agent/*.md`, `agent/manifests/*.json`) on a feature branch.
2. Open a PR; the other person reviews and merges.
3. After merging, either of you runs `npm run agent:sync`.
4. Both test in the same TrueForge UI. Each person's chat history is private to them;
   the agent itself is shared.

**Never edit the agent only in the TrueForge UI.** The next sync overwrites UI-only changes.
If you experiment in the UI, copy what worked back into the repo files.

## Notes

- Everyone who can log in sees every agent: don't put secrets in instructions.
- Only admins can change Settings (models, connectors, sandbox).
