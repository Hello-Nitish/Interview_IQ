import { describe, expect, it } from "vitest";
import { freePort, launchSpec, newToken, waitForHealth } from "./engine";

const paths = { packaged: false, resources: "R", projectRoot: "P", dataDir: "D" };

describe("engine launch", () => {
  it("keeps the token out of the command line", () => {
    const token = newToken();
    const spec = launchSpec(paths, 5000, token, 42);
    expect(spec.args.join(" ")).not.toContain(token);
    expect(spec.env.INTERVIEWIQ_TOKEN).toBe(token);
    expect(spec.args).toContain("--parent-pid");
  });
  it("uses the bundled engine when packaged and the user data folder", () => {
    const spec = launchSpec({ ...paths, packaged: true }, 5000, "t", 1);
    expect(spec.command.replace(/\\/g, "/")).toBe("R/sidecar/sidecar.exe");
    expect(spec.env.INTERVIEWIQ_DB_PATH?.replace(/\\/g, "/")).toBe("D/interviewiq.db");
  });
  it("gives distinct tokens and a usable port", async () => {
    expect(newToken()).not.toBe(newToken());
    expect(await freePort()).toBeGreaterThan(1023);
  });
  it("gives up when the engine never answers", async () => {
    const down = (async () => { throw new Error("refused"); }) as unknown as typeof fetch;
    await expect(waitForHealth("http://127.0.0.1:1/health", 600, down)).rejects.toThrow(/did not answer/);
  });
  it("returns once the engine answers", async () => {
    const up = (async () => new Response("ok")) as unknown as typeof fetch;
    await expect(waitForHealth("http://x/health", 2000, up)).resolves.toBeUndefined();
  });
});
