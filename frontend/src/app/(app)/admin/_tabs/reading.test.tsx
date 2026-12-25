import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ReadingTab } from "@/app/(app)/admin/_tabs/reading";
import { adminReadingApi } from "@/services/reading-service";

describe("ReadingTab", () => {
  it("lista o desafio em rascunho e publica", async () => {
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
    await userEvent.setup().click(screen.getByRole("button", { name: "Publicar" }));
    expect(setStatus).toHaveBeenCalledWith(3, "published");
  });
});
