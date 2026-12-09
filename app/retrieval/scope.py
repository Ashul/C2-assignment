"""Team scope: the single place that decides which teams' documents a principal may read."""

KNOWN_TEAMS = {"hr", "finance", "general"}


def allowed_teams(team: str) -> list[str]:
    if team not in KNOWN_TEAMS:
        raise ValueError("unknown team")
    return sorted({team, "all"})
