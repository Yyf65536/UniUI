// Read-only execution review inventory, not a conformance filter or sandbox.
const fs=require('fs'),path=require('path');
const ts=require(path.resolve(__dirname,'../../renderers/expo-runner/node_modules/typescript'));
const input=process.argv[2],code=fs.readFileSync(input,'utf8');
const file=ts.createSourceFile(input,code,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
const imports=[],calls=new Set(),constructors=[],tagged=[],special=new Set(),tags=new Set(),handlers=[],resourceAttrs=[];
function walk(n){
 if(ts.isImportDeclaration(n)||ts.isImportEqualsDeclaration(n))imports.push(n.getText(file));
 if(ts.isCallExpression(n))calls.add(n.expression.getText(file));
 if(ts.isNewExpression(n))constructors.push(n.getText(file));
 if(ts.isTaggedTemplateExpression(n))tagged.push(n.getText(file));
 if(ts.isIdentifier(n)&&/^(globalThis|global|window|document|fetch|require|eval|Function|WebSocket|XMLHttpRequest|process|navigator|location|setTimeout|setInterval|Linking|NativeModules)$/.test(n.text))special.add(n.text);
 if(ts.isJsxOpeningElement(n)||ts.isJsxSelfClosingElement(n))tags.add(n.tagName.getText(file));
 if(ts.isJsxAttribute(n)){const k=n.name.getText(file);if(/^on[A-Z]/.test(k))handlers.push(n.getText(file));if(['source','src','href','dangerouslySetInnerHTML'].includes(k))resourceAttrs.push(n.getText(file));}
 ts.forEachChild(n,walk);
}walk(file);
console.log(JSON.stringify({file:input,imports,calls:[...calls],constructors,tagged,special:[...special],tags:[...tags],handlers:[...new Set(handlers)],resourceAttrs,parseErrors:file.parseDiagnostics.map(d=>ts.flattenDiagnosticMessageText(d.messageText,' ')),codeExecuted:false},null,2));
