import { env } from "cloudflare:test";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TerminalHubEvent } from "../src/terminal-hub";

interface TestHubStub {
  notify(event: TerminalHubEvent): Promise<void>;
}
interface TestHubBinding {
  idFromName(name: string): unknown;
  get(id: unknown): TestHubStub;
}

const hubs = (env as unknown as { TERMINAL_HUB: TestHubBinding }).TERMINAL_HUB;
const getHub = (name: string) => hubs.get(hubs.idFromName(name));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("TerminalHub event dispatch", () => {
  it("dispatches the DW runner workflow for a newly accepted owner message", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await getHub("dispatch-new-owner-message").notify({
      type: "message_available",
      cursor: 1,
      dispatchRunner: true,
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(
      "https://api.github.com/repos/denzumaru9/dw/actions/workflows/dw-terminal-runner.yml/dispatches",
    );
    expect(init.method).toBe("POST");
    const headers = new Headers(init.headers);
    expect(headers.get("authorization")).toBe("Bearer test-only-github-token");
    expect(headers.get("user-agent")).toBe("DW-Terminal-Worker/1.0");
    expect(headers.get("accept")).toBe("application/vnd.github+json");
    expect(JSON.parse(String(init.body))).toEqual({ ref: "main" });
  });

  it("does not dispatch the runner for reply notifications", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await getHub("reply-notification-only").notify({
      type: "reply_available",
      cursor: 2,
    });

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("coalesces repeated message notifications inside the dispatch cooldown", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const hub = getHub("dispatch-cooldown");

    await hub.notify({ type: "message_available", cursor: 1, dispatchRunner: true });
    await hub.notify({ type: "message_available", cursor: 2, dispatchRunner: true });

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("allows a retry after GitHub rejects a workflow dispatch", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(null, { status: 503 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const hub = getHub("dispatch-retry");

    await hub.notify({ type: "message_available", cursor: 1, dispatchRunner: true });
    await hub.notify({ type: "message_available", cursor: 2, dispatchRunner: true });

    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
