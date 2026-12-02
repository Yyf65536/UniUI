// Conservative static execution review, separate from layout conformance.
const fs=require('fs'),path=require('path');
const ts=require(path.resolve(__dirname,'../../renderers/expo-runner/node_modules/typescript'));
const source=fs.readFileSync(process.argv[2],'utf8');
const sf=ts.createSourceFile(process.argv[2],source,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
const allowed=new Set(['react','react-native','@expo/vector-icons','expo-linear-gradient']);
const forbidden=new Set(['globalThis','global','window','document','fetch','require','eval','Function','WebSocket','XMLHttpRequest','process','navigator','location','setTimeout','setInterval','Linking','NativeModules','AsyncStorage']);
const issues=[];const imports=[];
function walk(n){
 if(ts.isImportDeclaration(n)){const v=n.moduleSpecifier.text;imports.push(v);if(!allowed.has(v))issues.push('import:'+v);}
 if(ts.isImportEqualsDeclaration(n)||ts.isExportDeclaration(n)&&n.moduleSpecifier)issues.push('indirect_module');
 if(ts.isIdentifier(n)&&forbidden.has(n.text))issues.push('capability:'+n.text);
 if(ts.isCallExpression(n)&&n.expression.kind===ts.SyntaxKind.ImportKeyword)issues.push('dynamic_import');
 if(ts.isNewExpression(n)||ts.isTaggedTemplateExpression(n))issues.push('unreviewed_constructor_or_tag');
 if(ts.isWhileStatement(n)||ts.isDoStatement(n)||ts.isForStatement(n))issues.push('unbounded_loop');
 if(ts.isElementAccessExpression(n)&&!ts.isNumericLiteral(n.argumentExpression)&&!ts.isIdentifier(n.argumentExpression))issues.push('computed_member');
 if(ts.isJsxAttribute(n)&&['source','src','href','dangerouslySetInnerHTML'].includes(n.name.getText(sf)))issues.push('external_resource_attribute');
 if(ts.isStringLiteral(n)&&/^(https?:|data:|file:|javascript:)/i.test(n.text))issues.push('resource_literal');
 ts.forEachChild(n,walk);
}walk(sf);
for(const d of sf.parseDiagnostics)issues.push('parse:'+ts.flattenDiagnosticMessageText(d.messageText,' '));
console.log(JSON.stringify({passed:issues.length===0,issues:[...new Set(issues)],imports,code_executed:false,basis:'AST review of imports, runtime capabilities, indirect evaluation, resources and unbounded loops; compiler/typecheck still required'}));
