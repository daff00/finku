import assert from "node:assert/strict";
import test from "node:test";
import {
  formatCurrencyAmount,
  selectAccountBalanceSource,
} from "../src/lib/currencyDisplay.ts";

const usdAccountBalance = {
  balance: "20.00",
  currency: "USD",
  idr_balance: "315000.00",
};

test("USD account displays its IDR equivalent in IDR mode", () => {
  const source = selectAccountBalanceSource(usdAccountBalance, "IDR");
  assert.deepEqual(source, { amount: "315000.00", sourceCurrency: "IDR" });

  const display = formatCurrencyAmount(
    Number(source.amount),
    source.sourceCurrency,
    "IDR",
    15750,
    false,
  );
  assert.match(display, /^Rp/);
  assert.match(display, /315\.000/);
});

test("USD account displays its native amount in USD mode", () => {
  const source = selectAccountBalanceSource(usdAccountBalance, "USD");
  assert.deepEqual(source, { amount: "20.00", sourceCurrency: "USD" });

  const display = formatCurrencyAmount(
    Number(source.amount),
    source.sourceCurrency,
    "USD",
    15750,
    false,
  );
  assert.equal(display, "$20.00");
});

test("IDR net-worth total converts once for USD and remains IDR without a rate", () => {
  assert.equal(
    formatCurrencyAmount(415000, "IDR", "USD", 15750, false),
    "$26.35",
  );
  assert.equal(
    formatCurrencyAmount(415000, "IDR", "IDR", undefined, false),
    "Rp 415.000",
  );
});

test("unavailable and loading rates do not fabricate converted amounts", () => {
  assert.equal(
    formatCurrencyAmount(415000, "IDR", "USD", undefined, false),
    "$ —",
  );
  assert.equal(
    formatCurrencyAmount(415000, "IDR", "USD", undefined, true),
    "$ •••",
  );
});

test("missing net-worth data and account balances do not become zero", () => {
  assert.equal(
    formatCurrencyAmount(undefined, "IDR", "IDR", undefined, false),
    "—",
  );
  assert.equal(selectAccountBalanceSource(undefined, "USD"), undefined);
});
