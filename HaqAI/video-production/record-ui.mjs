import { chromium } from "playwright";
import { execFileSync } from "node:child_process";
import { copyFile, mkdir, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const RAW = path.join(ROOT, "raw");
const ASSETS = path.join(ROOT, "assets");
const DEMO_IMAGE = path.join(ASSETS, "fictional-demo-notice.png");
const ORIGIN = "http://localhost:3000";
const API = "http://localhost:8000/api/v1";
const VIEWPORT = { width: 1920, height: 1080 };
const VIDEO_SIZE = { width: 1920, height: 1080 };

await mkdir(RAW, { recursive: true });
await mkdir(ASSETS, { recursive: true });
if (!existsSync(DEMO_IMAGE)) throw new Error("The fictional OCR sample image is missing.");

function runBackendPython(source, args = []) {
  return execFileSync(
    "docker",
    ["compose", "exec", "-T", "backend", "python", "-c", source, ...args],
    { cwd: path.resolve(ROOT, ".."), encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] },
  ).trim();
}

function createDemoAccount() {
  const py = String.raw`
import json, secrets, uuid, httpx
from app.config import get_settings
s = get_settings()
email = f"dastak-video-demo-{uuid.uuid4().hex[:12]}@example.com"
password = secrets.token_urlsafe(30)
secret = s.supabase_secret_key.strip()
r = httpx.post(
    s.supabase_auth_issuer.rstrip("/") + "/admin/users",
    headers={"Authorization": "Bearer " + secret, "apikey": secret},
    json={"email": email, "password": password, "email_confirm": True,
          "user_metadata": {"display_name": "Dastak Demo"}},
    timeout=25,
)
r.raise_for_status()
print(json.dumps({"id": r.json()["id"], "email": email, "password": password}))
`;
  return JSON.parse(runBackendPython(py));
}

