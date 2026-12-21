"""Talk to the user's chosen LLM through LiteLLM, and sort its failures into three kinds."""

import os
from typing import Protocol

from pydantic import SecretStr


class LLMSetupError(Exception):
    """The LLM can't be used at all, e.g. a wrong key or model name. Stop the run."""


class LLMTemporaryError(Exception):
    """The LLM is busy or unreachable. Leave the job unscored and try again next run."""


class LLMJobError(Exception):
    """This job can't be scored, e.g. it is too long or was blocked. Don't retry it."""


class LLMClient(Protocol):
    model: str

    def complete(self, system: str, user: str) -> str:
        """Send one system + user message and return the reply text."""
        ...


class LiteLLMClient:
    """LLMClient for any provider LiteLLM supports (Gemini, OpenAI, Claude, Ollama, ...)."""

    def __init__(self, model: str, api_key: SecretStr | None, timeout: float = 60.0) -> None:
        self.model = model
        self._api_key = api_key
        self._timeout = timeout

    def complete(self, system: str, user: str) -> str:
        # Use LiteLLM's built-in price list instead of downloading it from GitHub on import.
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm  # Takes about 12 seconds, so only load it when scoring actually runs.

        options: dict[str, object] = {"timeout": self._timeout, "num_retries": 2}
        if self._api_key is not None:
            options["api_key"] = self._api_key.get_secret_value()
        if "response_format" in (litellm.get_supported_openai_params(model=self.model) or []):
            options["response_format"] = {"type": "json_object"}
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        try:
            response = litellm.completion(model=self.model, messages=messages, **options)
        except (litellm.AuthenticationError, litellm.PermissionDeniedError) as error:
            raise LLMSetupError(
                f"The LLM provider rejected the API key ({type(error).__name__}). "
                "Check LLM_API_KEY in .env and llm.model in config.yaml."
            ) from error
        except litellm.NotFoundError as error:
            raise LLMSetupError(
                f"Model {self.model!r} was not found. Check llm.model in config.yaml."
            ) from error
        except (litellm.ContextWindowExceededError, litellm.ContentPolicyViolationError) as error:
            raise LLMJobError(type(error).__name__) from error
        except litellm.BadRequestError as error:
            raise LLMSetupError(f"The LLM provider refused the request: {error}") from error
        except (
            litellm.RateLimitError,
            litellm.APIConnectionError,
            litellm.Timeout,
            litellm.ServiceUnavailableError,
            litellm.InternalServerError,
            litellm.APIError,
        ) as error:
            raise LLMTemporaryError(type(error).__name__) from error
        return response.choices[0].message.content or ""
