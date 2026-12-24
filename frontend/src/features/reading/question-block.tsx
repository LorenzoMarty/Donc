"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { readingApi, type ReadingAnswerResult, type ReadingQuestion } from "@/services/reading-service";
import { cn } from "@/utils";

export function QuestionBlock({ question, index }: { question: ReadingQuestion; index: number }) {
  const [answer, setAnswer] = useState("");
  const [hint, setHint] = useState("");
  const [result, setResult] = useState<ReadingAnswerResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tutorReply, setTutorReply] = useState<{ message: string; from_ai: boolean; answer: string } | null>(null);
  const [reviewedAnswer, setReviewedAnswer] = useState("");
  const [lastSent, setLastSent] = useState("");
  const tutor = tutorReply?.answer === answer ? tutorReply : null;
  const reviewSent = Boolean(reviewedAnswer) && reviewedAnswer === answer;
  const locked = busy || Boolean(result && !result.can_retry);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível concluir. Tente de novo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-card border border-border bg-card p-4" aria-label={`Pergunta ${index + 1}`}>
      <p className="text-safe font-semibold">
        {index + 1}. {question.prompt}
      </p>
      {question.answered && !result ? (
        <p className="mt-1 text-xs text-muted-foreground">Você já respondeu esta pergunta. Responder de novo é só treino: não muda sua evolução.</p>
      ) : null}

      {question.kind === "choice" ? (
        <div className="mt-3 grid gap-2">
          {question.options.map((option) => (
            <button
              key={option.key}
              type="button"
              aria-pressed={answer === option.key}
              disabled={locked}
              onClick={() => setAnswer(option.key)}
              className={cn(
                "min-h-[44px] rounded-control border px-3 py-2 text-left text-sm disabled:opacity-60",
                answer === option.key ? "border-primary bg-primary/10 font-semibold" : "border-border",
              )}
            >
              {option.text}
            </button>
          ))}
        </div>
      ) : (
        <Field label="Sua resposta" className="mt-3">
          <Textarea value={answer} maxLength={2000} disabled={locked} onChange={(event) => setAnswer(event.target.value)} />
        </Field>
      )}

      <div className="mt-3 flex flex-wrap gap-2">
        <Button
          className="min-h-[44px]"
          disabled={locked || !answer.trim() || Boolean(result?.can_retry && answer === lastSent)}
          onClick={() =>
            run(async () => {
              setResult(await readingApi.answer(question.id, answer, Boolean(hint || tutorReply)));
              setLastSent(answer);
            })
          }
        >
          {result?.can_retry ? "Tentar de novo" : question.answered && !result ? "Praticar de novo" : "Responder"}
        </Button>
        {question.has_hint && !hint ? (
          <Button
            variant="outline"
            className="min-h-[44px]"
            disabled={locked}
            onClick={() => run(async () => setHint((await readingApi.hint(question.id)).hint))}
          >
            Pedir uma pista
          </Button>
        ) : null}
        <Button
          variant="ghost"
          className="min-h-[44px]"
          disabled={busy || !answer.trim()}
          onClick={() => run(async () => setTutorReply({ ...(await readingApi.tutor(question.id, answer)), answer }))}
        >
          Conversar com o tutor (IA)
        </Button>
      </div>

      {hint ? <p className="mt-3 rounded-control bg-muted p-3 text-sm">Pista: {hint}</p> : null}
      {tutor ? (
        <div role="status" className="mt-3 rounded-control bg-muted p-3 text-sm">
          <p className="text-xs font-semibold">{tutor.from_ai ? "Resposta gerada por IA. Pode errar." : "Pista escrita pela equipe."}</p>
          <p className="mt-1">{tutor.message}</p>
        </div>
      ) : null}
      {tutor || result ? (
        reviewSent ? (
          <p className="mt-3 text-sm text-muted-foreground">Pedido de revisão enviado. Acompanhe em Suporte.</p>
        ) : (
          <Button
            variant="ghost"
            className="mt-2 min-h-[44px]"
            disabled={busy}
            onClick={() =>
              run(async () => {
                const chosen = question.options.find((option) => option.key === answer)?.text ?? answer;
                await readingApi.requestReview(question.id, `Minha resposta: ${chosen}`);
                setReviewedAnswer(answer);
              })
            }
          >
            Pedir revisão de uma pessoa
          </Button>
        )
      ) : null}
      {error ? (
        <p role="alert" className="mt-3 text-sm text-destructive">
          {error}
        </p>
      ) : null}

      {result ? (
        <div role="status" className="mt-3 space-y-2 rounded-control border border-border p-3 text-sm">
          {result.is_correct !== null ? <p className="font-semibold">{result.is_correct ? "Isso mesmo." : "Ainda não. Releia o texto."}</p> : null}
          {result.feedback ? <p>{result.feedback}</p> : null}
          {result.expected_answer ? <p>Uma resposta possível: {result.expected_answer}</p> : null}
          {result.explanation ? <p>{result.explanation}</p> : null}
          {result.application ? <p className="text-muted-foreground">No dia a dia: {result.application}</p> : null}
        </div>
      ) : null}
    </section>
  );
}
