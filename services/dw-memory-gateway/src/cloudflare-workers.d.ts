declare module "cloudflare:workers" {
  export interface DurableObjectStorage {
    get<T = unknown>(key: string): Promise<T | undefined>;
    put<T = unknown>(key: string, value: T): Promise<void>;
  }

  export interface DurableObjectState {
    acceptWebSocket(socket: WebSocket): void;
    getWebSockets(): WebSocket[];
    storage: DurableObjectStorage;
  }

  export class DurableObject<Env = unknown> {
    protected ctx: DurableObjectState;
    protected env: Env;
    constructor(ctx: DurableObjectState, env: Env);
  }

  export const env: import("./worker").Env;
}

declare global {
  interface ResponseInit {
    webSocket?: WebSocket;
  }

  class WebSocketPair {
    0: WebSocket;
    1: WebSocket;
  }
}

export {};
