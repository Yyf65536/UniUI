#!/usr/bin/env node

const fs = require("fs");
const http = require("http");
const path = require("path");
const { spawn } = require("child_process");
const { chromium } = require("playwright");

const DEVICE_PRESETS = {
  iphone: { width: 375, height: 812 },
  android: { width: 360, height: 800 },
  tablet: { width: 768, height: 1024 },
};

function parseArgs(argv) {
  const args = {
    component: null,
    expoDir: process.cwd(),
    componentDest: "components/generated/GeneratedComponent.tsx",
    outputDir: "outputs/render",
    port: 8081,
    device: "iphone",
    timeoutMs: 60000,
    startCommand: null,
  };

  const tokens = [...argv];
  if (tokens.length && !tokens[0].startsWith("--")) {
    args.component = tokens.shift();
  }

  while (tokens.length) {
    const key = tokens.shift();
    const value = tokens[0] && !tokens[0].startsWith("--") ? tokens.shift() : true;
    switch (key) {
      case "--expo-dir":
        args.expoDir = String(value);
        break;
      case "--component-dest":
        args.componentDest = String(value);
        break;
      case "--output":
      case "--output-dir":
        args.outputDir = String(value);
        break;
      case "--port":
        args.port = Number(value);
        break;
      case "--device":
        args.device = String(value);
        break;
      case "--timeout":
      case "--timeout-ms":
        args.timeoutMs = Number(value);
        break;
      case "--start-command":
        args.startCommand = String(value);
        break;
      default:
        throw new Error(`Unknown argument: ${key}`);
    }
  }

  if (!args.component) {
    throw new Error("Usage: node renderers/expo-render.js <GeneratedComponent.tsx> --expo-dir <expo-project>");
  }
  if (!DEVICE_PRESETS[args.device]) {
    throw new Error(`Unknown device preset: ${args.device}`);
  }
  return args;
}

function copyGeneratedComponent(componentPath, expoDir, componentDest) {
  const source = path.resolve(componentPath);
  const dest = path.resolve(expoDir, componentDest);
  if (!fs.existsSync(source)) {
    throw new Error(`Component file does not exist: ${source}`);
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.copyFileSync(source, dest);
  return dest;
}

function spawnExpo(expoDir, port, startCommand) {
  const command = startCommand || `npx expo start --web --port ${port}`;
  const child = spawn(command, {
    cwd: expoDir,
    shell: true,
    stdio: ["ignore", "pipe", "pipe"],
    env: {
      ...process.env,
      BROWSER: "none",
      CI: "true",
      EXPO_NO_TELEMETRY: "1",
    },
  });

  child.stdout.on("data", (chunk) => process.stdout.write(`[expo] ${chunk}`));
  child.stderr.on("data", (chunk) => process.stderr.write(`[expo] ${chunk}`));
  return child;
}

function probe(url) {
  return new Promise((resolve) => {
    const request = http.get(url, (response) => {
      response.resume();
      resolve(response.statusCode && response.statusCode < 500);
    });
    request.on("error", () => resolve(false));
    request.setTimeout(1000, () => {
      request.destroy();
      resolve(false);
    });
  });
}

async function waitForServer(url, timeoutMs) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (await probe(url)) return;
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(`Timed out waiting for Expo server: ${url}`);
}

async function render(args) {
  const expoDir = path.resolve(args.expoDir);
  const outputDir = path.resolve(args.outputDir);
  fs.mkdirSync(outputDir, { recursive: true });

  const copiedComponent = copyGeneratedComponent(args.component, expoDir, args.componentDest);
  console.log(`Copied component to ${copiedComponent}`);

  const url = `http://127.0.0.1:${args.port}`;
  const expoProcess = spawnExpo(expoDir, args.port, args.startCommand);
  let browser = null;

  try {
    await waitForServer(url, args.timeoutMs);

    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage();
    await page.setViewportSize(DEVICE_PRESETS[args.device]);
    await page.goto(url, { waitUntil: "networkidle", timeout: args.timeoutMs });
    await page.waitForSelector("#root, [data-testid='app-root']", { timeout: args.timeoutMs });
    await page.waitForTimeout(1500);

    const basename = path.basename(args.component, path.extname(args.component));
    const screenshotPath = path.join(outputDir, `${basename}.png`);
    await page.screenshot({ path: screenshotPath, fullPage: false });
    console.log(`Screenshot saved to ${screenshotPath}`);
  } finally {
    if (browser) await browser.close();
    if (process.platform === "win32") {
      spawn("taskkill", ["/pid", String(expoProcess.pid), "/t", "/f"], { stdio: "ignore" });
    } else {
      expoProcess.kill("SIGTERM");
    }
  }
}

render(parseArgs(process.argv.slice(2))).catch((error) => {
  console.error(error);
  process.exit(1);
});
