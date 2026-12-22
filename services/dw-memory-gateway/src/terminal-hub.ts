import { DurableObject } from "cloudflare:workers";

export interface TerminalHubEvent {
  type: "message_available" | "reply_available";
  cursor: number;
}

/**
 * Owner-scoped WebSocket fan-out. Message bodies never cross this channel:
 * clients receive only a cursor hint and fetch authenticated, encrypted-history
 * records through the existing HTTP API.
 */
export class TerminalHub extends DurableObject {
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

    const payload = JSON.stringify(event);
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
