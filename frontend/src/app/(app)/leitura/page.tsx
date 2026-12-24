"use client";

import { useCallback, useEffect, useState } from "react";

import { ErrorState } from "@/components/shared/error-state";
import { LoadingCard } from "@/components/shared/loading-card";
import { PageHeader, Surface } from "@/components/shared/premium-ui";
import { Button } from "@/components/ui/button";
import { AreaSwitcher } from "@/features/reading/area-switcher";
import { ChallengeCard } from "@/features/reading/challenge-card";
import { ProgressList } from "@/features/reading/progress-list";
import { useAuth } from "@/providers/app-providers";
import { readingApi, type ReadingHome, type ReadingSkillProgress, type ReadingStatus, type ReadingTrail } from "@/services/reading-service";

// Por aluno: o navegador pode ser compartilhado.
const skipKey = (userId: number | undefined) => `donc.reading.skip-diagnostic.${userId ?? "anon"}`;

type Data = { home: ReadingHome; trails: ReadingTrail[]; progress: ReadingSkillProgress[] };

export default function ReadingPage() {
  const [status, setStatus] = useState<ReadingStatus | null>(null);
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  const { user } = useAuth();
  const [skippedNow, setSkipped] = useState(false);

  const fail = useCallback((err: unknown) => setError(err instanceof Error ? err.message : "Não foi possível carregar a Leitura."), []);

  useEffect(() => {
    readingApi.status().then(setStatus).catch(fail);
  }, [fail]);

  const ready = Boolean(status?.enabled && status.adult_confirmed);
  useEffect(() => {
    if (!ready) return;
    Promise.all([readingApi.home(), readingApi.trails(), readingApi.progress()])
      .then(([home, trails, progress]) => setData({ home, trails, progress }))
      .catch(fail);
  }, [ready, fail]);

  if (error) return <ErrorState title="Leitura indisponível" description={error} />;
  if (!status) return <LoadingCard />;

  if (!status.enabled) {
    return <PageHeader eyebrow="Leitura" title="Em breve" description="A área de Leitura ainda não está disponível." />;
  }

  if (!status.adult_confirmed) {
    return (
      <div className="space-y-5">
        <AreaSwitcher current="leitura" />
        <PageHeader
          eyebrow="Leitura"
          title="Piloto para maiores de 18 anos"
          description="Guardamos suas respostas para mostrar sua evolução. O texto das respostas abertas é apagado depois de um prazo."
        />
        <Button className="min-h-[44px]" onClick={() => readingApi.confirmAdult().then(setStatus).catch(fail)}>
          Tenho 18 anos ou mais e quero participar
        </Button>
      </div>
    );
  }

  if (!data) return <LoadingCard />;
  const { home, trails, progress } = data;
  const next = home.in_progress ?? home.recommended;
  // Só lido depois que os dados chegam (nunca no HTML do servidor).
  const skipped = skippedNow || window.localStorage.getItem(skipKey(user?.id)) === "1";
  const diagnostic = skipped ? [] : home.diagnostic;

  return (
    <div className="space-y-5 md:space-y-6">
      <AreaSwitcher current="leitura" />
      <PageHeader eyebrow="Leitura" title="Ler para entender" description="Missões curtas, sem nota geral e sem ranking." />

      {diagnostic.length ? (
        <Surface>
          <h2 className="text-lg font-semibold">Comece por aqui (opcional)</h2>
          <p className="mt-1 text-sm text-muted-foreground">Poucas perguntas para sugerir as próximas missões. Não é uma prova.</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {diagnostic.map((challenge) => (
              <ChallengeCard key={challenge.id} challenge={challenge} />
            ))}
          </div>
          <Button variant="ghost" className="mt-2 min-h-[44px]" onClick={() => {
              window.localStorage.setItem(skipKey(user?.id), "1");
              setSkipped(true);
            }}>
            Pular por agora
          </Button>
        </Surface>
      ) : null}

      <Surface>
        <h2 className="text-lg font-semibold">{home.in_progress ? "Continue de onde parou" : "Missão recomendada"}</h2>
        <div className="mt-3">
          {next ? <ChallengeCard challenge={next} /> : <p className="text-sm text-muted-foreground">Nenhuma missão nova por enquanto.</p>}
        </div>
      </Surface>

      <Surface>
        <h2 className="text-lg font-semibold">Sua evolução</h2>
        <div className="mt-3">
          <ProgressList items={progress} />
        </div>
      </Surface>

      {trails.map((trail) => (
        <Surface key={trail.skill.slug}>
          <h2 className="text-lg font-semibold">Trilha: {trail.skill.name}</h2>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {trail.challenges.map((challenge) => (
              <ChallengeCard key={challenge.id} challenge={challenge} />
            ))}
          </div>
        </Surface>
      ))}
    </div>
  );
}
