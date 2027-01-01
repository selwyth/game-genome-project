import json

import anthropic
from app.config import settings
from app.taxonomy import taxonomy_prompt_block, format_names, genre_names, mechanism_names

_client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

MODEL = "claude-opus-5-5"


def _string_list(description: str) -> dict:
    return {"type": "array", "items": {"type": "string"}, "description": description}


# JSON schema for structured outputs. Claude Opus 5.5 rejects forced tool use, so the
# classification comes back as a JSON response instead of a classify_game tool call.
# Structured outputs don't support array-length limits, so the 3-genre / 5-mechanism caps
# are stated in the descriptions and enforced in classify().
_SCHEMA = {
    "type": "object",
    "properties": {
        # The allowed names are filled in per request by _schema(), from the live taxonomy.
        "game_format": {"type": "string", "description": "Exactly one format name from the taxonomy."},
        "genres": _string_list(
            "Genre names from the taxonomy that define this game: at most 3, and fewer when fewer "
            "clearly apply. Other genres that partly fit go in additional_genres."
        ),
        "additional_genres": _string_list(
            "Further genres from the taxonomy that apply beyond the top 3. Empty if none."
        ),
        "proposed_genres": _string_list(
            "Genre labels NOT in the taxonomy that you believe should exist. Empty if none."
        ),
        "mechanisms": _string_list(
            "Mechanism names from the taxonomy that define this game: at most 5, and fewer when "
            "fewer clearly apply. Other mechanisms that partly fit go in additional_mechanisms."
        ),
        "additional_mechanisms": _string_list(
            "Further mechanisms from the taxonomy that apply beyond the top 5. Empty if none."
        ),
        "proposed_mechanisms": _string_list(
            "Mechanism labels NOT in the taxonomy that you believe should exist. Empty if none."
        ),
        "rationale": {"type": "string", "description": "2–4 sentence explanation of the classification choices."},
    },
    "required": [
        "game_format", "genres", "additional_genres", "proposed_genres",
        "mechanisms", "additional_mechanisms", "proposed_mechanisms", "rationale",
    ],
    "additionalProperties": False,
}


def _schema() -> dict:
    """The response schema, with game_format limited to the taxonomy's full format names.

    Without the enum the model sometimes returned a bare code such as "IIP" for
    "IIP (Cooperative)", which then failed validation and was dropped.
    """
    fmt = {**_SCHEMA["properties"]["game_format"], "enum": format_names()}
    return {**_SCHEMA, "properties": {**_SCHEMA["properties"], "game_format": fmt}}

_SYSTEM = """\
You are an expert board game taxonomist. You will be given a rulebook excerpt and must \
classify the game strictly using the taxonomy below. Only use values that appear verbatim \
in the taxonomy — do not invent new categories.

When choosing Genres: focus primarily on sections describing how the game is won or ended — \
look for headings such as "How to Win", "Game End", "Victory", "Winning the Game", \
"End of Game", "Scoring", or similar. The win condition is the strongest signal for genre.

When choosing Mechanisms: focus primarily on sections describing turn structure — \
look for headings such as "Sequence of Play", "Turn Order", "A Player's Turn", \
"Phase Structure", "Round Summary", or similar. If no such section exists, infer from \
the general rules how a turn or round is structured.

The caps of 3 genres and 5 mechanisms are limits, not targets. Tag only what defines the \
game: if removing a tag would not change how the game plays, leave it out. Most games have \
1–2 genres and 2–4 mechanisms. Follow each taxonomy entry's description strictly, including \
any "do not" or "instead" rules, rather than tagging anything that loosely resembles it.

{taxonomy}
"""


def classify(game_name: str, rulebook_text: str) -> dict:
    """Call Claude to classify a game. Returns dict with game_format, genres, mechanisms, rationale."""
    system = _SYSTEM.format(taxonomy=taxonomy_prompt_block())
    parts = [
        f"Game name: {game_name}",
        f"Rulebook excerpt:\n{rulebook_text}",
    ]

    parts.append("Classify this game. Respond with the classification as JSON matching the schema.")
    user_msg = "\n\n".join(parts)

    response = _client.beta.messages.create(
        model=MODEL,
        # Thinking is always on for Opus 5.5 and counts toward max_tokens.
        max_tokens=16000,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": _schema()}},
        # If a safety classifier declines, the API retries on a fallback model in the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system,
        messages=[{"role": "user", "content": user_msg}],
    )
    return parse_response(response)


def parse_response(response) -> dict:
    """Turn a structured-output response into the classification dict."""
    if response.stop_reason == "refusal":
        category = getattr(response.stop_details, "category", None)
        raise RuntimeError(f"Claude declined to classify this game (category: {category})")
    if response.stop_reason != "end_turn":
        # max_tokens or schema_enforcement_failed: the JSON may be missing or cut short.
        raise RuntimeError(f"Claude did not return a complete classification (stop_reason: {response.stop_reason})")

    texts = [b.text for b in response.content if b.type == "text"]
    if texts:
        inp = json.loads(texts[-1])

        # Validate primary tags against taxonomy
        game_format = _validate_one(inp.get("game_format"), format_names())
        genres = _validate_list(inp.get("genres", [])[:3], genre_names())
        mechanisms = _validate_list(inp.get("mechanisms", [])[:5], mechanism_names())

        # Build rationale, appending overflow and proposed tags
        rationale_parts = [inp.get("rationale", "").strip()]

        additional_genres = _validate_list(inp.get("additional_genres", []), genre_names())
        additional_mechanisms = _validate_list(inp.get("additional_mechanisms", []), mechanism_names())
        proposed_genres = [g.strip() for g in inp.get("proposed_genres", []) if g.strip()]
        proposed_mechanisms = [m.strip() for m in inp.get("proposed_mechanisms", []) if m.strip()]

        if additional_genres:
            rationale_parts.append(
                f"Additional genres that also apply: {', '.join(additional_genres)}."
            )
        if additional_mechanisms:
            rationale_parts.append(
                f"Additional mechanisms that also apply: {', '.join(additional_mechanisms)}."
            )
        if proposed_genres:
            rationale_parts.append(
                f"Proposed new genres not yet in taxonomy: {', '.join(proposed_genres)}."
            )
        if proposed_mechanisms:
            rationale_parts.append(
                f"Proposed new mechanisms not yet in taxonomy: {', '.join(proposed_mechanisms)}."
            )

        return {
            "game_format": game_format,
            "genres": genres,
            "mechanisms": mechanisms,
            "rationale": " ".join(rationale_parts),
        }

    raise RuntimeError("Claude returned no classification text")


def _validate_one(value: str | None, valid: list[str]) -> str | None:
    if value in valid:
        return value
    lower = {v.lower(): v for v in valid}
    return lower.get((value or "").lower())


def _validate_list(values: list[str], valid: list[str]) -> list[str]:
    valid_set = set(valid)
    lower = {v.lower(): v for v in valid}
    result = []
    for v in values:
        if v in valid_set:
            result.append(v)
        elif v.lower() in lower:
            result.append(lower[v.lower()])
    return result
