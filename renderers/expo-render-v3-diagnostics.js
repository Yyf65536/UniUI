#!/usr/bin/env node

const fs = require("fs");
const http = require("http");
const net = require("net");
const path = require("path");
const { spawn, spawnSync } = require("child_process");
const { captureDiagnostics } = require("./capture-diagnostics-v3");
const { withRunnerGuard } = require("./runner-guard");
const { installAssets, assetEvidence } = require("./common-assets");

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
    width: null,
    height: null,
    timeoutMs: 60000,
    startCommand: null,
    typecheck: true,
    assetCatalog: null,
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
      case "--width":
      case "--height":
        if (value === true) throw new Error(`${key} requires an integer value`);
        args[key.slice(2)] = Number(value);
        break;
      case "--timeout":
      case "--timeout-ms":
        args.timeoutMs = Number(value);
        break;
      case "--start-command":
        args.startCommand = String(value);
        break;
      case "--skip-typecheck":
        args.typecheck = false;
        break;
      case "--asset-catalog":
        if (value === true) throw new Error('--asset-catalog requires a path');
        args.assetCatalog = String(value);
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
  if ((args.width === null) !== (args.height === null)) {
    throw new Error("--width and --height must be supplied together");
  }
  if (args.width !== null && (![args.width, args.height].every(v => Number.isInteger(v) && v > 0))) {
    throw new Error("--width and --height must be positive integers");
  }
  args.viewport = args.width === null ? { ...DEVICE_PRESETS[args.device] } : { width: args.width, height: args.height };
  return args;
}

