import { createServer } from "node:http";
import { readFile, unlink, writeFile } from "node:fs/promises";
import { randomBytes } from "node:crypto";

const credentialsPath = process.argv[2];

if (!credentialsPath) {
  console.error("Usage: node scripts/setup-blogger-oauth.mjs <credentials.json>");
  process.exit(1);
}

const credentials = JSON.parse(await readFile(credentialsPath, "utf8"));
const oauth = credentials.installed ?? credentials.web;

if (!oauth?.client_id || !oauth?.client_secret) {
  throw new Error("The credentials file does not contain an OAuth client ID and secret.");
}

const state = randomBytes(24).toString("hex");
let redirectUri;

const authorizationCode = await new Promise((resolve, reject) => {
  const server = createServer((request, response) => {
    const requestUrl = new URL(request.url ?? "/", "http://localhost");

    if (requestUrl.pathname !== "/oauth2callback") {
      response.writeHead(404).end("Not found");
      return;
    }

    const error = requestUrl.searchParams.get("error");
    const code = requestUrl.searchParams.get("code");
    const returnedState = requestUrl.searchParams.get("state");

    if (error || !code || returnedState !== state) {
      response.writeHead(400, { "Content-Type": "text/plain; charset=utf-8" });
      response.end(`OAuth failed: ${error ?? "invalid callback"}`);
      server.close();
      reject(new Error(error ?? "Invalid OAuth callback"));
      return;
    }

    response.writeHead(200, { "Content-Type": "text/plain; charset=utf-8" });
    response.end("Blogger API authorization completed. You can close this window.");
    server.close();
    resolve(code);
  });

  server.on("error", reject);
  server.listen(0, "127.0.0.1", () => {
    const address = server.address();
    redirectUri = `http://127.0.0.1:${address.port}/oauth2callback`;
    const authorizationUrl = new URL("https://accounts.google.com/o/oauth2/v2/auth");
    authorizationUrl.search = new URLSearchParams({
      client_id: oauth.client_id,
      redirect_uri: redirectUri,
      response_type: "code",
      scope: "https://www.googleapis.com/auth/blogger",
      access_type: "offline",
      prompt: "consent",
      state,
    });

    writeFile(".blogger-oauth-url", authorizationUrl.toString(), "utf8").catch(reject);
    console.log(`REDIRECT_URI=${redirectUri}`);
    console.log(`AUTH_URL=${authorizationUrl}`);
  });
});

if (!redirectUri) {
  throw new Error("Missing OAuth redirect URI.");
}

const tokenResponse = await fetch("https://oauth2.googleapis.com/token", {
  method: "POST",
  headers: { "Content-Type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({
    code: authorizationCode,
    client_id: oauth.client_id,
    client_secret: oauth.client_secret,
    redirect_uri: redirectUri,
    grant_type: "authorization_code",
  }),
});

const tokens = await tokenResponse.json();

if (!tokenResponse.ok || !tokens.refresh_token) {
  throw new Error(`Token exchange failed: ${JSON.stringify(tokens)}`);
}

const envPath = ".env";
let env = "";

try {
  env = await readFile(envPath, "utf8");
} catch (error) {
  if (error.code !== "ENOENT") throw error;
}

const values = {
  BLOGGER_CLIENT_ID: oauth.client_id,
  BLOGGER_CLIENT_SECRET: oauth.client_secret,
  BLOGGER_REFRESH_TOKEN: tokens.refresh_token,
};

for (const [key, value] of Object.entries(values)) {
  const line = `${key}=${value}`;
  const pattern = new RegExp(`^${key}=.*$`, "m");
  env = pattern.test(env) ? env.replace(pattern, line) : `${env.replace(/\s*$/, "")}\n${line}\n`;
}

await writeFile(envPath, env, "utf8");
await unlink(".blogger-oauth-url").catch(() => {});
console.log("Blogger OAuth credentials were saved to .env.");
