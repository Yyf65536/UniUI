// Diagnostics only: never move, resize or hide generated content for a better score.
async function captureDiagnostics(page) {
  return page.evaluate(() => {
    const viewport = { width: innerWidth, height: innerHeight };
    const outside = [];
    let outsideCount = 0;
    for (const el of document.querySelectorAll("button, a, p, span, [role=button], [dir=auto]")) {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      if (!r.width || !r.height || s.display === "none" || s.visibility === "hidden") continue;
      if (r.bottom > innerHeight + 1 || r.right > innerWidth + 1 || r.top < -1 || r.left < -1) {
        outsideCount++;
        if (outside.length < 20) outside.push({
          tag: el.tagName, text: (el.textContent || "").trim().slice(0, 100),
          box: [r.x, r.y, r.width, r.height],
        });
      }
    }
    const images = [...document.images];
    const regionGeometry = [...document.querySelectorAll('[data-testid^="uniui-region-"], [data-testid="uniui-canvas"]')].map(el => {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      let visible = true;
      for (let ancestor = el; ancestor; ancestor = ancestor.parentElement) {
        const ancestorStyle = getComputedStyle(ancestor);
        if (ancestorStyle.display === 'none' || ancestorStyle.visibility === 'hidden' || Number(ancestorStyle.opacity) === 0) {
          visible = false;
          break;
        }
      }
      return {id: el.getAttribute('data-testid'), box: [r.left, r.top, r.width, r.height],
        css: {position:s.position, overflow:s.overflow, zIndex:s.zIndex},
        visible};
    });
    // Text-node ranges avoid counting every ancestor's concatenated label.
    // Read-only evidence: no injected styles, clipping, or DOM corrections.
    const textGeometry = [];
    const ownedText = {};
    let textGeometryCount = 0;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const rawText = node.textContent;
      const text = rawText.trim();
      const el = node.parentElement;
      if (!el || el.closest('script,style,noscript,template')) continue;
      let visible = true;
      for (let ancestor = el; ancestor; ancestor = ancestor.parentElement) {
        const s = getComputedStyle(ancestor);
        if (s.display === 'none' || s.visibility === 'hidden' || Number(s.opacity) === 0) { visible = false; break; }
      }
      if (!visible) continue;
      const owner = el.closest('[data-testid^="uniui-region-"]');
      if (owner) {
        const ownerId = owner.getAttribute('data-testid');
        ownedText[ownerId] = (ownedText[ownerId] || '') + rawText;
      }
      if (!text) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      const rects = [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0);
      if (!rects.length) continue;
      textGeometryCount++;
      if (textGeometry.length >= 400) continue;
      const style = getComputedStyle(el);
      const r = range.getBoundingClientRect();
      const elementBox = el.getBoundingClientRect();
      textGeometry.push({id: textGeometryCount, text: text.slice(0, 300),
        ownerTestId: owner ? owner.getAttribute('data-testid') : null,
        textTruncated: text.length > 300,
        box: [r.left, r.top, r.right, r.bottom],
        lineBoxes: rects.map(r => [r.left, r.top, r.right, r.bottom]),
        elementBox: [elementBox.left, elementBox.top, elementBox.right, elementBox.bottom],
        css: {position: style.position, left: style.left, top: style.top,
          fontSize: style.fontSize, lineHeight: style.lineHeight,
          fontWeight: style.fontWeight, fontFamily: style.fontFamily}});
    }
    return {
      viewport, documentSize: { width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight },
      fontStatus: document.fonts.status, imageCount: images.length, regionGeometry,
      incompleteImageCount: images.filter(el => !el.complete || el.naturalWidth === 0).length,
      outsideViewportElementCount: outsideCount, outsideViewportExamples: outside,
      textGeometry, textGeometryCount, textGeometryTruncated: textGeometryCount > textGeometry.length,
      ownedText,
      note: "Diagnostic warnings, not proof of a defect; no content was modified."
    };
  });
}

module.exports = { captureDiagnostics };
