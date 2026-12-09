// Dishbon Pinterest OAuth (09/12/2026, copied from calm-jellyfish-reels). Reuses the Practical Tools Pinterest app (Standard access); own token file in the vault. Sign in to Pinterest as hello@dishbon.com first.
// node auth/pinterest_auth.mjs --start   -> prints the link;  node auth/pinterest_auth.mjs --finish=<the practicaltools.co/pinterest/callback?... address>
import { readFileSync, writeFileSync, existsSync, unlinkSync } from "fs";
import { randomBytes } from "crypto";
const ENV = "/Users/talozeri/Projects/Practical tools/video/.env";
const DIR = "/Users/talozeri/.config/claude-vault";
const TOK = DIR + "/dishbon-pinterest.json", PEND = DIR + "/dishbon-pinterest-pending.json";
const env = Object.fromEntries(readFileSync(ENV, "utf8").split("\n").filter(l => l.includes("=") && !l.trim().startsWith("#")).map(l => [l.slice(0, l.indexOf("=")).trim(), l.slice(l.indexOf("=") + 1).trim()]));
const { PINTEREST_APP_ID: id, PINTEREST_APP_SECRET: secret, PINTEREST_REDIRECT_URI: redirect } = env;
const arg = process.argv[2] || "";
if (arg === "--start") {
  const state = randomBytes(16).toString("hex");
  writeFileSync(PEND, JSON.stringify({ state }));
  const u = new URL("https://www.pinterest.com/oauth/");
  Object.entries({ client_id: id, redirect_uri: redirect, response_type: "code", scope: "boards:read,boards:write,boards:read_secret,boards:write_secret,pins:read,pins:write,pins:read_secret,pins:write_secret,user_accounts:read", state }).forEach(([k, v]) => u.searchParams.set(k, v));
  console.log(u.toString());
} else if (arg.startsWith("--finish=")) {
  const url = new URL(arg.slice(9)); const { state } = JSON.parse(readFileSync(PEND, "utf8"));
  if (url.searchParams.get("state") !== state) throw new Error("state mismatch");
  const res = await fetch("https://api.pinterest.com/v5/oauth/token", { method: "POST", headers: { Authorization: "Basic " + Buffer.from(`${id}:${secret}`).toString("base64"), "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ grant_type: "authorization_code", code: url.searchParams.get("code"), redirect_uri: redirect }).toString() });
  const d = await res.json(); if (!res.ok) throw new Error(JSON.stringify(d));
  const now = Date.now();
  writeFileSync(TOK, JSON.stringify({ access_token: d.access_token, refresh_token: d.refresh_token, scope: d.scope, expires_at: now + d.expires_in * 1000, refresh_expires_at: now + (d.refresh_token_expires_in ?? 0) * 1000, obtained_at: new Date(now).toISOString() }, null, 2), { mode: 0o600 });
  unlinkSync(PEND);
  const me = await (await fetch("https://api.pinterest.com/v5/user_account", { headers: { Authorization: "Bearer " + d.access_token } })).json();
  console.log("Authorized as:", me.username, me.account_type, "| scopes:", d.scope);
}
