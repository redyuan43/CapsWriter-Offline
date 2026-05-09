const { app, globalShortcut, BrowserWindow, ipcMain, dialog } = require("electron");
const path = require("path");
const { spawn, execSync } = require("child_process");

// Initialize log manager
const LogManager = require("./src/helpers/logManager");

// Create logger instance
const logger = new LogManager();

const HEADLESS_MODE = process.env.SPEECH_TRANSCRIPTION_HEADLESS === '1';
const MANAGED_STACK_MODE = process.env.CAPSWRITER_DEV_MANAGED === '1';
const MANAGED_STACK_SCRIPT = process.env.CAPSWRITER_DEV_SCRIPT || '';
let managedStackStopRequested = false;

// Handle uncaught exceptions
process.on("uncaughtException", (error) => {
  logger.error("Uncaught Exception:", error);
  if (error.code === "EPIPE") {
    return;
  }
  logger.error("Error stack:", error.stack);
});

process.on("unhandledRejection", (reason, promise) => {
  logger.error("Unhandled Rejection at:", { promise, reason });
});

// Import managers
const EnvironmentManager = require("./src/helpers/environment");
const WindowManager = require("./src/helpers/windowManager");
const DatabaseManager = require("./src/helpers/database");
const ClipboardManager = require("./src/helpers/clipboard");
const TrayManager = require("./src/helpers/tray");
const HotkeyManager = require("./src/helpers/hotkeyManager");
const IPCHandlers = require("./src/helpers/ipcHandlers");
const CapsLockListener = require("./src/helpers/capsLockListener");
const ProcessMonitorManager = require("./src/helpers/processMonitorManager");

// Setup production PATH for Python
function setupProductionPath() {
  logger.info('Setting up production PATH', {
    platform: process.platform,
    nodeEnv: process.env.NODE_ENV,
    currentPath: process.env.PATH
  });

  if (process.platform === 'darwin' && process.env.NODE_ENV !== 'development') {
    const commonPaths = [
      '/usr/local/bin',
      '/opt/homebrew/bin',
      '/usr/bin',
      '/bin',
      '/usr/sbin',
      '/sbin',
      '/Library/Frameworks/Python.framework/Versions/3.12/bin',
      '/Library/Frameworks/Python.framework/Versions/3.11/bin',
      '/Library/Frameworks/Python.framework/Versions/3.10/bin',
      '/Library/Frameworks/Python.framework/Versions/3.9/bin',
      '/Library/Frameworks/Python.framework/Versions/3.8/bin',
      // Homebrew Python paths
      '/opt/homebrew/opt/python@3.11/bin',
      '/opt/homebrew/opt/python@3.10/bin',
      '/opt/homebrew/opt/python@3.9/bin',
      '/usr/local/opt/python@3.11/bin',
      '/usr/local/opt/python@3.10/bin',
      '/usr/local/opt/python@3.9/bin'
    ];
    
    const currentPath = process.env.PATH || '';
    const pathsToAdd = commonPaths.filter(p => !currentPath.includes(p));
    
    if (pathsToAdd.length > 0) {
      const newPath = `${currentPath}:${pathsToAdd.join(':')}`;
      process.env.PATH = newPath;
      logger.info('PATH updated', {
        addedPaths: pathsToAdd,
        newPath: newPath
      });
    } else {
      logger.info('PATH already contains all required paths');
    }
  } else if (process.platform === 'win32' && process.env.NODE_ENV !== 'development') {
    // Windows Python paths
    const commonPaths = [
      'C:\\Python311\\Scripts',
      'C:\\Python311',
      'C:\\Python310\\Scripts',
      'C:\\Python310',
      'C:\\Python39\\Scripts',
      'C:\\Python39',
      'C:\\Users\\' + require('os').userInfo().username + '\\AppData\\Local\\Programs\\Python\\Python311\\Scripts',
      'C:\\Users\\' + require('os').userInfo().username + '\\AppData\\Local\\Programs\\Python\\Python311',
      'C:\\Users\\' + require('os').userInfo().username + '\\AppData\\Local\\Programs\\Python\\Python310\\Scripts',
      'C:\\Users\\' + require('os').userInfo().username + '\\AppData\\Local\\Programs\\Python\\Python310'
    ];
    
    const currentPath = process.env.PATH || '';
    const pathsToAdd = commonPaths.filter(p => !currentPath.includes(p));
    
    if (pathsToAdd.length > 0) {
      const newPath = `${currentPath};${pathsToAdd.join(';')}`;
      process.env.PATH = newPath;
      logger.info('Windows PATH updated', {
        addedPaths: pathsToAdd,
        newPath: newPath
      });
    }
  }
}

