/**
 * Experimental. Each component's props and each hook's signature, for dist/manifest.json.
 *
 * `karni explain ui <Component>` prints them, one line per prop with its type
 * and default, so a coding agent does not read dist/*.d.ts to learn them.
 * It reads the TypeScript program of src/index.ts with the compiler's own
 * type checker:
 *
 * - a component's props are the first parameter of its call signature
 *   (plain functions, forwardRef and memo alike);
 * - a prop declared under src/ is listed with its type, whether it is
 *   required, and the default its destructuring gives it;
 * - props declared elsewhere (React's HTML and ARIA attributes, `ref`, `key`)
 *   are only counted, with the names of the types they come from;
 * - a hook is its call signature, cut at 400 characters, and the members of
 *   its result when the result type is declared under src/.
 */
import { existsSync } from "node:fs";
import { dirname, resolve, sep } from "node:path";
import ts from "typescript";

/** A type longer than this is cut, with an ellipsis: unions of many literals stay readable. */
const TYPE_LIMIT = 160;

function compilerOptions(root) {
  const configPath = resolve(root, "tsconfig.json");
  if (!existsSync(configPath)) {
    return { jsx: ts.JsxEmit.ReactJSX, strict: true, skipLibCheck: true, noEmit: true };
  }
  const config = ts.readConfigFile(configPath, ts.sys.readFile);
  const parsed = ts.parseJsonConfigFileContent(config.config, ts.sys, dirname(configPath));
  return { ...parsed.options, noEmit: true, types: [] };
}

function clip(text, limit = TYPE_LIMIT) {
  // `(id?: string | undefined) => void` says `| undefined` twice: the `?` is enough.
  const flat = text.replace(/\s+/g, " ").replace(/(\?: [^?]*?) \| undefined(?=[,)])/g, "$1");
  return flat.length > limit ? `${flat.slice(0, limit - 3)}...` : flat;
}

/** The first function-like node at or under `node`: forwardRef(...), memo(...) unwrapped. */
function implementation(node) {
  if (!node) return undefined;
  if (ts.isFunctionLike(node)) return node;
  if (ts.isVariableDeclaration(node)) return implementation(node.initializer);
  if (ts.isCallExpression(node)) {
    for (const arg of node.arguments) {
      const found = implementation(arg);
      if (found) return found;
    }
    return undefined;
  }
  if (ts.isParenthesizedExpression(node) || ts.isAsExpression(node)) {
    return implementation(node.expression);
  }
  return undefined;
}

/** The bindings of `{ size = "md", ...rest }`: prop name -> default's source text. */
function bindingDefaults(pattern, out) {
  for (const element of pattern.elements) {
    if (!element.initializer || element.dotDotDotToken) continue;
    const key = element.propertyName ?? element.name;
    if (ts.isIdentifier(key) || ts.isStringLiteral(key)) {
      out[key.text] = clip(element.initializer.getText());
    }
  }
  return out;
}

/**
 * The defaults of a component's props: from its first parameter's destructuring, or, when
 * the parameter is one name (`props`), from a `const { ... } = props` among the body's
 * top-level statements.
 */
function defaults(declaration) {
  const fn = implementation(declaration);
  const first = fn?.parameters?.[0];
  const out = {};
  if (!first) return out;
  if (ts.isObjectBindingPattern(first.name)) return bindingDefaults(first.name, out);
  if (!ts.isIdentifier(first.name) || !fn.body || !ts.isBlock(fn.body)) return out;
  const param = first.name.text;
  for (const statement of fn.body.statements) {
    if (!ts.isVariableStatement(statement)) continue;
    for (const variable of statement.declarationList.declarations) {
      const init = variable.initializer;
      if (ts.isObjectBindingPattern(variable.name) && init && ts.isIdentifier(init)) {
        if (init.text === param) bindingDefaults(variable.name, out);
      }
    }
  }
  return out;
}

function ownerName(declaration) {
  const parent = declaration?.parent;
  if (parent && (ts.isInterfaceDeclaration(parent) || ts.isTypeAliasDeclaration(parent))) {
    return parent.name.text;
  }
  return undefined;
}

const FORMAT =
  ts.TypeFormatFlags.NoTruncation | ts.TypeFormatFlags.UseAliasDefinedOutsideCurrentScope;

