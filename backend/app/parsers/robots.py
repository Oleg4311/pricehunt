"""robots.txt rules as described by RFC 9309, including ``*`` and ``$``.

``urllib.robotparser`` compares plain prefixes and would silently ignore wildcard rules.
"""
from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit


def _pattern(rule: str) -> re.Pattern[str]:
    anchored = rule.endswith("$")
    parts = unquote(rule[:-1] if anchored else rule).split("*")
    return re.compile(".*".join(re.escape(part) for part in parts) + ("$" if anchored else ""))


class RobotsRules:
    def __init__(self, text: str, agent: str) -> None:
        groups: dict[str, list[tuple[str, str]]] = {}
        agents: list[str] = []
        in_rules = False
        for line in text.lstrip("\ufeff").splitlines():
            key, separator, value = line.split("#", 1)[0].partition(":")
            key, value = key.strip().lower(), value.strip()
            if not separator:
                continue
            if key == "user-agent":
                if in_rules:
                    agents, in_rules = [], False
                agents.append(value.lower())
                groups.setdefault(value.lower(), [])
            elif key in {"allow", "disallow", "crawl-delay"}:
                in_rules = True
                for name in agents:
                    groups[name].append((key, value))
        selected = groups.get(agent.lower(), groups.get("*", []))
        self._rules = [(key == "allow", value, _pattern(value)) for key, value in selected
                       if key != "crawl-delay" and value]
        self.crawl_delay = 0.0
        for key, value in selected:
            if key == "crawl-delay" and re.fullmatch(r"\d+(\.\d+)?", value):
                self.crawl_delay = float(value)

    def allows(self, url: str) -> bool:
        parts = urlsplit(url)
        target = unquote((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
        # The longest matching rule wins; on a tie, Allow wins.
        matches = [(len(value), allow) for allow, value, pattern in self._rules if pattern.match(target)]
        return max(matches)[1] if matches else True
