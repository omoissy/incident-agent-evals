"""Allow `python -m incident_agent`."""

from incident_agent.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
