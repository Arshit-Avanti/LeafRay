import fs from "node:fs";
import path from "node:path";

/**
 * Prepare an isolated, D:\-locked browser profile, Crashpad dir, disk cache, and env.
 */
export function prepareBrowserProfile(prefix = "browser-") {
  const profileRoot =
    process.env.LEAFRAY_BROWSER_PROFILE_DIR || "D:\\LeafRayData\\temp\\browser_profile";
  const runtimeTmp =
    process.env.LEAFRAY_RUNTIME_TMP ||
    process.env.TEMP ||
    "D:\\LeafRayData\\temp\\runtime_tmp";
  const crashpadDir = path.join(profileRoot, "crashpad");
  const envHomeDir = path.join(profileRoot, "env_home");
  for (const dir of [profileRoot, runtimeTmp, crashpadDir, envHomeDir]) {
    fs.mkdirSync(dir, { recursive: true });
  }
  const userDataDir = fs.mkdtempSync(path.join(profileRoot, prefix));
  const diskCacheDir = path.join(userDataDir, "disk_cache");
  fs.mkdirSync(diskCacheDir, { recursive: true });
  const browserEnv = {
    ...process.env,
    TEMP: runtimeTmp,
    TMP: runtimeTmp,
    TMPDIR: runtimeTmp,
    LOCALAPPDATA: envHomeDir,
    APPDATA: envHomeDir,
    USERPROFILE: envHomeDir,
    HOME: envHomeDir,
    XDG_CACHE_HOME: path.join(envHomeDir, ".cache"),
  };
  const profileArgs = [
    `--crash-dumps-dir=${crashpadDir}`,
    `--disk-cache-dir=${diskCacheDir}`,
    "--disable-crash-reporter",
    "--no-first-run",
    "--no-default-browser-check",
  ];
  return {
    userDataDir,
    browserEnv,
    profileArgs,
    cleanup() {
      try {
        fs.rmSync(userDataDir, { recursive: true, force: true });
      } catch {
        // Best-effort temp profile cleanup
      }
    },
  };
}
