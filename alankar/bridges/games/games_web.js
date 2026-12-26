// The graphics and games pillar in a browser: the same functions as games_bridge.c (alkg_...), on a canvas (2D),
// WebAudio and the Gamepad API, given to the program (WebAssembly) as its imports. The program waits for each
// frame in alkg_next_frame: a WebAssembly.Suspending import (JSPI), so the page keeps drawing between frames.
//
// games(memoryOf, io) -> { imports, suspending, started(instance), finished() }
//   io.canvas            the canvas to draw on (a fake one in tests)
//   io.files             { name: { picture: an image (decoded) } or { sound: an AudioBuffer } }
//   io.audio             an AudioContext, or null (no sound)
//   io.frame()           a promise of the time (ms) of the next frame: requestAnimationFrame in a page
//   io.write(text, isError)
//   io.settings          as games_bridge.c's ALANKAR_GAME_...: { frames, step, input } (tests)
(function (root) {
  'use strict';

  // The colour words, as games_bridge.c (and pillar.py) has them.
  const NAMED = {
    'white': [255, 255, 255], 'black': [0, 0, 0], 'red': [230, 41, 55], 'maroon': [190, 33, 55],
    'orange': [255, 161, 0], 'gold': [255, 203, 0], 'yellow': [253, 249, 0], 'green': [0, 228, 48],
    'lime': [0, 158, 47], 'dark green': [0, 117, 44], 'sky blue': [102, 191, 255], 'light blue': [173, 216, 230],
    'blue': [0, 121, 241], 'dark blue': [0, 82, 172], 'navy': [0, 0, 128], 'purple': [200, 122, 255],
    'violet': [135, 60, 190], 'dark purple': [112, 31, 126], 'pink': [255, 109, 194], 'magenta': [255, 0, 255],
    'cyan': [0, 255, 255], 'beige': [211, 176, 131], 'brown': [127, 106, 79], 'dark brown': [76, 63, 47],
    'grey': [130, 130, 130], 'gray': [130, 130, 130], 'light grey': [200, 200, 200],
    'light gray': [200, 200, 200], 'dark grey': [80, 80, 80], 'dark gray': [80, 80, 80],
  };

  // The browser's key names (KeyboardEvent.code) as raylib numbers them.
  const KEYS = { Space: 32, Escape: 256, Enter: 257, NumpadEnter: 257, Tab: 258, Backspace: 259, Insert: 260,
    Delete: 261, ArrowRight: 262, ArrowLeft: 263, ArrowDown: 264, ArrowUp: 265, PageUp: 266, PageDown: 267,
    Home: 268, End: 269, ShiftLeft: 340, ControlLeft: 341, AltLeft: 342, ShiftRight: 344, ControlRight: 345,
    AltRight: 346 };
  for (let c = 65; c <= 90; c++) KEYS['Key' + String.fromCharCode(c)] = c;
  for (let d = 0; d <= 9; d++) KEYS['Digit' + d] = 48 + d;
  for (let f = 1; f <= 12; f++) KEYS['F' + f] = 289 + f;
  // A standard controller's buttons (Gamepad API) as raylib numbers them.
  const PAD = { 0: 7, 1: 6, 2: 8, 3: 5, 4: 9, 5: 11, 6: 10, 7: 12, 8: 13, 9: 15, 12: 1, 13: 3, 14: 4, 15: 2 };

  class Stopped { constructor(message) { this.message = message; } }

  function games(memoryOf, io) {
    const settings = io.settings || {};
    const decoder = new TextDecoder(), encoder = new TextEncoder();
    const view = () => new DataView(memoryOf().buffer);
    const text = (at) => {
      if (!at) return '';
      const bytes = new Uint8Array(memoryOf().buffer, at);
      return decoder.decode(bytes.subarray(0, bytes.indexOf(0)));
    };
    let instance = null, stopFunction = 0;
    let canvas = null, g = null, opened = false, inFrame = false, closing = false, escapeCloses = true;
    let frames = 0, frameSeconds = 1 / 60, gameSeconds = 0, lastTime = 0, fpsCount = 0, fpsSince = 0, fps = 0;

    // --- stopping --------------------------------------------------------------------------------------------
    function stop(message) {
      if (instance && stopFunction) {  // the program's own stop: it shows the message and ends the program
        const at = instance.exports.malloc(encoder.encode(message).length + 1);
        const bytes = encoder.encode(message);
        new Uint8Array(memoryOf().buffer, at, bytes.length + 1).set([...bytes, 0]);
        instance.exports.__indirect_function_table.get(stopFunction)(at);
      }
      throw new Stopped(message);
    }
    const number = (n) => (Number.isInteger(n) ? String(n) : String(+n.toPrecision(6)));

    // --- colours -----------------------------------------------------------------------------------------------
    const css = (rgba) => {
      const v = BigInt.asUintN(64, BigInt(rgba));
      const r = Number((v >> 24n) & 255n), gr = Number((v >> 16n) & 255n), b = Number((v >> 8n) & 255n);
      return `rgba(${r},${gr},${b},${Number(v & 255n) / 255})`;
    };
    function colourOf(name) {
      if (/^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$/.test(name)) {
        const hex = name.slice(1);
        return BigInt('0x' + (hex.length === 6 ? hex + 'FF' : hex));
      }
      const known = NAMED[name.toLowerCase()];
      if (!known) stop(`"${name}" isn't a colour. A colour is one of the colour words (white, black, red, sky blue, ` +
                       `...), or "#RRGGBB": red, green and blue in hexadecimal, for example "#FF8800".`);
      return (BigInt(known[0]) << 24n) | (BigInt(known[1]) << 16n) | (BigInt(known[2]) << 8n) | 255n;
    }

    // --- files -------------------------------------------------------------------------------------------------
    function file(name, what) {
      const found = io.files[name];
      if (!found || !found[what]) stop(`I can't find the ${what} "${name}": it wasn't with the program when it was ` +
                                       `built for the web.`);
      return found[what];
    }

    // --- input ---------------------------------------------------------------------------------------------------
    const keysNow = new Uint8Array(400), keysBefore = new Uint8Array(400), keysHeld = new Uint8Array(400);
    const buttonsNow = new Uint8Array(18), buttonsBefore = new Uint8Array(18), axes = new Float64Array(6);
    let mouseNow = false, mouseBefore = false, mouseHeld = false, mouseX = 0, mouseY = 0;
    const script = [];  // (tests) [frame, what, ...]
    for (const part of (settings.input || '').split(';')) {
      const m = part.trim().match(/^(\d+)\s*:\s*(.*)$/);
      if (m) script.push([Number(m[1]), m[2].trim().split(/\s+/)]);
    }
    const scripted = script.length > 0;
    const scriptKeys = new Uint8Array(400), scriptButtons = new Uint8Array(18), scriptAxes = new Float64Array(6);
    let scriptMouse = false, scriptX = 0, scriptY = 0;

    function listen() {
      if (scripted || typeof window === 'undefined') return;
      window.addEventListener('keydown', (e) => {
        const code = KEYS[e.code];
        if (code === undefined) return;
        keysHeld[code] = 1;
        if (code === 32 || (code >= 262 && code <= 265)) e.preventDefault();  // (not scrolling the page)
        if (io.audio && io.audio.state === 'suspended') io.audio.resume();
        fullNow();  // (a key press lets a page go full screen; F11 stays the browser's own)
      });
      window.addEventListener('keyup', (e) => { const code = KEYS[e.code]; if (code !== undefined) keysHeld[code] = 0; });
      window.addEventListener('blur', () => keysHeld.fill(0));
      // (the canvas may be shown bigger or smaller than the game, with bars: 'object-fit: contain' when it fits the
      // page or the screen; the mouse is worked back to the game's pixels. Gives no if it is on a bar.)
      const where = (e) => {
        const box = canvas.getBoundingClientRect();
        const scale = Math.min(box.width / canvas.width, box.height / canvas.height) || 1;
        const left = box.left + (box.width - canvas.width * scale) / 2;
        const top = box.top + (box.height - canvas.height * scale) / 2;
        mouseX = (e.clientX - left) / scale;
        mouseY = (e.clientY - top) / scale;
        return mouseX >= 0 && mouseY >= 0 && mouseX < canvas.width && mouseY < canvas.height;
      };
      canvas.addEventListener('mousemove', where);
      canvas.addEventListener('mousedown', (e) => { if (where(e) && e.button === 0) mouseHeld = true;
        fullNow();  // (a click lets a page go full screen)
        if (io.audio && io.audio.state === 'suspended') io.audio.resume(); });
      window.addEventListener('mouseup', (e) => { if (e.button === 0) mouseHeld = false; });
    }

    // --- full screen: a page may only ask for it just after a key press or a click, so a wish made before then waits
    // for one ('switch to full screen' in the program's first steps, for example) --------------------------------------
    let fullWanted = null;  // (yes, no, or null: nothing asked)
    function fullNow() {
      if (fullWanted === null || typeof document === 'undefined' || !canvas) return;
      const full = !!document.fullscreenElement;
      if (fullWanted && !full && canvas.requestFullscreen) {
        canvas.requestFullscreen().then(() => { fullWanted = null; }, () => {});  // (refused: waits for a key or click)
      } else if (!fullWanted && full && document.exitFullscreen) {
        document.exitFullscreen().then(() => { fullWanted = null; }, () => {});
      } else fullWanted = null;
    }

    function readInput() {
      keysBefore.set(keysNow);
      buttonsBefore.set(buttonsNow);
      mouseBefore = mouseNow;
      if (scripted) {
        for (const [when, what] of script) {
          if (when !== frames + 1) continue;  // (the frame about to start)
          if (what[0] === 'key') scriptKeys[+what[1]] = what[2] === 'down' ? 1 : 0;
          else if (what[0] === 'button') scriptButtons[+what[1]] = what[2] === 'down' ? 1 : 0;
          else if (what[0] === 'stick') scriptAxes[+what[1]] = +what[2];
          else if (what[0] === 'mouse' && what.length === 3) { scriptX = +what[1]; scriptY = +what[2]; }
          else if (what[0] === 'mouse') scriptMouse = what[1] === 'down';
        }
        keysNow.set(scriptKeys); buttonsNow.set(scriptButtons); axes.set(scriptAxes);
        mouseNow = scriptMouse; mouseX = scriptX; mouseY = scriptY;
        return;
      }
      keysNow.set(keysHeld);
      mouseNow = mouseHeld;
      buttonsNow.fill(0); axes.fill(0);
      const pads = typeof navigator !== 'undefined' && navigator.getGamepads ? navigator.getGamepads() : [];
      const pad = [...pads].find((p) => p && p.connected);
      if (pad) {
        pad.buttons.forEach((b, i) => { if (PAD[i] !== undefined && b.pressed) buttonsNow[PAD[i]] = 1; });
        for (let a = 0; a < 4 && a < pad.axes.length; a++) axes[a] = pad.axes[a];
      }
    }
    const keyIs = (state, key) => {
      key = Number(key);
      if (key >= 340 && key <= 342) return !!(state[key] || state[key + 4]);
      return key >= 0 && key < 400 && !!state[key];
    };

    // --- sprites: records of the program's, 8 bytes a field (pillar.py: SPRITE_FIELDS) -----------------------------
    const F = { x: 0, y: 8, width: 16, height: 24, xSpeed: 32, ySpeed: 40, picture: 48, colour: 56, pictures: 64,
                frame: 72, clock: 80, hidden: 88, standing: 96, flipped: 104 };
    const SIZE = 112;
    const get = (s, f) => view().getFloat64(s + F[f], true);
    const set = (s, f, v) => view().setFloat64(s + F[f], v, true);
    const whole = (s, f) => Number(view().getBigInt64(s + F[f], true));
    const setWhole = (s, f, v) => view().setBigInt64(s + F[f], BigInt(v), true);
    const pointer = (s, f) => view().getUint32(s + F[f], true);
    function each(given, isList) {  // a sprite, or each sprite of a list (length, capacity, items)
      if (!Number(isList)) return [given];
      const length = Number(view().getBigInt64(given, true)), items = view().getUint32(given + 16, true);
      const all = [];
      for (let i = 0; i < length; i++) all.push(view().getUint32(items + i * 8, true));
      return all;
    }
    function newSprite() {
      const s = instance.exports.malloc(SIZE);
      new Uint8Array(memoryOf().buffer, s, SIZE).fill(0);
      setWhole(s, 'pictures', 1); setWhole(s, 'frame', 1);
      return s;
    }

    function drawing(what) {
      if (!opened) stop(`'${what}' draws in the game window, so the program needs one first: for example 'create a ` +
                        `game window showing "My Game", 800 by 450'.`);
      if (!inFrame) stop(`'${what}' draws in a frame of the game, so it goes under 'every frame:' (or in a sentence ` +
                         `taught to the program that is used there).`);
    }
    function overlap(a, b) {
      if (a === b || whole(a, 'hidden') || whole(b, 'hidden')) return false;
      return get(a, 'x') < get(b, 'x') + get(b, 'width') && get(b, 'x') < get(a, 'x') + get(a, 'width') &&
             get(a, 'y') < get(b, 'y') + get(b, 'height') && get(b, 'y') < get(a, 'y') + get(a, 'height');
    }
    function pushOut(a, b, bounce) {
      if (!overlap(a, b)) return;
      const out = [get(a, 'x') + get(a, 'width') - get(b, 'x'), get(b, 'x') + get(b, 'width') - get(a, 'x'),
                   get(a, 'y') + get(a, 'height') - get(b, 'y'), get(b, 'y') + get(b, 'height') - get(a, 'y')];
      let way = 0;
      for (let i = 1; i < 4; i++) if (out[i] < out[way]) way = i;
      const turn = (f, wrongWay) => { if (wrongWay(get(a, f))) set(a, f, bounce ? -get(a, f) : 0); };
      if (way === 0) { set(a, 'x', get(a, 'x') - out[0]); turn('xSpeed', (v) => v > 0); }
      else if (way === 1) { set(a, 'x', get(a, 'x') + out[1]); turn('xSpeed', (v) => v < 0); }
      else if (way === 2) { set(a, 'y', get(a, 'y') - out[2]); turn('ySpeed', (v) => v > 0); if (!bounce) setWhole(a, 'standing', 1); }
      else { set(a, 'y', get(a, 'y') + out[3]); turn('ySpeed', (v) => v < 0); }
    }
    function keepInside(given, isList, bounce) {
      const width = canvas.width, height = canvas.height;
      for (const s of each(given, isList)) {
        if (whole(s, 'hidden')) continue;
        const turn = (f, wrongWay) => { if (wrongWay(get(s, f))) set(s, f, bounce ? -get(s, f) : 0); };
        if (get(s, 'x') < 0) { set(s, 'x', 0); turn('xSpeed', (v) => v < 0); }
        if (get(s, 'x') + get(s, 'width') > width) { set(s, 'x', width - get(s, 'width')); turn('xSpeed', (v) => v > 0); }
        if (get(s, 'y') < 0) { set(s, 'y', 0); turn('ySpeed', (v) => v < 0); }
        if (get(s, 'y') + get(s, 'height') >= height) {
          set(s, 'y', height - get(s, 'height')); turn('ySpeed', (v) => v > 0);
          if (!bounce) setWhole(s, 'standing', 1);
        }
      }
    }

    // --- sound -----------------------------------------------------------------------------------------------------
    let master = null, music = null, musicName = '';
    function audio() {
      if (!io.audio) return null;
      if (!master) { master = io.audio.createGain(); master.connect(io.audio.destination); }
      return master;
    }
    function heard(what, name) { if (settings.sounds) io.write(`ALANKAR_GAME_SOUND ${what} ${name}\n`, true); }

    // --- the functions the program calls -----------------------------------------------------------------------------
    const imports = {
      alkg_begin(stop, folder, escape, f11) { stopFunction = stop; escapeCloses = !!escape; },  // (F11: the browser's)
      alkg_full_screen(on) { fullWanted = !!Number(on); fullNow(); },
      alkg_window(title, width, height, resizable) {
        if (opened) stop('A program has one game window, and this one already has it.');
        if (!(width >= 1 && height >= 1 && width <= 16384 && height <= 16384))
          stop(`A game window can't be ${number(width)} by ${number(height)}: each side is from 1 to 16384.`);
        canvas = io.canvas;
        canvas.width = Math.floor(width); canvas.height = Math.floor(height);
        // (a resizable one fits the page, as big as fits, with bars; the game keeps its own size, as in a window)
        if (Number(resizable) && canvas.classList) canvas.classList.add('fits');
        g = canvas.getContext('2d');
        if (typeof document !== 'undefined') document.title = text(title);
        if (io.titled) io.titled(text(title));
        opened = true;
        listen();
      },
      alkg_close() { closing = true; },
      alkg_frame_time: () => (frames ? frameSeconds : 0),
      alkg_game_time: () => gameSeconds,
      alkg_fps: () => BigInt(settings.step ? Math.round(1 / settings.step) : fps),
      alkg_screen_width: () => BigInt(opened ? canvas.width : 0),
      alkg_screen_height: () => BigInt(opened ? canvas.height : 0),

      alkg_colour: (at) => colourOf(text(at)),
      alkg_rgb(r, gr, b) {
        for (const part of [r, gr, b])
          if (!(part >= 0 && part <= 255)) stop(`A colour is made from three numbers from 0 to 255 (how much red, ` +
                                               `green and blue), but one of them is ${number(part)}.`);
        const made = '#' + [r, gr, b].map((v) => Math.round(v).toString(16).toUpperCase().padStart(2, '0')).join('');
        const at = instance.exports.malloc(8);
        new Uint8Array(memoryOf().buffer, at, 8).set([...encoder.encode(made), 0]);
        return at;
      },
      alkg_fill(colour) { drawing('fill the screen'); g.fillStyle = css(colour); g.fillRect(0, 0, canvas.width, canvas.height); },
      alkg_rectangle(w, h, colour, x, y) { drawing('draw a rectangle'); g.fillStyle = css(colour); g.fillRect(x, y, w, h); },
      alkg_circle(r, colour, x, y) {
        drawing('draw a circle');
        g.fillStyle = css(colour); g.beginPath(); g.arc(x, y, r, 0, 2 * Math.PI); g.fill();
      },
      alkg_line(x1, y1, x2, y2, colour) {
        drawing('draw a line');
        g.strokeStyle = css(colour); g.lineWidth = 2; g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
      },
      alkg_text(at, colour, x, y, size) {
        drawing('draw text');
        if (!(size > 0 && size <= 1000)) stop(`Text can't be ${number(size)} pixels high: give a size from 1 to 1000.`);
        g.fillStyle = css(colour); g.font = `${size}px "Segoe UI", system-ui, sans-serif`; g.textBaseline = 'top';
        g.fillText(text(at), x, y);
      },
      alkg_picture(at, x, y, w, h) {
        drawing('draw the picture');
        const picture = file(text(at), 'picture');
        g.drawImage(picture, x, y, w < 0 ? picture.width : w, h < 0 ? picture.height : h);
      },

      alkg_sprite_picture(at, count, x, y) {
        if (!opened) stop('A sprite with a picture needs the game window first: create it before the sprite.');
        count = Number(count);
        if (count < 1 || count > 4096) stop(`A sprite's file can't have ${count} pictures: give a number from 1 to 4096.`);
        const picture = file(text(at), 'picture'), s = newSprite();
        view().setBigUint64(s + F.picture, BigInt(at), true);
        setWhole(s, 'pictures', count);
        set(s, 'width', picture.width / count); set(s, 'height', picture.height); set(s, 'x', x); set(s, 'y', y);
        return s;
      },
      alkg_sprite_box(w, h, colour, x, y) {
        if (!(w >= 0 && h >= 0)) stop(`A sprite can't be ${number(w)} by ${number(h)}: its sides can't be less than 0.`);
        colourOf(text(colour));
        const s = newSprite();
        view().setBigUint64(s + F.colour, BigInt(colour), true);
        set(s, 'width', w); set(s, 'height', h); set(s, 'x', x); set(s, 'y', y);
        return s;
      },
      alkg_draw_sprite(given, isList) {
        drawing('draw');
        for (const s of each(given, isList)) {
          if (whole(s, 'hidden')) continue;
          const x = get(s, 'x'), y = get(s, 'y'), w = get(s, 'width'), h = get(s, 'height');
          const name = text(pointer(s, 'picture'));
          if (!name) { g.fillStyle = css(colourOf(text(pointer(s, 'colour')))); g.fillRect(x, y, w, h); continue; }
          const picture = file(name, 'picture'), count = Math.max(1, whole(s, 'pictures'));
          const across = picture.width / count, frame = Math.min(Math.max(whole(s, 'frame'), 1), count);
          if (whole(s, 'flipped')) {
            g.save(); g.translate(x + w, y); g.scale(-1, 1);
            g.drawImage(picture, across * (frame - 1), 0, across, picture.height, 0, 0, w, h);
            g.restore();
          } else g.drawImage(picture, across * (frame - 1), 0, across, picture.height, x, y, w, h);
        }
      },
      alkg_animate(given, isList, rate) {
        if (!(rate >= 0 && rate <= 1000)) stop(`A sprite can't be animated at ${number(rate)} pictures a second: give a ` +
                                               `number from 0 to 1000.`);
        const seconds = imports.alkg_frame_time();
        for (const s of each(given, isList)) {
          const count = whole(s, 'pictures');
          if (count <= 1 || rate === 0) continue;
          let clock = get(s, 'clock') + seconds, frame = whole(s, 'frame');
          while (clock >= 1 / rate) { clock -= 1 / rate; frame = frame >= count ? 1 : frame + 1; }
          set(s, 'clock', clock); setWhole(s, 'frame', frame);
        }
      },
      alkg_hide(given, isList) { for (const s of each(given, isList)) setWhole(s, 'hidden', 1); },
      alkg_face(given, isList, left) { for (const s of each(given, isList)) setWhole(s, 'flipped', left ? 1 : 0); },

      alkg_key_down: (key) => (keyIs(keysNow, key) ? 1 : 0),
      alkg_key_up: (key) => (keyIs(keysNow, key) ? 0 : 1),
      alkg_key_pressed: (key) => (keyIs(keysNow, key) && !keyIs(keysBefore, key) ? 1 : 0),
      alkg_key_released: (key) => (!keyIs(keysNow, key) && keyIs(keysBefore, key) ? 1 : 0),
      alkg_mouse_x: () => BigInt(Math.floor(mouseX)),
      alkg_mouse_y: () => BigInt(Math.floor(mouseY)),
      alkg_mouse_down: () => (mouseNow ? 1 : 0),
      alkg_mouse_clicked: () => (mouseNow && !mouseBefore ? 1 : 0),
      alkg_button_down: (b) => (buttonsNow[Number(b)] ? 1 : 0),
      alkg_button_pressed: (b) => (buttonsNow[Number(b)] && !buttonsBefore[Number(b)] ? 1 : 0),
      alkg_stick(which) { const v = axes[Number(which)] || 0; return Math.abs(v) < 0.1 ? 0 : v; },

      alkg_touches(a, aList, b, bList) {
        for (const one of each(a, aList)) for (const other of each(b, bList)) if (overlap(one, other)) return 1;
        return 0;
      },
      alkg_mouse_over(given, isList) {
        for (const s of each(given, isList))
          if (!whole(s, 'hidden') && mouseX >= get(s, 'x') && mouseX < get(s, 'x') + get(s, 'width') &&
              mouseY >= get(s, 'y') && mouseY < get(s, 'y') + get(s, 'height')) return 1;
        return 0;
      },

      alkg_sound(at) {
        if (!opened) stop("'play the sound' needs the game window first.");
        const name = text(at), sound = file(name, 'sound');
        heard('sound', name);
        const out = audio();
        if (!out || sound === true) return;  // (no sound here: silent)
        const source = io.audio.createBufferSource();
        source.buffer = sound; source.connect(out); source.start();
      },
      alkg_music(at) {
        if (!opened) stop("'play the music' needs the game window first.");
        const name = text(at), sound = file(name, 'sound');
        heard('music', name);
        if (music && musicName === name) return;
        imports.alkg_stop_music(true);
        musicName = name;
        const out = audio();
        if (!out || sound === true) return;
        music = io.audio.createBufferSource();
        music.buffer = sound; music.loop = true; music.connect(out); music.start();
      },
      alkg_stop_music(quietly) {
        if (quietly !== true) heard('stop', 'music');
        if (music) music.stop();
        music = null; musicName = '';
      },
      alkg_volume(percent) {
        if (!(percent >= 0 && percent <= 100)) stop(`The volume can't be ${number(percent)} percent: give a number from 0 to 100.`);
        heard('volume', number(percent));
        const out = audio();
        if (out) out.gain.value = percent / 100;
      },

      alkg_move(given, isList) {
        const seconds = imports.alkg_frame_time();
        for (const s of each(given, isList)) {
          set(s, 'x', get(s, 'x') + get(s, 'xSpeed') * seconds);
          set(s, 'y', get(s, 'y') + get(s, 'ySpeed') * seconds);
          setWhole(s, 'standing', 0);
        }
      },
      alkg_gravity(given, isList, strength) {
        const seconds = imports.alkg_frame_time();
        for (const s of each(given, isList)) set(s, 'ySpeed', get(s, 'ySpeed') + strength * seconds);
      },
      alkg_keep_out(a, aList, b, bList) { for (const one of each(a, aList)) for (const other of each(b, bList)) pushOut(one, other, false); },
      alkg_bounce_off(a, aList, b, bList) { for (const one of each(a, aList)) for (const other of each(b, bList)) pushOut(one, other, true); },
      alkg_keep_on_screen(given, isList) { keepInside(given, isList, false); },
      alkg_bounce_edges(given, isList) { keepInside(given, isList, true); },

      alkg_finish() { finished(); },
    };

    // The frame: waits for the page's next frame (the program is suspended meanwhile), then starts it.
    async function nextFrame() {
      if (!opened) stop("'every frame:' needs a game window: create one first, for example 'create a game window " +
                        "showing \"My Game\", 800 by 450'.");
      inFrame = false;
      if (closing || (settings.frames && frames >= settings.frames)) return 0;
      const now = (await io.frame()) / 1000;
      readInput();
      if (escapeCloses && keyIs(keysNow, 256) && !keyIs(keysBefore, 256)) return 0;
      if (settings.step) frameSeconds = settings.step;
      else if (frames > 0) frameSeconds = Math.min(now - lastTime, 0.1);
      lastTime = now;
      gameSeconds += frameSeconds;
      frames++;
      fpsCount++;
      if (now - fpsSince >= 1) { fps = fpsCount; fpsCount = 0; fpsSince = now; }
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.fillStyle = '#000'; g.fillRect(0, 0, canvas.width, canvas.height);
      inFrame = true;
      return 1;
    }
    function finished() {
      inFrame = false;
      if (music) { music.stop(); music = null; }
      if (io.finished) io.finished();
    }
    return {
      imports, nextFrame, Stopped,
      started(made) { instance = made; },
      get frames() { return frames; },
    };
  }

  // Everything a game needs before it starts: its pictures decoded and its sounds made ready to play.
  // (A sound the browser hasn't decoded within a few seconds is left silent, rather than the game never starting.)
  async function prepare(files, audio, write) {
    const ready = {}, waiting = [];
    let silent = false;
    const giveUp = (seconds) => new Promise((done) => setTimeout(() => done(null), seconds * 1000));
    for (const [name, { type, data }] of Object.entries(files)) {
      const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
      if (type.startsWith('image/')) {
        const picture = new Image();
        picture.src = URL.createObjectURL(new Blob([bytes], { type }));
        waiting.push(picture.decode().then(() => { ready[name] = { picture }; }));
      } else if (audio) {
        const decoding = audio.decodeAudioData(bytes.buffer).catch(() => null);
        waiting.push(Promise.race([decoding, giveUp(3)]).then((sound) => {
          ready[name] = { sound: sound || true };
          if (!sound) silent = true;
        }));
      } else ready[name] = { sound: true };
    }
    await Promise.all(waiting);
    if (silent && write) write('This browser could not get the sounds ready in time, so the game is silent.\n', true);
    return ready;
  }

  const made = { games, prepare, Stopped };
  if (typeof module !== 'undefined' && module.exports) module.exports = made;
  else root.AlankarGames = made;
})(this);
