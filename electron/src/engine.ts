import { ChildProcess, spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { createWriteStream, existsSync, mkdirSync } from "node:fs";
import { createServer } from "node:net";
import { join } from "node:path";

export interface LaunchSpec {
  command: string;
  args: string[];
  cwd: string;
  env: NodeJS.ProcessEnv;
}

export interface EnginePaths {
  packaged: boolean;
  resources: string; // folder holding sidecar/ when packaged
  projectRoot: string; // source checkout when not packaged
  dataDir: string; // %LOCALAPPDATA%\InterviewIQ
}

export function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address() as { port: number };
      server.close(() => resolve(port));
    });
  });
}

export function newToken(): string {
  return randomBytes(32).toString("hex");
}

/** How to start the engine. The token travels in the environment, never on the command line. */
export function launchSpec(paths: EnginePaths, port: number, token: string, parentPid: number): LaunchSpec {
  const common = ["--host", "127.0.0.1", "--port", String(port), "--parent-pid", String(parentPid)];
  const env: NodeJS.ProcessEnv = {
    ...process.env,
    INTERVIEWIQ_TOKEN: token,
    INTERVIEWIQ_DB_PATH: join(paths.dataDir, "interviewiq.db"),
    INTERVIEWIQ_SESSIONS_DIR: join(paths.dataDir, "sessions"),
    PYTHON_DOTENV_DISABLED: "1",
  };
  if (paths.packaged) {
    const dir = join(paths.resources, "sidecar");
    return { command: join(dir, "sidecar.exe"), args: common, cwd: dir, env };
  }
  const python = join(paths.projectRoot, ".venv", "Scripts", "python.exe");
  return {
    command: existsSync(python) ? python : "python",
    args: ["-m", "sidecar.server", ...common],
    cwd: paths.projectRoot,
    env: { ...env, PYTHONPATH: paths.projectRoot },
  };
}

export async function waitForHealth(url: string, timeoutMs: number, fetcher: typeof fetch = fetch): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const response = await fetcher(url, { signal: AbortSignal.timeout(2000) });
      if (response.ok) return;
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`The analysis engine did not answer at ${url} within ${Math.round(timeoutMs / 1000)} seconds.`);
}

export class Engine {
  private child: ChildProcess | null = null;
  baseUrl = "";

  constructor(private readonly paths: EnginePaths, private readonly startupMs = 45_000) {}

  async start(): Promise<string> {
    const port = await freePort();
    const spec = launchSpec(this.paths, port, newToken(), process.pid);
    mkdirSync(join(this.paths.dataDir, "sessions"), { recursive: true });
    const log = createWriteStream(join(this.paths.dataDir, "engine.log"), { flags: "w" });
    this.child = spawn(spec.command, spec.args, { cwd: spec.cwd, env: spec.env, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
    this.child.stdout?.pipe(log);
    this.child.stderr?.pipe(log);
    const failed = new Promise<never>((_, reject) => {
      this.child?.once("error", (e) => reject(new Error(`Could not start the engine: ${e.message}`)));
      this.child?.once("exit", (code) => reject(new Error(`The engine stopped at start-up (exit code ${code}).`)));
    });
    this.baseUrl = `http://127.0.0.1:${port}`;
    await Promise.race([waitForHealth(`${this.baseUrl}/health`, this.startupMs), failed]);
    this.child.removeAllListeners("exit");
    return this.baseUrl;
  }

  stop(): void {
    if (this.child && !this.child.killed) this.child.kill();
    this.child = null;
  }
}
