"""Provider-neutral recall. The caller must query with the user's JWT and RLS."""
import re
import unicodedata
from typing import Literal
from pydantic import BaseModel, Field

Scope = Literal['private', 'project']
Kind = Literal['fact', 'decision', 'preference', 'procedure']


class MemoryInput(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    scope: Scope = 'private'
    kind: Kind = 'fact'


def tokens(value: str) -> set[str]:
    normalized = unicodedata.normalize('NFKD', value.casefold())
    plain = ''.join(c for c in normalized if not unicodedata.combining(c))
    return set(re.findall(r'\w{3,}', plain))


def recall_project(items: list[dict], prompt: str, org: str, project: str,
                   limit: int = 5, budget: int = 6000) -> list[str]:
    """Rank authorized shared candidates; no private data in shared runs.

    Candidates arrive most-recent first, ties retain that order. No external
    embedding call, no automatic promotion of generated text into memory.
    """
    query = tokens(prompt)
    candidates = [item for item in items if item.get('scope') == 'project'
                  and item.get('organization_id') == org and item.get('project_id') == project
                  and isinstance(item.get('content'), str)]
    candidates.sort(key=lambda item: len(query & tokens(item['content'])), reverse=True)
    result = []
    for item in candidates[:limit]:
        value = item['content'].strip()[:budget]
        if value:
            result.append(value)
            budget -= len(value)
        if budget <= 0:
            break
    return result
