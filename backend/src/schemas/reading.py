from pydantic import BaseModel, Field


class ReadingStatus(BaseModel):
    enabled: bool
    adult_confirmed: bool


class ReadingSkillRef(BaseModel):
    slug: str
    name: str


class ReadingChallengeSummary(BaseModel):
    id: int
    title: str
    genre: str
    universe: str
    complexity: int
    estimated_minutes: int
    question_count: int
    answered_count: int
    skills: list[ReadingSkillRef]


class ReadingHome(BaseModel):
    recommended: ReadingChallengeSummary | None
    in_progress: ReadingChallengeSummary | None
    diagnostic: list[ReadingChallengeSummary]


class ReadingTrail(BaseModel):
    skill: ReadingSkillRef
    challenges: list[ReadingChallengeSummary]


class ReadingStudentOption(BaseModel):
    key: str
    text: str


class ReadingStudentQuestion(BaseModel):
    id: int
    kind: str
    prompt: str
    options: list[ReadingStudentOption]
    has_hint: bool
    answered: bool


class ReadingStudentChallenge(BaseModel):
    id: int
    title: str
    text_title: str
    text_body: str
    genre: str
    source: str
    author: str
    license: str
    accessibility_note: str
    questions: list[ReadingStudentQuestion]


class ReadingAnswerRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)
    used_hint: bool = False


class ReadingAnswerResult(BaseModel):
    is_correct: bool | None
    feedback: str
    # Só vem quando acerta, na resposta aberta ou a partir da 2ª tentativa: antes disso entregaria o gabarito.
    explanation: str
    application: str
    expected_answer: str
    can_retry: bool


class ReadingHint(BaseModel):
    hint: str


class ReadingTutorRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)


class ReadingReviewRequest(BaseModel):
    # Cabe uma resposta inteira (2000) mais o prefixo.
    message: str = Field(min_length=5, max_length=2100)


class ReadingTutorReply(BaseModel):
    message: str
    from_ai: bool


class ReadingSkillProgress(BaseModel):
    skill: ReadingSkillRef
    practiced: int
    correct_first_try: int
    genres_correct: int
    level: str  # "sem-evidencia" | "em-pratica" | "consolidando" | "transferindo"