/** An optional prop's type without its `| undefined` (and the parentheses that leaves). */
function withoutUndefined(written) {
  const stripped = written.replace(/ \| undefined$/, "");
  if (stripped === written) return written;
  const inner = /^\((.*)\)$/.exec(stripped);
  return inner ? inner[1] : stripped;
}

function describeProps(checker, declaration, signature, srcRoot) {
  const entry = { props: [], inherited: 0, from: [] };
  const parameter = signature?.getParameters()[0];
  if (!parameter) return entry;
  const propsType = checker.getTypeOfSymbolAtLocation(parameter, declaration);
  const given = defaults(declaration);
  const from = new Set();
  for (const prop of checker.getPropertiesOfType(propsType)) {
    const propDeclaration = prop.declarations?.[0];
    const file = propDeclaration?.getSourceFile().fileName ?? "";
    if (!resolve(file).startsWith(srcRoot)) {
      entry.inherited += 1;
      const owner = ownerName(propDeclaration);
      if (owner) from.add(owner);
      continue;
    }
    const type = checker.getTypeOfSymbolAtLocation(prop, propDeclaration);
    const optional = (prop.flags & ts.SymbolFlags.Optional) !== 0;
    const written = checker.typeToString(type, undefined, FORMAT);
    const line = {
      name: prop.name,
      type: clip(optional ? withoutUndefined(written) : written),
      required: !optional,
    };
    if (prop.name in given) line.default = given[prop.name];
    entry.props.push(line);
  }
  // Required props first, each group in declaration order (Array.prototype.sort is stable).
  entry.props.sort((a, b) => Number(b.required) - Number(a.required));
  entry.from = [...from].sort();
  return entry;
}

/** `name: type` of each member of `type` declared under src/ (a hook's result object). */
function ownMembers(checker, type, declaration, srcRoot) {
  const members = [];
  for (const member of checker.getPropertiesOfType(type)) {
    const memberDeclaration = member.declarations?.[0];
    const file = memberDeclaration?.getSourceFile().fileName ?? "";
    if (!resolve(file).startsWith(srcRoot)) continue;
    const written = checker.typeToString(
      checker.getTypeOfSymbolAtLocation(member, memberDeclaration ?? declaration),
      undefined,
      FORMAT,
    );
    const optional = (member.flags & ts.SymbolFlags.Optional) !== 0;
    members.push(
      `${member.name}${optional ? "?" : ""}: ${clip(optional ? withoutUndefined(written) : written)}`,
    );
  }
  return members;
}

/**
 * @param {string} root the package root
 * @param {string} barrelPath its src/index.ts
 * @param {string[]} components the components to describe
 * @param {string[]} hooks the hooks to give a signature
 * @returns {{props: Record<string, {props: {name: string, type: string, required: boolean, default?: string}[], inherited: number, from: string[]}>, signatures: Record<string, {signature: string, returns: string[]}>}}
 */
export function describeExports(root, barrelPath, components, hooks = []) {
  const program = ts.createProgram([barrelPath], compilerOptions(root));
  const checker = program.getTypeChecker();
  const barrel = program.getSourceFile(barrelPath);
  const moduleSymbol = barrel && checker.getSymbolAtLocation(barrel);
  const props = {};
  const signatures = {};
  if (!moduleSymbol) return { props, signatures };
  const srcRoot = resolve(root, "src") + sep;
  const isComponent = new Set(components);
  const isHook = new Set(hooks);
  for (const exported of checker.getExportsOfModule(moduleSymbol)) {
    if (!isComponent.has(exported.name) && !isHook.has(exported.name)) continue;
    const symbol =
      exported.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(exported) : exported;
    const declaration = symbol.valueDeclaration ?? symbol.declarations?.[0];
    if (!declaration) continue;
    const signature = checker.getTypeOfSymbolAtLocation(symbol, declaration).getCallSignatures()[0];
    if (isComponent.has(exported.name)) {
      props[exported.name] = describeProps(checker, declaration, signature, srcRoot);
    } else if (signature) {
      signatures[exported.name] = {
        signature: clip(checker.signatureToString(signature, undefined, FORMAT), 400),
        returns: ownMembers(checker, signature.getReturnType(), declaration, srcRoot),
      };
    }
  }
  return { props, signatures };
}
