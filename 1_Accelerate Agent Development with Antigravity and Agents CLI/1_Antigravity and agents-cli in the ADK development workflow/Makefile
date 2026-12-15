.PHONY: setup-skills install test demo

setup-skills:
	uvx google-agents-cli==1.18.0 setup

install:
	uv sync --extra dev

test:
	python -m unittest discover -s tests -v

demo:
	python agent.py
