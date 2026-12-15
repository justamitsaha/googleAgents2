# Agent Runtime & Deployment Workflow

## 1. Agent Runtime Infrastructure
- **Purpose**: Managed production execution layer where deployed ADK agents run and connect natively to `Sessions`, `Memory Bank`, and `Skill Registry`.
- **Core capabilities** (usable individually or combined):
  - **Managed deployment & scaling**: End-to-end deployment, lifecycle management, and auto-scaling without manual infrastructure ops.
  - **Custom container images**: Customize runtime containers using build-time installation scripts for OS packages and system dependencies.
  - **Integrated resource allocation**: Provision and bind compute and storage resources directly to the Agent Runtime instance.

## 2. Standard Agent Deployment Workflow
1. **Project & SDK setup**: Configure Google project and install the latest Agent Platform SDK for Python.
2. **Develop agent**: Build an ADK agent structured for Agent Runtime execution and state bindings.
3. **Deploy to runtime**: Package (with any custom container build script/resources) and deploy to the managed Agent Runtime.
4. **Query deployed agent**: Send runtime API requests; ADK + Agent Runtime handle `Sessions`, `Memory Bank`, and `Skill Registry` persistence across turns.
5. **Manage & delete**: Inspect, update, or delete deployed agent instances when no longer needed.
