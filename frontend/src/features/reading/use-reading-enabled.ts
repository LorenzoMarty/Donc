"use client";

import { useEffect, useState } from "react";

import { readingApi } from "@/services/reading-service";

/** A área de Leitura só aparece quando o backend liga a flag do piloto. Falha = escondida. */
export function useReadingEnabled(active: boolean): boolean {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    Promise.resolve(readingApi.status())
      .then((status) => {
        if (!cancelled) setEnabled(Boolean(status?.enabled));
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [active]);
  return enabled;
}
