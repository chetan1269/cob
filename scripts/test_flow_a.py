"""Run Flow A locally without Outlook. Usage: python scripts/test_flow_a.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.flow_a import execute_flow_a

SCENARIOS = [
    {
        "name": "Overturned (EXT ended before DOS)",
        "body": "Appeal for claimid: 1001\nstartdate: 2024-03-15",
    },
    {
        "name": "Manual review (active EXT)",
        "body": "Appeal for claimid: 1002\nstartdate: 2024-06-01",
    },
    {
        "name": "Not COB denial",
        "body": "Appeal for claimid: 1003\nstartdate: 2024-01-10",
    },
]


def main():
    for scenario in SCENARIOS:
        print(f"\n=== {scenario['name']} ===")
        result = execute_flow_a(
            subject="Provider dispute",
            body=scenario["body"],
        )
        print(f"  Result: {result.final_result}")
        if result.decision:
            print(f"  Decision: {result.decision}")


if __name__ == "__main__":
    main()
