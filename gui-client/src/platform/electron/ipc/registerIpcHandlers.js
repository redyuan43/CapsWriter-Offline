const { registerClipboardHandlers } = require("./clipboardHandlers");
const { registerDatabaseHandlers } = require("./databaseHandlers");
const { registerMiscHandlers } = require("./miscHandlers");
const { forwardMonitorEvents, registerProcessMonitorHandlers } = require("./processMonitorHandlers");
const { registerSettingsHandlers } = require("./settingsHandlers");
const { registerWindowHandlers } = require("./windowHandlers");

function registerIpcHandlers(ctx) {
  registerSettingsHandlers(ctx);
  registerDatabaseHandlers(ctx);
  registerClipboardHandlers(ctx);
  registerWindowHandlers(ctx);
  registerProcessMonitorHandlers(ctx);
  registerMiscHandlers(ctx);
}

module.exports = { forwardMonitorEvents, registerIpcHandlers };
