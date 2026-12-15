"""End-to-end promotion demo: ADK tree -> Agent Runtime -> Gemini Registration -> Sharing."""

from __future__ import annotations

import json

from deploy_pipeline import (
    AgentRuntimeDeployer,
    AgentTree,
    GeminiRegistrationService,
    build_adk_cli_command,
)


def run_deployment_demo() -> dict[str, object]:
    # 1. Multi-agent tree rooted at root_agent deploys as ONE reasoningEngine
    tree = AgentTree(
        root_agent_name="support_coordinator",
        sub_agents=("billing_agent", "shipping_agent", "returns_agent"),
    )
    cli_cmd = build_adk_cli_command(
        project="cymbal-agents-prod",
        region="us-central1",
        display_name="Support Coordinator",
        agent_dir="support_agent",
    )

    deployer = AgentRuntimeDeployer()
    engine = deployer.create(
        project="cymbal-agents-prod",
        region="us-central1",
        agent_tree=tree,
        source_kind="local_source",
        config={
            "display_name": "Order Support Agent",
            "min_instances": 1,
            "max_instances": 10,
            "resource_limits": {"cpu": "4", "memory": "8Gi"},
        },
    )

    # 2. Cross-project registration into a US Gemini app
    gemini = GeminiRegistrationService()
    gemini.grant_cross_project_role("cymbal-agents-prod")

    registered = gemini.register(
        app_project="cymbal-enterprise-web",
        app_id="cymbal-gemini-app",
        app_location="us",
        display_name="Order Support Agent",
        description="Handles order status, billing questions, and return requests.",
        reasoning_engine=engine.resource_path,
    )

    # 3. Share across email group, WIF pool, and org-wide
    gemini.share(registered, "group_email", "support-leads@cymbal.example")
    gemini.share(registered, "workforce_identity", "locations/global/workforcePools/cymbal-staff/subject/*")
    acl = gemini.share(registered, "all_users", "org:cymbal.example")

    return {
        "cli_command": cli_cmd,
        "reasoning_engine_path": engine.resource_path,
        "hosted_agents_in_single_unit": list(engine.hosted_agents),
        "rest_payload": registered.rest_payload,
        "shared_principals": acl,
    }


if __name__ == "__main__":
    print(json.dumps(run_deployment_demo(), indent=2))
