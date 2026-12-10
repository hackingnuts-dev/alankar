// Alankar for VS Code.
//
// This file is deliberately thin. All knowledge of the language lives in the
// Alankar language server (python -m alankar.langserver), which reuses the real
// compiler, so the same server can be used by any other editor. This client:
//   1. finds a Python that has the Alankar compiler installed,
//   2. starts the language server and connects VS Code to it,
//   3. adds the Run button (and Ctrl+F5), which runs `alankar run` on the file,
//   4. adds the Write-with-AI button, which runs `alankar write "..."` and opens the result,
//   5. starts the Alankar debugger (python -m alankar.debugger) for Run and Debug, breakpoints and the
//      Debug button, and adds Write Documentation (`alankar docs`) and Open Interactive Alankar,
//   6. adds Examine a Built Program: the outline, functions or machine instructions of a program you built
//      (`alankar outline`, `alankar functions`, `alankar instructions`), opened beside the code.
// Format Document is the language server's (it does what `alankar tidy` does).

'use strict';

const vscode = require('vscode');
const fs = require('fs');
const path = require('path');
const { execFile, spawn } = require('child_process');
const { LanguageClient, TransportKind } = require('vscode-languageclient/node');

/** @type {LanguageClient | undefined} */
let client;
/** @type {vscode.OutputChannel} */
let output;

const VENV_PYTHONS = process.platform === 'win32'
    ? ['.venv/Scripts/python.exe', 'venv/Scripts/python.exe']
    : ['.venv/bin/python', 'venv/bin/python'];

/** Does this file exist (and not a folder)? */
function isFile(file) {
    try {
        return fs.statSync(file).isFile();
    } catch {
        return false;
    }
}

/**
 * The Python inside an installed Alankar (a release: one folder with its own Python), or null. Found as the
 * person's terminal finds Alankar: `alankar.cmd` (Windows) or `alankar` (Linux) on the PATH, whose Python is
 * python\python.exe beside it, or ../python/bin/python3 from bin/alankar; on Windows also the installer's own
 * folder, %LOCALAPPDATA%\Programs\Alankar. An installed Alankar keeps each version in versions/X.Y.Z and uses
 * the one its `current` file names (`alankar upgrade` changes it), so that version's Python is the one.
 */
function installedAlankarPython() {
    const windows = process.platform === 'win32';
    const candidates = [];
    const add = (root) => {
        const python = windows ? ['python', 'python.exe'] : ['python', 'bin', 'python3'];
        let current = '';
        try { current = fs.readFileSync(path.join(root, 'current'), 'utf8').trim(); } catch { /* (not versioned) */ }
        if (current && /^[0-9A-Za-z.-]+$/.test(current)) {
            candidates.push(path.join(root, 'versions', current, ...python));
        }
        candidates.push(path.join(root, ...python));
    };
    for (const dir of (process.env.PATH || '').split(path.delimiter).filter(Boolean)) {
        const launcher = path.join(dir, windows ? 'alankar.cmd' : 'alankar');
        if (!isFile(launcher)) continue;
        if (windows) {
            add(dir);
        } else {
            let real = launcher;
            try { real = fs.realpathSync(launcher); } catch { /* (a broken link: its own folder) */ }
            add(path.dirname(path.dirname(real)));
        }
    }
    if (windows && process.env.LOCALAPPDATA) {
        add(path.join(process.env.LOCALAPPDATA, 'Programs', 'Alankar'));
    }
    return candidates.find((python) => isFile(python) && isReleasePython(python)) || null;
}

/** Is this the Python inside an installed Alankar (its launcher beside it)? */
function isReleasePython(python) {
    const here = path.dirname(python);
    return process.platform === 'win32'
        ? isFile(path.join(here, '..', 'alankar.cmd'))
        : isFile(path.join(here, '..', '..', 'bin', 'alankar'));
}

