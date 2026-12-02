// Read-only geometry evidence. No changes to CSS, layout, viewport, or content.
const { captureDiagnostics: original } = require('./capture-diagnostics');
async function captureDiagnostics(page) {
  const baseline = await original(page);
  const dslGeometry = await page.evaluate(() => [...document.querySelectorAll('[data-testid]')]
    .filter(el => /^g\d+(?:__.*)?$/.test(el.getAttribute('data-testid')))
    .map(el => {
      const r = el.getBoundingClientRect(), s = getComputedStyle(el);
      return {id: el.getAttribute('data-testid'), box: [r.left,r.top,r.right,r.bottom],
        text: (el.textContent || '').trim().slice(0,120),
        css: {width:s.width,height:s.height,minWidth:s.minWidth,minHeight:s.minHeight,
          flexDirection:s.flexDirection,flexShrink:s.flexShrink,flexGrow:s.flexGrow,
          overflow:s.overflow,position:s.position,fontSize:s.fontSize,lineHeight:s.lineHeight}};
    }));
  return {...baseline, dslGeometry};
}
module.exports = { captureDiagnostics };
