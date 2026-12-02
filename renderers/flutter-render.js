#!/usr/bin/env node

const fs = require("fs");
const http = require("http");
const path = require("path");
const { spawnSync } = require("child_process");
const { chromium } = require("playwright");
const { captureDiagnostics } = require("./capture-diagnostics");
const { withRunnerGuard } = require("./runner-guard");

function parseArgs(argv) {
  const args = {
    source: null,
    flutterDir: path.join(__dirname, "flutter-runner"),
    outputDir: "outputs/render",
    width: 375,
    height: 812,
    timeoutMs: 180000,
    pubGet: "auto",
  };
  const tokens = [...argv];
  if (tokens.length && !tokens[0].startsWith("--")) args.source = tokens.shift();
  while (tokens.length) {
    const key = tokens.shift();
    const value = tokens[0] && !tokens[0].startsWith("--") ? tokens.shift() : true;
    switch (key) {
      case "--flutter-dir": args.flutterDir = String(value); break;
      case "--output":
      case "--output-dir": args.outputDir = String(value); break;
      case "--width": args.width = Number(value); break;
      case "--height": args.height = Number(value); break;
      case "--timeout":
      case "--timeout-ms": args.timeoutMs = Number(value); break;
      case "--pub-get": args.pubGet = true; break;
      case "--skip-pub-get": args.pubGet = false; break;
      default: throw new Error(`Unknown argument: ${key}`);
    }
  }
  if (!args.source) throw new Error("Usage: node renderers/flutter-render.js <main.dart> --flutter-dir <project>");
  return args;
}

function run(command, commandArgs, cwd, timeoutMs) {
  const result = spawnSync(command, commandArgs, {
    cwd,
    encoding: "utf8",
    stdio: "pipe",
    timeout: timeoutMs,
    env: { ...process.env, CI: "true", FLUTTER_SUPPRESS_ANALYTICS: "true" },
  });
  if (result.stdout) process.stdout.write(result.stdout);
  if (result.stderr) process.stderr.write(result.stderr);
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${command} exited with status ${result.status}`);
}

function contentType(filePath) {
  const ext = path.extname(filePath);
  return ({
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".wasm": "application/wasm",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
  })[ext] || "application/octet-stream";
}

function startStaticServer(root) {
  const server = http.createServer((request, response) => {
    const pathname = decodeURIComponent(new URL(request.url, "http://127.0.0.1").pathname);
    const relative = pathname === "/" ? "index.html" : pathname.replace(/^\/+/, "");
    const candidate = path.resolve(root, relative);
    if (!candidate.startsWith(`${path.resolve(root)}${path.sep}`) || !fs.existsSync(candidate)) {
      response.writeHead(404);
      response.end("Not found");
      return;
    }
    response.writeHead(200, { "Content-Type": contentType(candidate), "Cache-Control": "no-store" });
    fs.createReadStream(candidate).pipe(response);
  });
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => resolve(server));
  });
}

async function render(args) {
  const source = path.resolve(args.source);
  const flutterDir = path.resolve(args.flutterDir);
  const outputDir = path.resolve(args.outputDir);
  const generated = path.join(flutterDir, "lib", "generated.dart");
  if (!fs.existsSync(source)) throw new Error(`Dart source does not exist: ${source}`);
  if (!fs.existsSync(path.join(flutterDir, "pubspec.yaml"))) throw new Error(`Flutter runner is missing: ${flutterDir}`);
  fs.mkdirSync(path.dirname(generated), { recursive: true });
  fs.mkdirSync(outputDir, { recursive: true });
  fs.copyFileSync(source, generated);

  const packageConfig = path.join(flutterDir, ".dart_tool", "package_config.json");
  if (args.pubGet === true || (args.pubGet === "auto" && !fs.existsSync(packageConfig))) {
    run("flutter", ["pub", "get"], flutterDir, args.timeoutMs);
  }
  run("flutter", ["analyze", "--no-fatal-infos", "lib/generated.dart"], flutterDir, args.timeoutMs);
  run("flutter", ["build", "web", "--release", "--no-wasm-dry-run", "--target", "lib/generated.dart"], flutterDir, args.timeoutMs);

  const server = await startStaticServer(path.join(flutterDir, "build", "web"));
  const address = server.address();
  const url = `http://127.0.0.1:${address.port}`;
  let browser;
  try {
    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage({ viewport: { width: args.width, height: args.height } });
    const consoleErrors = [];
    const pageErrors = [];
    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("pageerror", (error) => pageErrors.push(error.stack || error.message));
    await page.goto(url, { waitUntil: "networkidle", timeout: args.timeoutMs });
    await page.waitForSelector("flt-glass-pane, flutter-view", { timeout: args.timeoutMs });
    await page.waitForTimeout(1500);
    const basename = path.basename(source, path.extname(source));
    const screenshot = path.join(outputDir, `${basename}.png`);
    const diagnostics = await captureDiagnostics(page);
    // Flutter canvas pixels are not semantic HTML controls; DOM checks cannot
    // establish whether its painted widgets extend beyond the viewport.
    diagnostics.semanticOverflowSupported = false;
    await page.screenshot({ path: screenshot, fullPage: false, animations: "disabled" });
    fs.writeFileSync(path.join(outputDir, `${basename}.json`), JSON.stringify({
      renderer: "flutter-web",
      source,
      width: args.width,
      height: args.height,
      screenshot,
      consoleErrors,
      pageErrors,
      diagnostics,
      browserVersion: browser.version(),
    }, null, 2));
    console.log(`Screenshot saved to ${screenshot}`);
    if (pageErrors.length) {
      throw new Error(`Flutter page error(s):\n${pageErrors.join("\n")}`);
    }
  } finally {
    if (browser) await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
}

async function renderRestoringRunner(args) {
  return withRunnerGuard(args.flutterDir, async () => {
    const generated = path.resolve(args.flutterDir, "lib", "generated.dart");
    const previous = fs.existsSync(generated) ? fs.readFileSync(generated) : null;
    try {
      return await render(args);
    } finally {
      if (previous === null) fs.rmSync(generated, { force: true });
      else fs.writeFileSync(generated, previous);
    }
  });
}

renderRestoringRunner(parseArgs(process.argv.slice(2))).catch((error) => {
  console.error(error);
  process.exit(1);
});
