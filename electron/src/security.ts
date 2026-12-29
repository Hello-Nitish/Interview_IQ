/** Rules for what the window may open. Pure functions, so they can be tested. */
export function sameOrigin(url: string, base: string): boolean {
  try {
    return new URL(url).origin === new URL(base).origin;
  } catch {
    return false;
  }
}

/** Only plain web links leave the app, and only in the user's own browser. */
export function mayOpenExternally(url: string): boolean {
  try {
    const protocol = new URL(url).protocol;
    return protocol === "https:" || protocol === "http:";
  } catch {
    return false;
  }
}

export function allowedPermission(permission: string, requestOrigin: string, base: string): boolean {
  return permission === "media" && sameOrigin(requestOrigin, base);
}
