#!/usr/bin/env node

const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");
const crypto = require("crypto");

const TARGETS = {
  html: { extensions: new Set([".html", ".htm"]), renderer: "html-render.js" },
  react_native: { extensions: new Set([".tsx", ".ts", ".jsx", ".js"]), renderer: "expo-render.js" },
  flutter: { extensions: new Set([".dart"]), renderer: "flutter-render.js" },
};

const TARGET_ALIASES = {
  web: "html",
  react: "react_native",
  "react-native": "react_native",
  expo: "react_native",
};

function usage() {
  return [
    "Usage:",
    "  node renderers/batch-render.js --target html|react_native|flutter",
    "    --input-dir <generated-code-root> --output-dir <render-root> [options]",
    "",
    "Options:",
    "  --force                 render successful samples again (resume is the default)",
    "  --limit N               process at most N source files",
    "  --width N --height N    explicit viewport for any target (both required)",
    "  --device PRESET         iphone|android|tablet for React Native",
    "  --timeout MS            per renderer phase timeout",
    "  --expo-dir PATH         Expo runner project",
    "  --flutter-dir PATH      Flutter runner project",
    "  --full-page             full-page HTML screenshot",
    "  --skip-typecheck        skip React Native TypeScript check",
    "  --pub-get               force Flutter pub get for every sample",
  ].join("\n");
}

function parseArgs(argv) {
  const args = {
    target: null,
    inputDir: null,
    outputDir: null,
    force: false,
    limit: Infinity,
    width: null,
    height: null,
    device: "iphone",
    timeoutMs: null,
    expoDir: path.join(__dirname, "expo-runner"),
    flutterDir: path.join(__dirname, "flutter-runner"),
    fullPage: false,
    typecheck: true,
    pubGet: false,
  };
  const tokens = [...argv];
  while (tokens.length) {
    const key = tokens.shift();
    const value = tokens[0] && !tokens[0].startsWith("--") ? tokens.shift() : true;
    switch (key) {
      case "--target": args.target = String(value); break;
      case "--input-dir": args.inputDir = String(value); break;
      case "--output":
      case "--output-dir": args.outputDir = String(value); break;
      case "--force": args.force = true; break;
      case "--limit": args.limit = Number(value); break;
      case "--width":
      case "--height":
        if (value === true) throw new Error(`${key} requires an integer value`);
        args[key.slice(2)] = Number(value);
        break;
      case "--device": args.device = String(value); break;
      case "--timeout":
      case "--timeout-ms": args.timeoutMs = Number(value); break;
      case "--expo-dir": args.expoDir = String(value); break;
      case "--flutter-dir": args.flutterDir = String(value); break;
      case "--full-page": args.fullPage = true; break;
      case "--skip-typecheck": args.typecheck = false; break;
      case "--pub-get": args.pubGet = true; break;
      case "--help":
      case "-h": console.log(usage()); process.exit(0); break;
      default: throw new Error(`Unknown argument: ${key}\n\n${usage()}`);
    }
  }
  args.target = TARGET_ALIASES[args.target] || args.target;
  if (!TARGETS[args.target] || !args.inputDir || !args.outputDir) {
    throw new Error(usage());
  }
  if (args.limit !== Infinity && (!Number.isFinite(args.limit) || args.limit < 1)) {
    throw new Error("--limit must be a positive number");
  }
  if ((args.width === null) !== (args.height === null)
      || (args.width !== null && ![args.width, args.height].every(v => Number.isInteger(v) && v > 0))) {
    throw new Error("--width and --height must be supplied together as positive integers");
  }
  return args;
}

function collectSources(root, extensions, excludedRoot) {
  const sources = [];
  function visit(directory) {
    for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
      const candidate = path.join(directory, entry.name);
      if (candidate === excludedRoot || candidate.startsWith(`${excludedRoot}${path.sep}`)) continue;
      if (entry.isDirectory()) visit(candidate);
      else if (entry.isFile() && extensions.has(path.extname(entry.name).toLowerCase())) sources.push(candidate);
    }
  }
  visit(root);
  return sources.sort((a, b) => a.localeCompare(b));
}

function sha256File(filePath) {
  return crypto.createHash("sha256").update(fs.readFileSync(filePath)).digest("hex");
}

function sha256Files(filePaths) {
  const hash = crypto.createHash("sha256");
  for (const filePath of filePaths) {
    hash.update(path.basename(filePath));
    hash.update(fs.readFileSync(filePath));
  }
  return hash.digest("hex");
}