/**
 * The arguments for running this Python: an installed Alankar's own Python is started with -I, as its launcher
 * starts it (no PYTHON* settings, no user packages: only what came with Alankar).
 * @param {string} python
 * @param {string[]} args
 */
function pythonArgs(python, args) {
    return isReleasePython(python) ? ['-I', ...args] : args;
}

/**
 * Which Python to use: the setting, else a .venv in the workspace or above the file (Alankar's source), else
 * the installed Alankar's own Python, else `python` on the PATH.
 * @param {vscode.TextDocument | undefined} document
 */
function findPython(document) {
    const folders = vscode.workspace.workspaceFolders || [];
    let configured = vscode.workspace.getConfiguration('alankar').get('pythonPath', '').trim();
    if (configured) {
        const folder = (document && vscode.workspace.getWorkspaceFolder(document.uri)) || folders[0];
        return folder ? configured.replace(/\$\{workspaceFolder\}/g, folder.uri.fsPath) : configured;
    }
    const roots = folders.map((f) => f.uri.fsPath);
    if (document && document.uri.scheme === 'file') {
        for (let dir = path.dirname(document.uri.fsPath); ; dir = path.dirname(dir)) {
            roots.push(dir);
            if (path.dirname(dir) === dir) break;
        }
    }
    for (const root of roots) {
        for (const candidate of VENV_PYTHONS) {
            const python = path.join(root, candidate);
            if (fs.existsSync(python)) return python;
        }
    }
    return installedAlankarPython() || (process.platform === 'win32' ? 'python' : 'python3');
}

/** Check that this Python can import the language server, with a readable reason if not. */
function canRunServer(python) {
    return new Promise((resolve) => {
        execFile(python, pythonArgs(python, ['-c', 'import alankar.langserver.server']), { timeout: 20000 }, (error, _out, stderr) => {
            resolve(error ? (stderr || error.message).trim() : null);
        });
    });
}

async function startClient() {
    const document = vscode.window.activeTextEditor && vscode.window.activeTextEditor.document;
    const python = findPython(document);
    output.appendLine(`Starting the Alankar language server with: ${python}`);

    const problem = await canRunServer(python);
    if (problem) {
        output.appendLine(problem);
        const choice = await vscode.window.showErrorMessage(
            `Alankar: "${python}" can't start the language server. Install Alankar (its installer, or its ` +
            `package for Linux), or, in Alankar's source, pip install -e ".[langserver]"; or choose another Python ` +
            `in the "alankar.pythonPath" setting.`,
            'Open Settings', 'Show Log');
        if (choice === 'Open Settings') {
            vscode.commands.executeCommand('workbench.action.openSettings', 'alankar.pythonPath');
        } else if (choice === 'Show Log') {
            output.show();
        }
        return;
    }

    client = new LanguageClient(
        'alankar',
        'Alankar Language Server',
        { command: python, args: pythonArgs(python, ['-m', 'alankar.langserver']), transport: TransportKind.stdio },
        { documentSelector: [{ language: 'alankar' }], outputChannel: output },
    );
    try {
        await client.start();
    } catch (error) {
        output.appendLine(String(error));
        vscode.window.showErrorMessage('Alankar: the language server stopped unexpectedly. See the "Alankar" output for details.');
        client = undefined;
    }
}

async function stopClient() {
    if (client) {
        const stopping = client;
        client = undefined;
        await stopping.stop();
    }
}

async function runProgram(uri) {
    return runAlankar(uri, 'run', 'Run');
}

/** 'alankar test': runs the program's 'test that' sentences and shows which pass. */
async function testProgram(uri) {
    return runAlankar(uri, 'test', 'Test');
}

