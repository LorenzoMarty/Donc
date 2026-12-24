"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ErrorState } from "@/components/shared/error-state";
import { LoadingCard } from "@/components/shared/loading-card";
import { PageHeader, Surface } from "@/components/shared/premium-ui";
import { Button } from "@/components/ui/button";
import { QuestionBlock } from "@/features/reading/question-block";
import { readingApi, type ReadingChallenge } from "@/services/reading-service";

export default function ReadingChallengePage() {
  const id = Number(useParams<{ id: string }>()?.id);
  if (!Number.isInteger(id)) return <ErrorState title="Missão indisponível" description="Missão não encontrada." />;
  // A `key` zera o estado ao trocar de missão: a anterior nunca fica na tela.
  return <Mission key={id} id={id} />;
}

function Mission({ id }: { id: number }) {
  const [challenge, setChallenge] = useState<ReadingChallenge | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    readingApi
      .challenge(id)
      .then(setChallenge)
      .catch((err) => setError(err instanceof Error ? err.message : "Não foi possível abrir a missão."));
  }, [id]);

  if (error) return <ErrorState title="Missão indisponível" description={error} />;
  if (!challenge) return <LoadingCard />;

  return (
    <div className="space-y-5">
      <PageHeader eyebrow={challenge.genre} title={challenge.title} description={challenge.accessibility_note || undefined} />
      <Surface>
        <article>
          <h2 className="text-lg font-semibold">{challenge.text_title}</h2>
          <p className="text-safe mt-2 whitespace-pre-line leading-7">{challenge.text_body}</p>
          <p className="mt-3 text-xs text-muted-foreground">
            Fonte: {[challenge.source, challenge.author, challenge.license].filter(Boolean).join(" · ")}
          </p>
        </article>
      </Surface>
      {challenge.questions.map((question, index) => (
        <QuestionBlock key={question.id} question={question} index={index} />
      ))}
      <Button asChild variant="outline" className="min-h-[44px]">
        <Link href="/leitura">Voltar para a Leitura</Link>
      </Button>
    </div>
  );
}
