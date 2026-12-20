import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(SCRIPT_DIR, "..", "..");

function resolveCsv(envKey, filename) {
  const candidates = [];
  if (process.env[envKey]) {
    candidates.push(path.resolve(process.env[envKey]));
  } else {
    candidates.push(
      path.join(REPO_ROOT, "data", filename),
      path.join(REPO_ROOT, "..", filename)
    );
  }
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) return candidate;
  }
  throw new Error(
    `Missing ${filename}. Checked: ${candidates.join(", ")}. ` +
      `Place ${filename} in data/ or set ${envKey}=/path/to/${filename}.`
  );
}

const BASE_URL = process.env.BASE_URL || "http://127.0.0.1:15173";
const CHROME_PATH = process.env.CHROME_PATH || undefined;
const HEADLESS = process.env.HEADLESS !== "0";
const TURE_CSV = resolveCsv("TURE_CSV", "ture.csv");
const VOLUNTARI_CSV = resolveCsv("VOLUNTARI_CSV", "voluntari.csv");
const OUT_DIR = path.resolve(
  process.env.DEMO_OUT_DIR || path.join(SCRIPT_DIR, "output")
);
const RAW_VIDEO_DIR = path.join(OUT_DIR, "raw-video");
const FINAL_WEBM = path.resolve(
  process.env.DEMO_OUT_WEBM || path.join(OUT_DIR, "demo_walkthrough.webm")
);

fs.mkdirSync(path.dirname(FINAL_WEBM), { recursive: true });
fs.mkdirSync(RAW_VIDEO_DIR, { recursive: true });
for (const f of fs.readdirSync(RAW_VIDEO_DIR)) {
  fs.rmSync(path.join(RAW_VIDEO_DIR, f), { recursive: true, force: true });
}

const VIEWPORT = { width: 1280, height: 800 };

// Human-like pointer state across client-side navigations
let curX = 640;
let curY = 260;
let activeRole = "public";

const pageErrors = [];
const consoleErrors = [];
const apiErrors = [];
const piiLeaks = [];
const sceneLog = [];
const tStart = Date.now();

