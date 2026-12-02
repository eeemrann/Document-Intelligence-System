"""Search ports and adapters.

Lexical search is implemented by the API's PostgreSQL full-text query. Semantic
search is intentionally a port: production teams can add an embeddings/vector
adapter without silently presenting substring matching as semantic relevance.
"""
