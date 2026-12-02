from app.core.config import Settings
from app.schemas.documents import InvoiceExtraction

from .base import ProcessingArtifact

PROMPT = """Extract invoice information from the supplied document text. Return only the requested schema.
Never guess: use null for absent or ambiguous scalar values and [] for unknown line items.
Preserve short source spans and confidence. Validate every number against the source text.
"""


class OpenAIProvider:
    name = "openai-structured"
    version = "1"

    def __init__(self, settings: Settings):
        self.settings = settings
        if not settings.openai_api_key:
            raise RuntimeError("OpenAI provider requires OPENAI_API_KEY")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("install the pinned openai package to use the OpenAI provider") from exc
        self.client = OpenAI(api_key=settings.openai_api_key.get_secret_value())

    def extract(self, artifact: ProcessingArtifact) -> InvoiceExtraction:
        completion = self.client.beta.chat.completions.parse(
            model=self.settings.openai_model,
            temperature=0,
            messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": artifact.text[:200000]}],
            response_format=InvoiceExtraction,
        )
        parsed = completion.choices[0].message.parsed
        if parsed is None:
            raise RuntimeError("structured model response was empty")
        result = InvoiceExtraction.model_validate(parsed.model_dump())
        result.provider = self.name
        result.provider_version = self.settings.openai_model
        result.prompt_version = self.settings.prompt_version
        return result


def provider_for(settings: Settings):
    if settings.extraction_provider == "openai":
        return OpenAIProvider(settings)
    from .deterministic import DeterministicProvider

    return DeterministicProvider(settings)
