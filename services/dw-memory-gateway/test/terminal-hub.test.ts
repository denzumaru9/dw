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
  it("dispatches the DW mailbox event for a newly accepted owner message", async () => {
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
      "https://api.github.com/repos/denzumaru9/dw/dispatches",
    );
    expect(init.method).toBe("POST");
    const headers = new Headers(init.headers);
    expect(headers.get("authorization")).toBe("Bearer test-only-github-token");
    expect(headers.get("user-agent")).toBe("DW-Terminal-Worker/1.0");
    expect(headers.get("accept")).toBe("application/vnd.github+json");
    expect(JSON.parse(String(init.body))).toEqual({ event_type: "dw-terminal-mailbox-message", client_payload: { source: "terminal-hub" } });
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

  it("dispatches each newly accepted message so burst messages cannot be stranded", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const hub = getHub("dispatch-cooldown");

    await hub.notify({ type: "message_available", cursor: 1, dispatchRunner: true });
    await hub.notify({ type: "message_available", cursor: 2, dispatchRunner: true });

    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("allows a retry after GitHub rejects a repository event dispatch", async () => {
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

  

describe("TerminalHub dispatch log redaction", () => {
  it("keeps dispatch failure logs free of synthetic token and message details", async () => {
    const privateToken = "synthetic-private-token-DO-NOT-LOG";
    const privateMessage = "synthetic-owner-message-DO-NOT-LOG";
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const fetchMock = vi.fn(async () => {
      throw new Error(`request failed: ${privateToken}; body=${privateMessage}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    await getHub("dispatch-log-redaction").notify({
      type: "message_available",
      cursor: 3,
      dispatchRunner: true,
    });

    const renderedLogs = warn.mock.calls.map((call) => call.map(String).join(" ")).join("\n");
    expect(renderedLogs).toContain("Runner dispatch request failed before an HTTP response.");
    expect(renderedLogs).not.toContain(privateToken);
    expect(renderedLogs).not.toContain(privateMessage);
    expect(renderedLogs).not.toContain("request failed:");
  });

  it("logs only the HTTP status for rejected dispatches, not the response body", async () => {
    const privateToken = "synthetic-private-token-DO-NOT-LOG";
    const privateMessage = "synthetic-owner-message-DO-NOT-LOG";
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const fetchMock = vi.fn(async () => new Response(
      `provider diagnostic: ${privateToken}; payload=${privateMessage}`,
      { status: 503 },
    ));
    vi.stubGlobal("fetch", fetchMock);

    await getHub("dispatch-response-log-redaction").notify({
      type: "message_available",
      cursor: 4,
      dispatchRunner: true,
    });

    const renderedLogs = JSON.stringify(warn.mock.calls);
    expect(renderedLogs).toContain("GitHub Runner dispatch rejected.");
    expect(renderedLogs).toContain("503");
    expect(renderedLogs).not.toContain(privateToken);
    expect(renderedLogs).not.toContain(privateMessage);
    expect(renderedLogs).not.toContain("provider diagnostic:");
  });
});
