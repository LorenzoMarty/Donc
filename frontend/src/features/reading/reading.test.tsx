import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { AreaSwitcher } from "@/features/reading/area-switcher";
import { ProgressList } from "@/features/reading/progress-list";
import { QuestionBlock } from "@/features/reading/question-block";
import { readingApi } from "@/services/reading-service";

describe("Leitura", () => {
  it("alterna entre as áreas por links (sem novo login)", () => {
    render(<AreaSwitcher current="leitura" />);
    expect(screen.getByRole("link", { name: "Redação" })).toHaveAttribute("href", "/dashboard");
    expect(screen.getByRole("link", { name: "Leitura" })).toHaveAttribute("aria-current", "page");
  });

  it("mostra evolução por habilidade, sem nota geral", () => {
    render(
      <ProgressList
        items={[{ skill: { slug: "localizar", name: "Localizar" }, practiced: 0, correct_first_try: 0, genres_correct: 0, level: "sem-evidencia" }]}
      />,
    );
    expect(screen.getByText("Ainda sem atividades")).toBeInTheDocument();
    expect(screen.queryByText(/nota/i)).not.toBeInTheDocument();
  });

  it("conta a conversa com o tutor como ajuda", async () => {
    vi.spyOn(readingApi, "tutor").mockResolvedValue({ message: "Releia o prazo.", from_ai: false });
    const answer = vi.spyOn(readingApi, "answer").mockResolvedValue({
      is_correct: null,
      feedback: "",
      explanation: "",
      application: "",
      expected_answer: "",
      can_retry: false,
    });
    const user = userEvent.setup();
    render(<QuestionBlock index={0} question={{ id: 11, kind: "short", prompt: "Por quê?", options: [], has_hint: false, answered: false }} />);
    await user.type(screen.getByRole("textbox"), "preço");
    await user.click(screen.getByRole("button", { name: "Conversar com o tutor (IA)" }));
    await screen.findByText("Releia o prazo.");
    await user.click(screen.getByRole("button", { name: "Responder" }));
    expect(answer).toHaveBeenCalledWith(11, "preço", true);
  });

  it("avisa que o tutor é IA", async () => {
    vi.spyOn(readingApi, "tutor").mockResolvedValue({ message: "O que o prazo provoca?", from_ai: true });
    const user = userEvent.setup();
    render(<QuestionBlock index={0} question={{ id: 8, kind: "short", prompt: "Por quê?", options: [], has_hint: false, answered: false }} />);
    await user.type(screen.getByRole("textbox"), "preço");
    await user.click(screen.getByRole("button", { name: "Conversar com o tutor (IA)" }));
    expect(await screen.findByText("Resposta gerada por IA. Pode errar.")).toBeInTheDocument();
  });

  it("avisa quando a pergunta já foi respondida", () => {
    render(<QuestionBlock index={0} question={{ id: 9, kind: "short", prompt: "Por quê?", options: [], has_hint: false, answered: true }} />);
    expect(screen.getByText(/Você já respondeu/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Praticar de novo" })).toBeInTheDocument();
  });

  it("responde pelo teclado, oferece pista e nova tentativa", async () => {
    vi.spyOn(readingApi, "hint").mockResolvedValue({ hint: "olhe o prazo" });
    const answer = vi.spyOn(readingApi, "answer").mockResolvedValue({
      is_correct: false,
      feedback: "veja de novo",
      explanation: "",
      application: "",
      expected_answer: "",
      can_retry: true,
    });
    const user = userEvent.setup();
    render(
      <QuestionBlock
        index={0}
        question={{ id: 7, kind: "choice", prompt: "Qual apressa?", options: [{ key: "a", text: "Só hoje" }], has_hint: true, answered: false }}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Pedir uma pista" }));
    expect(await screen.findByText("Pista: olhe o prazo")).toBeInTheDocument();
    screen.getByRole("button", { name: "Só hoje" }).focus();
    await user.keyboard("{Enter}");
    await user.click(screen.getByRole("button", { name: "Responder" }));
    expect(answer).toHaveBeenCalledWith(7, "a", true);
    // A mesma alternativa errada não pode ser reenviada só para destravar a explicação.
    expect(await screen.findByRole("button", { name: "Tentar de novo" })).toBeDisabled();
  });
});
