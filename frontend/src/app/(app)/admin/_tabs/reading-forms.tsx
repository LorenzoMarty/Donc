"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  adminReadingApi,
  type AdminReadingChallenge,
  type AdminReadingChallengeInput,
  type AdminReadingQuestion,
  type AdminReadingSkill,
  type AdminReadingText,
} from "@/services/reading-service";

export const UNIVERSES = [
  { value: "consumo", label: "Consumo e escolhas" },
  { value: "informacao", label: "Informação e sociedade" },
  { value: "cultura", label: "Cultura e humanidade" },
  { value: "vida-pratica", label: "Vida prática" },
  { value: "ciencia", label: "Ciência e conhecimento" },
  { value: "argumentos", label: "Ideias e argumentos" },
];

const errorMessage = (err: unknown) => (err instanceof Error ? err.message : "Não foi possível salvar.");

const EMPTY_TEXT = { title: "", body: "", genre: "", universe: "consumo", source: "", author: "", license: "" };

export function TextModal({ text, onClose, onSaved }: { text: AdminReadingText | null; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<Omit<AdminReadingText, "id">>(() => (text ? { ...text } : EMPTY_TEXT));
  const [busy, setBusy] = useState(false);
  const set = (key: keyof typeof EMPTY_TEXT) => (event: { target: { value: string } }) =>
    setForm((prev) => ({ ...prev, [key]: event.target.value }));

  async function save() {
    setBusy(true);
    try {
      await adminReadingApi.saveText(form, text?.id);
      onSaved();
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={text ? "Editar texto" : "Novo texto"}
      size="lg"
      footer={
        <Button className="min-h-[44px]" disabled={busy} onClick={save}>
          Salvar texto
        </Button>
      }
    >
      <div className="grid gap-3">
        <Field label="Título" required>
          <Input value={form.title} onChange={set("title")} />
        </Field>
        <Field label="Texto-base" required>
          <Textarea rows={8} value={form.body} onChange={set("body")} />
        </Field>
        <Field label="Gênero" hint="anúncio, notícia, aviso…" required>
          <Input value={form.genre} onChange={set("genre")} />
        </Field>
        <Field label="Universo">
          <Select value={form.universe} onChange={set("universe")}>
            {UNIVERSES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Fonte" hint="Obrigatória para publicar">
          <Input value={form.source} onChange={set("source")} />
        </Field>
        <Field label="Autoria">
          <Input value={form.author} onChange={set("author")} />
        </Field>
        <Field label="Licença" hint="Obrigatória para publicar">
          <Input value={form.license} onChange={set("license")} />
        </Field>
      </div>
    </Modal>
  );
}

const OPTION_KEYS = ["a", "b", "c", "d"];

function emptyQuestion(skillId: number): AdminReadingQuestion {
  return { skill_id: skillId, kind: "choice", prompt: "", options: [], correct_key: "a", expected_answer: "", hint: "", explanation: "", application: "" };
}

function withOptionSlots(question: AdminReadingQuestion): AdminReadingQuestion {
  // Mantém toda opção existente (a API aceita chaves além de a–d) e completa as vagas a–d.
  const missing = OPTION_KEYS.filter((key) => !question.options.some((o) => o.key === key)).map((key) => ({ key, text: "", feedback: "" }));
  const options = [...question.options, ...missing].sort((a, b) => a.key.localeCompare(b.key));
  return { ...question, options };
}

export function ChallengeModal({
  challenge,
  texts,
  skills,
  onClose,
  onSaved,
}: {
  challenge: AdminReadingChallenge | null;
  texts: AdminReadingText[];
  skills: AdminReadingSkill[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form, setForm] = useState<AdminReadingChallengeInput>(() => ({
    text_id: challenge?.text_id ?? texts[0]?.id ?? 0,
    title: challenge?.title ?? "",
    complexity: challenge?.complexity ?? 1,
    estimated_minutes: challenge?.estimated_minutes ?? 5,
    accessibility_note: challenge?.accessibility_note ?? "",
    is_diagnostic: challenge?.is_diagnostic ?? false,
    questions: (challenge?.questions ?? [emptyQuestion(skills[0]?.id ?? 0)]).map(withOptionSlots),
  }));
  const [busy, setBusy] = useState(false);

  const update = (patch: Partial<AdminReadingChallengeInput>) => setForm((prev) => ({ ...prev, ...patch }));
  const updateQuestion = (index: number, patch: Partial<AdminReadingQuestion>) =>
    setForm((prev) => ({ ...prev, questions: prev.questions.map((q, i) => (i === index ? { ...q, ...patch } : q)) }));

  async function save() {
    setBusy(true);
    try {
      const questions = form.questions.map((q) => ({
        ...q,
        options: q.kind === "choice" ? q.options.filter((o) => o.text.trim()) : [],
        correct_key: q.kind === "choice" ? q.correct_key : "",
      }));
      await adminReadingApi.saveChallenge({ ...form, questions }, challenge?.id);
      onSaved();
      onClose();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={challenge ? "Editar desafio" : "Novo desafio"}
      size="xl"
      footer={
        <Button className="min-h-[44px]" disabled={busy} onClick={save}>
          Salvar rascunho
        </Button>
      }
    >
      <div className="grid gap-3">
        <Field label="Título" required>
          <Input value={form.title} onChange={(e) => update({ title: e.target.value })} />
        </Field>
        <Field label="Texto-base">
          <Select value={form.text_id} onChange={(e) => update({ text_id: Number(e.target.value) })}>
            {texts.map((text) => (
              <option key={text.id} value={text.id}>
                {text.title}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Complexidade">
          <Select value={form.complexity} onChange={(e) => update({ complexity: Number(e.target.value) })}>
            <option value={1}>1 · inicial</option>
            <option value={2}>2 · intermediária</option>
            <option value={3}>3 · avançada</option>
          </Select>
        </Field>
        <Field label="Minutos estimados">
          <Input type="number" min={1} max={20} value={form.estimated_minutes} onChange={(e) => update({ estimated_minutes: Number(e.target.value) })} />
        </Field>
        <Field label="Nota de acessibilidade">
          <Input value={form.accessibility_note} onChange={(e) => update({ accessibility_note: e.target.value })} />
        </Field>
        <Field label="Uso no diagnóstico inicial">
          <Select value={form.is_diagnostic ? "sim" : "nao"} onChange={(e) => update({ is_diagnostic: e.target.value === "sim" })}>
            <option value="nao">Não</option>
            <option value="sim">Sim</option>
          </Select>
        </Field>

        {form.questions.map((question, index) => (
          <fieldset key={index} className="grid gap-3 rounded-card border border-border p-3">
            <legend className="px-1 text-sm font-semibold">Pergunta {index + 1}</legend>
            <Field label="Enunciado" required>
              <Textarea value={question.prompt} onChange={(e) => updateQuestion(index, { prompt: e.target.value })} />
            </Field>
            <Field label="Habilidade">
              <Select value={question.skill_id} onChange={(e) => updateQuestion(index, { skill_id: Number(e.target.value) })}>
                {skills.map((skill) => (
                  <option key={skill.id} value={skill.id}>
                    {skill.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Tipo de resposta">
              <Select value={question.kind} onChange={(e) => updateQuestion(index, { kind: e.target.value as AdminReadingQuestion["kind"] })}>
                <option value="choice">Alternativas</option>
                <option value="short">Resposta curta</option>
              </Select>
            </Field>
            {question.kind === "choice" ? (
              <>
                {question.options.map((option, optionIndex) => (
                  <div key={option.key} className="grid gap-2 sm:grid-cols-2">
                    {(["text", "feedback"] as const).map((part) => (
                      <Field key={part} label={`${part === "text" ? "Alternativa" : "Feedback"} ${option.key.toUpperCase()}`}>
                        <Input
                          value={option[part]}
                          onChange={(e) =>
                            updateQuestion(index, {
                              options: question.options.map((o, i) => (i === optionIndex ? { ...o, [part]: e.target.value } : o)),
                            })
                          }
                        />
                      </Field>
                    ))}
                  </div>
                ))}
                <Field label="Gabarito">
                  <Select value={question.correct_key} onChange={(e) => updateQuestion(index, { correct_key: e.target.value })}>
                    {question.options.map(({ key }) => (
                      <option key={key} value={key}>
                        {key.toUpperCase()}
                      </option>
                    ))}
                  </Select>
                </Field>
              </>
            ) : (
              <Field label="Resposta esperada" required>
                <Textarea value={question.expected_answer} onChange={(e) => updateQuestion(index, { expected_answer: e.target.value })} />
              </Field>
            )}
            <Field label="Pista">
              <Input value={question.hint} onChange={(e) => updateQuestion(index, { hint: e.target.value })} />
            </Field>
            <Field label="Justificativa pedagógica" required>
              <Textarea value={question.explanation} onChange={(e) => updateQuestion(index, { explanation: e.target.value })} />
            </Field>
            <Field label="Aplicação no cotidiano">
              <Input value={question.application} onChange={(e) => updateQuestion(index, { application: e.target.value })} />
            </Field>
            {form.questions.length > 1 ? (
              <Button variant="ghost" className="min-h-[44px]" onClick={() => update({ questions: form.questions.filter((_, i) => i !== index) })}>
                Remover pergunta
              </Button>
            ) : null}
          </fieldset>
        ))}
        {form.questions.length < 3 ? (
          <Button
            variant="outline"
            className="min-h-[44px]"
            onClick={() => update({ questions: [...form.questions, withOptionSlots(emptyQuestion(skills[0]?.id ?? 0))] })}
          >
            Adicionar pergunta
          </Button>
        ) : null}
      </div>
    </Modal>
  );
}
