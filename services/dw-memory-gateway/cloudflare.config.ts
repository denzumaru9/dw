import { bindings, defineConfig } from "cf/config";
import * as entrypoint from "./src/index.ts" with { type: "cf-worker" };

export default defineConfig({
  worker: {
    name: "dw-memory-gateway",
    entrypoint,
    compatibilityDate: "2026-12-21",
    env: {
      DW_API_ORIGIN: bindings.secret(),
      DW_GATEWAY_HMAC_KEY: bindings.secret(),
      INSTALLATION_REGISTRY: bindings.secret(),
      RATE_LIMITER: bindings.rateLimit({
        namespace: "dw-memory-gateway-installations",
        simple: { limit: 60, period: 60 },
      }),
    },
  },
});