function sourceFingerprint(filePath) {
  const stat = fs.statSync(filePath);
  return { size: stat.size, mtimeMs: stat.mtimeMs, sha256: sha256File(filePath) };
}

function renderConfiguration(args, spec) {
  const rendererPath = path.join(__dirname, spec.renderer);
  const config = {
    target: args.target,
    nodeVersion: process.version,
    rendererSha256: sha256File(rendererPath),
    playwrightLockSha256: sha256File(path.join(__dirname, "..", "package-lock.json")),
  };
  if (args.target === "html") {
    Object.assign(config, {
      width: args.width || 1280,
      height: args.height || 960,
      fullPage: args.fullPage,
    });
  } else if (args.target === "react_native") {
    const expoDir = path.resolve(args.expoDir);
    Object.assign(config, {
      device: args.device,
      width: args.width,
      height: args.height,
      typecheck: args.typecheck,
      expoDir,
      runnerSha256: sha256Files([
        path.join(expoDir, "package-lock.json"),
        path.join(expoDir, "app.json"),
        path.join(expoDir, "App.tsx"),
        path.join(expoDir, "tsconfig.json"),
      ]),
    });
  } else {
    const flutterDir = path.resolve(args.flutterDir);
    Object.assign(config, {
      width: args.width || 375,
      height: args.height || 812,
      flutterDir,
      flutterVersion: process.env.UNIUI_FLUTTER_VERSION || "unknown",
      runnerSha256: sha256Files([
        path.join(flutterDir, "pubspec.yaml"),
        path.join(flutterDir, "pubspec.lock"),
        path.join(flutterDir, "web", "index.html"),
      ]),
    });
  }
  return config;
}

function configurationSignature(config) {
  return crypto.createHash("sha256").update(JSON.stringify(config)).digest("hex");
}

function readSuccessfulStatus(statusPath, screenshotPath, fingerprint, renderSignature) {
  if (!fs.existsSync(statusPath) || !fs.existsSync(screenshotPath)) return false;
  try {
    const previous = JSON.parse(fs.readFileSync(statusPath, "utf8"));
    return previous.status === "success"
      && previous.sourceFingerprint?.sha256 === fingerprint.sha256
      && previous.renderSignature === renderSignature;
  } catch (_) {
    return false;
  }
}

function rendererArgs(args, source, sampleOutput) {
  const shared = [source, "--output-dir", sampleOutput];
  if (args.target === "html") {
    shared.push("--width", String(args.width || 1280), "--height", String(args.height || 960));
    shared.push("--timeout", String(args.timeoutMs || 60000));
    if (args.fullPage) shared.push("--full-page");
  } else if (args.target === "react_native") {
    shared.push("--expo-dir", path.resolve(args.expoDir), "--device", args.device);
    if (args.width !== null) shared.push("--width", String(args.width), "--height", String(args.height));
    shared.push("--timeout", String(args.timeoutMs || 120000));
    if (!args.typecheck) shared.push("--skip-typecheck");
  } else {
    shared.push("--flutter-dir", path.resolve(args.flutterDir));
    shared.push("--width", String(args.width || 375), "--height", String(args.height || 812));
    shared.push("--timeout", String(args.timeoutMs || 180000));
    if (args.pubGet) shared.push("--pub-get");
  }
  return shared;
}

function writeJson(filePath, value) {
  const temporary = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(temporary, `${JSON.stringify(value, null, 2)}\n`);
  try {
    fs.renameSync(temporary, filePath);
  } catch (error) {
    if (process.platform !== "win32") throw error;
    fs.rmSync(filePath, { force: true });
    fs.renameSync(temporary, filePath);
  } finally {
    fs.rmSync(temporary, { force: true });
  }
}