// Call setup before initialization
setupProductionPath();

// Set ELECTRON_USER_DATA for Python subprocess
process.env.ELECTRON_USER_DATA = app.getPath('userData');
logger.info('ELECTRON_USER_DATA set', {
  ELECTRON_USER_DATA: process.env.ELECTRON_USER_DATA
});

// Initialize managers
const environmentManager = new EnvironmentManager();
const windowManager = new WindowManager();
const databaseManager = new DatabaseManager();
const clipboardManager = new ClipboardManager(logger);
const trayManager = new TrayManager();
const hotkeyManager = new HotkeyManager();
const capsLockListener = new CapsLockListener(logger);
const processMonitorManager = new ProcessMonitorManager(logger);
let clipboardWatchTimer = null;
let clipboardWatchEnabled = false;
let lastClipboardText = "";
const CLIPBOARD_WATCH_INTERVAL_MS = 500;

function safeSendToMainWindow(channel, payload) {
  const win = windowManager.mainWindow;
  if (!win || win.isDestroyed()) return false;
  const wc = win.webContents;
  if (!wc || wc.isDestroyed()) return false;
  try {
    wc.send(channel, payload);
    return true;
  } catch (error) {
    logger.warn(`Failed to send IPC to main window: ${channel}`, error?.message || error);
    return false;
  }
}

function emitClipboardTextChanged(text) {
  logger.info("Clipboard watch emitted change", { textLength: text.length });
  safeSendToMainWindow("clipboard-text-changed", {
    text,
    ts: Date.now(),
  });
}

async function pollClipboardText() {
  if (!clipboardWatchEnabled) return;
  try {
    const text = await clipboardManager.readClipboard();
    const normalized = String(text || "").trim();
    if (!normalized) return;
    if (normalized === lastClipboardText) return;
    lastClipboardText = normalized;
    emitClipboardTextChanged(normalized);
  } catch (error) {
    logger.warn("Clipboard watch poll failed", error?.message || error);
  }
}

function startClipboardWatch() {
  if (clipboardWatchEnabled) return true;
  clipboardWatchEnabled = true;
  if (!clipboardWatchTimer) {
    clipboardWatchTimer = setInterval(() => {
      pollClipboardText();
    }, CLIPBOARD_WATCH_INTERVAL_MS);
  }
  pollClipboardText();
  logger.info("Clipboard watch started", { intervalMs: CLIPBOARD_WATCH_INTERVAL_MS });
  return true;
}

function stopClipboardWatch() {
  clipboardWatchEnabled = false;
  if (clipboardWatchTimer) {
    clearInterval(clipboardWatchTimer);
    clipboardWatchTimer = null;
  }
  logger.info("Clipboard watch stopped");
  return true;
}

function requestManagedStackShutdown() {
  if (!MANAGED_STACK_MODE || managedStackStopRequested) {
    return;
  }

  const scriptPath = MANAGED_STACK_SCRIPT.trim();
  if (!scriptPath) {
    logger.warn("Managed stack mode is enabled but CAPSWRITER_DEV_SCRIPT is empty");
    managedStackStopRequested = true;
    return;
  }

  managedStackStopRequested = true;
  try {
    const child = spawn("bash", [scriptPath, "stop"], {
      detached: true,
      stdio: "ignore",
      cwd: path.dirname(scriptPath),
    });
    child.unref();
    logger.info("Requested managed CapsWriter stack shutdown", { scriptPath });
  } catch (error) {
    logger.error("Failed to request managed stack shutdown", error);
  }
}

