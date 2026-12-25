"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { LoadingCard } from "@/components/shared/loading-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChallengeModal, TextModal } from "@/app/(app)/admin/_tabs/reading-forms";
import { ReadingMetricsPanel } from "@/app/(app)/admin/_tabs/reading-metrics";
import {
  adminReadingApi,
  type AdminReadingChallenge,
  type AdminReadingSkill,
  type AdminReadingText,
} from "@/services/reading-service";

const STATUS_LABEL = { draft: "Rascunho", published: "Publicado", archived: "Arquivado" };

type Data = { texts: AdminReadingText[]; challenges: AdminReadingChallenge[]; skills: AdminReadingSkill[] };
type Editing = { type: "text"; item: AdminReadingText | null } | { type: "challenge"; item: AdminReadingChallenge | null } | null;

export function ReadingTab() {
  const [data, setData] = useState<Data | null>(null);
  const [editing, setEditing] = useState<Editing>(null);

  const load = useCallback(() => {
    Promise.all([adminReadingApi.texts(), adminReadingApi.challenges(), adminReadingApi.skills()])
      .then(([texts, challenges, skills]) => setData({ texts, challenges, skills }))
      .catch((err) => toast.error(err instanceof Error ? err.message : "Não foi possível carregar a Leitura."));
  }, []);

  useEffect(load, [load]);

  async function setStatus(challenge: AdminReadingChallenge, status: AdminReadingChallenge["status"]) {
    try {
      await adminReadingApi.setStatus(challenge.id, status);
      load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Não foi possível mudar o status.");
    }
  }

  if (!data) return <LoadingCard />;
  const published = data.challenges.filter((c) => c.status === "published").length;

  return (
    <div className="space-y-4">
      <ReadingMetricsPanel />
      <p className="text-sm text-muted-foreground">
        {published} publicados de {data.challenges.length} desafios. Revise o texto, o gabarito e a licença antes de publicar.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button className="min-h-[44px]" onClick={() => setEditing({ type: "text", item: null })}>
          Novo texto
        </Button>
        <Button className="min-h-[44px]" disabled={!data.texts.length} onClick={() => setEditing({ type: "challenge", item: null })}>
          Novo desafio
        </Button>
      </div>

      <ul className="grid gap-2">
        {data.challenges.map((challenge) => {
          const text = data.texts.find((item) => item.id === challenge.text_id);
          return (
            <li key={challenge.id} className="flex flex-wrap items-center gap-2 rounded-card border border-border bg-card p-3">
              <div className="min-w-0 flex-1">
                <p className="text-safe font-semibold">{challenge.title}</p>
                <p className="text-xs text-muted-foreground">
                  {text?.genre} · versão {challenge.version} · {text?.license || "sem licença"}
                </p>
              </div>
              <Badge variant={challenge.status === "published" ? "success" : "outline"}>{STATUS_LABEL[challenge.status]}</Badge>
              {text ? (
                <Button variant="ghost" className="min-h-[44px]" onClick={() => setEditing({ type: "text", item: text })}>
                  Texto
                </Button>
              ) : null}
              <Button variant="outline" className="min-h-[44px]" onClick={() => setEditing({ type: "challenge", item: challenge })}>
                Editar
              </Button>
              <Button
                variant="outline"
                className="min-h-[44px]"
                disabled={challenge.status !== "published" && !(text?.source && text?.license)}
                onClick={() => setStatus(challenge, challenge.status === "published" ? "archived" : "published")}
              >
                {challenge.status === "published" ? "Arquivar" : "Publicar"}
              </Button>
            </li>
          );
        })}
      </ul>

      {editing?.type === "text" ? <TextModal text={editing.item} onClose={() => setEditing(null)} onSaved={load} /> : null}
      {editing?.type === "challenge" ? (
        <ChallengeModal challenge={editing.item} texts={data.texts} skills={data.skills} onClose={() => setEditing(null)} onSaved={load} />
      ) : null}
    </div>
  );
}
