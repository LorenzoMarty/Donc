from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from src.agents.exercise import ExerciseGeneratorAgent
from src.agents.image_generator import generate_supporting_image
from src.agents.theme_generator import ThemeGeneratorAgent
from src.config.ai_pricing import image_generation_cost_micro_usd
from src.middlewares.errors import AppError
from src.models import AIGeneratedExercise, AIInteractionLog, Difficulty, Essay, EssayTheme, Exercise, Lesson, Module, ModuleItem
from src.schemas.admin import (
    AdminActivityRead,
    AdminLessonRead,
    AdminModuleItemRead,
    AdminModuleRead,
    AIGeneratedExerciseRead,
)
from src.services.ai_telemetry import record_ai_interaction, safe_persist_interaction
from src.services.content_versioning import record_version
from src.utils.ai_idempotency import find_cached_generation


MAX_THEME_GENERATION_ATTEMPTS = 3


_PLACEHOLDER_VIDEO_ID = "dQw4w9WgXcQ"  # Rickroll do seed demo — nunca pode chegar ao aluno


def _is_missing_video(video_url: str) -> bool:
    return not video_url.strip() or _PLACEHOLDER_VIDEO_ID in video_url


class AdminContentService:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ── Essay Themes ─────────────────────────────────────────────────────────

    def list_essay_themes(self) -> list[EssayTheme]:
        # P3b REQ-4/5: inclui pending pra aparecer na fila de revisao/aba Temas; rejeitado
        # continua fora (so acessivel via review-queue historico, nao "conteudo gerenciavel").
        themes = list(
            self.db.scalars(
                select(EssayTheme)
                .where(or_(EssayTheme.is_active.is_(True), EssayTheme.status == "pending"))
                .order_by(EssayTheme.created_at.desc())
            )
        )
        # Anexado no objeto (nao e coluna mapeada) so pra a resposta de admin mostrar quantas
        # redacoes dependem do tema antes de excluir — sem isso o admin decide "às cegas" (auditoria
        # de UX, achado #6.1). EssayThemeRead.essays_count le esse atributo via from_attributes.
        if themes:
            counts = dict(
                self.db.execute(
                    select(Essay.theme_id, func.count(Essay.id))
                    .where(Essay.theme_id.in_([theme.id for theme in themes]))
                    .group_by(Essay.theme_id)
                ).all()
            )
            for theme in themes:
                theme.essays_count = counts.get(theme.id, 0)
        return themes

    def generate_essay_theme(
        self,
        *,
        focus: str | None,
        admin_user_id: int,
        supporting_text_requirements: dict[str, int] | None = None,
        idempotency_key: str | None = None,
    ) -> EssayTheme:
        cached = find_cached_generation(
            self.db, user_id=admin_user_id, workflow="admin_theme_generation", idempotency_key=idempotency_key
        )
        if cached is not None and cached.content_id is not None:
            existing = self.db.get(EssayTheme, cached.content_id)
            if existing is not None:
                return existing

        existing_titles = [theme.title for theme in self.db.scalars(select(EssayTheme))]
        # REQ-1: tipos menos comuns (ex.: postagem+manchete+tirinha+charge juntos) sao mais dificeis
        # da IA acertar de primeira — retry antes de bloquear o admin com erro. Titulo duplicado
        # (abaixo) nao entra nesse retry: e decisao imediata, nao falha de geracao.
        last_error: AppError | None = None
        for _attempt in range(MAX_THEME_GENERATION_ATTEMPTS):
            agent = ThemeGeneratorAgent()
            result = agent.generate_batch(
                focus=focus,
                existing_titles=existing_titles,
                count=1,
                supporting_text_requirements=supporting_text_requirements,
                user_id=admin_user_id,
                session_id=f"admin:{admin_user_id}:theme-generator",
            )
            generated = result.themes[0]
            title = self._clean_theme_title(generated.title)
            if self._normalize_theme_title(title) in {self._normalize_theme_title(item) for item in existing_titles}:
                raise AppError("A IA retornou um tema já existente. Tente gerar novamente.", status_code=409, code="duplicate_theme")

            self._generate_supporting_images(generated.supporting_texts, admin_user_id=admin_user_id)
            # So valida contra o sorteio aleatorio interno quando a IA real de fato rodou — em modo
            # fallback (sem OPENAI_API_KEY ou falha do agno) o conteudo fixo de degradacao graciosa
            # nao tem como respeitar tipos sorteados, e isso e esperado, nao um erro do usuario.
            effective_requirements = supporting_text_requirements
            if effective_requirements is None and not agent.runner.last_used_fallback:
                effective_requirements = agent.last_effective_requirements
            try:
                normalized_texts = self._normalize_supporting_texts(
                    [supporting_text.model_dump() for supporting_text in generated.supporting_texts],
                    requirements=effective_requirements,
                )
            except AppError as exc:
                last_error = exc
                continue
            break
        else:
            raise last_error  # type: ignore[misc]

        theme = EssayTheme(
            title=title,
            context=generated.context,
            source="IA Donc",
            supporting_texts=normalized_texts,
            is_active=False,
            status="pending",
        )
        self.db.add(theme)
        self.db.flush()  # popula theme.id — usado como content_id do AIInteractionLog abaixo.
        record_ai_interaction(
            self.db,
            workflow="admin_theme_generation",
            agent="ThemeGeneratorAgent",
            user_id=admin_user_id,
            runner=agent.runner,
            meta={"focus": focus, "generated_count": 1, "supporting_text_requirements": effective_requirements},
            content_id=theme.id,
            content_type="EssayTheme",
            idempotency_key=idempotency_key,
        )
        self.db.commit()
        self.db.refresh(theme)
        return theme

    def suggest_essay_theme_titles(
        self,
        *,
        context: str | None,
        focus: str | None,
        admin_user_id: int,
    ) -> list[str]:
        """Alternativas de titulo pra criacao/edicao manual — nao gera contexto nem textos de apoio."""
        existing_titles = [theme.title for theme in self.db.scalars(select(EssayTheme))]
        agent = ThemeGeneratorAgent()
        result = agent.generate_title_suggestions(
            context=context,
            focus=focus,
            existing_titles=existing_titles,
            count=4,
            user_id=admin_user_id,
            session_id=f"admin:{admin_user_id}:theme-title-suggestions",
        )
        record_ai_interaction(
            self.db,
            workflow="admin_theme_title_suggestions",
            agent="ThemeGeneratorAgent",
            user_id=admin_user_id,
            runner=agent.runner,
            meta={"focus": focus, "has_context": bool(context)},
        )
        self.db.commit()
        return result.titles

    def generate_essay_theme_draft(
        self,
        *,
        title: str | None,
        context: str | None,
        admin_user_id: int,
        supporting_text_requirements: dict[str, int] | None = None,
    ) -> dict:
        focus_parts = [part.strip() for part in [title, context] if part and part.strip()]
        focus = ". ".join(focus_parts) or "tema atual de impacto social no Brasil"
        last_error: AppError | None = None
        for _attempt in range(MAX_THEME_GENERATION_ATTEMPTS):
            agent = ThemeGeneratorAgent()
            generated = agent.generate(
                focus=focus,
                supporting_text_requirements=supporting_text_requirements,
                user_id=admin_user_id,
                session_id=f"admin:{admin_user_id}:theme-draft-generator",
            )
            self._generate_supporting_images(generated.supporting_texts, admin_user_id=admin_user_id)
            effective_requirements = supporting_text_requirements
            if effective_requirements is None and not agent.runner.last_used_fallback:
                effective_requirements = agent.last_effective_requirements
            try:
                normalized_texts = self._normalize_supporting_texts(
                    [supporting_text.model_dump() for supporting_text in generated.supporting_texts],
                    requirements=effective_requirements,
                )
            except AppError as exc:
                last_error = exc
                continue
            break
        else:
            raise last_error  # type: ignore[misc]

        record_ai_interaction(
            self.db,
            workflow="admin_theme_draft_generation",
            agent="ThemeGeneratorAgent",
            user_id=admin_user_id,
            runner=agent.runner,
            meta={"has_title": bool(title), "has_context": bool(context), "supporting_text_requirements": effective_requirements},
        )
        self.db.commit()
        return {"context": generated.context, "supporting_texts": normalized_texts}

    def create_essay_theme(
        self,
        *,
        title: str,
        context: str,
        supporting_texts: list[dict],
    ) -> EssayTheme:
        """Criação manual (sem IA) — nasce pending, mesma fila de revisão do tema gerado."""
        cleaned_title = self._clean_theme_title(title)
        if len(cleaned_title) < 8:
            raise AppError("Título do tema precisa ter pelo menos 8 caracteres.", status_code=422, code="invalid_theme_title")
        normalized_title = self._normalize_theme_title(cleaned_title)
        existing_titles = list(self.db.scalars(select(EssayTheme.title)))
        if normalized_title in {self._normalize_theme_title(item) for item in existing_titles}:
            raise AppError("Já existe um tema com esse título.", status_code=409, code="duplicate_theme")
        cleaned_context = context.strip()
        if len(cleaned_context) < 20:
            raise AppError("Contexto do tema precisa ter pelo menos 20 caracteres.", status_code=422, code="invalid_theme_context")
        theme = EssayTheme(
            title=cleaned_title,
            context=cleaned_context,
            source="Admin",
            supporting_texts=self._normalize_supporting_texts(supporting_texts),
            is_active=False,
            status="pending",
        )
        self.db.add(theme)
        self.db.commit()
        self.db.refresh(theme)
        return theme

    def regenerate_essay_theme_supporting_texts(
        self,
        *,
        theme_id: int,
        admin_user_id: int,
        supporting_text_requirements: dict[str, int] | None = None,
    ) -> list[dict]:
        """REQ-4: gera novo lote de textos de apoio a partir do tema ja salvo, sem persistir —
        o admin revisa/edita o retorno e confirma via update_essay_theme (PATCH)."""
        theme = self._get_manageable_essay_theme(theme_id)
        # REQ-1: mesmo retry de generate_essay_theme — combinacoes de tipo menos comuns exigem
        # segunda/terceira chance antes de bloquear o admin com erro.
        last_error: AppError | None = None
        for _attempt in range(MAX_THEME_GENERATION_ATTEMPTS):
            agent = ThemeGeneratorAgent()
            generated = agent.generate(
                focus=f"{theme.title}. {theme.context}",
                supporting_text_requirements=supporting_text_requirements,
                user_id=admin_user_id,
                session_id=f"admin:{admin_user_id}:theme-generator:{theme_id}",
            )
            self._generate_supporting_images(generated.supporting_texts, admin_user_id=admin_user_id)
            effective_requirements = supporting_text_requirements
            if effective_requirements is None and not agent.runner.last_used_fallback:
                effective_requirements = agent.last_effective_requirements
            try:
                normalized = self._normalize_supporting_texts(
                    [supporting_text.model_dump() for supporting_text in generated.supporting_texts],
                    requirements=effective_requirements,
                )
            except AppError as exc:
                last_error = exc
                continue
            break
        else:
            raise last_error  # type: ignore[misc]

        record_ai_interaction(
            self.db,
            workflow="admin_theme_generation",
            agent="ThemeGeneratorAgent",
            user_id=admin_user_id,
            runner=agent.runner,
            meta={
                "theme_id": theme_id,
                "supporting_text_requirements": effective_requirements,
                "action": "regenerate_supporting_texts",
            },
            content_id=theme_id,
            content_type="EssayTheme",
        )
        self.db.commit()
        return normalized

    def update_essay_theme(
        self,
        *,
        theme_id: int,
        title: str | None = None,
        context: str | None = None,
        supporting_texts: list[dict] | None = None,
        admin_user_id: int | None = None,
    ) -> EssayTheme:
        theme = self._get_manageable_essay_theme(theme_id)
        will_change = (
            (title is not None and title != theme.title)
            or (context is not None and context != theme.context)
            or (supporting_texts is not None and supporting_texts != theme.supporting_texts)
        )
        if will_change:
            # REQ-9 (P2c): snapshot ANTES da sobrescrita — tema continua publicado direto (sem
            # fila nova), so ganha historico de versoes.
            record_version(
                self.db,
                content_type="EssayTheme",
                content_id=theme.id,
                snapshot={"title": theme.title, "context": theme.context, "supporting_texts": theme.supporting_texts},
                edited_by=admin_user_id,
            )
        if title is not None:
            cleaned_title = self._clean_theme_title(title)
            if len(cleaned_title) < 8:
                raise AppError("Título do tema precisa ter pelo menos 8 caracteres.", status_code=422, code="invalid_theme_title")
            normalized_title = self._normalize_theme_title(cleaned_title)
            active_titles = list(
                self.db.scalars(
                    select(EssayTheme.title).where(EssayTheme.id != theme_id, EssayTheme.is_active.is_(True))
                )
            )
            if normalized_title in {self._normalize_theme_title(item) for item in active_titles}:
                raise AppError("Já existe um tema ativo com esse título.", status_code=409, code="duplicate_theme")
            theme.title = cleaned_title
        if context is not None:
            cleaned_context = context.strip()
            if len(cleaned_context) < 20:
                raise AppError("Contexto do tema precisa ter pelo menos 20 caracteres.", status_code=422, code="invalid_theme_context")
            theme.context = cleaned_context
        if supporting_texts is not None:
            theme.supporting_texts = self._normalize_supporting_texts(supporting_texts)
        self.db.commit()
        self.db.refresh(theme)
        return theme

    def _generate_supporting_images(self, supporting_texts: list, *, admin_user_id: int) -> None:
        """Gera imagem real (charge/tirinha) para os textos de apoio que pedirem, in-place.

        Falha ou ausencia de API key mantem image_url=None (fallback textual no frontend);
        telemetria de custo/latencia sempre e registrada, mesmo em falha."""

        for supporting_text in supporting_texts:
            supporting_text.image_url = None
            if supporting_text.type not in {"charge", "tirinha"} or not supporting_text.image_prompt:
                continue
            image_url, meta = generate_supporting_image(supporting_text.image_prompt)
            supporting_text.image_url = image_url
            usage = {
                "text_input_tokens": meta.text_input_tokens,
                "image_input_tokens": meta.image_input_tokens,
                "output_tokens": meta.output_tokens,
            }
            input_tokens = meta.text_input_tokens + meta.image_input_tokens
            safe_persist_interaction(
                self.db,
                AIInteractionLog(
                    user_id=admin_user_id,
                    workflow="admin_theme_generation",
                    agent="image_generator",
                    status=meta.status,
                    latency_ms=meta.latency_ms,
                    token_count=input_tokens + meta.output_tokens,
                    input_tokens=input_tokens,
                    output_tokens=meta.output_tokens,
                    cost_micro_usd=image_generation_cost_micro_usd(meta.model, **usage) if meta.status == "success" else 0,
                    model=meta.model,
                    error=meta.error,
                    meta={"supporting_text_type": supporting_text.type},
                ),
            )

    def _normalize_supporting_texts(self, texts: list[dict], requirements: dict[str, int] | None = None) -> list[dict]:
        allowed = {
            "motivador",
            "dados",
            "repertorio",
            "imagem",
            "grafico",
            "infografico",
            "postagem",
            "manchete",
            "tirinha",
            "charge",
        }
        structured_keys = (
            "chart_points",
            "stat_items",
            "comic_panels",
            "post_author",
            "post_handle",
            "headline_subtitle",
            "headline_source",
            "image_prompt",
            "image_url",
        )
        cleaned: list[dict] = []
        for item in texts:
            kind = str(item.get("type") or "motivador").strip()
            title = str(item.get("title") or "").strip()
            content = str(item.get("content") or "").strip()
            if kind not in allowed:
                raise AppError("Tipo de texto motivador inválido.", status_code=422, code="invalid_supporting_text_type")
            if len(title) < 4:
                raise AppError("Título do texto motivador precisa ter pelo menos 4 caracteres.", status_code=422, code="invalid_supporting_text")
            if len(content) < 40:
                raise AppError("Texto motivador precisa ter pelo menos 40 caracteres.", status_code=422, code="invalid_supporting_text")
            normalized = {"title": title, "content": content, "type": kind}
            for key in structured_keys:
                if item.get(key) is not None:
                    normalized[key] = item[key]
            cleaned.append(normalized)
        if not cleaned:
            raise AppError("Adicione pelo menos um texto motivador.", status_code=422, code="missing_supporting_texts")
        if len(cleaned) > 4:
            raise AppError("Use no máximo 4 textos motivadores por tema.", status_code=422, code="too_many_supporting_texts")
        for kind, amount in (requirements or {}).items():
            if amount > 0 and sum(1 for item in cleaned if item["type"] == kind) < amount:
                raise AppError("A IA não gerou a quantidade solicitada de textos motivadores.", status_code=422, code="supporting_text_count_mismatch")
        return cleaned

    def delete_essay_theme(self, *, theme_id: int) -> None:
        theme = self._get_manageable_essay_theme(theme_id)
        theme.is_active = False
        # Sempre um status terminal explicito — nunca deixar "approved"/outro status nao-terminal
        # sobrevivendo com is_active=False, ou o tema fica com rotulo enganoso (parece aprovado)
        # e nenhuma rota de admin consegue mais achá-lo (list_essay_themes só mostra
        # is_active=True ou pending). "rejected" pra quem ainda estava em revisão (fluxo normal
        # de reprovação), "archived" pra quem já era conteúdo publicado e foi removido depois.
        theme.status = "rejected" if theme.status == "pending" else "archived"
        self.db.commit()

    def review_essay_theme(self, *, theme_id: int, action: str, reviewer_id: int | None) -> EssayTheme:
        """P3b REQ-2: aprovar publica (is_active=True); rejeitar mantem despublicado."""
        theme = self._get_manageable_essay_theme(theme_id)
        if theme.status != "pending":
            raise AppError(
                "Este item já foi revisado por outro admin.", status_code=409, code="already_reviewed",
            )
        if action == "approve" and len(theme.supporting_texts or []) < 2:
            raise AppError(
                "Tema precisa de pelo menos 2 textos motivadores para ser aprovado.",
                status_code=422,
                code="insufficient_supporting_texts",
            )
        theme.status = "approved" if action == "approve" else "rejected"
        theme.is_active = action == "approve"
        self.db.commit()
        self.db.refresh(theme)
        return theme

    def _get_manageable_essay_theme(self, theme_id: int) -> EssayTheme:
        theme = self.db.get(EssayTheme, theme_id)
        if not theme or not (theme.is_active or theme.status == "pending"):
            raise AppError("Tema de redação não encontrado.", status_code=404, code="theme_not_found")
        return theme

    def _clean_theme_title(self, title: str) -> str:
        cleaned = re.sub(r"^\s*(?:tema\s*)?\d+\s*[\).:\-]\s*", "", title.strip(), flags=re.IGNORECASE)
        cleaned = cleaned.strip(" \"'")
        return re.sub(r"\s+", " ", cleaned)

    def _normalize_theme_title(self, title: str) -> str:
        text = unicodedata.normalize("NFKD", title.lower())
        text = "".join(char for char in text if not unicodedata.combining(char))
        return re.sub(r"[^a-z0-9]+", "", text)

    # ── Content Tree ─────────────────────────────────────────────────────────

    def content_tree(self) -> list[AdminModuleRead]:
        modules = self.db.scalars(
            select(Module)
            .options(
                selectinload(Module.lessons),
                selectinload(Module.exercises),
                selectinload(Module.items).selectinload(ModuleItem.lesson),
                selectinload(Module.items).selectinload(ModuleItem.exercise),
            )
            .order_by(Module.order, Module.id)
        ).all()
        return [self._module_to_admin_read(module) for module in modules]

    def create_module(self, *, title: str, slug: str | None, description: str, color: str, order: int | None) -> list[AdminModuleRead]:
        normalized_slug = self._unique_module_slug(slug or title)
        module = Module(
            title=title.strip(),
            slug=normalized_slug,
            description=description.strip(),
            color=color.strip() or "#65BE02",
            order=order or self._next_module_order(),
        )
        self.db.add(module)
        self.db.commit()
        self.db.refresh(module)
        return self.content_tree()

    def create_lesson(
        self,
        *,
        module_id: int,
        title: str,
        description: str,
        thumbnail_url: str,
        video_url: str,
        pdf_url: str | None = None,
        summary: str,
        duration_minutes: int,
        order: int | None,
        targets: list[str] | None = None,
    ) -> AdminLessonRead:
        module = self.db.get(Module, module_id)
        if not module:
            raise AppError("Módulo não encontrado.", status_code=404, code="module_not_found")
        lesson_order = order or self._next_lesson_order(module_id)
        item_order = order or self._next_item_order(module_id)
        lesson = Lesson(
            module_id=module_id,
            title=title.strip(),
            description=description.strip(),
            thumbnail_url=thumbnail_url.strip() or "/images/lessons/default.jpg",
            video_url=video_url.strip(),
            pdf_url=(pdf_url or "").strip() or None,
            summary=summary.strip(),
            duration_minutes=duration_minutes,
            order=lesson_order,
            targets=targets or [],
            published=False,  # nasce rascunho; so aparece pro aluno apos publicar (valida video)
        )
        self.db.add(lesson)
        self.db.flush()
        self.db.add(
            ModuleItem(
                module_id=module_id,
                kind="lesson",
                lesson_id=lesson.id,
                order=item_order,
            )
        )
        self.db.commit()
        self.db.refresh(lesson)
        return self._lesson_to_admin_read(lesson)

    def create_activity(
        self,
        *,
        module_id: int,
        statement: str,
        options: list[str],
        correct_answer: str,
        explanation: str,
        skill: str,
        difficulty: str,
        lesson_id: int | None,
        base_lesson_ids: list[int],
        order: int | None,
        targets: list[str] | None = None,
    ) -> list[AdminModuleRead]:
        module = self.db.get(Module, module_id)
        if not module:
            raise AppError("Módulo não encontrado.", status_code=404, code="module_not_found")
        self._validate_activity_lessons(module_id=module_id, lesson_id=lesson_id, base_lesson_ids=base_lesson_ids)
        exercise = Exercise(
            module_id=module_id,
            lesson_id=lesson_id,
            statement=statement.strip(),
            options=[option.strip() for option in options],
            correct_answer=correct_answer,
            explanation=explanation.strip(),
            skill=skill.strip(),
            difficulty=Difficulty(difficulty),
            base_lesson_ids=base_lesson_ids,
            targets=targets or [],
        )
        self.db.add(exercise)
        self.db.flush()
        item_order = order or self._next_item_order(module_id)
        self.db.add(ModuleItem(module_id=module_id, kind="activity", exercise_id=exercise.id, order=item_order))
        self.db.commit()
        return self.content_tree()

    def generate_activity_drafts(
        self,
        *,
        module_id: int,
        lesson_ids: list[int],
        difficulty: str,
        count: int,
        focus: str | None,
        admin_user_id: int,
        idempotency_key: str | None = None,
    ) -> list[AIGeneratedExerciseRead]:
        # REQ-2 (P2c): geracao passa a persistir AIGeneratedExercise(status=pending) em vez de
        # devolver draft efemero — idempotencia reaproveita find_cached_generation (mesmo padrao
        # do jogo/tema, P2b), ja que agora ha content_id de verdade.
        cached = find_cached_generation(
            self.db, user_id=admin_user_id, workflow="admin_activity_generation", idempotency_key=idempotency_key
        )
        if cached is not None:
            rows = list(
                self.db.scalars(
                    select(AIGeneratedExercise).where(AIGeneratedExercise.id.in_(cached.meta.get("content_ids", [])))
                )
            )
            if rows:
                return [AIGeneratedExerciseRead.model_validate(row) for row in rows]

        module = self.db.get(Module, module_id)
        if not module:
            raise AppError("Módulo não encontrado.", status_code=404, code="module_not_found")
        lessons = list(
            self.db.scalars(select(Lesson).where(Lesson.module_id == module_id, Lesson.id.in_(lesson_ids)).order_by(Lesson.order, Lesson.id))
        )
        if len(lessons) != len(set(lesson_ids)):
            raise AppError("Selecione apenas aulas deste módulo.", status_code=422, code="invalid_activity_lessons")
        lesson_context = "\n\n".join(
            f"Aula: {lesson.title}\nDescricao: {lesson.description}\nResumo: {lesson.summary}" for lesson in lessons
        )
        generation_focus = focus.strip() if focus else f"atividade de fixacao com base nas aulas selecionadas:\n{lesson_context}"
        agent = ExerciseGeneratorAgent()
        result = agent.generate(
            focus=generation_focus,
            difficulty=difficulty,  # type: ignore[arg-type]
            count=count,
            profile={"source": "admin_module_builder", "lesson_ids": lesson_ids},
            user_id=admin_user_id,
            session_id=f"admin:{admin_user_id}:module-activity",
        )
        rows: list[AIGeneratedExercise] = []
        for question in result.questions[:count]:
            row = AIGeneratedExercise(
                module_id=module_id,
                lesson_id=lesson_ids[-1] if lesson_ids else None,
                statement=question.statement,
                options=question.options,
                correct_answer=question.correct_answer,
                explanation=question.explanation,
                skill=question.skill,
                difficulty=question.difficulty,
                base_lesson_ids=lesson_ids,
                status="pending",
            )
            self.db.add(row)
            rows.append(row)
        self.db.flush()
        record_ai_interaction(
            self.db,
            workflow="admin_activity_generation",
            agent="ExerciseGeneratorAgent",
            user_id=admin_user_id,
            runner=agent.runner,
            content_id=rows[0].id if rows else None,
            content_type="AIGeneratedExercise",
            meta={
                "module_id": module_id,
                "lesson_ids": lesson_ids,
                "difficulty": difficulty,
                "count": count,
                "content_ids": [row.id for row in rows],
            },
            idempotency_key=idempotency_key,
        )
        self.db.commit()
        return [AIGeneratedExerciseRead.model_validate(row) for row in rows]

    def list_ai_exercises(self, *, status: str | None = None) -> list[AIGeneratedExerciseRead]:
        query = select(AIGeneratedExercise).order_by(AIGeneratedExercise.created_at.desc())
        if status:
            query = query.where(AIGeneratedExercise.status == status)
        return [AIGeneratedExerciseRead.model_validate(row) for row in self.db.scalars(query)]

    def review_ai_exercise(
        self,
        ai_exercise_id: int,
        *,
        action: str,
        notes: str | None,
        statement: str | None,
        options: list[str] | None,
        correct_answer: str | None,
        explanation: str | None,
        skill: str | None,
        difficulty: str | None,
        lesson_id: int | None,
        base_lesson_ids: list[int] | None,
        order: int | None,
        targets: list[str] | None,
        reviewer_id: int,
    ) -> AIGeneratedExerciseRead:
        row = self.db.get(AIGeneratedExercise, ai_exercise_id)
        if not row:
            raise AppError("Exercício gerado não encontrado.", status_code=404, code="ai_exercise_not_found")
        if row.status != "pending":
            # Sem essa checagem, revisar o mesmo item pendente duas vezes (dois admins, ou
            # duplo-clique que escapou do disabled do botao) reaprova e cria um segundo Exercise
            # publicado a partir do mesmo AIGeneratedExercise (ver bloco de aprovacao abaixo).
            raise AppError(
                "Este item já foi revisado por outro admin.", status_code=409, code="already_reviewed",
            )

        edited = False
        if statement is not None and statement != row.statement:
            row.statement, edited = statement, True
        if options is not None and options != row.options:
            row.options, edited = options, True
        if correct_answer is not None and correct_answer != row.correct_answer:
            row.correct_answer, edited = correct_answer, True
        if explanation is not None and explanation != row.explanation:
            row.explanation, edited = explanation, True
        if skill is not None and skill != row.skill:
            row.skill, edited = skill, True
        if difficulty is not None and difficulty != row.difficulty:
            row.difficulty, edited = difficulty, True
        if lesson_id is not None and lesson_id != row.lesson_id:
            row.lesson_id, edited = lesson_id, True
        if base_lesson_ids is not None and base_lesson_ids != row.base_lesson_ids:
            row.base_lesson_ids, edited = base_lesson_ids, True
        if edited:
            row.edited_after_generation = True
        if targets is not None:
            row.targets = targets

        row.status = "approved" if action == "approve" else "rejected"
        row.reviewed_at = datetime.now(timezone.utc)
        row.reviewed_by = reviewer_id
        if notes is not None:
            row.admin_notes = notes

        if action == "approve":
            self._validate_activity_lessons(module_id=row.module_id, lesson_id=row.lesson_id, base_lesson_ids=row.base_lesson_ids)
            exercise = Exercise(
                module_id=row.module_id,
                lesson_id=row.lesson_id,
                statement=row.statement.strip(),
                options=[option.strip() for option in row.options],
                correct_answer=row.correct_answer,
                explanation=row.explanation.strip(),
                skill=row.skill.strip(),
                difficulty=Difficulty(row.difficulty),
                base_lesson_ids=row.base_lesson_ids,
                targets=row.targets or [],
            )
            self.db.add(exercise)
            self.db.flush()
            item_order = order or self._next_item_order(row.module_id)
            self.db.add(ModuleItem(module_id=row.module_id, kind="activity", exercise_id=exercise.id, order=item_order))

        self.db.commit()
        self.db.refresh(row)
        return AIGeneratedExerciseRead.model_validate(row)

    def update_module(self, *, module_id: int, title: str | None, description: str | None, color: str | None) -> list[AdminModuleRead]:
        module = self.db.get(Module, module_id)
        if not module:
            raise AppError("Módulo não encontrado.", status_code=404, code="module_not_found")
        if title is not None:
            module.title = title.strip()
        if description is not None:
            module.description = description.strip()
        if color is not None:
            module.color = color.strip() or module.color
        self.db.commit()
        return self.content_tree()

    def delete_module(self, *, module_id: int) -> list[AdminModuleRead]:
        module = self.db.get(Module, module_id)
        if not module:
            raise AppError("Módulo não encontrado.", status_code=404, code="module_not_found")
        self.db.delete(module)
        self.db.commit()
        return self.content_tree()

    def move_module(self, *, module_id: int, direction: str) -> list[AdminModuleRead]:
        module = self.db.get(Module, module_id)
        if not module:
            raise AppError("Módulo não encontrado.", status_code=404, code="module_not_found")
        siblings = list(self.db.scalars(select(Module).order_by(Module.order, Module.id)))
        self._swap_order(siblings, module.id, direction)
        self.db.commit()
        return self.content_tree()

    def update_lesson(
        self,
        *,
        lesson_id: int,
        title: str | None,
        description: str | None,
        summary: str | None,
        thumbnail_url: str | None,
        video_url: str | None,
        duration_minutes: int | None,
        targets: list[str] | None = None,
        pdf_url: str | None = None,
        published: bool | None = None,
    ) -> list[AdminModuleRead]:
        lesson = self.db.get(Lesson, lesson_id)
        if not lesson:
            raise AppError("Aula não encontrada.", status_code=404, code="lesson_not_found")
        if title is not None:
            lesson.title = title.strip()
        if description is not None:
            lesson.description = description.strip()
        if summary is not None:
            lesson.summary = summary.strip()
        if thumbnail_url is not None:
            lesson.thumbnail_url = thumbnail_url.strip() or lesson.thumbnail_url
        video_changed = video_url is not None and video_url.strip() != lesson.video_url
        if video_url is not None:
            lesson.video_url = video_url.strip()
        if pdf_url is not None:
            lesson.pdf_url = pdf_url.strip() or None
        if duration_minutes is not None:
            lesson.duration_minutes = duration_minutes
        if targets is not None:
            lesson.targets = targets
        if published is not None:
            lesson.published = published
        # Vale ao publicar e quando o video MUDA numa aula publicada. A UI reenvia o video_url a cada
        # edicao; sem comparar com o valor atual, editar so o titulo travaria aulas legadas.
        if lesson.published and (published or video_changed) and _is_missing_video(lesson.video_url):
            self.db.rollback()
            raise AppError(
                "Informe a URL real do vídeo antes de publicar a aula.", status_code=400, code="lesson_video_required"
            )
        self.db.commit()
        return self.content_tree()

    def delete_lesson(self, *, lesson_id: int) -> list[AdminModuleRead]:
        lesson = self.db.get(Lesson, lesson_id)
        if not lesson:
            raise AppError("Aula não encontrada.", status_code=404, code="lesson_not_found")
        self.db.delete(lesson)
        self.db.commit()
        return self.content_tree()

    def move_lesson(self, *, lesson_id: int, direction: str) -> list[AdminModuleRead]:
        lesson = self.db.get(Lesson, lesson_id)
        if not lesson:
            raise AppError("Aula não encontrada.", status_code=404, code="lesson_not_found")
        item = self.db.scalar(select(ModuleItem).where(ModuleItem.lesson_id == lesson_id))
        if item:
            return self.move_module_item(item_id=item.id, direction=direction)
        siblings = list(
            self.db.scalars(
                select(Lesson).where(Lesson.module_id == lesson.module_id).order_by(Lesson.order, Lesson.id)
            )
        )
        self._swap_order(siblings, lesson.id, direction)
        self.db.commit()
        return self.content_tree()

    def update_activity(
        self,
        *,
        activity_id: int,
        statement: str | None,
        options: list[str] | None,
        correct_answer: str | None,
        explanation: str | None,
        skill: str | None,
        difficulty: str | None,
        lesson_id: int | None,
        base_lesson_ids: list[int] | None,
        targets: list[str] | None = None,
        admin_user_id: int | None = None,
    ) -> list[AdminModuleRead]:
        exercise = self.db.get(Exercise, activity_id)
        if not exercise:
            raise AppError("Atividade não encontrada.", status_code=404, code="activity_not_found")
        if base_lesson_ids is not None or lesson_id is not None:
            self._validate_activity_lessons(
                module_id=exercise.module_id,
                lesson_id=lesson_id,
                base_lesson_ids=base_lesson_ids if base_lesson_ids is not None else exercise.base_lesson_ids,
            )
        will_change = any(
            (
                (statement is not None and statement.strip() != exercise.statement),
                (options is not None and [o.strip() for o in options] != exercise.options),
                (correct_answer is not None and correct_answer != exercise.correct_answer),
                (explanation is not None and explanation.strip() != exercise.explanation),
                (skill is not None and skill.strip() != exercise.skill),
                (difficulty is not None and difficulty != exercise.difficulty.value),
                (lesson_id is not None and lesson_id != exercise.lesson_id),
                (base_lesson_ids is not None and base_lesson_ids != exercise.base_lesson_ids),
            )
        )
        if will_change:
            # REQ-8 (P2c): snapshot ANTES da sobrescrita — edicao pos-aprovacao do Exercise real.
            record_version(
                self.db,
                content_type="Exercise",
                content_id=exercise.id,
                snapshot={
                    "statement": exercise.statement,
                    "options": exercise.options,
                    "correct_answer": exercise.correct_answer,
                    "explanation": exercise.explanation,
                    "skill": exercise.skill,
                    "difficulty": exercise.difficulty.value,
                    "lesson_id": exercise.lesson_id,
                    "base_lesson_ids": exercise.base_lesson_ids,
                },
                edited_by=admin_user_id,
            )
        if statement is not None:
            exercise.statement = statement.strip()
        if options is not None:
            exercise.options = [option.strip() for option in options]
        if correct_answer is not None:
            exercise.correct_answer = correct_answer
        if explanation is not None:
            exercise.explanation = explanation.strip()
        if skill is not None:
            exercise.skill = skill.strip()
        if difficulty is not None:
            exercise.difficulty = Difficulty(difficulty)
        if lesson_id is not None:
            exercise.lesson_id = lesson_id
        if base_lesson_ids is not None:
            exercise.base_lesson_ids = base_lesson_ids
        if targets is not None:
            exercise.targets = targets
        self.db.commit()
        return self.content_tree()

    def archive_activity(self, *, activity_id: int) -> list[AdminModuleRead]:
        """REQ-12 (P2c): despublica reversivelmente — exercicio some de GET /exercises (aluno)
        mas continua no banco, vinculado ao modulo/aula."""
        exercise = self.db.get(Exercise, activity_id)
        if not exercise:
            raise AppError("Atividade não encontrada.", status_code=404, code="activity_not_found")
        exercise.archived = True
        self.db.commit()
        return self.content_tree()

    def unarchive_activity(self, *, activity_id: int) -> list[AdminModuleRead]:
        exercise = self.db.get(Exercise, activity_id)
        if not exercise:
            raise AppError("Atividade não encontrada.", status_code=404, code="activity_not_found")
        exercise.archived = False
        self.db.commit()
        return self.content_tree()

    def delete_activity(self, *, activity_id: int) -> list[AdminModuleRead]:
        exercise = self.db.get(Exercise, activity_id)
        if not exercise:
            raise AppError("Atividade não encontrada.", status_code=404, code="activity_not_found")
        item = self.db.scalar(select(ModuleItem).where(ModuleItem.exercise_id == activity_id))
        if item:
            self.db.delete(item)
        self.db.delete(exercise)
        self.db.commit()
        return self.content_tree()

    def move_module_item(self, *, item_id: int, direction: str) -> list[AdminModuleRead]:
        item = self.db.get(ModuleItem, item_id)
        if not item:
            raise AppError("Item do módulo não encontrado.", status_code=404, code="module_item_not_found")
        siblings = list(
            self.db.scalars(select(ModuleItem).where(ModuleItem.module_id == item.module_id).order_by(ModuleItem.order, ModuleItem.id))
        )
        self._swap_order(siblings, item.id, direction)
        self._sync_lesson_orders(item.module_id)
        self.db.commit()
        return self.content_tree()

    def _swap_order(self, siblings: list, item_id: int, direction: str) -> None:
        # Normaliza ordens sequenciais (1..n) e troca com o vizinho.
        for position, sibling in enumerate(siblings):
            sibling.order = position + 1
        index = next((i for i, s in enumerate(siblings) if s.id == item_id), None)
        if index is None:
            return
        target = index - 1 if direction == "up" else index + 1
        if target < 0 or target >= len(siblings):
            return
        siblings[index].order, siblings[target].order = siblings[target].order, siblings[index].order

    def _next_module_order(self) -> int:
        current = self.db.scalar(select(func.max(Module.order))) or 0
        return int(current) + 1

    def _next_lesson_order(self, module_id: int) -> int:
        current = self.db.scalar(select(func.max(Lesson.order)).where(Lesson.module_id == module_id)) or 0
        return int(current) + 1

    def _next_item_order(self, module_id: int) -> int:
        current = self.db.scalar(select(func.max(ModuleItem.order)).where(ModuleItem.module_id == module_id)) or 0
        if current:
            return int(current) + 1
        return self._next_lesson_order(module_id)

    def _sync_lesson_orders(self, module_id: int) -> None:
        items = list(
            self.db.scalars(
                select(ModuleItem).where(ModuleItem.module_id == module_id, ModuleItem.kind == "lesson").order_by(ModuleItem.order, ModuleItem.id)
            )
        )
        for position, item in enumerate(items, start=1):
            if item.lesson:
                item.lesson.order = position

    def _validate_activity_lessons(self, *, module_id: int, lesson_id: int | None, base_lesson_ids: list[int]) -> None:
        ids = {item for item in [lesson_id, *base_lesson_ids] if item is not None}
        if not ids:
            return
        found = set(self.db.scalars(select(Lesson.id).where(Lesson.module_id == module_id, Lesson.id.in_(ids))))
        if found != ids:
            raise AppError("Selecione apenas aulas deste módulo para a atividade.", status_code=422, code="invalid_activity_lessons")

    def _unique_module_slug(self, value: str) -> str:
        base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "modulo"
        slug = base[:140]
        suffix = 2
        while self.db.scalar(select(Module.id).where(Module.slug == slug)):
            suffix_text = f"-{suffix}"
            slug = f"{base[: 140 - len(suffix_text)]}{suffix_text}"
            suffix += 1
        return slug

    def _module_to_admin_read(self, module: Module) -> AdminModuleRead:
        lessons = sorted(module.lessons, key=lambda item: item.order)
        items = self._module_items(module)
        return AdminModuleRead(
            id=module.id,
            title=module.title,
            slug=module.slug,
            description=module.description,
            color=module.color,
            order=module.order,
            lessons=[self._lesson_to_admin_read(lesson) for lesson in lessons],
            items=items,
        )

    def _lesson_to_admin_read(self, lesson: Lesson) -> AdminLessonRead:
        return AdminLessonRead(
            id=lesson.id,
            title=lesson.title,
            description=lesson.description,
            thumbnail_url=lesson.thumbnail_url,
            video_url=lesson.video_url,
            pdf_url=lesson.pdf_url,
            summary=lesson.summary,
            duration_minutes=lesson.duration_minutes,
            order=lesson.order,
            targets=lesson.targets or [],
            published=lesson.published,
        )

    def _activity_to_admin_read(self, exercise: Exercise, order: int | None = None) -> AdminActivityRead:
        item_order = order
        if item_order is None and exercise.module_item:
            item_order = exercise.module_item.order
        return AdminActivityRead(
            id=exercise.id,
            statement=exercise.statement,
            options=exercise.options,
            correct_answer=exercise.correct_answer,
            explanation=exercise.explanation,
            skill=exercise.skill,
            difficulty=exercise.difficulty.value,
            lesson_id=exercise.lesson_id,
            base_lesson_ids=exercise.base_lesson_ids or [],
            order=item_order or 0,
            targets=exercise.targets or [],
        )

    def _module_items(self, module: Module) -> list[AdminModuleItemRead]:
        explicit_items = [item for item in module.items if (item.kind == "lesson" and item.lesson) or (item.kind == "activity" and item.exercise)]
        if not explicit_items:
            return [
                AdminModuleItemRead(id=0 - lesson.id, kind="lesson", order=lesson.order, lesson=self._lesson_to_admin_read(lesson))
                for lesson in sorted(module.lessons, key=lambda item: (item.order, item.id))
            ]
        return [
            AdminModuleItemRead(
                id=item.id,
                kind="lesson" if item.kind == "lesson" else "activity",
                order=item.order,
                lesson=self._lesson_to_admin_read(item.lesson) if item.kind == "lesson" and item.lesson else None,
                activity=self._activity_to_admin_read(item.exercise, order=item.order) if item.kind == "activity" and item.exercise else None,
            )
            for item in sorted(explicit_items, key=lambda entry: (entry.order, entry.id))
        ]
