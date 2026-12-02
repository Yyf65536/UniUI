// Offline intrinsic text measurement using the existing renderer's Chromium.
// No source/generated screenshots are changed and no external URLs are loaded.
const fs = require('fs');
const { chromium } = require('playwright');
const SYSTEM = 'system-ui';

async function main() {
  const [input, output] = process.argv.slice(2);
  if (!input || !output || fs.existsSync(output)) throw new Error('NEW_OUTPUT_REQUIRED');
  const tasks = JSON.parse(fs.readFileSync(input, 'utf8'));
  const browser = await chromium.launch({headless:true});
  try {
    const page = await browser.newPage();
    let networkAttempts = 0;
    await page.route('**/*', route => { networkAttempts++; return route.abort(); });
    await page.setContent('<!doctype html><html><body></body></html>');
    const rows = await page.evaluate(async ({tasks, SYSTEM}) => {
      await document.fonts.ready;
      return tasks.map(task => {
        const style = task.style;
        const el = document.createElement('span');
        // Same RN-Web standalone Text defaults and compiler font family mapping.
        el.style.cssText = 'position:absolute;display:inline-block;white-space:pre;word-wrap:normal;margin:0;padding:0;border:0;';
        el.style.font = '14px ' + SYSTEM;
        if (style.fontFamily === 'sans-serif') el.style.fontFamily = 'sans-serif';
        if (style.fontFamily === 'serif') el.style.fontFamily = 'serif';
        if (style.fontFamily === 'monospace') el.style.fontFamily = 'monospace';
        for (const key of ['fontSize','lineHeight','letterSpacing']) {
          if (typeof style[key] === 'number') el.style[key] = style[key] + 'px';
        }
        if (style.fontWeight != null) el.style.fontWeight = String(style.fontWeight);
        if (style.fontStyle != null) el.style.fontStyle = style.fontStyle;
        document.body.appendChild(el);
        const css = getComputedStyle(el);
        const resolved = Object.fromEntries(['fontSize','fontFamily','fontWeight','fontStyle','lineHeight','letterSpacing'].map(k=>[k,css[k]]));
        const lines = task.lines.map(line => {
          if (/[\r\n]/.test(line.text)) throw new Error('EXPECTED_SINGLE_LINE');
          el.textContent = line.text;
          const range = document.createRange(); range.selectNodeContents(el);
          const box = range.getBoundingClientRect();
          return {...line, advance:box.width, range_height:box.height};
        });
        el.remove();
        return {id:task.id, computed:resolved, lines};
      });
    }, {tasks, SYSTEM});
    if (networkAttempts !== 0) throw new Error('UNEXPECTED_NETWORK_ATTEMPT');
    fs.writeFileSync(output, JSON.stringify({browser_version:browser.version(),network_attempts:networkAttempts,rows},null,2), {flag:'wx'});
  } finally { await browser.close(); }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