function findLegacyCoreClientProcesses() {
  if (process.platform === "linux" || process.platform === "darwin") {
    try {
      const output = execSync("ps -eo pid,args", { encoding: "utf-8" });
      return output
        .split("\n")
        .slice(1)
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line) => {
          const firstSpace = line.indexOf(" ");
          if (firstSpace === -1) {
            return null;
          }
          const pid = line.slice(0, firstSpace).trim();
          const cmd = line.slice(firstSpace + 1).trim();
          return { pid, cmd };
        })
        .filter((item) => item && /\bcore_client\.py\b/.test(item.cmd));
    } catch (error) {
      logger.warn("Failed to inspect running processes for legacy core client", error.message);
      return [];
    }
  }

  if (process.platform === "win32") {
    try {
      const output = execSync(
        'wmic process where "CommandLine like \'%core_client.py%\'" get ProcessId,CommandLine /FORMAT:LIST',
        { encoding: "utf-8" }
      );
      const blocks = output
        .split(/\r?\n\r?\n/)
        .map((block) => block.trim())
        .filter(Boolean);
      return blocks
        .map((block) => {
          const lines = block.split(/\r?\n/);
          const pidLine = lines.find((line) => line.startsWith("ProcessId="));
          const cmdLine = lines.find((line) => line.startsWith("CommandLine="));
          if (!pidLine || !cmdLine) {
            return null;
          }
          return {
            pid: pidLine.replace("ProcessId=", "").trim(),
            cmd: cmdLine.replace("CommandLine=", "").trim()
          };
        })
        .filter((item) => item && /\bcore_client\.py\b/i.test(item.cmd));
    } catch (error) {
      logger.warn("Failed to inspect running processes for legacy core client", error.message);
      return [];
    }
  }

  return [];
}

async function warnIfLegacyCoreClientRunning() {
  if (HEADLESS_MODE) {
    return;
  }

  const processes = findLegacyCoreClientProcesses();
  if (!processes.length) {
    return;
  }

  const pidSummary = processes.map((p) => p.pid).join(", ");
  logger.warn("Detected legacy core_client.py process alongside GUI client", { pids: pidSummary });

  await dialog.showMessageBox({
    type: "warning",
    title: "检测到旧版客户端仍在运行",
    message: "检测到 core_client.py 正在运行",
    detail:
      `core_client.py 也会监听快捷键并执行粘贴，可能导致一次输入出现两次。\n` +
      `建议先关闭旧版客户端后再使用 GUI 客户端。\n\n` +
      `检测到的进程 PID: ${pidSummary}`,
    buttons: ["我知道了"],
    defaultId: 0,
    noLink: true
  });
}

// Ensure data directory and initialize database
const dataDirectory = environmentManager.ensureDataDirectory();
databaseManager.initialize(dataDirectory);
clipboardManager.setDatabaseManager(databaseManager);

// Initialize process monitor manager
processMonitorManager.setDatabaseManager(databaseManager);

// Setup IPC handlers
const ipcHandlers = new IPCHandlers({
  environmentManager,
  databaseManager,
  clipboardManager,
  windowManager,
  hotkeyManager,
  logger,
  processMonitorManager,
});

ipcMain.handle("set-clipboard-watch-enabled", (_event, enabled) => {
  const next = !!enabled;
  if (next) {
    return startClipboardWatch();
  }
  return stopClipboardWatch();
});

ipcMain.handle("get-clipboard-watch-enabled", () => {
  return { success: true, enabled: clipboardWatchEnabled };
});

ipcMain.handle("set-caps-min-hold-ms", (_event, ms) => {
  const value = Number(ms);
  if (!Number.isFinite(value) || value < 0) {
    return { success: false, error: "Invalid value" };
  }
  capsLockListener.minHoldMs = value;
  return { success: true, minHoldMs: value };
});

ipcMain.handle("get-caps-min-hold-ms", () => {
  return { success: true, minHoldMs: capsLockListener.minHoldMs };
});