async function runAlankar(uri, command, verb) {
    let document = uri instanceof vscode.Uri
        ? await vscode.workspace.openTextDocument(uri)
        : vscode.window.activeTextEditor && vscode.window.activeTextEditor.document;
    if (!document || document.languageId !== 'alankar') {
        vscode.window.showWarningMessage('Open an Alankar (.alk) program to run it.');
        return;
    }
    if (document.isUntitled) {
        vscode.window.showWarningMessage('Save the program as a .alk file first, then run it.');
        return;
    }
    if (document.isDirty && !(await document.save())) {
        return;
    }

    const file = document.uri.fsPath;
    const python = findPython(document);
    const scope = vscode.workspace.getWorkspaceFolder(document.uri) || vscode.TaskScope.Workspace;
    // A task runs the program directly (no shell), so paths with spaces need no quoting.
    const task = new vscode.Task(
        { type: 'alankar', file },
        scope,
        `${verb} ${path.basename(file)}`,
        'alankar',
        new vscode.ProcessExecution(python, pythonArgs(python, ['-m', 'alankar', command, file]),
            { cwd: path.dirname(file) }),
    );
    task.presentationOptions = {
        reveal: vscode.TaskRevealKind.Always,
        panel: vscode.TaskPanelKind.Dedicated,
        clear: true,
        echo: false,
        focus: false,
        showReuseMessage: false,
    };
    await vscode.tasks.executeTask(task);
}

/** The open (or given) .alk program, saved; undefined (with a message) if there isn't one. */
async function savedProgram(uri, verb) {
    const document = uri instanceof vscode.Uri
        ? await vscode.workspace.openTextDocument(uri)
        : vscode.window.activeTextEditor && vscode.window.activeTextEditor.document;
    if (!document || document.languageId !== 'alankar') {
        vscode.window.showWarningMessage(`Open an Alankar (.alk) program to ${verb} it.`);
        return undefined;
    }
    if (document.isUntitled) {
        vscode.window.showWarningMessage(`Save the program as a .alk file first, then ${verb} it.`);
        return undefined;
    }
    if (document.isDirty && !(await document.save())) return undefined;
    return document;
}

/** Run and Debug: the program pauses at breakpoints and 'pause here' lines. */
async function debugProgram(uri) {
    const document = await savedProgram(uri, 'debug');
    if (!document) return;
    const folder = vscode.workspace.getWorkspaceFolder(document.uri);
    await vscode.debug.startDebugging(folder, {
        type: 'alankar', request: 'launch', name: `Debug ${path.basename(document.uri.fsPath)}`,
        program: document.uri.fsPath,
    });
}

/** Starts `python -m alankar.debugger`, which speaks the Debug Adapter Protocol. */
const debugAdapterFactory = {
    createDebugAdapterDescriptor(session) {
        const program = session.configuration.program;
        const document = vscode.workspace.textDocuments.find((d) => d.uri.fsPath === program)
            || (vscode.window.activeTextEditor && vscode.window.activeTextEditor.document);
        const python = findPython(document);
        return new vscode.DebugAdapterExecutable(python, pythonArgs(python, ['-m', 'alankar.debugger']));
    },
};

/** F5 with no launch.json: debug the open .alk file. */
const debugConfigurationProvider = {
    resolveDebugConfiguration(_folder, config) {
        if (!config.type && !config.request && !config.name) {
            const editor = vscode.window.activeTextEditor;
            if (editor && editor.document.languageId === 'alankar') {
                Object.assign(config, { type: 'alankar', request: 'launch', name: 'Debug this Alankar program',
                                        program: '${file}' });
            }
        }
        if (!config.program) {
            vscode.window.showInformationMessage('Open an Alankar (.alk) program to debug it.');
            return undefined;
        }
        return config;
    },
};

/** `alankar docs`: documentation made from the program's notes, opened as a preview. */
async function writeDocs(uri) {
    const document = await savedProgram(uri, 'document');
    if (!document) return;
    const file = document.uri.fsPath;
    const markdown = file.replace(/\.alk$/i, '') + '.md';
    const python = findPython(document);
    execFile(python, pythonArgs(python, ['-m', 'alankar', 'docs', file, '-o', markdown]), { cwd: path.dirname(file) },
        (error, _out, stderr) => {
            if (error) {
                output.appendLine(stderr || error.message);
                vscode.window.showErrorMessage('Alankar: the documentation could not be written. See the "Alankar" output.');
                return;
            }
            vscode.commands.executeCommand('markdown.showPreviewToSide', vscode.Uri.file(markdown));
        });
}

