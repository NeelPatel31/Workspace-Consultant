from langchain.agents.middleware import SummarizationMiddleware

from .llms import model

summarization_middleware = SummarizationMiddleware(
    model=model,
    trigger=[("fraction", 0.6), ("messages", 100)],
    keep=("messages", 20)
)