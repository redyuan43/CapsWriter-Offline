const { BrowserWindow } = require("electron");
const path = require("path");
const { execSync } = require("child_process");

const isHeadless = process.env.SPEECH_TRANSCRIPTION_HEADLESS === '1';
const devServerPort = process.env.VITE_DEV_PORT || '5175';
const devServerUrl = `http://localhost:${devServerPort}`;

class WindowManager {
  constructor() {
    this.mainWindow = null;
    this.controlPanelWindow = null;
    this.historyWindow = null;
    this.settingsWindow = null;
    this.isHeadless = isHeadless;
    this.lastPosition = null;
    this.previousActiveWindow = null; // 记录显示悬浮球前的活动窗口
    this.floatingWindowDefaultSize = { width: 400, height: 72 };
    this.floatingWindowMaxSize = { width: 1100, height: 640 };
  }

  async createMainWindow() {
    if (this.mainWindow) {
      this.mainWindow.focus();
      this.mainWindow.show();
      return this.mainWindow;
    }

    const { screen } = require('electron');
    const primaryDisplay = screen.getPrimaryDisplay();
    const { width, height } = primaryDisplay.workAreaSize;

    const defaultX = Math.max(0, width - this.floatingWindowDefaultSize.width - 40);
    const defaultY = Math.max(0, height - this.floatingWindowDefaultSize.height - 40);

    this.mainWindow = new BrowserWindow({
      width: this.floatingWindowDefaultSize.width,
      height: this.floatingWindowDefaultSize.height,
      x: this.lastPosition ? this.lastPosition.x : defaultX,
      y: this.lastPosition ? this.lastPosition.y : defaultY,
      frame: false,
      transparent: true,
      alwaysOnTop: true,
      resizable: false,
      skipTaskbar: true,
      movable: true,
      show: false,
      title: '',
      focusable: true,
      hasShadow: false,
      webPreferences: {
        nodeIntegration: false,
        contextIsolation: true,
        backgroundThrottling: false,
        preload: path.join(__dirname, "..", "..", "preload.js"),
      },
    });

    this.mainWindow.on('moved', () => {
      if (this.mainWindow) {
        const [x, y] = this.mainWindow.getPosition();
        this.lastPosition = { x, y };
      }
    });

    if (this.isHeadless) {
      this.mainWindow.setAlwaysOnTop(false);
    }

    const isDev = process.env.NODE_ENV === "development";

    try {
      if (isDev) {
        await this.mainWindow.loadURL(devServerUrl);
        console.log(`Main window loaded URL: ${devServerUrl}`);
      } else {
        await this.mainWindow.loadFile(path.join(__dirname, "..", "dist", "index.html"));
        console.log('Main window loaded file');
      }
    } catch (loadError) {
      console.error('Failed to load main window:', loadError);
    }

    // 监听页面加载完成事件
    this.mainWindow.webContents.on('did-finish-load', () => {
      console.log('Main window finished loading');
    });

    this.mainWindow.webContents.on('did-fail-load', (event, errorCode, errorDescription) => {
      console.error('Main window failed to load:', errorCode, errorDescription);
    });

    // 悬浮球默认隐藏，按 Caps Lock 时才显示
    // this.mainWindow.show();
    // this.mainWindow.focus();

    // if (isDev) {
    //   this.mainWindow.webContents.openDevTools({ mode: 'detach' });
    //   console.log('DevTools opened');
    // }

    this.mainWindow.on("closed", () => {
      this.mainWindow = null;
    });

    return this.mainWindow;
  }

  showFloatingBall() {
    if (this.mainWindow) {
      // 记录当前活动窗口 (Linux only)
      if (process.platform === 'linux') {
        try {
          this.previousActiveWindow = execSync('xdotool getactivewindow 2>/dev/null', { encoding: 'utf-8' }).trim();
          console.log('Previous active window:', this.previousActiveWindow);
        } catch {
          this.previousActiveWindow = null;
        }
      }
      
      this.resizeFloatingBall(
        this.floatingWindowDefaultSize.width,
        this.floatingWindowDefaultSize.height
      );
      this.mainWindow.show();
      this.mainWindow.moveTop();
      if (process.platform === 'linux' && !this.mainWindow.isFocused()) {
        // Align Caps-triggered activation with tray "显示主窗口" path on Linux.
        this.mainWindow.focus();
      }
      console.log('Floating ball shown');
    }
  }

  hideFloatingBall() {
    if (this.mainWindow) {
      this.resizeFloatingBall(
        this.floatingWindowDefaultSize.width,
        this.floatingWindowDefaultSize.height
      );
      const [x, y] = this.mainWindow.getPosition();
      this.lastPosition = { x, y };
      this.mainWindow.hide();
      console.log('Floating ball hidden, position saved:', this.lastPosition);
      // 不在这里激活窗口，让 clipboardManager 在粘贴时激活
    }
  }