const EXAMINING = [
    { label: 'Outline', key: 'outline', description: 'what it does, in plain English' },
    { label: 'Functions', key: 'functions', description: 'where each function is, how big, what it calls' },
    { label: 'Machine instructions', key: 'instructions', description: "the program's own code, annotated" },
];

/**
 * Examine a Built Program: `alankar outline` (or functions, instructions) on a program you built. The .exe next
 * to the open .alk file if there is one, otherwise one chosen; the answer opens beside the code. Only your own
 * programs: one Alankar didn't build is refused unless you confirm it is yours.
 */
async function examineProgram(uri) {
    const editor = vscode.window.activeTextEditor;
    let exe = uri && uri.fsPath && uri.fsPath.toLowerCase().endsWith('.exe') ? uri.fsPath : undefined;
    if (!exe && editor && editor.document.languageId === 'alankar') {
        const beside = editor.document.uri.fsPath.replace(/\.alk$/i, '') + '.exe';
        if (fs.existsSync(beside)) exe = beside;
    }
    if (!exe) {
        const chosen = await vscode.window.showOpenDialog({ filters: { Programs: ['exe'] }, openLabel: 'Examine' });
        if (!chosen || !chosen.length) return;
        exe = chosen[0].fsPath;
    }
    const how = await vscode.window.showQuickPick(EXAMINING, { placeHolder: `Examine ${path.basename(exe)}` });
    if (!how) return;
    const python = findPython(editor && editor.document);
    const run = (extra) => new Promise((resolve) => execFile(python,
        pythonArgs(python, ['-m', 'alankar', how.key, exe, ...extra]),
        { cwd: path.dirname(exe), maxBuffer: 64 * 1024 * 1024 },
        (error, stdout, stderr) => resolve({ error, stdout, stderr })));
    let result = await run([]);
    if (result.error && /--mine/.test(result.stderr)) {
        const answer = await vscode.window.showWarningMessage(
            `${path.basename(exe)} wasn't built by Alankar. These tools are only for programs you own or have ` +
            'permission to examine. Is it yours?', { modal: true }, 'It is mine');
        if (answer !== 'It is mine') return;
        result = await run(['--mine']);
    }
    if (result.error) {
        output.appendLine(result.stderr || result.error.message);
        vscode.window.showErrorMessage(`Alankar: ${(result.stderr || result.error.message).trim().split(/\r?\n/)[0]}`);
        return;
    }
    const document = await vscode.workspace.openTextDocument({ content: result.stdout, language: 'plaintext' });
    await vscode.window.showTextDocument(document, vscode.ViewColumn.Beside);
}

const BOARDS = [
    { label: 'Arduino Uno', key: 'uno', description: 'pins, sensors, I2C, SPI' },
    { label: 'ESP32', key: 'esp32', description: 'also Wi-Fi and Bluetooth' },
    { label: 'Raspberry Pi Pico', key: 'pico', description: 'pins, sensors, I2C, SPI' },
];

/** Builds the program for a board, then shows it running on a simulated one, with the Wokwi extension: the board,
 *  its lights and sensors (drag a sensor's slider while it runs), and what it sends over serial. */