function logScene(title) {
  const sec = ((Date.now() - tStart) / 1000).toFixed(1);
  sceneLog.push({ sec: Number(sec), title });
  console.log(`[${sec}s] SCENE: ${title}`);
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function clamp(val, min, max) {
  return Math.max(min, Math.min(max, val));
}

function easeInOutCubic(t) {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

async function setCaption(page, text) {
  await page
    .evaluate((label) => {
      if (window.__demoSetCaption) window.__demoSetCaption(label);
    }, text)
    .catch(() => {});
}

async function smoothMoveTo(page, targetX, targetY, durationMs) {
  const startX = curX;
  const startY = curY;
  const dx = targetX - startX;
  const dy = targetY - startY;
  const dist = Math.hypot(dx, dy);
  if (dist < 2) {
    curX = targetX;
    curY = targetY;
    return;
  }

  const dur = durationMs ?? clamp(dist * 0.95, 420, 860);
  const steps = Math.max(18, Math.round(dur / 16));
  const nx = -dy / dist;
  const ny = dx / dist;
  const arcOffset = Math.min(44, dist * 0.12);
  const cx = (startX + targetX) / 2 + nx * arcOffset;
  const cy = (startY + targetY) / 2 + ny * arcOffset;

  for (let i = 1; i <= steps; i++) {
    const rawT = i / steps;
    const t = easeInOutCubic(rawT);
    const inv = 1 - t;
    const x = inv * inv * startX + 2 * inv * t * cx + t * t * targetX;
    const y = inv * inv * startY + 2 * inv * t * cy + t * t * targetY;
    await page.mouse.move(x, y);
    await sleep(dur / steps);
  }
  curX = targetX;
  curY = targetY;
}

async function smoothScrollTo(page, targetY, durationMs = 1400) {
  await page.evaluate(
    async ({ y, dur }) => {
      const start = window.scrollY;
      const maxScroll = Math.max(
        0,
        document.documentElement.scrollHeight - window.innerHeight
      );
      const dest = Math.max(0, Math.min(maxScroll, y));
      const diff = dest - start;
      if (Math.abs(diff) < 8) return;

      await new Promise((resolve) => {
        const t0 = performance.now();
        const ease = (p) => -(Math.cos(Math.PI * p) - 1) / 2; // easeInOutSine
        function frame(now) {
          const p = Math.min(1, (now - t0) / dur);
          window.scrollTo(0, start + diff * ease(p));
          if (p < 1) {
            requestAnimationFrame(frame);
          } else {
            resolve();
          }
        }
        requestAnimationFrame(frame);
      });
    },
    { y: targetY, dur: durationMs }
  );
  await sleep(220);
}

async function smoothScrollBy(page, deltaY, durationMs = 1450) {
  const current = await page.evaluate(() => window.scrollY);
  await smoothScrollTo(page, current + deltaY, durationMs);
}

async function smoothScrollToLocator(page, locator, durationMs = 1150) {
  const metrics = await locator.evaluate((el) => {
    const r = el.getBoundingClientRect();
    return {
      top: r.top,
      bottom: r.bottom,
      height: r.height,
      scrollY: window.scrollY,
      vh: window.innerHeight,
    };
  });
  // Only scroll if element is outside the comfortable middle band
  if (metrics.top >= 96 && metrics.bottom <= metrics.vh - 64) {
    return;
  }
  const desiredTop = metrics.vh * 0.36;
  const targetY = Math.max(0, metrics.scrollY + metrics.top - desiredTop);
  if (Math.abs(targetY - metrics.scrollY) > 60) {
    await smoothScrollTo(page, targetY, durationMs);
  }
}

async function smoothClick(page, locator, opts = {}) {
  const { postWait = 650, hoverWait = 260, moveDuration } = opts;
  await locator.first().waitFor({ state: "visible", timeout: 15000 });
  const target = locator.first();
  await smoothScrollToLocator(page, target);
  const box = await target.boundingBox();
  if (!box) throw new Error("Locator has no boundingBox");
  const tx = box.x + box.width / 2;
  const ty = box.y + box.height / 2;
  await smoothMoveTo(page, tx, ty, moveDuration);
  await sleep(hoverWait);
  await page.mouse.down();
  await sleep(95);
  await page.mouse.up();
  await sleep(postWait);
}

async function smoothUpload(page, buttonLocator, inputSelector, filePath) {
  await buttonLocator.first().waitFor({ state: "visible", timeout: 15000 });
  const btn = buttonLocator.first();
  await smoothScrollToLocator(page, btn);
  const box = await btn.boundingBox();
  if (!box) throw new Error("Upload button has no boundingBox");
  const tx = box.x + box.width / 2;
  const ty = box.y + box.height / 2;
  await smoothMoveTo(page, tx, ty);
  await sleep(260);
  await page.evaluate(
    ({ x, y }) => {
      if (window.__demoRipple) window.__demoRipple(x, y);
    },
    { x: tx, y: ty }
  );
  await sleep(160);
  await page.locator(inputSelector).setInputFiles(filePath);
}

async function signOut(page) {
  await smoothScrollTo(page, 0, 950);
  const btn = page.getByRole("button", { name: "Sign Out" });
  await smoothClick(page, btn, { postWait: 900 });
  await page.waitForURL("**/login", { timeout: 10000 });
  activeRole = "public";
}

function buildOverlayInitScript() {
  return () => {
    if (window.__demoOverlayInstalled) return;
    window.__demoOverlayInstalled = true;

    const STYLE_ID = "pw-demo-overlay-style";
    const install = () => {
      if (!document.head || !document.body) {
        requestAnimationFrame(install);
        return;
      }
      if (!document.getElementById(STYLE_ID)) {
        const style = document.createElement("style");
        style.id = STYLE_ID;
        style.textContent = `
          #pw-demo-cursor {
            position: fixed;
            left: 0;
            top: 0;
            width: 28px;
            height: 28px;
            margin-left: -3px;
            margin-top: -2px;
            pointer-events: none;
            z-index: 2147483647;
            transform: translate3d(640px, 260px, 0);
            transition: scale 90ms ease;
            filter: drop-shadow(0 2px 5px rgba(15, 23, 42, 0.35));
            will-change: transform;
          }
          #pw-demo-cursor.is-down svg {
            transform: scale(0.86);
            transform-origin: 3px 2px;
          }
          .pw-demo-ripple {
            position: fixed;
            width: 18px;
            height: 18px;
            margin-left: -9px;
            margin-top: -9px;
            border-radius: 9999px;
            border: 2.5px solid rgba(15, 118, 110, 0.85);
            background: rgba(15, 118, 110, 0.18);
            pointer-events: none;
            z-index: 2147483646;
            animation: pwDemoRipple 520ms cubic-bezier(0.16, 1, 0.3, 1) forwards;
          }
          @keyframes pwDemoRipple {
            0% { transform: scale(0.45); opacity: 0.95; }
            100% { transform: scale(2.8); opacity: 0; }
          }
          #pw-demo-caption {
            position: fixed;
            left: 18px;
            bottom: 18px;
            max-width: 560px;
            padding: 8px 14px;
            border-radius: 9999px;
            background: rgba(15, 23, 42, 0.88);
            color: #f8fafc;
            border: 1px solid rgba(255, 255, 255, 0.14);
            font: 600 13px/1.25 system-ui, -apple-system, sans-serif;
            letter-spacing: 0.01em;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.25);
            backdrop-filter: blur(8px);
            pointer-events: none;
            z-index: 2147483645;
            opacity: 0;
            transition: opacity 280ms ease;
          }
          #pw-demo-caption.visible {
            opacity: 1;
          }
        `;
        document.head.appendChild(style);
      }

      let cursor = document.getElementById("pw-demo-cursor");
      if (!cursor) {
        cursor = document.createElement("div");
        cursor.id = "pw-demo-cursor";
        cursor.innerHTML = `
          <svg width="28" height="28" viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M4.2 2.8L22.6 12.1L14.2 14.8L10.8 23.1L4.2 2.8Z" fill="#FFFFFF" stroke="#0F172A" stroke-width="2" stroke-linejoin="round"/>
          </svg>`;
        document.body.appendChild(cursor);
      }

      let caption = document.getElementById("pw-demo-caption");
      if (!caption) {
        caption = document.createElement("div");
        caption.id = "pw-demo-caption";
        document.body.appendChild(caption);
      }

      const spawnRipple = (x, y) => {
        const ring = document.createElement("div");
        ring.className = "pw-demo-ripple";
        ring.style.left = `${x}px`;
        ring.style.top = `${y}px`;
        document.body.appendChild(ring);
        setTimeout(() => ring.remove(), 560);
      };

      window.__demoRipple = spawnRipple;
      window.__demoSetCaption = (text) => {
        const el = document.getElementById("pw-demo-caption");
        if (!el) return;
        if (!text) {
          el.classList.remove("visible");
          return;
        }
        el.textContent = text;
        el.classList.add("visible");
      };

      let lastX = window.__demoLastX ?? 640;
      let lastY = window.__demoLastY ?? 260;
      cursor.style.transform = `translate3d(${lastX}px, ${lastY}px, 0)`;

      window.addEventListener(
        "mousemove",
        (e) => {
          lastX = e.clientX;
          lastY = e.clientY;
          window.__demoLastX = lastX;
          window.__demoLastY = lastY;
          const el = document.getElementById("pw-demo-cursor");
          if (el) el.style.transform = `translate3d(${lastX}px, ${lastY}px, 0)`;
        },
        { passive: true, capture: true }
      );
      window.addEventListener(
        "mousedown",
        (e) => {
          const el = document.getElementById("pw-demo-cursor");
          if (el) el.classList.add("is-down");
          spawnRipple(e.clientX, e.clientY);
        },
        { passive: true, capture: true }
      );
      window.addEventListener(
        "mouseup",
        () => {
          const el = document.getElementById("pw-demo-cursor");
          if (el) el.classList.remove("is-down");
        },
        { passive: true, capture: true }
      );
    };

    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", install, { once: true });
    } else {
      install();
    }
  };
}

async function main() {
  let browser;
  let context;
  try {
    browser = await chromium.launch({
      ...(CHROME_PATH ? { executablePath: CHROME_PATH } : {}),
      headless: HEADLESS,
      args: [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu-sandbox",
      ],
    });

    context = await browser.newContext({
      viewport: VIEWPORT,
      deviceScaleFactor: 1,
      recordVideo: {
        dir: RAW_VIDEO_DIR,
        size: VIEWPORT,
      },
    });

    await context.addInitScript(buildOverlayInitScript());

    const page = await context.newPage();
    page.setDefaultTimeout(15000);

    page.on("pageerror", (err) => {
      pageErrors.push(err.message);
      console.error("[PAGEERROR]", err.message);
    });

    page.on("console", (msg) => {
      if (msg.type() === "error") {
        const text = msg.text();
        // Ignore harmless external Google Maps tile/offline failures inside headless
        if (text.includes("maps.google.com") || text.includes("googleapis")) {
          return;
        }
        consoleErrors.push(text);
        console.error("[CONSOLE.ERROR]", text);
      }
    });

    page.on("response", async (res) => {
      const url = res.url();
      const status = res.status();
      if (!url.includes("/api/v1/")) {
        if (status >= 400 && !url.includes("maps.google.com") && !url.includes("googleapis")) {
          console.log(`[STATIC ${status}] ${url}`);
        }
        return;
      }
      if (status >= 400) {
        let snippet = "";
        try {
          snippet = (await res.text()).slice(0, 220);
        } catch {}
        apiErrors.push({ method: res.request().method(), status, url, snippet });
        console.error(`[API ${status}] ${res.request().method()} ${url} ${snippet}`);
        return;
      }

      // Check zero PII leakage for non-organizer roles
      if (
        (activeRole === "public" ||
          activeRole === "coordinator" ||
          activeRole === "volunteer") &&
        !url.includes("/auth/login") &&
        !url.includes("/auth/me")
      ) {
        try {
          const ct = res.headers()["content-type"] || "";
          if (ct.includes("application/json")) {
            const body = await res.text();
            if (
              body.includes('"pii"') ||
              body.includes("@gmail.com") ||
              body.includes("+373")
            ) {
              piiLeaks.push({ role: activeRole, url });
              console.error(`[PII LEAK] role=${activeRole} url=${url}`);
            }
          }
        } catch {}
      }
    });

    // ------------------------------------------------------------------
    // SCENE 1: 4-Role Sign In (/login)
    // ------------------------------------------------------------------
    logScene("1 / 8 · 4-Role Sign In (/login)");
    await page.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
    await page.mouse.move(curX, curY);
    await setCaption(page, "1 / 8 · 4-Role Sign In (Admin, Organizer, Coordinator, Volunteer)");
    await sleep(3000);

    const orgCard = page
      .getByRole("button")
      .filter({ hasText: "Organizer" })
      .filter({ hasText: "Full access + PII" });
    await smoothClick(page, orgCard, { postWait: 900 });
    await page.waitForURL("**/shifts", { timeout: 15000 });
    activeRole = "organizer";
    await sleep(900);
    await smoothClick(
      page,
      page.locator("header nav").getByRole("link", { name: "Import" }),
      { postWait: 900 }
    );
    await page.waitForURL("**/import", { timeout: 15000 });

    // ------------------------------------------------------------------
    // SCENE 2: Organizer — Real CSV Import & Deduplication (/import) [KEY]
    // ------------------------------------------------------------------
    logScene("2 / 8 · Organizer — Real CSV Import & Deduplication (/import)");
    await setCaption(
      page,
      "2 / 8 · Organizer · Uploading real ture.csv & voluntari.csv (SQLite)"
    );
    await sleep(1800);

    const chooseButtons = page.getByRole("button", { name: "Choose CSV" });
    await smoothUpload(page, chooseButtons.nth(0), "#shifts-csv-input", TURE_CSV);
    await page.getByText(/14/).first().waitFor({ state: "visible", timeout: 15000 });
    await sleep(2800);

    await setCaption(
      page,
      "2 / 8 · Organizer · Merging duplicates & parsing Disponibilitate"
    );
    await smoothUpload(
      page,
      chooseButtons.nth(1),
      "#volunteers-csv-input",
      VOLUNTARI_CSV
    );
    await page.getByText("120").first().waitFor({ state: "visible", timeout: 20000 });
    // Smoothly frame the full Volunteers Import Report Card (150 -> 120 unique)
    await setCaption(
      page,
      "2 / 8 · Import Report · 150 rows merged → 120 unique volunteers"
    );
    await smoothScrollBy(page, 300, 1100);
    await sleep(4800);

    await setCaption(
      page,
      "2 / 8 · Volunteers Directory · PII visible exclusively to Organizer"
    );
    await smoothScrollBy(page, 460, 1500);
    await sleep(3800);

    await smoothScrollTo(page, 0, 1300);
    await sleep(600);
    await smoothClick(
      page,
      page.locator("header nav").getByRole("link", { name: "Shifts" }),
      { postWait: 900 }
    );
    await page.waitForURL("**/shifts", { timeout: 15000 });

    // ------------------------------------------------------------------
    // SCENE 3: MRV Auto-Assign & Shift Coverage (/shifts) [KEY]
    // ------------------------------------------------------------------
    logScene("3 / 8 · MRV Auto-Assign & Shift Coverage (/shifts)");
    await setCaption(
      page,
      "3 / 8 · Shifts & Coverage · Before MRV Auto-Assign"
    );
    await page.getByText("Total shifts").waitFor({ state: "visible", timeout: 15000 });
    await sleep(2400);

    await smoothClick(page, page.getByRole("button", { name: "Auto-Assign" }), {
      postWait: 700,
    });
    await setCaption(page, "3 / 8 · Auto-Assign Options · Frozen check-ins supported");
    await sleep(2200);

    await smoothClick(
      page,
      page.getByRole("button", { name: /Reset & Reassign All/i }),
      { postWait: 1100 }
    );
    await page
      .getByText(/Auto-assign summary:/i)
      .waitFor({ state: "visible", timeout: 15000 });
    await setCaption(
      page,
      "3 / 8 · MRV Auto-Assign Complete · Min/Max & availability respected"
    );
    await sleep(4600);

    await smoothScrollBy(page, 640, 1650);
    await sleep(3200);

    await signOut(page);

    // ------------------------------------------------------------------
    // SCENE 4: Coordinator — Mobile Check-in & Zero PII [KEY]
    // ------------------------------------------------------------------
    logScene("4 / 8 · Coordinator — Check-in & Zero PII (/checkin)");
    await setCaption(page, "4 / 8 · Switching to Coordinator (strictly zero PII)");
    await sleep(1400);
    const coordCard = page
      .getByRole("button")
      .filter({ hasText: "Coordinator" })
      .filter({ hasText: "No PII" });
    await smoothClick(page, coordCard, { postWait: 1000 });
    await page.waitForURL("**/checkin", { timeout: 15000 });
    activeRole = "coordinator";
    await sleep(2800);

    // Pick first shift link with assigned volunteers
    const shiftLinks = page.locator('a[href^="/checkin/"]');
    const linkCount = await shiftLinks.count();
    let chosenShift = shiftLinks.first();
    for (let i = 0; i < linkCount; i++) {
      const txt = await shiftLinks.nth(i).innerText();
      // Prefer a shift showing >= 3 assigned (e.g. "0 / 5" or "0/5")
      const m = txt.match(/(\d+)\s*\/\s*(\d+)/);
      if (m && Number(m[2]) >= 3) {
        chosenShift = shiftLinks.nth(i);
        break;
      }
    }
    await smoothClick(page, chosenShift, { postWait: 1100 });
    await page.waitForURL("**/checkin/*", { timeout: 15000 });
    await page
      .locator('button[aria-pressed]')
      .filter({ hasText: /^Present$/ })
      .first()
      .waitFor({ state: "visible", timeout: 15000 });
    await setCaption(
      page,
      "4 / 8 · Shift Check-in Roster · Zero PII sent by server"
    );
    await sleep(3000);

    // Volunteer #1 -> Present (use button[aria-pressed] to skip top status filter pills!)
    const presentButtons = page
      .locator('button[aria-pressed]')
      .filter({ hasText: /^Present$/ });
    await smoothClick(page, presentButtons.nth(0), { postWait: 2400 });

    // Volunteer #2 -> Late -> 30m chip
    const lateButtons = page
      .locator('button[aria-pressed]')
      .filter({ hasText: /^Late$/ });
    if ((await lateButtons.count()) >= 2) {
      await setCaption(
        page,
        "4 / 8 · Late Check-in · Instant worked-hours recalculation"
      );
      await smoothClick(page, lateButtons.nth(1), { postWait: 1800 });
      const chip30 = page.getByRole("button", { name: /^30\s*m$/i }).first();
      if (await chip30.isVisible().catch(() => false)) {
        await smoothClick(page, chip30, { postWait: 3400 });
      } else {
        await sleep(2800);
      }
    }

    // Volunteer #3 -> Absent
    const absentButtons = page
      .locator('button[aria-pressed]')
      .filter({ hasText: /^Absent$/ });
    if ((await absentButtons.count()) >= 3) {
      await setCaption(
        page,
        "4 / 8 · Absent · Live active_count updated immediately"
      );
      await smoothClick(page, absentButtons.nth(2), { postWait: 2800 });
    }

    // Briefly open QR Scan modal if button exists
    await smoothScrollTo(page, 0, 1000);
    const qrBtn = page.getByRole("button", { name: /QR/i }).first();
    if (await qrBtn.isVisible().catch(() => false)) {
      await setCaption(page, "4 / 8 · Offline QR Check-in Scanner (3 modes)");
      await smoothClick(page, qrBtn, { postWait: 2400 });
      await page.keyboard.press("Escape");
      await sleep(700);
    }

    await signOut(page);

    // ------------------------------------------------------------------
    // SCENE 5: Public Live Schedule (No Login, Zero PII) [KEY]
    // ------------------------------------------------------------------
    logScene("5 / 8 · Public Live Schedule (/schedule)");
    await setCaption(
      page,
      "5 / 8 · Public Live Schedule · No login required, zero PII"
    );
    await smoothClick(
      page,
      page.getByRole("link", { name: /View public schedule/i }),
      { postWait: 1100 }
    );
    await page.waitForURL("**/schedule", { timeout: 15000 });
    await page.getByText("TOTAL WORKED HOURS").waitFor({ state: "visible", timeout: 15000 });
    activeRole = "public";
    await sleep(4200);

    await smoothScrollBy(page, 680, 1750);
    await sleep(3400);
    await smoothScrollTo(page, 0, 1200);

    // ------------------------------------------------------------------
    // SCENE 6: V3 Multi-Event Catalog, Maps, Staff Profiles, Trainings & Charter
    // ------------------------------------------------------------------
    logScene("6 / 8 · V3 Multi-Event, Maps, Staff Profiles, Trainings & Charter");
    await setCaption(page, "6 / 8 · V3 Multi-Event Catalog & Search");
    await smoothClick(
      page,
      page.locator("header nav").getByRole("link", { name: "Events" }),
      { postWait: 1000 }
    );
    await page.waitForURL("**/events", { timeout: 15000 });
    await sleep(2800);

    const openEventLink = page.locator('a[href="/events/evt_default"]').first();
    if (await openEventLink.isVisible().catch(() => false)) {
      await smoothClick(page, openEventLink, { postWait: 1100 });
    } else {
      const anyEvent = page.locator('a[href^="/events/"]').first();
      await smoothClick(page, anyEvent, { postWait: 1100 });
    }
    await page.waitForURL("**/events/*", { timeout: 15000 });
    await setCaption(page, "6 / 8 · Event Detail · Completeness checklist & info");
    await sleep(2400);

    await setCaption(
      page,
      "6 / 8 · Venue & Post Maps (Google Maps embed + offline fallback)"
    );
    await smoothScrollBy(page, 660, 1700);
    await sleep(3800);

    const staffLink = page.locator('a[href^="/staff/"]').first();
    if (await staffLink.isVisible().catch(() => false)) {
      await setCaption(page, "6 / 8 · Public Staff Profile (zero volunteer PII)");
      await smoothClick(page, staffLink, { postWait: 1100 });
      await sleep(2800);
    }

    await setCaption(page, "6 / 8 · Voluntary Anonymous Trainings Catalog");
    await smoothClick(
      page,
      page.locator("header nav").getByRole("link", { name: "Trainings" }),
      { postWait: 1000 }
    );
    await page.waitForURL("**/trainings", { timeout: 15000 });
    await sleep(2400);

    await setCaption(page, "6 / 8 · Platform Code of Conduct (Charter)");
    await smoothClick(
      page,
      page.locator("header nav").getByRole("link", { name: "Charter" }),
      { postWait: 1000 }
    );
    await page.waitForURL("**/charter", { timeout: 15000 });
    await sleep(2200);

    // ------------------------------------------------------------------
    // SCENE 7: Volunteer — Guide, My Shifts, QR Pass & Community [KEY]
    // ------------------------------------------------------------------
    logScene("7 / 8 · Volunteer — Guide, My Shifts, QR Pass & Community");
    await setCaption(page, "7 / 8 · Signing in as Volunteer");
    await smoothClick(
      page,
      page.locator("header").getByRole("link", { name: "Sign In" }),
      { postWait: 900 }
    );
    await page.waitForURL("**/login", { timeout: 15000 });
    await sleep(1000);

    const volCard = page
      .getByRole("button")
      .filter({ hasText: "Volunteer" })
      .filter({ hasText: "Personal pass" });
    await smoothClick(page, volCard, { postWait: 1100 });
    await page.waitForURL("**/my-schedule", { timeout: 15000 });
    activeRole = "volunteer";
    await sleep(900);

    // Handle Bee Mascot Onboarding Guide if auto-opened
    const guideTitle = page.getByText("Quick Volunteer Guide");
    if (await guideTitle.isVisible().catch(() => false)) {
      await setCaption(
        page,
        "7 / 8 · Dismissible 3-Step Onboarding Guide (Bee Mascot)"
      );
      await sleep(1800);
      await smoothClick(page, page.getByRole("button", { name: "Next" }), {
        postWait: 1700,
      });
      await smoothClick(page, page.getByRole("button", { name: "Next" }), {
        postWait: 1700,
      });
      await smoothClick(page, page.getByRole("button", { name: "Got it" }), {
        postWait: 800,
      });
    }

    await setCaption(
      page,
      "7 / 8 · My Shifts · Personal schedule & 72h confirmation"
    );
    await sleep(3400);

    await setCaption(
      page,
      "7 / 8 · Personal QR Check-in Pass (ID-only, zero PII)"
    );
    await smoothScrollBy(page, 560, 1550);
    await sleep(3400);

    await smoothScrollTo(page, 0, 1100);
    await setCaption(
      page,
      "7 / 8 · Community · P2P Shift Swap Board"
    );
    await smoothClick(
      page,
      page.locator("header nav").getByRole("link", { name: "Community" }),
      { postWait: 1000 }
    );
    await page.waitForURL("**/community", { timeout: 15000 });
    await sleep(2600);

    await setCaption(
      page,
      "7 / 8 · Community · Daily 5×5 Route Puzzle (between events)"
    );
    await smoothClick(
      page,
      page.getByRole("tab", { name: /Daily Route Puzzle/i }),
      { postWait: 1100 }
    );
    await page.getByRole("grid", { name: "Daily route puzzle grid" }).waitFor({
      state: "visible",
      timeout: 15000,
    });
    await sleep(1800);

    // Locate waypoint 1 cell and smoothly click 3 valid adjacent cells
    const wp1 = page.locator('[aria-label*="waypoint 1"]').first();
    const wp1Label = (await wp1.getAttribute("aria-label")) || "";
    const match = wp1Label.match(/Row (\d+) column (\d+)/);
    if (match) {
      let r = Number(match[1]);
      let c = Number(match[2]);
      const visited = new Set([`${r},${c}`]);
      const dirs = [
        [0, 1],
        [1, 0],
        [0, -1],
        [-1, 0],
      ];
      for (let step = 0; step < 3; step++) {
        let moved = false;
        for (const [dr, dc] of dirs) {
          const nr = r + dr;
          const nc = c + dc;
          if (nr < 1 || nr > 5 || nc < 1 || nc > 5) continue;
          if (visited.has(`${nr},${nc}`)) continue;
          const cellBtn = page
            .locator(`[aria-label^="Row ${nr} column ${nc}"]`)
            .first();
          const label = (await cellBtn.getAttribute("aria-label")) || "";
          // Avoid jumping straight onto a higher waypoint (> next expected)
          const wpMatch = label.match(/waypoint (\d+)/);
          if (wpMatch && Number(wpMatch[1]) > 2) continue;
          await smoothClick(page, cellBtn, {
            postWait: 520,
            hoverWait: 180,
            moveDuration: 360,
          });
          visited.add(`${nr},${nc}`);
          r = nr;
          c = nc;
          moved = true;
          break;
        }
        if (!moved) break;
      }
      await sleep(2400);
    }

    await signOut(page);

    // ------------------------------------------------------------------
    // SCENE 8: Admin Governance Panel (/admin/accounts)
    // ------------------------------------------------------------------
    logScene("8 / 8 · Admin Governance Panel (/admin/accounts)");
    await setCaption(
      page,
      "8 / 8 · Admin Governance · Exclusive platform account control (Variant A)"
    );
    await sleep(1000);
    const adminCard = page
      .getByRole("button")
      .filter({ hasText: "Admin" })
      .filter({ hasText: "Governance" });
    await smoothClick(page, adminCard, { postWait: 1100 });
    await page.waitForURL("**/admin/accounts", { timeout: 15000 });
    activeRole = "admin";
    await sleep(3600);

    await smoothScrollBy(page, 320, 1300);
    await sleep(2600);

    const rawVideo = page.video();
    await context.close();
    context = undefined;

    if (rawVideo) {
      const savedPath = await rawVideo.path();
      fs.copyFileSync(savedPath, FINAL_WEBM);
      console.log(`VIDEO_SAVED=${FINAL_WEBM}`);
    }

    const totalSec = ((Date.now() - tStart) / 1000).toFixed(1);
    console.log("--- SUMMARY ---");
    console.log(`TOTAL_DURATION_SEC=${totalSec}`);
    console.log(`PAGE_ERRORS=${pageErrors.length}`);
    console.log(`CONSOLE_ERRORS=${consoleErrors.length}`);
    console.log(`API_ERRORS=${apiErrors.length}`);
    console.log(`PII_LEAKS=${piiLeaks.length}`);
    console.log("SCENES=" + JSON.stringify(sceneLog));

    if (pageErrors.length > 0 || apiErrors.length > 0 || piiLeaks.length > 0) {
      console.error("ISSUES_FOUND", { pageErrors, apiErrors, piiLeaks });
      process.exitCode = 2;
    }
  } finally {
    if (context) await context.close().catch(() => {});
    if (browser) await browser.close().catch(() => {});
  }
}

main().catch((err) => {
  console.error("RECORDING_FAILED:", err);
  process.exit(1);
});
