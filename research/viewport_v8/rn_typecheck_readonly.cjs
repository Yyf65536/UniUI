// Run the renderer's TypeScript configuration with an in-memory component.
// Does not copy code into the active Expo runner, emit JS, start a renderer,
// execute generated code, or change the experiment's availability table.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const root = path.resolve(__dirname, '../..');
const expo = path.join(root, 'renderers/expo-runner');
const ts = require(path.join(expo, 'node_modules/typescript'));
const hash = data => crypto.createHash('sha256').update(data).digest('hex');

function inspect(input) {
  input = path.resolve(input);
  const code = fs.readFileSync(input, 'utf8');
  const configPath = path.join(expo, 'tsconfig.json');
  const configReads = new Map();
  const readConfigFile = name => {
    const data = ts.sys.readFile(name);
    if (data !== undefined) configReads.set(path.resolve(name), hash(data));
    return data;
  };
  const config = ts.readConfigFile(configPath, readConfigFile);
  if (config.error) throw new Error(ts.flattenDiagnosticMessageText(config.error.messageText, '\n'));
  const parsed = ts.parseJsonConfigFileContent(config.config,
    {...ts.sys, readFile: readConfigFile}, expo, {noEmit: true}, configPath);
  if (parsed.errors.length) throw new Error(parsed.errors.map(x => ts.flattenDiagnosticMessageText(x.messageText, '\n')).join('\n'));
  const virtualPath = path.join(expo, 'components/generated/GeneratedComponent.tsx');
  const host = ts.createCompilerHost(parsed.options);
  const baseRead = host.readFile.bind(host);
  const baseExists = host.fileExists.bind(host);
  const baseSource = host.getSourceFile.bind(host);
  const isVirtual = name => path.resolve(name) === virtualPath;
  host.readFile = name => isVirtual(name) ? code : baseRead(name);
  host.fileExists = name => isVirtual(name) || baseExists(name);
  host.getSourceFile = (name, languageVersion, onError, shouldCreateNewSourceFile) => isVirtual(name)
    ? ts.createSourceFile(name, code, languageVersion, true, ts.ScriptKind.TSX)
    : baseSource(name, languageVersion, onError, shouldCreateNewSourceFile);
  host.writeFile = () => { throw new Error('READ_ONLY_CHECK_MUST_NOT_EMIT'); };
  const names = [...new Set([...parsed.fileNames, virtualPath])];
  const program = ts.createProgram(names, parsed.options, host);
  const diagnostics = ts.getPreEmitDiagnostics(program).map(d => {
    const loc = d.file && typeof d.start === 'number' ? d.file.getLineAndCharacterOfPosition(d.start) : null;
    return {code: d.code, category: ts.DiagnosticCategory[d.category],
      file: d.file ? (isVirtual(d.file.fileName) ? input : d.file.fileName) : null,
      line: loc ? loc.line + 1 : null, column: loc ? loc.character + 1 : null,
      message: ts.flattenDiagnosticMessageText(d.messageText, '\n')};
  });
  if (hash(fs.readFileSync(input)) !== hash(code)) throw new Error('INPUT_CHANGED_DURING_CHECK');
  for (const [name, digest] of configReads) {
    if (hash(fs.readFileSync(name)) !== digest) throw new Error('CONFIG_CHANGED_DURING_CHECK');
  }
  return {source: input, source_sha256: hash(code), typescript_version: ts.version,
    implementation_sha256: hash(fs.readFileSync(__filename)),
    config_bindings: Object.fromEntries(configReads), root_files: names,
    typecheck_pass: !diagnostics.some(d => d.category === 'Error'), diagnostics,
    generated_component_in_memory_only: true, generated_code_executed: false,
    files_emitted: false, render_attempted: false, formal_matrix_modified: false,
    limit: 'Pre-render typecheck only; no layout, source-content or render-success claim.'};
}

module.exports = {inspect};
if (require.main === module) {
  const [input, output] = process.argv.slice(2);
  if (!input || !output) throw new Error('input.tsx and new output.json required');
  const result = inspect(input);
  fs.writeFileSync(output, JSON.stringify(result, null, 2) + '\n', {flag: 'wx'});
  console.log(JSON.stringify({source: input, typecheck_pass: result.typecheck_pass,
    diagnostics: result.diagnostics.map(d => ({code: d.code, line: d.line, message: d.message}))}));
}
