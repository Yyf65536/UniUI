// Capture native HTML boxes in the geometry contract consumed by Mobile v1.
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

async function capture(page) {
  return page.evaluate(() => {
    const box = rect => [rect.left, rect.top, rect.right, rect.bottom];
    const key = element => element.dataset.uniuiNode ?? element.dataset.uniuiGroup ?? null;
    const dslGeometry = [...document.querySelectorAll("[data-uniui-node], [data-uniui-group]")]
      .map(element => {
        const style = getComputedStyle(element);
        return {
          id: key(element), box: box(element.getBoundingClientRect()),
          text: (element.textContent || "").trim().slice(0, 120),
          css: Object.fromEntries([
            "width", "height", "minWidth", "minHeight", "flexDirection", "flexShrink",
            "flexGrow", "overflow", "position", "fontSize", "lineHeight"
          ].map(name => [name, style[name]])),
        };
      });
    const dslTextFragments = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let text;
    while ((text = walker.nextNode())) {
      if (!text.textContent.trim()) continue;
      const owner = text.parentElement.closest("[data-uniui-node]");
      if (!owner) continue;
      const range = document.createRange();
      range.selectNodeContents(text);
      const lineBoxes = [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0).map(box);
      if (!lineBoxes.length) continue;
      const clips = [];
      for (let el = text.parentElement; el; el = el.parentElement) {
        const { overflowX, overflowY } = getComputedStyle(el);
        if (overflowX !== "visible" || overflowY !== "visible") {
          clips.push({ id: key(el), box: box(el.getBoundingClientRect()), overflowX, overflowY });
        }
      }
      dslTextFragments.push({ id: key(owner), text: text.textContent, lineBoxes, clips });
    }
    return {
      dslGeometry, dslTextFragments,
      viewport: { width: innerWidth, height: innerHeight },
      documentSize: { width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight },
    };
  });
}

async function main() {
  const [file, output, widthArg, heightArg] = process.argv.slice(2);
  const width = Number(widthArg);
  const height = Number(heightArg);
  if (!file || !output || ![width, height].every(n => Number.isInteger(n) && n > 0)) {
    throw new Error("Expected input HTML, new output directory, width and height.");
  }
  fs.mkdirSync(output);
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width, height }, javaScriptEnabled: false });
    const externalRequests = [];
    const source = pathToFileURL(path.resolve(file)).href;
    await page.route("**/*", route => {
      if (route.request().url() === source) return route.continue();
      externalRequests.push(route.request().url());
      return route.abort();
    });
    await page.goto(source, { waitUntil: "load", timeout: 30000 });
    await page.evaluate(() => document.fonts.ready.then(() => true));
    const diagnostics = await capture(page);
    await page.screenshot({ path: path.join(output, "GeneratedScreen.png"), animations: "disabled" });
    fs.writeFileSync(path.join(output, "GeneratedScreen.json"),
      JSON.stringify({ browserVersion: browser.version(), diagnostics, externalRequests }, null, 2));
    if (externalRequests.length) throw new Error("Unexpected external resource in compiled HTML.");
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