async function watchOnBoard(uri) {
    const document = await savedProgram(uri, 'simulate');
    if (!document) return;
    const wokwi = vscode.extensions.getExtension('wokwi.wokwi-vscode');
    if (!wokwi) {
        const install = 'Install Wokwi Simulator';
        if (await vscode.window.showInformationMessage(
            'Watching a board needs the Wokwi Simulator extension (free for personal use; it asks you to sign in '
            + 'and get a licence the first time: run "Wokwi: Request a New License").', install) === install) {
            vscode.commands.executeCommand('workbench.extensions.installExtension', 'wokwi.wokwi-vscode');
        }
        return;
    }
    const remembered = vscode.workspace.getConfiguration('alankar').get('board', '');
    const choices = BOARDS.map((b) => Object.assign({ picked: b.key === remembered }, b));
    const board = await vscode.window.showQuickPick(choices, { placeHolder: 'Which board?' });
    if (!board) return;
    await vscode.workspace.getConfiguration('alankar').update('board', board.key, vscode.ConfigurationTarget.Global);
    const file = document.uri.fsPath;
    const folder = path.join(path.dirname(file), `${path.basename(file, path.extname(file))}_${board.key}`);
    await vscode.window.withProgress({
        location: vscode.ProgressLocation.Notification, title: `Building ${path.basename(file)} for the ${board.label}`,
    }, () => new Promise((resolve) => {
        const python = findPython(document);
        execFile(python, pythonArgs(python, ['-m', 'alankar', 'build', 'for', board.key, file]),
            { cwd: path.dirname(file) },
            async (error, stdout, stderr) => {
                resolve();
                if (error) {
                    output.appendLine(stderr || stdout || error.message);
                    output.show(true);
                    vscode.window.showErrorMessage(`Alankar: it couldn't be built for the ${board.label}. See the "Alankar" output.`);
                    return;
                }
                output.appendLine(stdout.trim());
                const config = vscode.Uri.file(path.join(folder, 'wokwi.toml'));
                const chosen = await vscode.commands.executeCommand('wokwi-vscode.selectConfigFile', config);
                if (chosen && chosen.result === false) {
                    vscode.window.showErrorMessage(`Wokwi couldn't use ${config.fsPath}: ${chosen.error}`);
                    return;
                }
                await vscode.commands.executeCommand('wokwi-vscode.start');
            });
    }));
}

/** `alankar interactive` in a terminal: type one sentence at a time. */
function openInteractive() {
    const document = vscode.window.activeTextEditor && vscode.window.activeTextEditor.document;
    const python = findPython(document);
    const terminal = vscode.window.createTerminal({
        name: 'Alankar interactive', shellPath: python, shellArgs: pythonArgs(python, ['-m', 'alankar', 'interactive']),
    });
    terminal.show();
}

/** A short file name from a description, the same way `alankar write` makes one. */
function fileNameFor(description) {
    const small = new Set(['a', 'an', 'the', 'to', 'of', 'and', 'that', 'which', 'program', 'write', 'me', 'please', 'for']);
    const words = (description.toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => !small.has(w));
    return (words.slice(0, 4).join('_') || 'program') + '.alk';
}

