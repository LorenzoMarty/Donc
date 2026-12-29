import type { ReadingLevel, ReadingSkillProgress } from "@/services/reading-service";

export const LEVEL_LABELS: Record<ReadingLevel, string> = {
  "sem-evidencia": "Ainda sem atividades",
  "em-pratica": "Em prática",
  consolidando: "Consolidando",
  transferindo: "Usando em textos diferentes",
};

/** Evolução por habilidade, sem nota geral e sem ranking. */
export function ProgressList({ items }: { items: ReadingSkillProgress[] }) {
  return (
    <ul className="grid gap-2 sm:grid-cols-2">
      {items.map((item) => (
        <li key={item.skill.slug} className="rounded-card border border-border bg-card p-4">
          <p className="font-semibold">{item.skill.name}</p>
          <p className="text-sm">{LEVEL_LABELS[item.level]}</p>
          {item.practiced ? (
            <p className="mt-1 text-xs text-muted-foreground">
              {item.correct_first_try} de {item.practiced} na primeira tentativa · {item.genres_correct} gênero(s) de texto
            </p>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
