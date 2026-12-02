#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium } = require("playwright");
const { captureDiagnostics } = require("./capture-diagnostics");

function parseArgs(argv) {
  const args = {
    html: null,
    outputDir: "outputs/render",
    width: 1280,
    height: 960,
    timeoutMs: 60000,
    fullPage: false,
  };

  const tokens = [...argv];
  if (tokens.length && !tokens[0].startsWith("--")) {
    args.html = tokens.shift();
  }

  while (tokens.length) {
    const key = tokens.shift();
    const value = tokens[0] && !tokens[0].startsWith("--") ? tokens.shift() : true;
    switch (key) {
      case "--html":
        args.html = String(value);
        break;
      case "--output":
      case "--output-dir":
        args.outputDir = String(value);
        break;
      case "--width":
        args.width = Number(value);
        break;
      case "--height":
        args.height = Number(value);
        break;
      case "--timeout":
      case "--timeout-ms":
        args.timeoutMs = Number(value);
        break;
      case "--full-page":
        args.fullPage = value === true || value === "true";
        break;
      default:
        throw new Error(`Unknown argument: ${key}`);
    }
  }

  if (!args.html) {
    throw new Error("Usage: node renderers/html-render.js <page.html> --output-dir <dir>");
  }
  return args;
}

async function render(args) {
  const startedAt = new Date();
  const startedMs = Date.now();
  const htmlPath = path.resolve(args.html);
  const outputDir = path.resolve(args.outputDir);
  if (!fs.existsSync(htmlPath)) {
    throw new Error(`HTML file does not exist: ${htmlPath}`);
  }
  fs.mkdirSync(outputDir, { recursive: true });

  const basename = path.basename(htmlPath, path.extname(htmlPath));
  const screenshotPath = path.join(outputDir, `${basename}.png`);

  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: args.width, height: args.height } });
    const consoleErrors = [];
    const pageErrors = [];
    const failedRequests = [];
    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("pageerror", (error) => pageErrors.push(error.stack || error.message));
    page.on("requestfailed", (request) => {
      failedRequests.push({
        url: request.url(),
        error: request.failure()?.errorText || "unknown error",
      });
    });
    await page.goto(pathToFileURL(htmlPath).href, { waitUntil: "networkidle", timeout: args.timeoutMs });
    await page.waitForTimeout(1000);
    const diagnostics = await captureDiagnostics(page);
    await page.screenshot({ path: screenshotPath, fullPage: args.fullPage, animations: "disabled" });
    fs.writeFileSync(path.join(outputDir, `${basename}.json`), JSON.stringify({
      renderer: "html-playwright",
      source: htmlPath,
      width: args.width,
      height: args.height,
      fullPage: args.fullPage,
      screenshot: screenshotPath,
      startedAt: startedAt.toISOString(),
      durationMs: Date.now() - startedMs,
      consoleErrors,
      pageErrors,
      failedRequests,
      diagnostics,
      browserVersion: browser.version(),
    }, null, 2));
    console.log(`Screenshot saved to ${screenshotPath}`);
    if (pageErrors.length) {
      throw new Error(`Page JavaScript error(s):\n${pageErrors.join("\n")}`);
    }
  } finally {
    await browser.close();
  }
}

render(parseArgs(process.argv.slice(2))).catch((error) => {
  console.error(error);
  process.exit(1);
});
