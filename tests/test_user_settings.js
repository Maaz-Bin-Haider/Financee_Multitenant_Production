/* Exercise the Settings page and existing sidebar together, including storage
   failures and cross-tab updates, with their real scripts. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const scripts = ['dark_mode.js', 'user_settings.js'].map(name => fs.readFileSync(path.join(root, 'static/js', name), 'utf8'));
function node(value) {
  const classes = new Set();
  return {value, checked: false, textContent: '', events: {}, attrs: {},
    classList: {add: x => classes.add(x), remove: x => classes.delete(x), contains: x => classes.has(x),
      toggle(x, on) { if (on) classes.add(x); else classes.delete(x); }},
    setAttribute(k, v) {this.attrs[k] = v;}, addEventListener(k, f) {this.events[k] = f;}};
}
function setup(blocked = false) {
  const elements = Object.fromEntries(['themeToggle', 'themeIcon', 'themeText', 'themeStatus'].map(key => [key, node()]));
  const radios = [node('dark'), node('light')], events = {};
  let stored = null;
  const document = {documentElement: node(), body: node(), getElementById: k => elements[k], querySelectorAll: () => radios};
  const window = {addEventListener(k, f) {(events[k] ||= []).push(f);},
    dispatchEvent(e) {(events[e.type] || []).forEach(fn => fn(e));}, gettext: value => 'translated:' + value};
  const ctx = {document, window, CustomEvent: class {constructor(type) {this.type = type;}},
    gettext: window.gettext, localStorage: {getItem: () => stored, setItem(k, v) {if (blocked) throw Error('blocked'); stored = v;}},
    setTimeout: () => 1, clearTimeout() {}};
  vm.createContext(ctx); scripts.forEach(source => vm.runInContext(source, ctx));
  return {elements, radios, window, stored: () => stored, storage: event => events.storage.forEach(fn => fn(event))};
}
const env = setup();
assert(env.radios[0].checked);
env.radios[1].events.change();
assert.equal(env.stored(), 'light');
assert(env.radios[1].checked);
assert.equal(env.elements.themeStatus.textContent, 'translated:Theme saved.');
assert.equal(env.elements.themeText.textContent, 'translated:Dark Mode');
env.elements.themeToggle.events.click();
assert(env.radios[0].checked);
env.storage({key: 'theme', newValue: 'light'});
assert(env.radios[1].checked);
env.storage({key: null, newValue: null});
assert(env.radios[0].checked);
const blocked = setup(true);
blocked.radios[1].events.change();
assert(blocked.radios[1].checked);
assert(blocked.elements.themeStatus.textContent.includes('storage is unavailable'));
const before = env.stored();
assert.equal(env.window.FinanceeTheme.set('unexpected'), false);
assert.equal(env.stored(), before);
console.log('Settings theme/sidebar, translation, cross-tab and blocked-storage checks passed.');
