import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import type { ReadingChallengeSummary } from "@/services/reading-service";

export function ChallengeCard({ challenge }: { challenge: ReadingChallengeSummary }) {
  const done = challenge.question_count > 0 && challenge.answered_count >= challenge.question_count;
  return (
    <Link
      href={`/leitura/desafios/${challenge.id}`}
      className="block min-h-[44px] rounded-card border border-border bg-card p-4 hover:border-primary/40 focus-visible:ring-2 focus-visible:ring-ring/40"
    >
      <p className="text-safe font-semibold">{challenge.title}</p>
      <p className="mt-1 text-xs text-muted-foreground">
        {challenge.genre} · cerca de {challenge.estimated_minutes} min · {challenge.skills.map((skill) => skill.name).join(", ")}
      </p>
      {done ? (
        <Badge variant="success" className="mt-2">
          Respondido
        </Badge>
      ) : null}
    </Link>
  );
}
