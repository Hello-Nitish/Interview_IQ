import { describe, expect, it } from "vitest";
import { allowedPermission, mayOpenExternally, sameOrigin } from "./security";

const base = "http://127.0.0.1:5000";

describe("window rules", () => {
  it("knows its own origin", () => {
    expect(sameOrigin("http://127.0.0.1:5000/api/x", base)).toBe(true);
    expect(sameOrigin("http://127.0.0.1:5001/", base)).toBe(false);
    expect(sameOrigin("https://example.com", base)).toBe(false);
    expect(sameOrigin("not a url", base)).toBe(false);
  });
  it("opens only web links outside", () => {
    expect(mayOpenExternally("https://example.com")).toBe(true);
    for (const bad of ["file:///c:/x", "javascript:alert(1)", "ms-msdt:x", "nope"]) expect(mayOpenExternally(bad)).toBe(false);
  });
  it("lets only our page use the microphone", () => {
    expect(allowedPermission("media", base + "/", base)).toBe(true);
    expect(allowedPermission("media", "https://example.com", base)).toBe(false);
    expect(allowedPermission("geolocation", base, base)).toBe(false);
  });
});