/** Describe a program in English; the AI writes it, the compiler checks it, and it opens here. */
async function writeWithAI(uri) {
    const description = await vscode.window.showInputBox({
        title: 'Write an Alankar program with AI',
        prompt: 'Describe what the program should do, in plain English.',
        placeHolder: 'e.g. remember my name and age, then greet me',
        ignoreFocusOut: true,
    });
    if (!description || !description.trim()) return;

    // Save next to: the folder clicked in the Explorer, else the open .alk file, else the workspace.
    const active = vscode.window.activeTextEditor && vscode.window.activeTextEditor.document;
    let folder;
    if (uri instanceof vscode.Uri && uri.scheme === 'file') {
        // The Explorer passes the folder; the editor title button passes the open file.
        folder = fs.existsSync(uri.fsPath) && fs.statSync(uri.fsPath).isDirectory() ? uri.fsPath : path.dirname(uri.fsPath);
    } else if (active && active.uri.scheme === 'file' && active.languageId === 'alankar') {
        folder = path.dirname(active.uri.fsPath);
    } else if (vscode.workspace.workspaceFolders) {
        folder = vscode.workspace.workspaceFolders[0].uri.fsPath;
    }
    const target = await vscode.window.showSaveDialog({
        title: 'Save the new program as',
        defaultUri: folder ? vscode.Uri.file(path.join(folder, fileNameFor(description))) : undefined,
        filters: { 'Alankar programs': ['alk'] },
    });
    if (!target) return;

    const python = findPython(active);
    const args = ['-m', 'alankar', 'write', description.trim(), '-o', target.fsPath, '--force'];
    const model = vscode.workspace.getConfiguration('alankar').get('aiModel', '').trim();
    if (model) args.push('--model', model);

    const result = await vscode.window.withProgress({
        location: vscode.ProgressLocation.Notification,
        title: 'Alankar AI',
        cancellable: true,
    }, (progress, cancel) => new Promise((resolve) => {
        progress.report({ message: 'Starting...' });
        const child = spawn(python, pythonArgs(python, args), { cwd: path.dirname(target.fsPath), env: process.env });
        let stderr = '';
        child.stderr.setEncoding('utf8');
        child.stderr.on('data', (text) => {
            stderr += text;
            const last = text.trim().split(/\r?\n/).pop();
            if (last && last.endsWith('...')) progress.report({ message: last });
        });
        cancel.onCancellationRequested(() => child.kill());
        child.on('error', (error) => resolve({ code: -1, stderr: error.message }));
        child.on('close', (code) => resolve({ code: cancel.isCancellationRequested ? null : code, stderr }));
    }));

    if (result.code === null) return; // cancelled
    output.appendLine(`alankar write: ${description.trim()}`);
    output.appendLine(result.stderr.trim());
    if (result.code === 0) {
        await vscode.window.showTextDocument(await vscode.workspace.openTextDocument(target));
        const choice = await vscode.window.showInformationMessage(
            'Alankar: the AI wrote this program and the compiler found no mistakes.', 'Run it');
        if (choice === 'Run it') await runProgram(target);
    } else if (result.code === 1 && fs.existsSync(target.fsPath)) {
        await vscode.window.showTextDocument(await vscode.workspace.openTextDocument(target));
        vscode.window.showWarningMessage("Alankar: the AI couldn't fix every mistake. They are underlined; see the Problems panel.");
    } else {
        const reason = (result.stderr.trim().split(/\r?\n/).pop() || 'it stopped unexpectedly.').replace(/^AI problem: /, '');
        const choice = await vscode.window.showErrorMessage(`Alankar AI: ${reason}`, 'Show Log');
        if (choice === 'Show Log') output.show();
    }
}

/** @param {vscode.ExtensionContext} context */
async function activate(context) {
    output = vscode.window.createOutputChannel('Alankar');
    context.subscriptions.push(
        output,
        vscode.commands.registerCommand('alankar.run', runProgram),
        vscode.commands.registerCommand('alankar.test', testProgram),
        vscode.commands.registerCommand('alankar.write', writeWithAI),
        vscode.commands.registerCommand('alankar.debug', debugProgram),
        vscode.commands.registerCommand('alankar.docs', writeDocs),
        vscode.commands.registerCommand('alankar.watchOnBoard', watchOnBoard),
        vscode.commands.registerCommand('alankar.interactive', openInteractive),
        vscode.commands.registerCommand('alankar.examine', examineProgram),
        vscode.debug.registerDebugAdapterDescriptorFactory('alankar', debugAdapterFactory),
        vscode.debug.registerDebugConfigurationProvider('alankar', debugConfigurationProvider),
        vscode.commands.registerCommand('alankar.restartServer', async () => {
            await stopClient();
            await startClient();
        }),
        vscode.workspace.onDidChangeConfiguration(async (event) => {
            if (event.affectsConfiguration('alankar.pythonPath')) {
                await stopClient();
                await startClient();
            }
        }),
    );
    await startClient();
}

function deactivate() {
    return stopClient();
}

module.exports = { activate, deactivate, forTests: { findPython, installedAlankarPython, isReleasePython, pythonArgs } };
