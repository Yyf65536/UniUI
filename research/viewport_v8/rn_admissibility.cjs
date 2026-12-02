// Resolve authored JSX styles without executing code. Unknowns never count as passes.
const fs = require('fs');
const path = require('path');
const ts = require(path.resolve(__dirname, '../../renderers/expo-runner/node_modules/typescript'));
const inventory = require('./rn_inventory.cjs');

function inspect(code, preflight) {
  const file = ts.createSourceFile('GeneratedScreen.tsx',code,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
  const base = inventory.inspect(code), issues = [...base.issues], unresolved = [], receipts = [];
  const bindings = new Map(), aliases = new Map(), dimensions = new Set(), seenStyles = [];
  const line = n => file.getLineAndCharacterOfPosition(n.getStart(file)).line+1;
  const literal = n => n && ts.isStringLiteralLike(n) ? n.text : null;
  function collect(n) {
    if (ts.isImportDeclaration(n)) {
      const named = n.importClause?.namedBindings;
      if (named && ts.isNamedImports(named)) for (const x of named.elements)
        aliases.set(x.name.text,(x.propertyName||x.name).text);
    }
    if (ts.isVariableDeclaration(n)) {
      if (ts.isIdentifier(n.name) && n.initializer) {
        const list=bindings.get(n.name.text)||[];list.push(n.initializer);bindings.set(n.name.text,list);
      }
      if (ts.isObjectBindingPattern(n.name) && n.initializer && ts.isCallExpression(n.initializer)
          && (aliases.get(n.initializer.expression.getText(file))||n.initializer.expression.getText(file))==='useWindowDimensions') {
        for (const x of n.name.elements) if (ts.isIdentifier(x.name)) {
          const key=(x.propertyName||x.name).getText(file);
          if (['width','height'].includes(key)) dimensions.add(x.name.text+':'+key);
        }
      }
    }
    ts.forEachChild(n,collect);
  }
  collect(file);
  function resolve(n, seen=new Set()) {
    if (!n) return {known:true,value:null};
    if (ts.isJsxExpression(n)||ts.isParenthesizedExpression(n)||ts.isAsExpression(n)||ts.isSatisfiesExpression(n))
      return resolve(n.expression,seen);
    if (ts.isStringLiteralLike(n)) return {known:true,value:n.text};
    if (ts.isNumericLiteral(n)) return {known:true,value:Number(n.text)};
    if (n.kind===ts.SyntaxKind.TrueKeyword) return {known:true,value:true};
    if (n.kind===ts.SyntaxKind.FalseKeyword) return {known:true,value:false};
    if (n.kind===ts.SyntaxKind.NullKeyword) return {known:true,value:null};
    if (ts.isPrefixUnaryExpression(n)) {
      const v=resolve(n.operand,seen);
      if(v.known && typeof v.value==='number' && [ts.SyntaxKind.MinusToken,ts.SyntaxKind.PlusToken].includes(n.operator))
        return {known:true,value:n.operator===ts.SyntaxKind.MinusToken?-v.value:v.value};
    }
    if (ts.isIdentifier(n) && !seen.has(n.text) && bindings.get(n.text)?.length===1)
      return resolve(bindings.get(n.text)[0],new Set([...seen,n.text]));
    if (ts.isPropertyAccessExpression(n)) {
      const o=resolve(n.expression,seen);
      if(o.known && o.value && Object.hasOwn(o.value,n.name.text)) return o.value[n.name.text];
    }
    if (ts.isElementAccessExpression(n)) {
      const o=resolve(n.expression,seen),k=resolve(n.argumentExpression,seen);
      if(o.known && k.known && o.value && Object.hasOwn(o.value,k.value)) return o.value[k.value];
    }
    if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && n.expression.name.text==='create'
        && (aliases.get(n.expression.expression.getText(file))||n.expression.expression.getText(file))==='StyleSheet'
        && n.arguments.length===1) return resolve(n.arguments[0],seen);
    if (ts.isArrayLiteralExpression(n)) {
      const items=n.elements.map(e=>resolve(e,seen));
      return {known:items.every(x=>x.known),array:items,value:items};
    }
    if (ts.isObjectLiteralExpression(n)) {
      const value={};let known=true;
      for(const p of n.properties) {
        if(ts.isSpreadAssignment(p)) {
          const spread=resolve(p.expression,seen);
          if(spread.known && spread.value && !spread.array) Object.assign(value,spread.value);else known=false;
        } else if(ts.isPropertyAssignment(p)||ts.isShorthandPropertyAssignment(p)) {
          if(ts.isComputedPropertyName(p.name)){known=false;continue;}
          const key=literal(p.name)||p.name.getText(file);
          value[key]=resolve(ts.isPropertyAssignment(p)?p.initializer:p.name,seen);
        } else known=false;
      }
      return {known,value};
    }
    return {known:false,expression:n.getText(file)};
  }
  function flatten(r) {
    if(r.array) {
      const entries=r.array.map(flatten);
      return {known:entries.every(x=>x.known),value:Object.assign({},...entries.map(x=>x.value))};
    }
    if(r.known && (r.value==null||r.value===false))return {known:true,value:{}};
    if(r.known && typeof r.value==='object')return r;
    return {known:false,value:{}};
  }
  const attrMap=n=>new Map([...n.attributes.properties].filter(ts.isJsxAttribute).map(a=>[a.name.getText(file),a.initializer]));
  const idOf=n=>resolve(attrMap(n).get('testID')).value;
  function layerGroup(n) {
    const own=idOf(n);
    if(typeof own==='string' && /^g\d+$/.test(own))return own;
    // The compiler's anonymous layer wrapper may hold exactly one group View.
    if(!ts.isJsxElement(n.parent)||n.parent.openingElement!==n)return null;
    const children=n.parent.children.filter(c=>!ts.isJsxText(c)||c.text.trim());
    if(children.length!==1)return null;
    const c=children[0];const opening=ts.isJsxElement(c)?c.openingElement:ts.isJsxSelfClosingElement(c)?c:null;
    if(!opening || (aliases.get(opening.tagName.getText(file))||opening.tagName.getText(file))!=='View')return null;
    const id=idOf(opening);return typeof id==='string' && /^g\d+$/.test(id)?id:null;
  }
  const layers=new Map((preflight.topology.layers||[]).map(x=>[x.node.id,x.node.box]));
  const noFill=new Set((preflight.topology.layers||[]).filter(x=>x.relation==='non_occluding').map(x=>x.node.id));
  function owner(n) {
    for(let p=n;p;p=p.parent) {
      const opening=ts.isJsxElement(p)?p.openingElement:
        (ts.isJsxOpeningElement(p)||ts.isJsxSelfClosingElement(p)?p:null);
      if(!opening)continue;
      const id=idOf(opening);
      if(typeof id==='string' && /^g\d+(?:__|$)/.test(id))return id.split('__')[0];
      const layer=layerGroup(opening);if(layer)return layer;
    }
    return null;
  }
  function visit(n) {
    if(ts.isJsxOpeningElement(n)||ts.isJsxSelfClosingElement(n)) {
      const attrs=attrMap(n),id=idOf(n),kind=aliases.get(n.tagName.getText(file))||n.tagName.getText(file);
      const style=flatten(resolve(attrs.get('style')));
      seenStyles.push({line:line(n),id,kind,style});
      if(!style.known)unresolved.push({code:'UNRESOLVED_STYLE_OBJECT',line:line(n),id});
      const values={};
      for(const [key,r] of Object.entries(style.value)) {
        if(r.known)values[key]=r.value;
        else if(id==='uniform-viewport' && ['width','height'].includes(key) && dimensions.has(r.expression+':'+key))
          receipts.push({code:'VIEWPORT_DIMENSION_BINDING',id,property:key,line:line(n)});
        else unresolved.push({code:'UNRESOLVED_STYLE_VALUE',id,property:key,line:line(n)});
      }
      if(['hidden','clip'].includes(values.overflow))issues.push({code:'RESOLVED_AUTHORED_CLIPPING',id,line:line(n)});
      if(kind==='Text' && values.height!=null)issues.push({code:'FIXED_TEXT_HEIGHT',id,line:line(n)});
      if(values.transform!=null)unresolved.push({code:'RESOLVED_TRANSFORM_REQUIRES_REVIEW',id,line:line(n)});
      if(values.display==='none'||values.opacity===0)issues.push({code:'AUTHORED_CONTENT_HIDING',id,line:line(n)});
      const gidOwner=owner(n);
      if(noFill.has(gidOwner) && (Object.hasOwn(style.value,'backgroundColor')||kind==='LinearGradient'))
        issues.push({code:'NONOCCLUDING_LAYER_FILL',group:gidOwner,id,line:line(n)});
      if(values.position==='absolute') {
        const gid=layerGroup(n),box=layers.get(gid);
        const expected=box&&{left:box[0],top:box[1],width:box[2]-box[0],height:box[3]-box[1]};
        if(kind!=='View'||!expected)issues.push({code:'ABSOLUTE_NOT_DECLARED_GROUP_LAYER',id,line:line(n)});
        else if(!Object.entries(expected).every(([k,v])=>typeof values[k]==='number'&&Math.abs(values[k]-v)<=1)
            || values.right!=null||values.bottom!=null)
          issues.push({code:'LAYER_COORDINATES_DIFFER_FROM_SOURCE',id,group:gid,line:line(n)});
        else receipts.push({code:'SOURCE_DECLARED_LAYER',group:gid,source_box:box,line:line(n)});
      }
    }
    ts.forEachChild(n,visit);
  }
  visit(file);
  // Absolute styles are resolved above on their actual JSX use, not approved by key alone.
  unresolved.push(...base.unresolved.filter(x=>!['ABSOLUTE_POSITION_SOURCE_LAYER_REVIEW','TRANSFORM_REQUIRES_LAYOUT_REVIEW'].includes(x.code)));
  return {issues,unresolved,receipts,style_elements_checked:seenStyles.length,
    admissible:issues.length===0 && unresolved.length===0,
    no_code_execution:true,canonical_constraints_unchanged:true,
    limits:['Static authored-style and layer audit; not a security sandbox',
      'DOM/typecheck/source-content/geometry and visual checks remain necessary',
      'Unresolved styles are unverified, never counted as passing']};
}
module.exports={inspect};
if(require.main===module) {
  const [source,preflight,output]=process.argv.slice(2);
  if(!source||!preflight||!output)throw Error('source.tsx preflight.json new-output.json required');
  fs.writeFileSync(output,JSON.stringify(inspect(fs.readFileSync(source,'utf8'),JSON.parse(fs.readFileSync(preflight,'utf8'))),null,2)+'\n',{flag:'wx'});
}
