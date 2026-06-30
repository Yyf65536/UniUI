#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium } = require("playwright");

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
    const page = await browser.newPage();
    await page.setViewportSize({ width: args.width, height: args.height });
    await page.goto(pathToFileURL(htmlPath).href, { waitUntil: "networkidle", timeout: args.timeoutMs });
    await page.waitForTimeout(1000);
    await page.screenshot({ path: screenshotPath, fullPage: args.fullPage });
    console.log(`Screenshot saved to ${screenshotPath}`);
  } finally {
    await browser.close();
  }
}

render(parseArgs(process.argv.slice(2))).catch((error) => {
  console.error(error);
  process.exit(1);
});
