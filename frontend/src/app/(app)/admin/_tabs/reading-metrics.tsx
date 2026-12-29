"use client";

import { useEffect, useState } from "react";

import { adminReadingApi, type AdminReadingMetrics } from "@/services/reading-service";

export function ReadingMetricsPanel() {
  const [data, setData] = useState<AdminReadingMetrics | null>(null);

  const [failed, setFailed] = useState(false);

  useEffect(() => {
    Promise.resolve(adminReadingApi.metrics())
      .then(setData)
      .catch(() => setFailed(true));
  }, []);

  if (failed) {
    return (
      <p role="alert" className="text-sm text-destructive">
        Não foi possível carregar os indicadores. Recarregue a página.
      </p>
    );
  }
  if (!data?.retention) return null;

  const items: [string, string][] = [
    ["Confirmaram 18+", String(data.confirmed_users)],
    ["Responderam algo", String(data.activated_users)],
    ["Concluíram missão", String(data.users_who_completed)],
    ["Ativos em 30 dias", String(data.active_users_30d)],
    ["Acertos em 2+ gêneros", String(data.transfer_users)],
    ...data.retention.map((r): [string, string] => [`Retorno D${r.days}`, `${r.returned} de ${r.eligible}`]),
    ["Custo de IA por ativo (US$)", (data.ai_cost_micro_usd_per_active_user / 1_000_000).toFixed(4)],
  ];

  return (
    <dl aria-label="Indicadores do piloto" className="grid grid-cols-2 gap-2 lg:grid-cols-3">
      {items.map(([label, value]) => (
        <div key={label} className="rounded-card border border-border bg-card p-3">
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="text-lg font-semibold tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
