import { bindings, defineConfig } from "cf/config";
import * as entrypoint from "./src/index.ts" with { type: "cf-worker" };

export default defineConfig({
  worker: {
    name: "dw-memory-gateway",
    entrypoint,
    compatibilityDate: "2026-11-30",
    env: {
      DW_API_ORIGIN: bindings.secret(),
      DW_GATEWAY_HMAC_KEY: bindings.secret(),
      DW_GATEWAY_KEY_ID: bindings.text("dw-gateway-v1"),
      INSTALLATION_REGISTRY: bindings.secret(),
      RATE_LIMITER: bindings.rateLimit({
        namespace: "dw-memory-gateway-installations",
        simple: { limit: 60, period: 60 },
      }),
    },
  },
});
