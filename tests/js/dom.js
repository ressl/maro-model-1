// A small DOM for the card tests. It parses the markup the cards write and
// covers only what they use: attributes, focus, form values and events.
"use strict";

const VOID = new Set(["br", "input"]);
const TAG = /<\/([\w-]+)\s*>|<([\w-]+)((?:\s+[^\s=>/"']+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'>]+))?)*)\s*(\/?)>/g;
const ATTRIBUTE = /([^\s=>/"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g;
const ENTITIES = { "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&amp;": "&" };
const decode = (text) => text.replace(/&(?:lt|gt|quot|#39|amp);/g, (entity) => ENTITIES[entity]);

const page = { width: 1000, active: null };

class Text {
  constructor(text) { this.textContent = text; }
}

class Node {
  constructor() {
    this.childNodes = [];
    this.parentNode = null;
    this.listeners = {};
  }

  get children() { return this.childNodes.filter((node) => node instanceof Element); }

  get textContent() { return this.childNodes.map((node) => node.textContent).join(""); }

  set textContent(text) { this.replaceChildren(new Text(String(text))); }

  get childElementCount() { return this.children.length; }

  replaceChildren(...nodes) {
    // Like a browser, removing the focused element leaves nothing focused.
    if (page.active && page.active !== this && this.contains(page.active)) page.active = null;
    for (const node of this.childNodes) node.parentNode = null;
    this.childNodes = [];
    for (const node of nodes) this.appendChild(node);
  }

  appendChild(node) {
    node.parentNode = this;
    this.childNodes.push(node);
    return node;
  }

  contains(node) {
    for (; node; node = node.parentNode) if (node === this) return true;
    return false;
  }

  get innerHTML() { return this.markup || ""; }

  set innerHTML(html) {
    this.replaceChildren();
    this.markup = html;
    let parent = this;
    let end = 0;
    const text = (to) => {
      if (to > end) parent.appendChild(new Text(decode(html.slice(end, to))));
    };
    TAG.lastIndex = 0;
    for (let match; (match = TAG.exec(html)); end = TAG.lastIndex) {
      text(match.index);
      const [, close, open, attributes, selfClosing] = match;
      if (close) {
        if (parent.localName !== close) throw new Error(`</${close}> closes <${parent.localName}>`);
        parent = parent.parentNode;
        continue;
      }
      const el = new Element(open);
      for (const [, name, double, single, bare] of attributes.matchAll(ATTRIBUTE)) {
        el.setAttribute(name, decode(double ?? single ?? bare ?? ""));
      }
      parent.appendChild(el);
      if (open === "style") {
        TAG.lastIndex = html.indexOf("</style>", TAG.lastIndex) + "</style>".length;
      } else if (!selfClosing && !VOID.has(open)) {
        parent = el;
      }
    }
    text(html.length);
    if (parent !== this) throw new Error(`<${parent.localName}> is not closed`);
  }

  querySelectorAll(selector) {
    const found = [];
    const visit = (node) => {
      for (const child of node.children) {
        if (child.matches(selector)) found.push(child);
        visit(child);
      }
    };
    visit(this);
    return found;
  }

  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }

  getElementById(id) { return this.querySelector("#" + id); }

  addEventListener(type, listener) { (this.listeners[type] ??= []).push(listener); }

  removeEventListener(type, listener) {
    this.listeners[type] = (this.listeners[type] || []).filter((entry) => entry !== listener);
  }

  // Bubbles, except that nothing here relies on stopping propagation.
  fire(type, detail = {}) {
    const event = { type, target: this, preventDefault() {}, stopPropagation() {}, ...detail };
    for (let node = this; node; node = node.parentNode) {
      node["on" + type]?.(event);
      for (const listener of node.listeners[type] || []) listener(event);
    }
  }
}

class Element extends Node {
  constructor(name = "div") {
    super();
    this.localName = name;
    this.values = new Map();
    this.style = {};
    this.canvas = { width: 300, height: 150 };
  }

  get attributes() { return Array.from(this.values, ([name, value]) => ({ name, value })); }
  getAttribute(name) { return this.values.get(name) ?? null; }
  hasAttribute(name) { return this.values.has(name); }
  setAttribute(name, value) { this.values.set(name, String(value)); }
  toggleAttribute(name, on) { if (on) this.values.set(name, ""); else this.values.delete(name); }

  get id() { return this.getAttribute("id") || ""; }
  get type() { return this.getAttribute("type") || (this.localName === "input" ? "text" : ""); }
  get name() { return this.getAttribute("name") || ""; }
  get disabled() { return this.hasAttribute("disabled"); }
  set disabled(on) { this.toggleAttribute("disabled", on); }
  get hidden() { return this.hasAttribute("hidden"); }
  set hidden(on) { this.toggleAttribute("hidden", on); }
  get open() { return this.hasAttribute("open"); }
  set open(on) { this.toggleAttribute("open", on); }

  get dataset() {
    return new Proxy({}, {
      get: (_, key) => this.values.get("data-" + String(key).replace(/[A-Z]/g, (c) => "-" + c.toLowerCase())),
    });
  }

  get classList() {
    const names = new Set((this.getAttribute("class") || "").split(/\s+/).filter(Boolean));
    const toggle = (name, on = !names.has(name)) => {
      if (on) names.add(name); else names.delete(name);
      this.setAttribute("class", [...names].join(" "));
    };
    return {
      toggle,
      contains: (name) => names.has(name),
      add: (name) => toggle(name, true),
      remove: (name) => toggle(name, false),
    };
  }

  get defaultValue() { return this.getAttribute("value") || ""; }
  get defaultChecked() { return this.hasAttribute("checked"); }
  get checked() { return this.ticked ?? this.defaultChecked; }
  set checked(on) { this.ticked = on; }

  get value() {
    if (this.typed !== undefined) return this.typed;
    if (this.localName !== "select") return this.defaultValue;
    const options = this.querySelectorAll("option");
    return (options.find((option) => option.hasAttribute("selected")) || options[0])?.defaultValue ?? "";
  }

  set value(value) {
    this.typed = String(value);
    if (this.isText) this.selectionStart = this.selectionEnd = this.typed.length;
  }

  get isText() { return this.localName === "input" && ["text", "url"].includes(this.type); }
  get selectionStart() { return this.isText ? this.caret?.[0] ?? 0 : null; }
  set selectionStart(at) { this.caret = [at, this.caret?.[1] ?? at]; }
  get selectionEnd() { return this.isText ? this.caret?.[1] ?? 0 : null; }
  set selectionEnd(at) { this.caret = [this.caret?.[0] ?? at, at]; }
  setSelectionRange(start, end) {
    if (!this.isText) throw new Error("InvalidStateError");
    this.caret = [start, end];
  }

  // Form controls by name. Checkboxes sharing a name are read with a selector.
  get elements() {
    return new Proxy({}, {
      get: (_, name) => this.querySelectorAll("input, select").find((el) => el.name === name),
    });
  }

  get focusable() {
    if (this.disabled) return false;
    return ["button", "input", "select", "summary"].includes(this.localName) ||
      (this.localName === "a" && this.hasAttribute("href")) || this.hasAttribute("tabindex");
  }

  focus() { if (this.focusable && this.isConnected) page.active = this; }

  // What Enter, Space or a pointer does to a native control.
  click() { if (!this.disabled) this.fire("click"); }

  // A click by keyboard: only possible on something that takes focus.
  press() {
    this.focus();
    if (page.active === this && ["button", "a", "summary"].includes(this.localName)) this.click();
    else this.fire("keydown", { key: "Enter" });
  }

  get isConnected() {
    let node = this;
    while (node.parentNode || node.host) node = node.parentNode || node.host;
    return node === page.body;
  }

  matches(selector) {
    return selector.split(",").some((part) => {
      const steps = part.trim().split(/\s+/);
      const last = steps.pop();
      if (!this.fits(last)) return false;
      let node = this.parentNode;
      while (steps.length) {
        while (node && !(node instanceof Element && node.fits(steps.at(-1)))) node = node.parentNode;
        if (!node) return false;
        steps.pop();
        node = node.parentNode;
      }
      return true;
    });
  }

  fits(simple) {
    const parts = simple.match(/:not\([^)]*\)|:[\w-]+|#[\w-]+|\.[\w-]+|\[[^\]]+\]|^[\w-]+/g) || [];
    if (parts.join("") !== simple) throw new Error("Unsupported selector: " + simple);
    return parts.every((part) => {
      if (part.startsWith(":not(")) return !this.fits(part.slice(5, -1));
      if (part === ":disabled") return this.disabled;
      if (part === ":checked") return this.checked;
      if (part[0] === "#") return this.id === part.slice(1);
      if (part[0] === ".") return this.classList.contains(part.slice(1));
      if (part[0] === "[") {
        const [, name, value] = part.match(/^\[([\w-]+)(?:="([^"]*)")?\]$/);
        return value === undefined ? this.hasAttribute(name) : this.getAttribute(name) === value;
      }
      return this.localName === part;
    });
  }

  closest(selector) {
    let node = this;
    while (node && !(node instanceof Element && node.matches(selector))) node = node.parentNode;
    return node || null;
  }

  // Canvas. Records the drawn labels, how far right they reach (at 6 px per
  // character), the bitmap size and the number of draws.
  get width() { return this.canvas.width; }
  set width(width) { this.canvas.width = width; this.canvas.draws = (this.canvas.draws || 0) + 1; Object.assign(this.canvas, { labels: [], right: 0 }); }
  get height() { return this.canvas.height; }
  set height(height) { this.canvas.height = height; }
  getBoundingClientRect() { return { left: 0, top: 0, width: page.width, height: 200 }; }
  getContext() {
    return new Proxy({}, {
      get: (_, name) => (...args) => {
        if (name === "measureText") return { width: args[0].length * 6 };
        if (name === "fillText") {
          this.canvas.labels.push(args[0]);
          this.canvas.right = Math.max(this.canvas.right, args[1] + args[0].length * 3);
        }
        return { addColorStop() {} };
      },
      set: () => true,
    });
  }

  attachShadow() {
    const root = new Node();
    root.host = this;
    Object.defineProperty(root, "activeElement", {
      get: () => (page.active && root.contains(page.active) ? page.active : null),
    });
    return (this.shadowRoot = root);
  }
}

page.body = new Element("body");

module.exports = { Element, Node, page };
