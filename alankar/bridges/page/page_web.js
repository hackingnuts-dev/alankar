// The screens and buttons pillar in a browser: a program's windows become a page. Each window is a part of the
// page, and its buttons, text boxes, labels, lists, menus, headings and pictures are the page's own elements
// (button, input, p, select, nav, h2, img), one row each, top to bottom. They are given to the program
// (WebAssembly) as its imports, alkp_..., the same functions as alankar/runtime/ui.py's alk_ui_... for Windows.
//
// The program waits for the next click (or choice, or typing, or scrolling) in alkp_next_event: a
// WebAssembly.Suspending import (JSPI), so the page goes on meanwhile. alkp_fetch ('get the page at ...') waits
// for the browser's fetch in the same way, so a page can ask the website it came from for anything (and alkp_send,
// 'send booking to the page at "/book"', can send it something).
//
// page(memoryOf, io) -> { imports, suspending, started(instance) }
//   io.document          the page's document (a fake one in tests)
//   io.window            what tells the page is scrolled (window in a page): scrollY, addEventListener
//   io.files             { "hills.jpg": "data:image/jpeg;base64,..." }: pictures held in the page
//   io.fetch             the browser's fetch
//   io.WebSocket         the browser's WebSocket (live connections: 'open a live connection to "/chat"')
//   io.base              the address relative addresses are from (the page's own)
//   io.write(text, isError)
(function (root) {
  'use strict';

  // What each control is, as alankar/runtime/ui.py numbers them.
  const BUTTON = 1, TEXT_BOX = 2, LABEL = 3, LIST = 4, WINDOW = 5, MENU = 6, MENU_ITEM = 7, HEADING = 8,
    PICTURE = 9;
  const LIVE_EVENT = 1048576;  // a message on a live connection (as alankar/bridges/web/pillar.py has it)

  function page(memoryOf, io) {
    const decoder = new TextDecoder(), encoder = new TextEncoder();
    const doc = io.document, win = io.window;
    const text = (at) => {
      if (!at) return '';
      const bytes = new Uint8Array(memoryOf().buffer, at);
      return decoder.decode(bytes.subarray(0, bytes.indexOf(0)));
    };
    let instance = null;
    const made = (said) => {  // text for the program, in its own memory (it keeps it)
      const bytes = encoder.encode(said);
      const at = instance.exports.malloc(bytes.length + 1);
      new Uint8Array(memoryOf().buffer, at, bytes.length + 1).set([...bytes, 0]);
      return at;
    };
    const n = (number) => Number(number);

    // Each window and control, by its number: { kind, element, window, row, items (a list's) }
    const controls = new Map();
    const rows = new Map();     // (window, row) -> the row's element
    let open = 0;               // windows not yet closed
    let firstTitle = null;

    // --- what happens, waiting to be handed to the program ----------------------------------------------------
    const waiting = [];
    let wake = null;
    let setting = false;        // (the program changing a text box's text isn't someone typing)
    function happened(number) {
      const c = controls.get(number);
      if (c && c.kind === WINDOW && waiting.includes(number)) return;  // (scrolling: once is enough)
      waiting.push(number);
      if (wake) { const w = wake; wake = null; w(); }
    }
    async function nextEvent() {
      for (;;) {
        if (waiting.length) return BigInt(waiting.shift());
        if (open + liveOpen <= 0) return 0n;  // (every window and live connection has closed)
        await new Promise((done) => { wake = done; });
      }
    }

    function element(tag, className) {
      const made = doc.createElement(tag);
      if (className) made.className = className;
      return made;
    }

    function rowOf(window, row) {
      const key = window + ':' + row;
      if (!rows.has(key)) {
        const made = element('div', 'alankar-row');
        controls.get(window).body.appendChild(made);
        rows.set(key, made);
      }
      return rows.get(key);
    }

    function picture(file) {
      return Object.prototype.hasOwnProperty.call(io.files || {}, file) ? io.files[file] : file;
    }

    const imports = {
      alkp_window(number, title, width) {
        const section = element('section', 'alankar-window');
        const shown = text(title);
        if (n(width) > 0) section.style.maxWidth = n(width) + 'px';
        section.setAttribute('aria-label', shown);
        const menus = element('nav', 'alankar-menus');
        menus.hidden = true;
        const body = element('div', 'alankar-body');
        section.appendChild(menus);
        section.appendChild(body);
        doc.body.appendChild(section);
        controls.set(n(number), { kind: WINDOW, element: section, body, menus, title: shown });
        if (firstTitle === null) { firstTitle = shown; doc.title = shown; }
        open++;
        return 1;
      },
      alkp_add(number, kind, window, row, said) {
        kind = n(kind); number = n(number);
        const place = rowOf(n(window), n(row));
        let made;
        if (kind === BUTTON) {
          made = element('button');
          made.type = 'button';
          made.textContent = text(said);
          made.addEventListener('click', () => happened(number));
          place.classList.add(place.children.length ? 'alankar-buttons' : 'alankar-button-row');
        } else if (kind === TEXT_BOX) {
          made = element('input');
          made.type = 'text';
          made.value = text(said);
          made.addEventListener('input', () => { if (!setting) happened(number); });
        } else if (kind === LIST) {
          made = element('select');
          made.size = 6;
          made.addEventListener('change', () => happened(number));
        } else if (kind === HEADING) {
          made = element('h2');
          made.textContent = text(said);
        } else if (kind === PICTURE) {
          made = element('img');
          made.src = picture(text(said));
          made.alt = '';
          place.classList.add('alankar-picture');
        } else {
          made = element('p');
          made.textContent = text(said);
        }
        place.appendChild(made);
        controls.set(number, { kind, element: made, window: n(window) });
        return 1;
      },
      alkp_menu(number, window, said) {
        const w = controls.get(n(window));
        const menu = element('div', 'alankar-menu');
        const name = element('span', 'alankar-menu-name');
        name.textContent = text(said);
        menu.appendChild(name);
        w.menus.appendChild(menu);
        w.menus.hidden = false;
        controls.set(n(number), { kind: MENU, element: menu, label: name, window: n(window) });
        return 1;
      },
      alkp_menu_item(number, menu, said) {
        const item = element('button', 'alankar-menu-item');
        item.type = 'button';
        item.textContent = text(said);
        number = n(number);
        item.addEventListener('click', () => happened(number));
        controls.get(n(menu)).element.appendChild(item);
        controls.set(number, { kind: MENU_ITEM, element: item });
        return 1;
      },
      alkp_show() {
        if (win && win.addEventListener) {
          win.addEventListener('scroll', () => {
            for (const [number, c] of controls) if (c.kind === WINDOW && !c.closed) happened(number);
          }, { passive: true });
        }
        return 1;
      },
      alkp_is_button: (number) => (controls.get(n(number)) || {}).kind === BUTTON ? 1 : 0,
      alkp_text(number) {
        const c = controls.get(n(number));
        if (!c) return made('');
        if (c.kind === WINDOW) return made(c.title);
        if (c.kind === MENU) return made(c.label.textContent);
        if (c.kind === TEXT_BOX) return made(c.element.value);
        if (c.kind === PICTURE) return made(c.file || '');
        return made(c.element.textContent);
      },
      alkp_set_text(number, said) {
        const c = controls.get(n(number));
        const shown = text(said);
        if (c.kind === WINDOW) { c.title = shown; c.element.setAttribute('aria-label', shown); doc.title = shown; }
        else if (c.kind === MENU) c.label.textContent = shown;
        else if (c.kind === TEXT_BOX) { setting = true; c.element.value = shown; setting = false; }
        else if (c.kind === PICTURE) { c.file = shown; c.element.src = picture(shown); }
        else c.element.textContent = shown;
        return 1;
      },
      alkp_list_add(number, said, atStart) {
        const c = controls.get(n(number));
        const option = element('option');
        option.textContent = text(said);
        if (n(atStart) && c.element.firstChild) c.element.insertBefore(option, c.element.firstChild);
        else c.element.appendChild(option);
        return 1;
      },
      alkp_choice(number) {
        const select = controls.get(n(number)).element;
        const at = select.selectedIndex;
        return made(at >= 0 ? select.options[at].textContent : '');
      },
      alkp_item_count: (number) => BigInt(controls.get(n(number)).element.options.length),
      alkp_item: (number, at) => made(controls.get(n(number)).element.options[n(at)].textContent),
      alkp_clear(number) {
        const c = controls.get(n(number));
        if (c.kind === LIST) while (c.element.firstChild) c.element.removeChild(c.element.firstChild);
        else if (c.kind === TEXT_BOX) { setting = true; c.element.value = ''; setting = false; }
        else c.element.textContent = '';
        return 1;
      },
      alkp_close(number) {
        const c = controls.get(n(number));
        if (c.kind !== WINDOW || c.closed) return 1;
        c.closed = true;
        c.element.remove();
        open--;
        if (wake) { const w = wake; wake = null; w(); }
        return 1;
      },
      // How far the page is scrolled down, in points (a window's 'scroll').
      alkp_scroll: () => (win ? win.scrollY || 0 : 0),
      // A control moved down by this many points (its 'offset'): parallax, as the page scrolls.
      alkp_set_offset(number, by) {
        const c = controls.get(n(number));
        const what = c.kind === WINDOW ? c.body : c.element;
        what.style.transform = by ? 'translateY(' + by + 'px)' : '';
        c.offset = by;
        return 1;
      },
      alkp_offset: (number) => controls.get(n(number)).offset || 0,
      alkp_stop_box(message) {  // a mistake: said on the page, where the person can read it
        const box = element('div', 'alankar-problem');
        box.setAttribute('role', 'alert');
        box.textContent = text(message);
        doc.body.appendChild(box);
        io.write(text(message) + '\n', true);
      },
    };

    // --- live connections: the browser's WebSocket -------------------------------------------------------------
    const lives = new Map();      // number -> WebSocket
    const messages = [];          // [number, text], waiting for the program
    let liveOpen = 0, livesMade = 0, taken = '';
    const wakeUp = () => { if (wake) { const w = wake; wake = null; w(); } };

    // open a live connection to "ws://..." (or "/chat": the page's own website): its number, once it is open.
    async function liveOpen_(address, failed) {
      const asked = text(address);
      const fail = (said) => { new DataView(memoryOf().buffer).setInt32(failed, 1, true); return made(said); };
      let url;
      try {
        url = new URL(asked, io.base || undefined);
        if (url.protocol === 'http:') url.protocol = 'ws:';
        else if (url.protocol === 'https:') url.protocol = 'wss:';
      } catch (e) {
        return fail("'" + asked + "' isn't the address of a live connection: it starts with ws:// (or wss://), " +
                    'as in "ws://localhost:8000/chat", or is an address of this website, as in "/chat".');
      }
      const Socket = io.WebSocket || (typeof WebSocket !== 'undefined' ? WebSocket : null);
      if (!Socket) return fail('This browser has no live connections (WebSocket).');
      const number = ++livesMade;
      let socket;
      try { socket = new Socket(url.href); } catch (e) {
        return fail("I couldn't open a live connection to '" + asked + "'.");
      }
      const opened = await new Promise((done) => {
        socket.onopen = () => done(true);
        socket.onerror = () => done(false);
        socket.onclose = () => done(false);
      });
      if (!opened) return fail("I couldn't open a live connection to '" + asked + "': there was no answer.");
      lives.set(number, socket);
      liveOpen++;
      socket.onmessage = (event) => {
        if (typeof event.data !== 'string') return;  // (only text is read)
        messages.push([number, event.data]);
        happened(LIVE_EVENT);
      };
      socket.onclose = () => { if (lives.delete(number)) { liveOpen--; wakeUp(); } };
      socket.onerror = () => {};
      return number;
    }

    imports.alkp_live_next = () => {  // the connection the next message came on (0: none waiting)
      const next = messages.shift();
      if (!next) return 0;
      taken = next[1];
      return next[0];
    };
    imports.alkp_live_taken = () => made(taken);
    imports.alkp_live_send = (number, said) => {
      const socket = lives.get(Number(number));
      if (socket && socket.readyState === 1) socket.send(text(said));
    };
    imports.alkp_live_close = (number) => {
      const socket = lives.get(Number(number));
      if (!socket) return;
      lives.delete(Number(number));
      liveOpen--;
      socket.close(1000);
      wakeUp();
    };

    // 'get the page at ...': the text at an address (relative ones are from the page's own address). No answer,
    // or an error answer: the failure, said in the text given back, and *failed set to 1.
    async function fetchText(address, failed) {
      const asked = text(address);
      const fail = (said) => { new DataView(memoryOf().buffer).setInt32(failed, 1, true); return made(said); };
      let answer;
      try {
        answer = await io.fetch(io.base ? new URL(asked, io.base).href : asked);
      } catch (e) {
        return fail("I couldn't get the page at '" + asked + "': there was no answer.");
      }
      if (answer.status >= 400) {
        await answer.text().catch(() => '');  // (read, so the connection can be used again)
        return fail("The page at '" + asked + "' answered with code " + answer.status + '.');
      }
      return made(await answer.text());
    }

    // 'send booking to the page at "/book"': the body POSTed there (as JSON when json is 1), then as fetchText.
    async function sendText(address, body, json, failed) {
      const asked = text(address);
      const fail = (said) => { new DataView(memoryOf().buffer).setInt32(failed, 1, true); return made(said); };
      const type = Number(json) ? 'application/json; charset=utf-8' : 'text/plain; charset=utf-8';
      let answer;
      try {
        answer = await io.fetch(io.base ? new URL(asked, io.base).href : asked,
                                { method: 'POST', headers: { 'Content-Type': type }, body: text(body) });
      } catch (e) {
        return fail("I couldn't send to the page at '" + asked + "': there was no answer.");
      }
      if (answer.status >= 400) {
        await answer.text().catch(() => '');  // (read, so the connection can be used again)
        return fail("The page at '" + asked + "' answered with code " + answer.status + '.');
      }
      return made(await answer.text());
    }

    return {
      imports,
      suspending: { alkp_next_event: nextEvent, alkp_fetch: fetchText, alkp_send: sendText,
                    alkp_live_open: liveOpen_ },
      started(made_) { instance = made_; },
    };
  }

  // The functions a program can import from the page (the build checks nothing else is missing).
  const FUNCTIONS = ['alkp_window', 'alkp_add', 'alkp_menu', 'alkp_menu_item', 'alkp_show', 'alkp_next_event',
    'alkp_is_button', 'alkp_text', 'alkp_set_text', 'alkp_list_add', 'alkp_choice', 'alkp_item_count',
    'alkp_item', 'alkp_clear', 'alkp_close', 'alkp_scroll', 'alkp_set_offset', 'alkp_offset', 'alkp_stop_box',
    'alkp_fetch', 'alkp_send', 'alkp_live_open', 'alkp_live_next', 'alkp_live_taken', 'alkp_live_send', 'alkp_live_close'];

  const api = { page, FUNCTIONS };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.AlankarPage = api;
})(this);
