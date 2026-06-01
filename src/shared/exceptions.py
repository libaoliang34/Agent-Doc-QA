class AgentDocQAError(Exception):
    """Base error for the project."""


class IngestError(AgentDocQAError):
    pass


class RetrievalError(AgentDocQAError):
    pass


class LLMError(AgentDocQAError):
    pass
