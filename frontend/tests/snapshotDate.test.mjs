import assert from "node:assert/strict";
import test from "node:test";
import { getJakartaCalendarDate } from "../src/lib/formatters.ts";

test("snapshot timestamps are compared using the Jakarta calendar date", () => {
  assert.equal(
    getJakartaCalendarDate("2026-11-28T18:00:00Z"),
    "2026-11-29",
  );
  assert.equal(
    getJakartaCalendarDate("2026-11-29T01:00:00+07:00"),
    "2026-11-29",
  );
});

test("naive database timestamps are interpreted as UTC", () => {
  assert.equal(
    getJakartaCalendarDate("2026-11-28T18:00:00"),
    "2026-11-29",
  );
});
