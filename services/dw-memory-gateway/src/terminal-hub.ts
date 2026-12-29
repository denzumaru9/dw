import { DurableObject } from "cloudflare:workers";

export interface TerminalHubEvent {
  type: "message_available" | "reply_available";
  cursor: number;
  dispatchRunner?: boolean;
}

interface TerminalHubEnv {
  DW_TERMINAL_GITHUB_TOKEN?: string;
}

/**
 * Owner-scoped WebSocket fan-out. Message bodies never cross this channel:
 * clients receive only a cursor hint and fetch authenticated, encrypted-history
 * records through the existing HTTP API.
 */
export class TerminalHub extends DurableObject<TerminalHubEnv> {
  async fetch(request: Request): Promise<Response> {
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
      return new Response("WebSocket upgrade required.", { status: 426 });
    }

    const pair = new WebSocketPair();
    this.ctx.acceptWebSocket(pair[1]);
    pair[1].send(JSON.stringify({ type: "connected" }));

    return new Response(null, {
      status: 101,
      webSocket: pair[0],
    });
  }

  async notify(event: TerminalHubEvent): Promise<void> {
    if (
      !event ||
      !["message_available", "reply_available"].includes(event.type) ||
      !Number.isSafeInteger(event.cursor) ||
      event.cursor < 1
    ) {
      throw new Error("Invalid terminal notification.");
    }

    const { dispatchRunner = false, ...notification } = event;
    const payload = JSON.stringify(notification);
    for (const socket of this.ctx.getWebSockets()) {
      try {
        socket.send(payload);
      } catch {
        try {
          socket.close(1011, "Notification delivery failed.");
        } catch {
          // A concurrently closed socket needs no further action.
        }
      }
    }
    if (dispatchRunner) await this.dispatchRunner();
  }

  private async dispatchRunner(): Promise<void> {
    const token = this.env.DW_TERMINAL_GITHUB_TOKEN;
    if (!token) {
      console.warn("[DW Terminal] Runner dispatch skipped: GitHub token binding is unavailable.");
      return; // Scheduled processing remains the recovery path.
    }

    const now = Date.now();
    const lastDispatch = await this.ctx.storage.get<number>("runner-dispatch-at");
    if (typeof lastDispatch === "number" && now - lastDispatch < 10_000) return;

    await this.ctx.storage.put("runner-dispatch-at", now);
    try {
      const result = await fetch(
        "https://api.github.com/repos/denzumaru9/dw/dispatches",
        {
          method: "POST",
          headers: {
            Accept: "application/vnd.github+json",
            Authorization: "Bearer " + token,
            "User-Agent": "DW-Terminal-Worker/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ event_type: "dw-terminal-mailbox-message", client_payload: { source: "terminal-hub" } }),
        },
      );
      if (!result.ok) {
        console.warn("[DW Terminal] GitHub Runner dispatch rejected.", { status: result.status });
        await this.ctx.storage.put("runner-dispatch-at", now - 10_000);
      }
    } catch {
      console.warn("[DW Terminal] GitHub Runner dispatch request failed before an HTTP response.");
      await this.ctx.storage.put("runner-dispatch-at", now - 10_000);
    }
  }

  webSocketMessage(socket: WebSocket, message: string | ArrayBuffer): void {
    // The channel is server-push only. A small application-level ping is
    // accepted for liveness; all other client payloads are rejected.
    if (message === "ping") {
      socket.send(JSON.stringify({ type: "pong" }));
      return;
    }
    socket.close(1008, "Client messages are not accepted.");
  }

  webSocketClose(
    socket: WebSocket,
    code: number,
    reason: string,
    _wasClean: boolean,
  ): void {
    try {
      socket.close(code, reason);
    } catch {
      // The peer may already have closed.
    }
  }

  webSocketError(socket: WebSocket): void {
    try {
      socket.close(1011, "WebSocket error.");
    } catch {
      // The runtime may already have closed the socket.
    }
  }
}
