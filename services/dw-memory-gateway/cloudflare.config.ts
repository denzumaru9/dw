import { bindings, defineConfig } from "cf/config";
import * as entrypoint from "./src/worker.ts" with { type: "cf-worker" };

export default defineConfig({
  worker: {
    name: "dw-memory-worker",
    entrypoint,
    compatibilityDate: "2026-11-30",
    env: {
      // Deliberately invalid sentinel until the zero-cost gate passes and a DW-only D1 database is approved.
      // Never deploy with this ID; replace it only after a verified DW database has been provisioned.
      DB: bindings.d1({
        id: "00000000-0000-0000-0000-000000000000",
        name: "dw-memory-db",
      }),
      DW_MEMORY_ENCRYPTION_KEYS: bindings.secret(),
      DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID: bindings.secret(),
      RATE_LIMITER: bindings.rateLimit({
        // Positive numeric namespace reserved for DW; read-only audit found no ENCEP rate-limit bindings.
        namespace: "84621379",
        simple: { limit: 60, period: 60 },
      }),
    },
  },
});
