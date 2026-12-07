import sys
from datetime import datetime

from .bootstrap import build_agent
from .config import load_settings
from .scenarios import SCENARIOS
from .sie import SIE


def main() -> int:
    settings = load_settings()
    sie = SIE(settings)
    failures = 0
    for scenario in SCENARIOS:
        agent, _, _ = build_agent(settings, sie)
        now = datetime.now()
        outcome = agent.handle_message(scenario.customer_id, scenario.text, now)
        steps = [(scenario.text, outcome, scenario.expected)]
        if scenario.followup:
            follow = agent.handle_message(scenario.customer_id, scenario.followup, now)
            steps.append((scenario.followup, follow, scenario.followup_expected))
        for text, result, expected in steps:
            passed = result.kind == expected and result.guard_ok
            failures += not passed
            label = "PASS" if passed else "FAIL"
            print(f"[{label}] {scenario.title}: expected {expected}, got {result.kind}")
            if not passed:
                for step in result.trace:
                    print(f"        {step}")
                print(f"        reply: {result.reply}")
    live = sum(1 for event in sie.events if event["cached"] < event["items"])
    print(f"\n{len(SCENARIOS)} scenarios, {failures} failing, {live} SIE calls went to the live API")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
