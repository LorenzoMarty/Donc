import Link from "next/link";
import { BookOpenText, FilePenLine } from "lucide-react";

import { cn } from "@/utils";

const AREAS = [
  { id: "redacao", href: "/dashboard", label: "Redação", icon: FilePenLine },
  { id: "leitura", href: "/leitura", label: "Leitura", icon: BookOpenText },
] as const;

export function AreaSwitcher({ current }: { current: "redacao" | "leitura" }) {
  return (
    <nav aria-label="Áreas do Donc" className="flex gap-2">
      {AREAS.map(({ id, href, label, icon: Icon }) => (
        <Link
          key={id}
          href={href}
          aria-current={current === id ? "page" : undefined}
          className={cn(
            "flex min-h-[44px] items-center gap-2 rounded-control border px-4 text-sm font-semibold",
            current === id ? "border-primary/40 bg-primary/10" : "border-border bg-card text-muted-foreground",
          )}
        >
          <Icon className="h-4 w-4" aria-hidden="true" />
          {label}
        </Link>
      ))}
    </nav>
  );
}
