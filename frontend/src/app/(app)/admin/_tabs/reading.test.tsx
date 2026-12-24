import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ReadingTab } from "@/app/(app)/admin/_tabs/reading";
import { adminReadingApi } from "@/services/reading-service";

describe("ReadingTab", () => {
  it("lista o desafio em rascunho e publica", async () => {
    vi.spyOn(adminReadingApi, "metrics").mockResolvedValue({
      confirmed_users: 2,
      activated_users: 1,
      users_who_completed: 1,
      active_users_30d: 1,
      transfer_users: 0,
      retention: [{ days: 7, eligible: 1, returned: 0 }],
      ai_cost_micro_usd_per_active_user: 0,
    });
    vi.spyOn(adminReadingApi, "texts").mockResolvedValue([
      { id: 1, title: "Anúncio", body: "Só hoje", genre: "anúncio", universe: "consumo", source: "próprio", author: "", license: "próprio" },
    ]);
    vi.spyOn(adminReadingApi, "skills").mockResolvedValue([]);
    vi.spyOn(adminReadingApi, "challenges").mockResolvedValue([
      {
        id: 3,
        text_id: 1,
        title: "Promoção",
        complexity: 1,
        estimated_minutes: 5,
        accessibility_note: "",
        is_diagnostic: false,
        questions: [],
        status: "draft",
        version: 1,
      },
    ]);
    const setStatus = vi.spyOn(adminReadingApi, "setStatus").mockResolvedValue({} as never);

    render(<ReadingTab />);
    expect(await screen.findByText("Promoção")).toBeInTheDocument();
    expect(await screen.findByText("Retorno D7")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Publicar" }));
    expect(setStatus).toHaveBeenCalledWith(3, "published");
  });
});
