import { formatIDR } from "./formatters.ts";

export type DisplayCurrency = "IDR" | "USD";

type AccountBalanceAmounts = {
  balance: string;
  currency: DisplayCurrency;
  idr_balance: string;
};

export function selectAccountBalanceSource(
  balance: AccountBalanceAmounts | undefined,
  displayCurrency: DisplayCurrency,
): { amount: string; sourceCurrency: DisplayCurrency } | undefined {
  if (!balance) return undefined;

  if (displayCurrency === "USD" && balance.currency === "USD") {
    return { amount: balance.balance, sourceCurrency: "USD" };
  }

  return { amount: balance.idr_balance, sourceCurrency: "IDR" };
}

export function formatCurrencyAmount(
  amount: number | undefined,
  sourceCurrency: DisplayCurrency,
  targetCurrency: DisplayCurrency,
  rate: number | undefined,
  isLoading: boolean,
): string {
  if (amount === undefined) return "—";

  const formatAsCurrency = (value: number, target: DisplayCurrency) => {
    if (target === "IDR") return formatIDR(value);
    return `$${value.toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  };

  if (sourceCurrency === targetCurrency) {
    return formatAsCurrency(amount, targetCurrency);
  }

  if (sourceCurrency === "USD" && targetCurrency === "IDR") {
    if (!rate) return "Rp —";
    return formatIDR(amount * rate);
  }

  if (sourceCurrency === "IDR" && targetCurrency === "USD") {
    if (isLoading) return "$ •••";
    if (!rate) return "$ —";
    return formatAsCurrency(amount / rate, "USD");
  }

  return formatAsCurrency(amount, targetCurrency);
}
