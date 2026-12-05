// Read-only, arm-neutral HTML text-line diagnostics. No output styles are changed.
const fs = require('fs');
const path = require('path');
const {pathToFileURL} = require('url');
const {chromium} = require('playwright');
async function main() {
  const [file, sourceFile, output, width, height] = process.argv.slice(2);
  if (fs.existsSync(output)) throw new Error('NEW_OUTPUT_REQUIRED');
  const sources=JSON.parse(fs.readFileSync(sourceFile,'utf8'));
  const browser=await chromium.launch({headless:true});
  try {
    const page=await browser.newPage({viewport:{width:Number(width),height:Number(height)},javaScriptEnabled:false});
    const url=pathToFileURL(path.resolve(file)).href;let external=0;
    await page.route('**/*',r=>r.request().url()===url?r.continue():(external++,r.abort()));
    await page.goto(url,{waitUntil:'load'});await page.evaluate(()=>document.fonts.ready);
    const rows=await page.evaluate(sources=>{
      const norm=s=>s.normalize('NFKC').replace(/[^\p{L}\p{N}]/gu,'').toLowerCase();
      const box=r=>[r.left,r.top,r.right,r.bottom];
      const rows=[];
      for (const group of document.querySelectorAll('[data-uniui-group]')) {
        const gid=group.dataset.uniuiGroup;const wanted=new Set((sources[gid]||[]).map(r=>r.key));
        for (const el of group.querySelectorAll('*')) {
          const text=el.textContent.trim();const key=norm(text);
          if (!wanted.has(key) || [...el.children].some(c=>norm(c.textContent)===key)) continue;
          if (!el.getBoundingClientRect().width || !el.getBoundingClientRect().height) continue;
          const range=document.createRange();range.selectNodeContents(el);
          const rects=[...range.getClientRects()].filter(r=>r.width>.1 && r.height>.1).map(box).sort((a,b)=>a[1]-b[1]||a[0]-b[0]);
          const lines=[];
          for(const r of rects){
            const line=lines.find(l=>Math.min(l[3],r[3])-Math.max(l[1],r[1])>=.5*Math.min(l[3]-l[1],r[3]-r[1]));
            if(line){line[0]=Math.min(line[0],r[0]);line[1]=Math.min(line[1],r[1]);line[2]=Math.max(line[2],r[2]);line[3]=Math.max(line[3],r[3]);}
            else lines.push([...r]);
          }
          if(!lines.length)continue;
          const css=getComputedStyle(el);const ancestors=[];
          for(let a=el.parentElement;a && a!==group;a=a.parentElement){
            const s=getComputedStyle(a);ancestors.push({tag:a.tagName.toLowerCase(),box:box(a.getBoundingClientRect()),display:s.display,direction:s.flexDirection,padding:[s.paddingLeft,s.paddingTop,s.paddingRight,s.paddingBottom],gap:s.gap});
          }
          rows.push({group:gid,key,text,tag:el.tagName.toLowerCase(),box:box(el.getBoundingClientRect()),lines,style:Object.fromEntries(['fontFamily','fontSize','fontWeight','fontStyle','letterSpacing','lineHeight','width'].map(k=>[k,css[k]])),ancestors});
        }
      }
      return rows;
    },sources);
    if(external)throw new Error('UNEXPECTED_EXTERNAL_RESOURCE');
    fs.writeFileSync(output,JSON.stringify({browser_version:browser.version(),external_requests:external,rows},null,2),{flag:'wx'});
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
