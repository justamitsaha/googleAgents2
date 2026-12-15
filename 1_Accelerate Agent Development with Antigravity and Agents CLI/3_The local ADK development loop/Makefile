.PHONY: install lint playground run test generate-traces grade eval enhance-cloud-run

# Step 2: Install / sync locked dependencies via uv
install:
	agents-cli install

# Step 4: Run Ruff checks before launching playground
lint:
	agents-cli lint

# Step 5a: Launch local ADK dev UI with hot reload
playground:
	agents-cli playground

# Step 5b: Quick single-turn CLI smoke test
run:
	agents-cli run "Approve expense for $$45 from bob@company.com, category meals"

# Run local unit tests against the baseline evaluation dataset
test:
	python -m unittest discover -s tests -v

# Step 6a: Run dataset cases and capture execution traces
generate-traces:
	agents-cli eval generate

# Step 6b: Score traces using LLM-as-judge metrics in tests/eval/eval_config.yaml
grade:
	agents-cli eval grade

# Full Step 6 eval cycle (always regenerate traces before grading)
eval:
	agents-cli eval generate
	agents-cli eval grade

# Optional Step 7 prep: Add Cloud Run target without overwriting app/agent.py or tests/
enhance-cloud-run:
	agents-cli scaffold enhance --deployment-target cloud_run
