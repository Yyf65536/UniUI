// Parse code without executing it. Shared read-only inventory for both arms.
const fs = require('fs');
const path = require('path');
const ts = require(path.resolve(__dirname, '../../renderers/expo-runner/node_modules/typescript'));

function inspect(code) {
  const file = ts.createSourceFile('GeneratedScreen.tsx', code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const aliases = new Map(), nodes = [], issues = [], unresolved = [];
  const allowed = new Set(['react', 'react-native', '@expo/vector-icons', 'expo-linear-gradient']);
  const semantic = new Set(['Text', 'TextInput', 'Pressable', 'MaterialIcons']);
  const literal = value => {
    if (!value) return null;
    if (ts.isStringLiteralLike(value)) return value.text;
    if (ts.isJsxExpression(value)) return literal(value.expression);
    return null;
  };
  const pos = node => file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1;
  for (const statement of file.statements) {
    if (!ts.isImportDeclaration(statement)) continue;
    const module = literal(statement.moduleSpecifier);
    if (!allowed.has(module)) issues.push({code: 'IMPORT_OUTSIDE_CONTROL_CONTRACT', module, line: pos(statement)});
    const bindings = statement.importClause?.namedBindings;
    if (bindings && ts.isNamedImports(bindings)) {
      for (const name of bindings.elements) aliases.set(name.name.text, (name.propertyName || name.name).text);
    }
  }
  function visit(node) {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const tag = node.tagName.getText(file), kind = aliases.get(tag) || tag;
      const attrs = new Map();
      for (const attribute of node.attributes.properties) {
        if (ts.isJsxSpreadAttribute(attribute)) unresolved.push({code:'SPREAD_ATTRIBUTES_REQUIRE_REVIEW',line:pos(attribute)});
        else attrs.set(attribute.name.getText(file), attribute.initializer);
      }
      const ident = literal(attrs.get('testID'));
      if (attrs.has('testID') && ident === null) unresolved.push({code:'DYNAMIC_ID',line:pos(node)});
      if (semantic.has(kind) && ident === null) issues.push({code:'SEMANTIC_NODE_WITHOUT_STATIC_ID',kind,line:pos(node)});
      if (ident && /^g\d+(?:__.*)?$/.test(ident)) nodes.push({id:ident,kind,line:pos(node),
        has_action_handler:attrs.has('onPress'),has_input_handler:attrs.has('onChangeText'),
        placeholder:literal(attrs.get('placeholder')),default_value:literal(attrs.get('defaultValue'))});
      if (kind === 'Pressable' && !attrs.has('onPress')) issues.push({code:'CONTROL_WITHOUT_HANDLER',id:ident,line:pos(node)});
      if (kind === 'TextInput' && !attrs.has('onChangeText')) issues.push({code:'INPUT_WITHOUT_HANDLER',id:ident,line:pos(node)});
      for (const name of ['numberOfLines','ellipsizeMode','adjustsFontSizeToFit','minimumFontScale']) {
        if (attrs.has(name)) issues.push({code:'TRUNCATION_OR_FONT_FIT_PROPERTY',id:ident,property:name,line:pos(node)});
      }
    }
    // Explicit clipping is a code property, unlike browser input defaults.
    if (ts.isPropertyAssignment(node)) {
      const name = literal(node.name) || node.name.getText(file), value = literal(node.initializer);
      if (name === 'overflow' && ['hidden','clip'].includes(value)) issues.push({code:'AUTHORED_CLIPPING',line:pos(node)});
      if (name === 'position' && value === 'absolute') unresolved.push({code:'ABSOLUTE_POSITION_SOURCE_LAYER_REVIEW',line:pos(node)});
      if (name === 'transform') unresolved.push({code:'TRANSFORM_REQUIRES_LAYOUT_REVIEW',line:pos(node)});
    }
    ts.forEachChild(node, visit);
  }
  visit(file);
  const counts = new Map();
  for (const node of nodes) counts.set(node.id, (counts.get(node.id)||0)+1);
  for (const [id,count] of counts) if (count>1) issues.push({code:'DUPLICATE_STATIC_ID',id,count});
  for (const diagnostic of file.parseDiagnostics) issues.push({code:'TSX_PARSE_ERROR',
    message:ts.flattenDiagnosticMessageText(diagnostic.messageText,'\n')});
  return {nodes,expected_ids:[...counts.keys()],issues,unresolved,
    inventory_pass:issues.length===0 && unresolved.length===0,
    code_executed:false,canonical_dsl_constructed:false,
    limits:['AST inventory is not a sandbox or proof of visual/content correctness',
      'Dynamic styles/conditional rendering and declared overlay coordinates need additional review',
      'Handler presence does not prove business behavior or source control coverage']};
}

module.exports = {inspect};
if (require.main === module) {
  const [input, output] = process.argv.slice(2);
  if (!input || !output) throw new Error('input.tsx and new output.json required');
  fs.writeFileSync(output, JSON.stringify(inspect(fs.readFileSync(input,'utf8')),null,2)+'\n',{flag:'wx'});
}
