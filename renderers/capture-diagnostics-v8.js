// Additional read-only DOM ancestry/native-field evidence shared by both arms.
const {captureDiagnostics: previous} = require('./capture-diagnostics-v4');
async function captureDiagnostics(page) {
  const baseline = await previous(page);
  const sourceControls = await page.evaluate(() => [...document.querySelectorAll('[data-testid]')]
    .filter(el => /^g\d+(?:__.*)?$/.test(el.getAttribute('data-testid')))
    .map(el => {
      const r=el.getBoundingClientRect(), s=getComputedStyle(el), ancestors=[];
      let visible=true;
      for(let p=el;p;p=p.parentElement){
        const style=getComputedStyle(p);
        if(style.display==='none'||style.visibility==='hidden'||Number(style.opacity)===0)visible=false;
        if(p!==el&&p.hasAttribute('data-testid'))ancestors.push(p.getAttribute('data-testid'));
      }
      return {id:el.getAttribute('data-testid'),ancestors,tag:el.tagName,
        role:el.getAttribute('role'),box:[r.left,r.top,r.right,r.bottom],visible,
        text:(el.textContent||'').trim(),placeholder:el.getAttribute('placeholder'),
        editable:['INPUT','TEXTAREA'].includes(el.tagName)&&!el.disabled&&!el.readOnly,
        nativeValue:['INPUT','TEXTAREA'].includes(el.tagName)?el.value:null,
        css:{backgroundColor:s.backgroundColor,color:s.color,borderTopWidth:s.borderTopWidth,
          borderRightWidth:s.borderRightWidth,borderBottomWidth:s.borderBottomWidth,
          borderLeftWidth:s.borderLeftWidth,position:s.position,zIndex:s.zIndex}};
    }));
  return {...baseline,sourceControls,controlEvidenceNote:'Read-only actual DOM ancestry and native editability; no event activation or business-behavior claim'};
}
module.exports={captureDiagnostics};
