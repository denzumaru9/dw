import { bindings, defineConfig, exports } from "cf/config";
import * as entrypoint from "./src/worker.ts" with { type: "cf-worker" };

export default defineConfig({
  worker: {
    name: "dw-memory-worker",
    entrypoint,
    compatibilityDate: "2026-11-30",
    exports: {
      TerminalHub: exports.durableObject({ storage: "sqlite" }),
    },
    env: {
      // Workers AI free allocation is capped by Cloudflare at 10,000 Neurons/day;
      // excess requests fail on Workers Free rather than incur overage charges.
      AI: bindings.ai(),
      // Dedicated DW-only D1 database provisioned and schema-migrated after the zero-cost gate passed.
      DB: bindings.d1({
        id: "19ca4701-b985-45b0-81da-f2870e9a88c4",
        name: "dw-memory-db",
      }),
      DW_MEMORY_ENCRYPTION_KEYS: bindings.secret(),
      DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID: bindings.secret(),
      TERMINAL_HUB: bindings.durableObject({
        worker: "dw-memory-worker",
        exportName: "TerminalHub",
      }),
      DW_TERMINAL_GITHUB_TOKEN: bindings.secret(),
      RATE_LIMITER: bindings.rateLimit({
        // Positive numeric namespace reserved for DW; read-only audit found no ENCEP rate-limit bindings.
        namespace: "84621379",
        simple: { limit: 60, period: 60 },
      }),
    },
  },
});
