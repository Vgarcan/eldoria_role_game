// Textos traducidos que el servidor deja en <script id="ui-strings"> (main/js_strings.py).
let strings;

export function t(key) {
  if (!strings) {
    try {
      strings = JSON.parse(document.getElementById('ui-strings')?.textContent || '{}');
    } catch {
      strings = {};
    }
  }
  return strings[key] ?? key;
}
