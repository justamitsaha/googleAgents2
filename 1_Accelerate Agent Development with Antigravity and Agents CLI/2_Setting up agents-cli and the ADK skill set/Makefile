.PHONY: setup pin-cli update verify test

# Install/refresh agents-cli and the 7 skills in ~/.agents/skills/
setup:
	uvx google-agents-cli==1.18.0 setup

# Pin exact agents-cli version globally for team consistency
pin-cli:
	uv tool install google-agents-cli==1.18.0

# Refresh skills and upgrade CLI after a major ADK release (restart agent afterward)
update:
	agents-cli update
	uv tool upgrade google-agents-cli

# Inspect local prerequisites, auth, CLI, and ~/.agents/skills/
verify:
	python verify_setup.py

test:
	python -m unittest discover -s tests -v
