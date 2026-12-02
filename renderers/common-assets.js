const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

function loadAssets(filename) {
  const root = path.dirname(fs.realpathSync(filename));
  const catalog = JSON.parse(fs.readFileSync(filename, 'utf8'));
  if (catalog.schema !== 'uniui-common-assets-v1') throw new Error('ASSET_SCHEMA_MISMATCH');
  const assets = new Map();
  for (const entry of catalog.assets) {
    if (!/^[a-z0-9_-]+$/.test(entry.id) || entry.uri !== `https://uniui-assets.invalid/${entry.id}.png` || assets.has(entry.uri)) {
      throw new Error('ASSET_IDENTIFIER_INVALID');
    }
    const source = fs.realpathSync(path.resolve(root, entry.file));
    const relative = path.relative(root, source);
    if (relative.startsWith('..') || path.isAbsolute(relative)) throw new Error('ASSET_PATH_OUTSIDE_CATALOG');
    const bytes = fs.readFileSync(source);
    if (crypto.createHash('sha256').update(bytes).digest('hex') !== entry.sha256) throw new Error('ASSET_HASH_MISMATCH');
    assets.set(entry.uri, { ...entry, bytes });
  }
  return { catalog, assets };
}

async function installAssets(page, filename) {
  if (!filename) return null;
  const loaded = loadAssets(filename);
  const requests = [];
  await page.route('https://uniui-assets.invalid/**', async route => {
    const uri = route.request().url();
    const entry = loaded.assets.get(uri);
    requests.push({ uri, id: entry?.id ?? null, sha256: entry?.sha256 ?? null, status: entry ? 200 : 404 });
    await route.fulfill(entry ? { status: 200, contentType: 'image/png', body: entry.bytes,
      headers: { 'access-control-allow-origin': '*' } } : { status: 404, body: 'Unknown declared local asset' });
  });
  return { ...loaded, requests, catalogPath: path.resolve(filename) };
}

async function assetEvidence(page, state) {
  if (!state) return null;
  const declared = [...state.assets.values()].map(({ id, uri, sha256 }) => ({ id, uri, sha256 }));
  const elements = await page.evaluate(entries => {
    const result = [];
    for (const element of document.querySelectorAll('*')) {
      const style = getComputedStyle(element);
      const background = style.backgroundImage;
      for (const entry of entries) {
        const isImage = element.tagName === 'IMG' && (element.currentSrc || element.src) === entry.uri;
        if (!isImage && !background.includes(entry.uri)) continue;
        const box = element.getBoundingClientRect();
        result.push({ id: entry.id, uri: entry.uri, role: isImage ? 'img' : 'css-background',
          box_xyxy: [box.left, box.top, box.right, box.bottom],
          display: style.display, visibility: style.visibility, opacity: Number(style.opacity),
          objectFit: style.objectFit, backgroundSize: style.backgroundSize,
          naturalSize: isImage ? [element.naturalWidth, element.naturalHeight] : null });
      }
    }
    return result;
  }, declared);
  return { catalog: state.catalogPath, declared, requests: state.requests, elements,
    note: 'DOM rectangles are diagnostic, not visible-pixel segmentation; hidden RN IMG helpers are retained and labelled.' };
}

module.exports = { loadAssets, installAssets, assetEvidence };
