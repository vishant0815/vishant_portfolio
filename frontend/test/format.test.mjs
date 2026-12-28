// Run with: npm test   (Node's built-in test runner, no extra packages)
import assert from "node:assert/strict";
import { test } from "node:test";

import { formatDuration, formatMonth, formatRange, formatYear } from "../src/lib/format.js";

test("months show as short month and year, whatever the server's time zone", () => {
  assert.equal(formatMonth("2023-06-01"), "Jun 2023");
  // Midnight UTC on the 1st must not slip back into the previous month west of Greenwich.
  assert.equal(formatMonth("2024-01-01"), "Jan 2024");
  assert.equal(formatMonth("2025-12-31"), "Dec 2025");
});

test("a range ends in 'present' for a current role", () => {
  assert.equal(formatRange("2023-06-01", "2025-07-31"), "Jun 2023 – Jul 2025");
  assert.equal(formatRange("2026-03-01", null), "Mar 2026 – present");
  assert.equal(formatRange("2026-03-01", ""), "Mar 2026 – present");
});

test("durations count both the first and last month", () => {
  assert.equal(formatDuration("2023-06-01", "2025-07-31"), "2 yrs 2 mos");
  assert.equal(formatDuration("2024-01-01", "2024-12-31"), "1 yr");
  assert.equal(formatDuration("2024-03-01", "2024-03-31"), "1 mo");
  assert.equal(formatDuration("2022-01-15", "2023-02-10"), "1 yr 2 mos");
  assert.equal(formatDuration("2020-09-01", "2022-08-31"), "2 yrs");
});

test("a current role has no duration", () => {
  assert.equal(formatDuration("2026-03-01", null), "");
  assert.equal(formatDuration("2026-03-01", undefined), "");
});

test("years-only dates show just the year", () => {
  assert.equal(formatYear("2019-01-01"), "2019");
});
