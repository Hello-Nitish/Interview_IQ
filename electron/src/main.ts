import { app, BrowserWindow, dialog, session, shell } from "electron";
import { join } from "node:path";
import { Engine } from "./engine";
import { allowedPermission, mayOpenExternally, sameOrigin } from "./security";

const dataDir = join(process.env.LOCALAPPDATA ?? app.getPath("userData"), "InterviewIQ");
const engine = new Engine({
  packaged: app.isPackaged,
  resources: process.resourcesPath,
  projectRoot: join(__dirname, "..", ".."),
  dataDir,
});

let window: BrowserWindow | null = null;

async function open(): Promise<void> {
  let base: string;
  try {
    base = await engine.start();
  } catch (error) {
    dialog.showErrorBox(
      "InterviewIQ could not start its analysis engine",
      `Close the app and open it again. If this repeats, check that antivirus software is not blocking sidecar.exe.\n\n${(error as Error).message}\n\nLog: ${join(dataDir, "engine.log")}`,
    );
    app.quit();
    return;
  }

  session.defaultSession.setPermissionRequestHandler((contents, permission, callback) =>
    callback(allowedPermission(permission, contents.getURL(), base)));

  window = new BrowserWindow({
    width: 1280, height: 860, minWidth: 960, minHeight: 650, backgroundColor: "#f8fafc",
    title: "InterviewIQ",
    webPreferences: { contextIsolation: true, sandbox: true, nodeIntegration: false, webSecurity: true },
  });
  window.removeMenu();
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (mayOpenExternally(url)) void shell.openExternal(url);
    return { action: "deny" };
  });
  window.webContents.on("will-navigate", (event, url) => {
    if (!sameOrigin(url, base)) {
      event.preventDefault();
      if (mayOpenExternally(url)) void shell.openExternal(url);
    }
  });
  await window.loadURL(base);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (window) {
      if (window.isMinimized()) window.restore();
      window.focus();
    }
  });
  app.whenReady().then(open);
  app.on("window-all-closed", () => app.quit());
  app.on("will-quit", () => engine.stop());
}
