// Read-only closed CSS borders for both Direct and DSL; no style mutations.
const fs=require('fs');const path=require('path');const {pathToFileURL}=require('url');const {chromium}=require('playwright');
async function main(){
  const [file,output,width,height]=process.argv.slice(2);if(fs.existsSync(output))throw Error('NEW_OUTPUT_REQUIRED');
  const browser=await chromium.launch({headless:true});
  try{
    const page=await browser.newPage({viewport:{width:+width,height:+height},javaScriptEnabled:false});const url=pathToFileURL(path.resolve(file)).href;let external=0;
    await page.route('**/*',r=>r.request().url()===url?r.continue():(external++,r.abort()));await page.goto(url,{waitUntil:'load'});await page.evaluate(()=>document.fonts.ready);
    const rows=await page.evaluate(()=>{
      const rows=[];const box=r=>[r.left,r.top,r.right,r.bottom];
      const hex=s=>{const m=s.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)$/);return m&&(!m[4]||+m[4]===1)?'#'+m.slice(1,4).map(v=>(+v).toString(16).padStart(2,'0')).join(''):null;};
      for(const group of document.querySelectorAll('[data-uniui-group]')){
        let index=0;for(const el of group.querySelectorAll('*')){
          const order=index++;const css=getComputedStyle(el);const b=el.getBoundingClientRect();if(b.width<20||b.height<8||css.display==='none'||css.visibility==='hidden')continue;
          const sides=['Top','Right','Bottom','Left'];const widths=sides.map(s=>parseFloat(css['border'+s+'Width']));const colors=sides.map(s=>hex(css['border'+s+'Color']));
          if(widths.some(w=>w<=0||w>3)||sides.some(s=>css['border'+s+'Style']!=='solid')||!colors[0]||colors.some(c=>c!==colors[0]))continue;
          const ancestors=[];for(let p=el.parentElement;p&&p!==group&&ancestors.length<3;p=p.parentElement){const s=getComputedStyle(p);ancestors.push({box:box(p.getBoundingClientRect()),direction:s.flexDirection,padding:[s.paddingLeft,s.paddingTop,s.paddingRight,s.paddingBottom],gap:s.gap});}
          rows.push({group:group.dataset.uniuiGroup,label:el.dataset.uniuiNode||el.tagName.toLowerCase()+'#'+order,box:box(b),color:colors[0],border_widths:widths,ancestors});
        }
      }return rows;
    });if(external)throw Error('UNEXPECTED_EXTERNAL_RESOURCE');fs.writeFileSync(output,JSON.stringify({browser_version:browser.version(),external_requests:external,rows},null,2),{flag:'wx'});
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
