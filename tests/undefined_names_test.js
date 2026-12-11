// Every name the scripts use must exist where it is used. 4.13/4.14 called a helper that lived inside another closure: it only failed when that line ran
// (at the flag of a campaign race), so no other test noticed. This check reads each file for names that are used but never defined.
const assert = require("assert"); const path = require("path");
let ESLint; for (const p of ["eslint", "/opt/node-tools/node_modules/eslint"]) { try { ESLint = require(p).ESLint; break; } catch (_) {} }
if (!ESLint) { console.log("undefined-name check skipped: eslint is not installed here"); process.exit(0); }
const browser = ["AbortController", "Array", "ArrayBuffer", "Audio", "Blob", "Boolean", "CompressionStream", "CustomEvent", "DOMParser", "DataView", "Date", "Element", "Error", "Event", "File", "FileReader", "Float64Array", "FormData", "Function", "GM", "GM_addStyle", "GM_getValue", "GM_info", "GM_registerMenuCommand", "GM_setValue", "GM_xmlhttpRequest", "HTMLElement", "HTMLInputElement", "HTMLSelectElement", "Headers", "Image", "Infinity", "Int32Array", "IntersectionObserver", "Intl", "JSON", "KeyboardEvent", "Map", "Math", "MouseEvent", "MutationObserver", "NaN", "Node", "NodeFilter", "Notification", "Number", "Object", "Promise", "Proxy", "Reflect", "RegExp", "Request", "ResizeObserver", "Response", "Set", "String", "Symbol", "TextDecoder", "TextEncoder", "URL", "Uint32Array", "Uint8Array", "WeakMap", "WebSocket", "Worker", "XMLHttpRequest", "addEventListener", "alert", "atob", "btoa", "clearInterval", "clearTimeout", "close", "confirm", "console", "crypto", "decodeURIComponent", "document", "encodeURIComponent", "escape", "fetch", "getComputedStyle", "getSelection", "history", "innerHeight", "innerWidth", "isFinite", "isNaN", "localStorage", "location", "matchMedia", "navigator", "open", "parent", "parseFloat", "parseInt", "performance", "postMessage", "prompt", "queueMicrotask", "removeEventListener", "requestAnimationFrame", "screen", "scrollTo", "self", "sessionStorage", "setInterval", "setTimeout", "structuredClone", "top", "undefined", "unescape", "unsafeWindow", "window"];
const mk = (extra) => { const g = {}; browser.concat(extra).forEach(n => { g[n] = "readonly"; }); return g; };
(async () => {
  const run = async (files, extra) => {
    const eslint = new ESLint({ overrideConfigFile: true, overrideConfig: [{ files: ["**/*.js", "**/*.gs"], languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: mk(extra) }, rules: { "no-undef": "error" } }], cwd: path.resolve(".") });
    const res = await eslint.lintFiles(files); const bad = [];
    res.forEach(r => r.messages.forEach(m => bad.push(path.basename(r.filePath) + ":" + m.line + " " + m.message)));
    return bad;
  };
  const bad = (await run(["tools/pll_recorder.user.js", "tools/pll_runner_core.js", "tools/pll_ranked_core.js"], [])).concat(await run(["tools/pll_upload.gs"], ["SpreadsheetApp", "PropertiesService", "ContentService", "LockService", "Utilities", "UrlFetchApp", "Logger", "CacheService", "ScriptApp", "DriveApp", "Session", "HtmlService", "DocumentApp", "MailApp", "XmlService", "Charts", "Browser"]));
  assert.deepStrictEqual(bad, [], "names used but never defined:\n" + bad.join("\n"));
  console.log("undefined-name check ok (recorder, cores, Apps Script)");
})().catch(e => { console.error(e); process.exit(1); });
