// How the extension finds Alankar's Python: the setting, a .venv (Alankar's source), the installed Alankar (a
// release, found through its launcher on the PATH or, on Windows, its installer's folder), else python on the
// PATH. Run with `node --test test/` (development only: VS Code's API is stood in for).
'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const Module = require('module');

const windows = process.platform === 'win32';
const settings = { pythonPath: '' };
let workspaceFolders = [];

const fakeVscode = {
    workspace: {
        get workspaceFolders() { return workspaceFolders; },
        getConfiguration: () => ({ get: (name, fallback) => (name in settings ? settings[name] : fallback) }),
        getWorkspaceFolder: () => workspaceFolders[0],
    },
};
const load = Module._load;
Module._load = function (request, ...rest) {
    if (request === 'vscode') return fakeVscode;
    if (request === 'vscode-languageclient/node') return { LanguageClient: class {}, TransportKind: {} };
    return load.call(this, request, ...rest);
};
const { findPython, installedAlankarPython, isReleasePython, pythonArgs } = require('../extension.js').forTests;

function folder() {
    return fs.mkdtempSync(path.join(os.tmpdir(), 'alankar-vscode-'));
}

function touch(file) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, '');
}

/** An installed Alankar, laid out as a release is: its folder, and the folder its launcher is in. */
function release() {
    const root = path.join(folder(), 'Alankar');
    if (windows) {
        touch(path.join(root, 'alankar.cmd'));
        touch(path.join(root, 'python', 'python.exe'));
        return { root, launcherFolder: root, python: path.join(root, 'python', 'python.exe') };
    }
    touch(path.join(root, 'bin', 'alankar'));
    touch(path.join(root, 'python', 'bin', 'python3'));
    return { root, launcherFolder: path.join(root, 'bin'), python: path.join(root, 'python', 'bin', 'python3') };
}

function withEnvironment(changes, run) {
    const before = { PATH: process.env.PATH, LOCALAPPDATA: process.env.LOCALAPPDATA };
    Object.assign(process.env, changes);
    for (const [name, value] of Object.entries(changes)) if (value === undefined) delete process.env[name];
    try {
        return run();
    } finally {
        for (const [name, value] of Object.entries(before)) {
            if (value === undefined) delete process.env[name]; else process.env[name] = value;
        }
    }
}

test.beforeEach(() => {
    settings.pythonPath = '';
    workspaceFolders = [];
});

/** An installed Alankar with versions (as its installer and 'alankar upgrade' lay it out): the one 'current'
 * names is used. */
function versionedRelease(current, others) {
    const root = path.join(folder(), 'Alankar');
    const python = (version) => windows
        ? path.join(root, 'versions', version, 'python', 'python.exe')
        : path.join(root, 'versions', version, 'python', 'bin', 'python3');
    touch(path.join(root, windows ? 'alankar.cmd' : path.join('bin', 'alankar')));
    fs.writeFileSync(path.join(root, 'current'), current);
    for (const version of [current, ...others]) {
        touch(python(version));
        touch(path.join(root, 'versions', version, windows ? 'alankar.cmd' : path.join('bin', 'alankar')));
    }
    return { root, launcherFolder: windows ? root : path.join(root, 'bin'), python: python(current) };
}

test('an installed Alankar with versions: the Python of the version "current" names', () => {
    const made = versionedRelease('0.2.0', ['0.1.0']);
    withEnvironment({ PATH: made.launcherFolder, LOCALAPPDATA: folder() }, () => {
        assert.strictEqual(installedAlankarPython(), made.python);
    });
    assert.deepStrictEqual(pythonArgs(made.python, ['-m', 'x']), ['-I', '-m', 'x']);
});

test('the installed Alankar is found through its launcher on the PATH, and its Python gets -I', () => {
    const made = release();
    withEnvironment({ PATH: [folder(), made.launcherFolder].join(path.delimiter), LOCALAPPDATA: folder() }, () => {
        assert.strictEqual(findPython(undefined), made.python);
    });
    assert.ok(isReleasePython(made.python));
    assert.deepStrictEqual(pythonArgs(made.python, ['-m', 'alankar.langserver']), ['-I', '-m', 'alankar.langserver']);
});

test('a .venv (Alankar\'s source) comes before the installed Alankar, and gets no -I', () => {
    const made = release();
    const workspace = folder();
    const venv = path.join(workspace, windows ? '.venv/Scripts/python.exe' : '.venv/bin/python');
    touch(venv);
    workspaceFolders = [{ uri: { fsPath: workspace } }];
    withEnvironment({ PATH: made.launcherFolder }, () => assert.strictEqual(findPython(undefined), venv));
    assert.deepStrictEqual(pythonArgs(venv, ['-m', 'alankar']), ['-m', 'alankar']);
});

test('the setting comes first', () => {
    const made = release();
    settings.pythonPath = path.join(folder(), 'chosen-python');
    withEnvironment({ PATH: made.launcherFolder }, () => assert.strictEqual(findPython(undefined), settings.pythonPath));
});

test('with no Alankar installed, python on the PATH', () => {
    withEnvironment({ PATH: folder(), LOCALAPPDATA: folder() }, () => {
        assert.strictEqual(installedAlankarPython(), null);
        assert.strictEqual(findPython(undefined), windows ? 'python' : 'python3');
    });
});

test('a launcher without a release beside it (alankar installed by pip) is not a release', () => {
    const elsewhere = folder();
    touch(path.join(elsewhere, windows ? 'alankar.cmd' : 'alankar'));
    withEnvironment({ PATH: elsewhere, LOCALAPPDATA: folder() }, () => assert.strictEqual(installedAlankarPython(), null));
});

test('on Windows, the installer\'s own folder, when alankar isn\'t on the PATH', { skip: !windows }, () => {
    const local = folder();
    const root = path.join(local, 'Programs', 'Alankar');
    touch(path.join(root, 'alankar.cmd'));
    touch(path.join(root, 'python', 'python.exe'));
    withEnvironment({ PATH: folder(), LOCALAPPDATA: local }, () => {
        assert.strictEqual(installedAlankarPython(), path.join(root, 'python', 'python.exe'));
    });
});

test('on Linux, a link to bin/alankar (as in ~/.local/bin) leads to the release', { skip: windows }, () => {
    const made = release();
    const links = folder();
    fs.symlinkSync(path.join(made.launcherFolder, 'alankar'), path.join(links, 'alankar'));
    withEnvironment({ PATH: links }, () => assert.strictEqual(installedAlankarPython(), made.python));
});