function runBatch(args) {
  const inputDir = path.resolve(args.inputDir);
  const outputDir = path.resolve(args.outputDir);
  if (!fs.existsSync(inputDir) || !fs.statSync(inputDir).isDirectory()) {
    throw new Error(`Input directory does not exist: ${inputDir}`);
  }
  fs.mkdirSync(outputDir, { recursive: true });

  const spec = TARGETS[args.target];
  const renderConfig = renderConfiguration(args, spec);
  const renderSignature = configurationSignature(renderConfig);
  const sources = collectSources(inputDir, spec.extensions, outputDir).slice(0, args.limit);
  if (!sources.length) throw new Error(`No ${args.target} source files found under ${inputDir}`);

  const batchStartedAt = new Date();
  const totals = { discovered: sources.length, attempted: 0, succeeded: 0, failed: 0, skipped: 0 };
  const failures = [];
  const summaryPath = path.join(outputDir, ".batch-summary.json");
  function checkpoint(status, currentSource = null) {
    const now = new Date();
    writeJson(summaryPath, {
      version: 1,
      target: args.target,
      inputDir,
      outputDir,
      status,
      currentSource,
      startedAt: batchStartedAt.toISOString(),
      updatedAt: now.toISOString(),
      finishedAt: status === "running" ? null : now.toISOString(),
      durationMs: now.getTime() - batchStartedAt.getTime(),
      renderConfig,
      renderSignature,
      totals,
      failures,
    });
  }
  checkpoint("running");
  console.log(`Found ${sources.length} ${args.target} source file(s). Resume mode is ${args.force ? "off" : "on"}.`);

  sources.forEach((source, index) => {
    const relative = path.relative(inputDir, source);
    const relativeWithoutExt = relative.slice(0, -path.extname(relative).length);
    const sampleOutput = path.join(outputDir, relativeWithoutExt);
    const basename = path.basename(source, path.extname(source));
    const screenshotPath = path.join(sampleOutput, `${basename}.png`);
    const statusPath = path.join(sampleOutput, ".render-status.json");
    const fingerprint = sourceFingerprint(source);
    fs.mkdirSync(sampleOutput, { recursive: true });

    if (!args.force && readSuccessfulStatus(statusPath, screenshotPath, fingerprint, renderSignature)) {
      totals.skipped += 1;
      console.log(`[${index + 1}/${sources.length}] skip ${relative}`);
      checkpoint("running");
      return;
    }

    totals.attempted += 1;
    const startedAt = new Date();
    const commandArgs = [path.join(__dirname, spec.renderer), ...rendererArgs(args, source, sampleOutput)];
    console.log(`[${index + 1}/${sources.length}] render ${relative}`);
    writeJson(statusPath, {
      version: 1,
      target: args.target,
      source,
      sourceRelative: relative,
      sourceFingerprint: fingerprint,
      renderConfig,
      renderSignature,
      status: "running",
      startedAt: startedAt.toISOString(),
      finishedAt: null,
    });
    checkpoint("running", relative);
    const result = spawnSync(process.execPath, commandArgs, {
      cwd: path.resolve(__dirname, ".."),
      encoding: "utf8",
      env: process.env,
      maxBuffer: 20 * 1024 * 1024,
    });
    const stdout = result.stdout || "";
    const stderr = result.stderr || "";
    fs.writeFileSync(path.join(sampleOutput, "render.stdout.log"), stdout);
    fs.writeFileSync(path.join(sampleOutput, "render.stderr.log"), stderr);
    const success = !result.error && result.status === 0 && fs.existsSync(screenshotPath);
    const status = {
      version: 1,
      target: args.target,
      source,
      sourceRelative: relative,
      sourceFingerprint: fingerprint,
      renderConfig,
      renderSignature,
      status: success ? "success" : "failed",
      startedAt: startedAt.toISOString(),
      finishedAt: new Date().toISOString(),
      durationMs: Date.now() - startedAt.getTime(),
      exitCode: result.status,
      signal: result.signal,
      spawnError: result.error ? result.error.message : null,
      screenshot: fs.existsSync(screenshotPath) ? screenshotPath : null,
      stdoutLog: path.join(sampleOutput, "render.stdout.log"),
      stderrLog: path.join(sampleOutput, "render.stderr.log"),
    };
    writeJson(statusPath, status);

    if (success) {
      totals.succeeded += 1;
      console.log(`  success in ${(status.durationMs / 1000).toFixed(1)}s`);
    } else {
      totals.failed += 1;
      failures.push({ source: relative, statusPath });
      console.error(`  failed in ${(status.durationMs / 1000).toFixed(1)}s; see ${statusPath}`);
    }
    checkpoint("running");
  });

  checkpoint(totals.failed ? "completed_with_failures" : "completed");
  console.log(`Batch complete: ${totals.succeeded} succeeded, ${totals.failed} failed, ${totals.skipped} skipped.`);
  if (totals.failed) process.exitCode = 1;
}

if (require.main === module) {
  try {
    runBatch(parseArgs(process.argv.slice(2)));
  } catch (error) {
    console.error(error.message || error);
    process.exit(1);
  }
}

module.exports = { parseArgs, rendererArgs, renderConfiguration };