function copyGeneratedComponent(componentPath, expoDir, componentDest) {
  const source = path.resolve(componentPath);
  const dest = path.resolve(expoDir, componentDest);
  if (!fs.existsSync(source)) {
    throw new Error(`Component file does not exist: ${source}`);
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  const previous = fs.existsSync(dest) ? fs.readFileSync(dest) : null;
  fs.copyFileSync(source, dest);
  return { dest, previous };
}

function restoreGeneratedComponent(state) {
  if (state.previous === null) {
    fs.rmSync(state.dest, { force: true });
  } else {
    fs.writeFileSync(state.dest, state.previous);
  }
}

function localToolCommand(expoDir, tool, args) {
  const entry = { expo: 'expo/bin/cli', tsc: 'typescript/bin/tsc' }[tool];
  if (!entry) throw new Error('Unknown local renderer tool');
  return [process.execPath, path.join(expoDir, 'node_modules', entry), ...args];
}

function spawnExpo(expoDir, port, startCommand) {
  // Use the installed project CLI with the already running Node binary.
  // No global npm/npx requirement and no implicit package installation.
  const [command, ...args] = startCommand ? [startCommand]
    : localToolCommand(expoDir, 'expo', ['start', '--web', '--port', String(port)]);
  const childEnv = {
    ...process.env,
    BROWSER: "none",
    CI: "true",
    EXPO_NO_TELEMETRY: "1",
  };
  delete childEnv.NO_COLOR;
  delete childEnv.FORCE_COLOR;
  const child = spawn(command, args, {
    cwd: expoDir,
    shell: Boolean(startCommand),
    detached: process.platform !== "win32",
    stdio: ["ignore", "pipe", "pipe"],
    env: childEnv,
  });

  child.rendererErrors = [];
  const record = (chunk, stream) => {
    const message = chunk.toString();
    stream.write(`[expo] ${message}`);
    if (/Bundling failed|Unable to resolve|TransformError|Metro error/i.test(message)) {
      child.rendererErrors.push(message.trim());
    }
  };
  child.stdout.on("data", (chunk) => record(chunk, process.stdout));
  child.stderr.on("data", (chunk) => record(chunk, process.stderr));
  return child;
}

function runTypeCheck(expoDir, timeoutMs) {
  const [command, ...args] = localToolCommand(expoDir, 'tsc', ['--noEmit', '--pretty', 'false']);
  const result = spawnSync(command, args, {
    cwd: expoDir,
    encoding: "utf8",
    timeout: timeoutMs,
    env: { ...process.env, CI: "true" },
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(`TypeScript check failed:\n${result.stdout || ""}${result.stderr || ""}`);
  }
  console.log("TypeScript check passed");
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

async function waitForServer(url, timeoutMs, child) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (await probe(url)) return;
    if (child.exitCode !== null) {
      throw new Error(`Expo server exited before becoming ready (status ${child.exitCode})`);
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(`Timed out waiting for Expo server: ${url}`);
}

async function terminateProcessTree(child) {
  if (!child || child.exitCode !== null) return;
  if (process.platform === "win32") {
    const killer = spawn("taskkill", ["/pid", String(child.pid), "/t", "/f"], { stdio: "ignore" });
    await new Promise((resolve) => {
      killer.once("error", resolve);
      killer.once("exit", resolve);
    });
    return;
  }
  try {
    process.kill(-child.pid, "SIGTERM");
  } catch (_) {
    child.kill("SIGTERM");
  }
  await new Promise((resolve) => setTimeout(resolve, 1000));
  try {
    process.kill(-child.pid, 0);
    process.kill(-child.pid, "SIGKILL");
  } catch (_) {
    // The process group exited cleanly.
  }
}

async function renderUnlocked(args) {
  const { chromium } = require("playwright");
  const expoDir = path.resolve(args.expoDir);
  const outputDir = path.resolve(args.outputDir);
  fs.mkdirSync(outputDir, { recursive: true });

  // An unrelated listener must not be mistaken for this generated app.
  await new Promise((resolve, reject) => {
    const probeServer = net.createServer();
    probeServer.once("error", (error) => reject(new Error("EXPO_PORT_UNAVAILABLE: " + error.code)));
    probeServer.listen(args.port, "127.0.0.1", () => probeServer.close(resolve));
  });

  const generatedState = copyGeneratedComponent(args.component, expoDir, args.componentDest);
  console.log(`Copied component to ${generatedState.dest}`);

  const url = `http://127.0.0.1:${args.port}`;
  let expoProcess = null;
  let browser = null;

  try {
    if (args.typecheck) runTypeCheck(expoDir, args.timeoutMs);
    expoProcess = spawnExpo(expoDir, args.port, args.startCommand);
    await waitForServer(url, args.timeoutMs, expoProcess);

    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage();
    const assetState = await installAssets(page, args.assetCatalog);
    const pageErrors = [];
    page.on("pageerror", (error) => pageErrors.push(error.message));
    await page.setViewportSize(args.viewport);
    await page.goto(url, { waitUntil: "networkidle", timeout: args.timeoutMs });
    await page.waitForSelector("#root, [data-testid='app-root']", { timeout: args.timeoutMs });
    await page.waitForTimeout(1500);
    if (expoProcess.rendererErrors.length || pageErrors.length) {
      throw new Error([
        ...expoProcess.rendererErrors,
        ...pageErrors,
      ].join("\n"));
    }

    const basename = path.basename(args.component, path.extname(args.component));
    const screenshotPath = path.join(outputDir, `${basename}.png`);
    const diagnostics = await captureDiagnostics(page);
    const assets = await assetEvidence(page, assetState);
    await page.screenshot({ path: screenshotPath, fullPage: false, animations: "disabled" });
    fs.writeFileSync(path.join(outputDir, `${basename}.json`), JSON.stringify({
      renderer: "react-native-expo-web",
      source: path.resolve(args.component),
      device: args.device,
      ...args.viewport,
      viewportSource: args.width === null ? "device-preset" : "explicit-canvas",
      screenshot: screenshotPath,
      typechecked: args.typecheck,
      pageErrors,
      diagnostics,
      assets,
      browserVersion: browser.version(),
    }, null, 2));
    console.log(`Screenshot saved to ${screenshotPath}`);
  } finally {
    if (browser) await browser.close();
    await terminateProcessTree(expoProcess);
    restoreGeneratedComponent(generatedState);
  }
}

async function render(args) {
  return withRunnerGuard(args.expoDir, () => renderUnlocked(args));
}

if (require.main === module) {
  render(parseArgs(process.argv.slice(2))).catch((error) => {
    console.error(error);
    process.exit(1);
  });
}

module.exports = { parseArgs, render, localToolCommand };