  resizeFloatingBall(width, height) {
    if (!this.mainWindow || this.mainWindow.isDestroyed()) return false;

    const targetWidth = Math.max(
      this.floatingWindowDefaultSize.width,
      Math.min(this.floatingWindowMaxSize.width, Number(width) || this.floatingWindowDefaultSize.width)
    );
    const targetHeight = Math.max(
      this.floatingWindowDefaultSize.height,
      Math.min(this.floatingWindowMaxSize.height, Number(height) || this.floatingWindowDefaultSize.height)
    );

    const [currentWidth, currentHeight] = this.mainWindow.getSize();
    if (currentWidth === targetWidth && currentHeight === targetHeight) {
      return true;
    }

    this.mainWindow.setSize(targetWidth, targetHeight, true);
    return true;
  }

  async createControlPanelWindow() {
    if (this.isHeadless) {
      return null;
    }

    if (this.controlPanelWindow) {
      this.controlPanelWindow.focus();
      return this.controlPanelWindow;
    }

    this.controlPanelWindow = new BrowserWindow({
      width: 800,
      height: 600,
      show: false,
      webPreferences: {
        nodeIntegration: false,
        contextIsolation: true,
        preload: path.join(__dirname, "..", "..", "preload.js"),
      },
    });

    const isDev = process.env.NODE_ENV === "development";

    if (isDev) {
      await this.controlPanelWindow.loadURL(`${devServerUrl}?panel=control`);
    } else {
      await this.controlPanelWindow.loadFile(
        path.join(__dirname, "..", "dist", "index.html"),
        { query: { panel: "control" } }
      );
    }

    this.controlPanelWindow.on("closed", () => {
      this.controlPanelWindow = null;
    });

    return this.controlPanelWindow;
  }

  async createHistoryWindow() {
    if (this.historyWindow) {
      this.historyWindow.focus();
      return this.historyWindow;
    }

    this.historyWindow = new BrowserWindow({
      width: 1000,
      height: 700,
      show: false,
      title: "转录历史 - 语音转写",
      alwaysOnTop: true,
      webPreferences: {
        nodeIntegration: false,
        contextIsolation: true,
        preload: path.join(__dirname, "..", "..", "preload.js"),
      },
    });

    const isDev = process.env.NODE_ENV === "development";

    if (isDev) {
      await this.historyWindow.loadURL(`${devServerUrl}/history.html`);
    } else {
      await this.historyWindow.loadFile(
        path.join(__dirname, "..", "dist", "history.html")
      );
    }

    this.historyWindow.on("closed", () => {
      this.historyWindow = null;
    });

    return this.historyWindow;
  }

  async createSettingsWindow() {
    if (this.settingsWindow) {
      this.settingsWindow.focus();
      return this.settingsWindow;
    }

    this.settingsWindow = new BrowserWindow({
      width: 700,
      height: 600,
      show: false,
      title: "设置 - 语音转写",
      alwaysOnTop: true,
      webPreferences: {
        nodeIntegration: false,
        contextIsolation: true,
        preload: path.join(__dirname, "..", "..", "preload.js"),
      },
    });

    const isDev = process.env.NODE_ENV === "development";

    if (isDev) {
      await this.settingsWindow.loadURL(`${devServerUrl}?page=settings`);
    } else {
      await this.settingsWindow.loadFile(
        path.join(__dirname, "..", "dist", "settings.html")
      );
    }

    this.settingsWindow.on("closed", () => {
      this.settingsWindow = null;
    });

    return this.settingsWindow;
  }

  showControlPanel() {
    if (this.controlPanelWindow) {
      this.controlPanelWindow.show();
      this.controlPanelWindow.focus();
    } else {
      this.createControlPanelWindow().then(() => {
        this.controlPanelWindow.show();
      });
    }
  }

  hideControlPanel() {
    if (this.controlPanelWindow) {
      this.controlPanelWindow.hide();
    }
  }

  showHistoryWindow() {
    if (this.historyWindow) {
      this.historyWindow.show();
      this.historyWindow.focus();
      this.historyWindow.setAlwaysOnTop(true);
    } else {
      this.createHistoryWindow().then(() => {
        this.historyWindow.show();
        this.historyWindow.focus();
        this.historyWindow.setAlwaysOnTop(true);
      });
    }
  }

  hideHistoryWindow() {
    if (this.historyWindow) {
      this.historyWindow.hide();
    }
  }

  closeHistoryWindow() {
    if (this.historyWindow) {
      this.historyWindow.close();
    }
  }

  showSettingsWindow() {
    if (this.settingsWindow) {
      this.settingsWindow.show();
      this.settingsWindow.focus();
      this.settingsWindow.setAlwaysOnTop(true);
    } else {
      this.createSettingsWindow().then(() => {
        this.settingsWindow.show();
        this.settingsWindow.focus();
        this.settingsWindow.setAlwaysOnTop(true);
      });
    }
  }

  hideSettingsWindow() {
    if (this.settingsWindow) {
      this.settingsWindow.hide();
    }
  }

  closeSettingsWindow() {
    if (this.settingsWindow) {
      this.settingsWindow.close();
    }
  }

  closeAllWindows() {
    if (this.mainWindow) {
      this.mainWindow.close();
    }
    if (this.controlPanelWindow) {
      this.controlPanelWindow.close();
    }
    if (this.historyWindow) {
      this.historyWindow.close();
    }
    if (this.settingsWindow) {
      this.settingsWindow.close();
    }
  }
}

module.exports = WindowManager;
