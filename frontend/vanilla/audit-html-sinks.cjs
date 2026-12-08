// Audits every HTML sink in frontend/dist/index.html (readiness item S6).
//
// For each `x.innerHTML = ...`, `x.innerHTML += ...`, `x.outerHTML = ...` and
// `insertAdjacentHTML(...)`, every `${...}` interpolation in the HTML template must be:
//   - wrapped in escapeHtml(...) or safeUrl(...);
//   - a number (literal, arithmetic, Math.*, toFixed, Number, parseInt, .length, ++/--);
//   - a nested template, ternary or `a || b` whose parts are themselves safe;
//   - a `.map(... => `...`).join(...)` whose callback returns a safe template;
//   - or a name listed in SAFE_NAMES (values the page builds itself, never from data).
// Anything else is printed and the script exits 1.
//
// Usage: node audit-html-sinks.cjs [path/to/index.html]

const fs = require("fs");
const path = require("path");
const acorn = require("acorn");
const walk = require("acorn-walk");

// Identifiers whose values come from the page's own constants or from earlier escaping.
const ALLOW = require("./html-sink-allowlist.json");
const SAFE_NAMES = new Set(Object.keys(ALLOW.safe_names));
const SAFE_CALLS = new Set(["escapeHtml", "safeUrl", ...Object.keys(ALLOW.safe_builders)]);
const NUMERIC_CALLS = new Set(["Number", "parseInt", "parseFloat", "Math.round", "Math.min", "Math.max",
  "Math.floor", "Math.ceil", "Math.abs"]);

const file = process.argv[2] || path.join(__dirname, "..", "dist", "index.html");
const html = fs.readFileSync(file, "utf8");
const scripts = [...html.matchAll(/<script(?![^>]*src=)[^>]*>([\s\S]*?)<\/script>/g)];

function calleeName(node) {
  if (node.type === "Identifier") return node.name;
  if (node.type === "MemberExpression" && !node.computed) {
    const obj = calleeName(node.object);
    return obj ? `${obj}.${node.property.name}` : node.property.name;
  }
  return null;
}

function isSafe(node) {
  switch (node.type) {
    case "Literal":
      return true;
    case "TemplateLiteral":
      return node.expressions.every(isSafe);
    case "ConditionalExpression":
      return isSafe(node.consequent) && isSafe(node.alternate);
    case "LogicalExpression":
      return isSafe(node.left) && isSafe(node.right);
    case "BinaryExpression":
      // Arithmetic on numbers is safe; string concatenation needs both sides safe.
      if (node.operator === "+") return isSafe(node.left) && isSafe(node.right);
      return true;
    case "UnaryExpression":
    case "UpdateExpression":
      return true;
    case "Identifier":
      return SAFE_NAMES.has(node.name);
    case "MemberExpression": {
      if (!node.computed && node.property.name === "length") return true;
      const name = calleeName(node);
      return name !== null && SAFE_NAMES.has(name);
    }
    case "CallExpression": {
      const name = calleeName(node.callee) || "";
      const last = name.split(".").pop();
      if (SAFE_CALLS.has(name) || NUMERIC_CALLS.has(name)) return true;
      if (last === "toFixed" || last === "toLocaleString") return true;
      if (last === "join" && node.callee.type === "MemberExpression") {
        return isSafe(node.callee.object);  // safe if what is joined is safe
      }
      if (last === "map" && node.arguments[0] && /Function/.test(node.arguments[0].type)) {
        const fn = node.arguments[0];
        if (fn.body.type !== "BlockStatement") return isSafe(fn.body);
        let ok = true;
        walk.simple(fn.body, {
          ReturnStatement(r) { if (r.argument && !isSafe(r.argument)) ok = false; },
        });
        return ok;
      }
      if (last === "slice" || last === "filter") {
        return node.callee.type === "MemberExpression" && isSafe(node.callee.object);
      }
      return false;
    }
    default:
      return false;
  }
}

const problems = [];
let sinks = 0;

function checkValue(value, code, offset) {
  const unsafe = [];
  const visit = (n) => {
    if (n.type === "TemplateLiteral") {
      n.expressions.forEach((e) => { if (!isSafe(e)) unsafe.push(e); });
    } else if (n.type === "BinaryExpression" && n.operator === "+") {
      visit(n.left); visit(n.right);
    } else if (!isSafe(n)) {
      unsafe.push(n);
    }
  };
  visit(value);
  for (const e of unsafe) {
    const lineNo = html.slice(0, offset + e.start).split("\n").length;
    problems.push(`index.html:${lineNo}  ${code.slice(e.start, e.end).slice(0, 120)}`);
  }
}

for (const m of scripts) {
  const code = m[1];
  const offset = m.index + m[0].indexOf(code);
  const ast = acorn.parse(code, { ecmaVersion: "latest", sourceType: "script", allowAwaitOutsideFunction: true });
  walk.simple(ast, {
    AssignmentExpression(node) {
      const prop = node.left.type === "MemberExpression" && !node.left.computed ? node.left.property.name : null;
      if (prop === "innerHTML" || prop === "outerHTML") {
        sinks += 1;
        checkValue(node.right, code, offset);
      }
    },
    CallExpression(node) {
      if (calleeName(node.callee) && calleeName(node.callee).endsWith("insertAdjacentHTML") && node.arguments[1]) {
        sinks += 1;
        checkValue(node.arguments[1], code, offset);
      }
    },
  });
}

console.log(`HTML sinks checked: ${sinks}`);
if (problems.length) {
  console.log(`Unescaped or unverified interpolations: ${problems.length}`);
  problems.forEach((p) => console.log("  " + p));
  process.exit(1);
}
console.log("All interpolations are escaped or verified safe.");
