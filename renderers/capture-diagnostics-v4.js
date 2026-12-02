// Extend box diagnostics with actual DOM text ranges; never alter rendering.
const { captureDiagnostics: previous } = require('./capture-diagnostics-v3');
async function captureDiagnostics(page) {
  const baseline = await previous(page);
  const dslTextFragments = await page.evaluate(() => {
    const result = [], walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (!node.textContent.trim() || !node.parentElement) continue;
      const el = node.parentElement.closest('[data-testid]');
      if (!el || !/^g\d+__/.test(el.getAttribute('data-testid'))) continue;
      const range = document.createRange();range.selectNodeContents(node);
      const rects = [...range.getClientRects()].filter(r => r.width>0 && r.height>0);
      if (!rects.length) continue;
      const clips = [];
      for (let a = node.parentElement; a; a = a.parentElement) {
        const s = getComputedStyle(a), r = a.getBoundingClientRect();
        if (['hidden','clip','scroll','auto'].includes(s.overflowX) || ['hidden','clip','scroll','auto'].includes(s.overflowY))
          clips.push({id:a.getAttribute('data-testid'),box:[r.left,r.top,r.right,r.bottom],overflowX:s.overflowX,overflowY:s.overflowY});
      }
      result.push({id:el.getAttribute('data-testid'),text:node.textContent,
        lineBoxes:rects.map(r=>[r.left,r.top,r.right,r.bottom]),clips});
    }
    return result;
  });
  return {...baseline,dslTextFragments};
}
module.exports={captureDiagnostics};