// Main app startup function
async function startApp() {
  logger.info('Application starting', {
    nodeEnv: process.env.NODE_ENV,
    platform: process.platform,
    arch: process.arch,
    electronVersion: process.versions.electron,
    appVersion: app.getVersion(),
    headless: HEADLESS_MODE
  });

  // Log system info
  logger.info('System info', logger.getSystemInfo());

  // Wait for Vite dev server in development
  if (process.env.NODE_ENV === "development") {
    logger.info('Development mode, waiting for Vite...');
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }

  // Show dock on macOS
  if (process.platform === 'darwin' && app.dock) {
    app.dock.show();
    logger.info('macOS Dock shown');
  }

  // Create main window
  try {
    logger.info('Creating main window...');
    await windowManager.createMainWindow();
    logger.info('Main window created successfully');
  } catch (error) {
    logger.error("Failed to create main window:", error);
  }

  // Create control panel window
  if (HEADLESS_MODE) {
    logger.info('Headless mode, skipping control panel window creation');
  } else {
    try {
      logger.info('Creating control panel window...');
      await windowManager.createControlPanelWindow();
      logger.info('Control panel window created successfully');
    } catch (error) {
      logger.error("Failed to create control panel window:", error);
    }
  }

  await warnIfLegacyCoreClientRunning();

  // Create system tray
  logger.info('Creating system tray...');
  trayManager.setWindows(
    windowManager.mainWindow,
    windowManager.controlPanelWindow
  );
  trayManager.setCreateControlPanelCallback(() =>
    windowManager.createControlPanelWindow()
  );
  trayManager.setCreateSettingsWindowCallback(() =>
    windowManager.showSettingsWindow()
  );
  await trayManager.createTray();
  logger.info('System tray created successfully');

  // Setup Caps Lock listener
  logger.info('Setting up Caps Lock listener...');
  capsLockListener.setOnCapsLockDown(() => {
    logger.info('Caps Lock pressed - showing floating ball and starting recording');
    windowManager.showFloatingBall();
    safeSendToMainWindow('caps-lock-down');
  });

  capsLockListener.setOnCapsLockUp(() => {
    logger.info('Caps Lock released - stopping recording, keep floating ball visible for result');
    
    // 设置剪贴板管理器的目标窗口 ID (用于 Linux 粘贴)
    if (windowManager.previousActiveWindow) {
      clipboardManager.setTargetWindow(windowManager.previousActiveWindow);
    }
    
    // 然后发送停止录音事件
    safeSendToMainWindow('caps-lock-up');

    setTimeout(() => {
      if (process.platform === 'linux') {
        const { execFile } = require('child_process');
        execFile('xdotool', ['key', 'Caps_Lock'], (error, _stdout, stderr) => {
          if (error || stderr) {
            logger.warn('Failed to restore CapsLock via xdotool:', error?.message || stderr);
            return;
          }
          logger.info('Caps Lock restored after release via xdotool');
        });
        return;
      }

      try {
        if (capsLockListener.restoreCapsLockState()) {
          logger.info('Caps Lock restored after release');
        }
      } catch (error) {
        logger.warn('Failed to restore Caps Lock state:', error?.message || error);
      }
    }, 10);
  });

  capsLockListener.setOnConfirmKey(() => {
    safeSendToMainWindow('dictation-confirm-requested');
  });

  capsLockListener.setOnCancelKey(() => {
    safeSendToMainWindow('dictation-cancel-requested');
  });

  const capsLockListenerStarted = capsLockListener.start();
  if (capsLockListenerStarted) {
    logger.info('Caps Lock listener started');
  } else {
    logger.warn('Caps Lock listener unavailable, Caps 唤醒功能已禁用');
  }

  logger.info('Application startup complete');
}

// App ready handler
app.whenReady().then(() => {
  startApp();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});

app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    windowManager.createMainWindow();
  }
});

app.on("will-quit", () => {
  stopClipboardWatch();
  globalShortcut.unregisterAll();
  processMonitorManager.destroy();
  requestManagedStackShutdown();
});

// Export managers for external use
module.exports = {
  environmentManager,
  windowManager,
  databaseManager,
  clipboardManager,
  trayManager,
  hotkeyManager,
  logger,
  processMonitorManager
};
