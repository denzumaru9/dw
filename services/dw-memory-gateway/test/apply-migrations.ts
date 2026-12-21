import { applyD1Migrations } from "cloudflare:test";
import { env } from "cloudflare:workers";
import { beforeAll } from "vitest";
import type { D1Database } from "../src/worker";

interface TestBindings {
  DB: D1Database;
  TEST_MIGRATIONS: string;
}

const testEnv = env as unknown as TestBindings;

beforeAll(async () => {
  const migrations = JSON.parse(testEnv.TEST_MIGRATIONS) as Parameters<typeof applyD1Migrations>[1];
  await applyD1Migrations(testEnv.DB, migrations);
});