function directAdminDelete(userId) {
  const py = String.raw`
import httpx, sys
from app.config import get_settings
s = get_settings()
secret = s.supabase_secret_key.strip()
r = httpx.delete(
    s.supabase_auth_issuer.rstrip("/") + "/admin/users/" + sys.argv[1],
    headers={"Authorization": "Bearer " + secret, "apikey": secret},
    timeout=25,
)
if r.status_code not in (200, 204, 404):
    raise SystemExit("auth cleanup failed: " + str(r.status_code))
print("deleted")
`;
  runBackendPython(py, [userId]);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function waitForApiResponse(page, pathPart, timeout = 120000) {
  return page.waitForResponse(
    (response) => response.url().includes(pathPart) && response.request().method() === "POST",
    { timeout },
  );
}

async function smoothScroll(page, targetY, duration = 950) {
  await page.evaluate(({ target, ms }) => new Promise((resolve) => {
    const start = window.scrollY;
    const began = performance.now();
    const step = (now) => {
      const raw = Math.min(1, (now - began) / ms);
      const eased = raw < 0.5 ? 2 * raw * raw : 1 - Math.pow(-2 * raw + 2, 2) / 2;
      window.scrollTo(0, start + (target - start) * eased);
      if (raw < 1) requestAnimationFrame(step);
      else resolve();
    };
    requestAnimationFrame(step);
  }), { target: targetY, ms: duration });
}

async function recordClip(browser, storageState, name, action) {
  const context = await browser.newContext({
    storageState,
    viewport: VIEWPORT,
    recordVideo: { dir: RAW, size: VIDEO_SIZE },
    locale: "en-PK",
    timezoneId: "Asia/Karachi",
    colorScheme: "light",
  });
  const page = await context.newPage();
  const pages = [page];
  page.on("popup", (popup) => pages.push(popup));
  let error = null;
  try {
    await action(page);
  } catch (cause) {
    error = cause;
  }
  const videos = pages.map((item) => item.video()).filter(Boolean);
  await context.close();
  for (let index = 0; index < videos.length; index += 1) {
    const source = await videos[index].path().catch(() => null);
    if (!source || !existsSync(source)) continue;
    const filename = index === 0 ? `${name}.webm` : `${name}-portal.webm`;
    await copyFile(source, path.join(RAW, filename));
  }
  if (error) throw error;
}

async function deleteDemoAccount(accessToken, statusToken) {
  if (!accessToken) return "admin_fallback";
  const accepted = await fetch(`${API}/profile/account`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!accepted.ok) return "admin_fallback";
  const body = await accepted.json();
  const token = body.status_token || statusToken;
  if (!token) return "requested";
  for (let attempt = 0; attempt < 55; attempt += 1) {
    const response = await fetch(`${API}/profile/account/deletion`, {
      headers: { "X-Account-Deletion-Token": token },
    });
    if (response.ok) {
      const status = await response.json();
      if (status.status === "completed") return "completed";
      if (status.status === "failed") return "failed";
    }
    await sleep(2500);
  }
  return "pending_worker_cleanup";
}

const summary = {
  origin: ORIGIN,
  viewport: VIEWPORT,
  clips: [],
  ocr: null,
  assistant: null,
  sourceSearch: null,
  scheme: null,
  accountCleanup: "not_started",
};
let demoUser = null;
let accessToken = null;
let storageState = null;
let browser = null;

try {
  demoUser = createDemoAccount();
  const cachedChromium = "C:/Users/TAHA/AppData/Local/ms-playwright/chromium-1228/chrome-win64/chrome.exe";
  browser = await chromium.launch({
    headless: true,
    ...(existsSync(cachedChromium) ? { executablePath: cachedChromium } : {}),
  });

  // Authenticate outside the recorded contexts so no login details appear in any clip.
  const authContext = await browser.newContext({ viewport: VIEWPORT, locale: "en-PK" });
  const authPage = await authContext.newPage();
  await authPage.goto(`${ORIGIN}/login`, { waitUntil: "domcontentloaded" });
  await authPage.getByLabel("Email", { exact: true }).fill(demoUser.email);
  await authPage.getByLabel("Password", { exact: true }).fill(demoUser.password);
  await authPage.getByRole("button", { name: "Sign in", exact: true }).click();
  await authPage.waitForURL(/\/dashboard(?:\?|$)/, { timeout: 45000 });
  await authPage.waitForTimeout(2200);
  storageState = await authContext.storageState();
  accessToken = await authPage.evaluate(() => {
    const key = Object.keys(localStorage).find((name) => name.startsWith("sb-") && name.endsWith("-auth-token"));
    if (!key) return null;
    try { return JSON.parse(localStorage.getItem(key) || "{}").access_token || null; }
    catch { return null; }
  });
  if (!accessToken) throw new Error("The authenticated session was not available.");
  await authContext.close();

  const publicData = await fetch(`${API}/opportunities?status=all&limit=100`).then((response) => response.json());
  const scheme = publicData.items.find((item) => item.slug === "kpef-merit-cum-inaffordability-2026-27");
  if (!scheme) throw new Error("The expected live KPEF listing was not returned by the API.");
  summary.scheme = { slug: scheme.slug, hasOfficialApplyLink: Boolean(scheme.application_url), deadline: scheme.deadline };

  await recordClip(browser, storageState, "01-home", async (page) => {
    await page.goto(ORIGIN, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: /Understand public information/ }).waitFor();
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(2800);
    const how = page.getByRole("heading", { name: /From a confusing message/ });
    await how.scrollIntoViewIfNeeded();
    await page.waitForTimeout(2600);
  });
  summary.clips.push("01-home.webm");

  await recordClip(browser, storageState, "02-ask-flow", async (page) => {
    await page.goto(`${ORIGIN}/ask-dastak`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: /Understand schemes, notices, and documents/ }).waitFor();
    await page.locator("#lang-select").selectOption("en");
    await page.waitForTimeout(1300);
    await page.locator('input[type="file"]').setInputFiles(DEMO_IMAGE);
    const editor = page.locator("#extracted-text-editor");
    await editor.waitFor({ state: "visible", timeout: 120000 });
    await page.waitForFunction(() => {
      const field = document.querySelector("#extracted-text-editor");
      return field && field.value.trim().length > 80;
    }, null, { timeout: 120000 });
    const extracted = await editor.inputValue();
    summary.ocr = {
      visible: extracted.length > 80,
      containsFictionalLabel: /fictional|demo only/i.test(extracted),
      length: extracted.length,
    };
    await editor.scrollIntoViewIfNeeded();
    await page.waitForTimeout(3500);
    await page.locator("#ask-dastak-input").fill(
      "This is explicitly a fictional demo notice. What does the supplied text state, and which details are missing or should be verified?",
    );
    const responsePromise = waitForApiResponse(page, "/assistant/chat");
    await page.getByRole("button", { name: "Explain with Dastak" }).click();
    const response = await responsePromise;
    if (!response.ok()) throw new Error(`The real assistant request returned HTTP ${response.status()}.`);
    const result = await response.json();
    const structured = result.assistant_message?.analysis?.structured_response;
    summary.assistant = {
      generated: Boolean(structured),
      language: result.assistant_message?.analysis?.response_language || null,
      hasUncertainty: Boolean(structured?.uncertainties?.length || structured?.important_warnings?.length),
      identifiesDemo: /fictional|demo|not a real/i.test(JSON.stringify(structured || {})),
    };
    if (!summary.assistant.generated) throw new Error("The assistant returned no structured explanation.");
    await page.getByText("1. What is this document?", { exact: true }).waitFor({ timeout: 30000 });
    const uncertainty = page.getByText("Details not stated / uncertain", { exact: true });
    if (await uncertainty.count()) await uncertainty.scrollIntoViewIfNeeded();
    else await page.getByText("1. What does it mean?", { exact: true }).scrollIntoViewIfNeeded();
    await page.waitForTimeout(6000);
  });
  summary.clips.push("02-ask-flow.webm");

  await recordClip(browser, storageState, "03-source-search", async (page) => {
    await page.goto(`${ORIGIN}/ask-dastak`, { waitUntil: "domcontentloaded" });
    const panel = page.locator('section[aria-label="Manual public source search"]');
    await panel.scrollIntoViewIfNeeded();
    const search = page.getByLabel("Manual public source search query");
    await search.fill("KPEF merit cum inaffordability scholarship 2026 27 official deadline");
    const responsePromise = waitForApiResponse(page, "/research/search", 45000).catch(() => null);
    await page.getByRole("button", { name: "Search sources" }).click();
    await Promise.race([
      page.getByText(/research candidate[s]? for/i).waitFor({ timeout: 45000 }).catch(() => null),
      page.getByText(/Source search failed/i).waitFor({ timeout: 45000 }).catch(() => null),
    ]);
    const response = await responsePromise;
    const cards = await page.getByText("Unverified research candidate", { exact: true }).count();
    const failed = await page.getByText(/Source search failed/i).count();
    summary.sourceSearch = { responseOk: Boolean(response?.ok()), candidates: cards, failed: failed > 0 };
    if (cards === 0 || failed > 0) throw new Error("Live source search did not produce reviewable candidates.");
    await page.getByText("Unverified research candidate", { exact: true }).first().scrollIntoViewIfNeeded();
    await page.waitForTimeout(6500);
  });
  summary.clips.push("03-source-search.webm");

  await recordClip(browser, storageState, "04-discover-detail", async (page) => {
    await page.goto(`${ORIGIN}/discover`, { waitUntil: "domcontentloaded" });
    const search = page.getByLabel("Search opportunities");
    await search.waitFor();
    await search.fill("KPEF");
    await search.press("Enter");
    const titleLink = page.getByRole("link", { name: /KPEF Merit-cum-Inaffordability Scholarship Scheme/ }).first();
    await titleLink.waitFor({ timeout: 30000 });
    await page.waitForTimeout(4300);
    await titleLink.click();
    await page.getByRole("heading", { name: /KPEF Merit-cum-Inaffordability Scholarship Scheme/ }).waitFor();
    await page.getByRole("button", { name: "Save opportunity", exact: true }).click();
    await page.getByRole("button", { name: "Saved", exact: true }).waitFor({ timeout: 15000 });
    await page.waitForTimeout(3000);
    const apply = page.getByRole("link", { name: "Apply on Official Website", exact: true });
    await apply.waitFor();
    const portalPromise = page.waitForEvent("popup", { timeout: 15000 }).catch(() => null);
    await apply.click();
    const portal = await portalPromise;
    if (portal) {
      await portal.waitForLoadState("domcontentloaded", { timeout: 25000 }).catch(() => null);
      await portal.waitForTimeout(3200);
      summary.officialPortal = {
        opened: portal.url().startsWith("https://ef.kp.gov.pk/"),
        titlePresent: Boolean(await portal.title().catch(() => "")),
      };
    } else {
      summary.officialPortal = { opened: false };
    }
    const headings = await page.locator("h1,h2,h3").allTextContents();
    summary.detailHeadings = headings.filter((heading) => /eligib|apply|document|benefit|verification|source/i.test(heading)).slice(0, 8);
    await page.getByRole("heading", { name: /How to apply/i }).first().scrollIntoViewIfNeeded().catch(() => null);
    await page.waitForTimeout(6500);
  });
  summary.clips.push("04-discover-detail.webm");
  if (summary.officialPortal?.opened) summary.clips.push("04-discover-detail-portal.webm");

  await recordClip(browser, storageState, "05-dashboard", async (page) => {
    await page.goto(`${ORIGIN}/dashboard`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading").first().waitFor();
    const savedTitle = page.getByText(/KPEF Merit-cum-Inaffordability Scholarship Scheme/).first();
    await savedTitle.waitFor({ timeout: 30000 });
    await savedTitle.scrollIntoViewIfNeeded();
    await page.waitForTimeout(4300);
  });
  summary.clips.push("05-dashboard.webm");
} catch (error) {
  summary.recordingError = error instanceof Error ? error.message : "Recording failed.";
} finally {
  if (browser) await browser.close().catch(() => {});
  if (demoUser) {
    try {
      summary.accountCleanup = await deleteDemoAccount(accessToken, null);
      if (summary.accountCleanup === "admin_fallback") {
        const py = String.raw`
import httpx, sys
from app.config import get_settings
s = get_settings()
secret = s.supabase_secret_key.strip()
r = httpx.delete(s.supabase_auth_issuer.rstrip("/") + "/admin/users/" + sys.argv[1],
    headers={"Authorization": "Bearer " + secret, "apikey": secret}, timeout=25)
if r.status_code not in (200, 204, 404): raise SystemExit(str(r.status_code))
print("deleted")
`;
        runBackendPython(py, [demoUser.id]);
        summary.accountCleanup = "auth_removed";
      }
    } catch {
      summary.accountCleanup = "needs_follow_up";
    }
  }
}

await writeFile(path.join(ROOT, "recording-summary.json"), `${JSON.stringify(summary, null, 2)}\n`);
console.log(JSON.stringify(summary, null, 2));
