"""A bank of realistic candidate answers used to drive simulated interviews.

Deliberately mixed quality: strong specific answers, one over-general claim
(index 1) that should be remembered and revisited later, and one non-answer
(index 3) that should trigger a clarification rather than a topic change.
"""

ANSWERS = [
    "We embedded each chunk with sentence transformers and stored the vectors in "
    "Chroma alongside metadata for plan type and document section, because "
    "filtering by plan before the similarity search removed most false matches.",

    "Larger chunks always improve retrieval because more context is better.",

    "We routed the query: if it mentioned a claim id or a date range it went to "
    "SQL, otherwise to the vector store, and we merged and deduplicated the two "
    "result sets before building the prompt.",

    "Not really sure.",

    "I would check whether the retrieved chunks contain the answer at all before "
    "blaming the model, so I would log the retrieved ids and compare them by hand "
    "against the sources I expected.",

    "Each tool call had a timeout and one retry, and if it still failed the agent "
    "returned a fallback message instead of guessing an answer.",

    "MCP gave us one standard protocol, so the same tools worked in a desktop "
    "client and in our own backend without rewriting the integration each time.",

    "Readiness checked the vector store connection and liveness only checked the "
    "process, because a cold index should stop traffic without restarting the pod.",

    "I would add a cache for repeated queries and measure token cost per request "
    "before and after.",

    "If I rebuilt it I would reconsider the chunk size and build the evaluation "
    "set much earlier.",
]
