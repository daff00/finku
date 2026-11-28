// frontend/src/contexts/CurrencyContext.tsx
import { createContext, useContext, useState, useEffect, type ReactNode } from "react";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import {
  formatCurrencyAmount,
  type DisplayCurrency,
} from "@/lib/currencyDisplay";

type Currency = DisplayCurrency;

interface CurrencyContextType {
  currency: Currency;
  toggleCurrency: () => void;
  setCurrency: (currency: Currency) => void;
  rate: number | undefined;
  isLoading: boolean;
  rateStatus: "loading" | "fresh" | "stale" | "unavailable";
  formatAmount: (amount: number | undefined, sourceCurrency?: Currency) => string;
}

const CurrencyContext = createContext<CurrencyContextType | undefined>(undefined);

const STORAGE_KEY = "finku_currency";

export function CurrencyProvider({ children }: { children: ReactNode }) {
  const [currency, setCurrency] = useState<Currency>(() => {
    const stored = localStorage.getItem(STORAGE_KEY);
    return (stored as Currency) || "IDR";
  });

  const { data, isLoading, isError } = useExchangeRate();
  const rate = isError ? undefined : data?.rate;
  const rateStatus = isLoading
    ? "loading"
    : isError || !data
      ? "unavailable"
      : data.is_stale
        ? "stale"
        : "fresh";

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, currency);
  }, [currency]);

  const toggleCurrency = () => {
    setCurrency((prev) => (prev === "IDR" ? "USD" : "IDR"));
  };

  const formatAmount = (
    amount: number | undefined,
    sourceCurrency: Currency = "IDR",
  ): string => {
    return formatCurrencyAmount(amount, sourceCurrency, currency, rate, isLoading);
  };

  return (
    <CurrencyContext.Provider
      value={{
        currency,
        toggleCurrency,
        setCurrency,
        rate,
        isLoading,
        rateStatus,
        formatAmount,
      }}
    >
      {children}
    </CurrencyContext.Provider>
  );
}

export function useCurrency() {
  const context = useContext(CurrencyContext);
  if (!context) {
    throw new Error("useCurrency must be used within a CurrencyProvider");
  }
  return context;
}