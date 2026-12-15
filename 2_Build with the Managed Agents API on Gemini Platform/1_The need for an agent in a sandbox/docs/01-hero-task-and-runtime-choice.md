# Hero Task & Runtime Model Choice

## Hero Task (Cymbal Retail)
- **Prompt**: *"Umbrella sales dropped 18% last quarter in the Northeast. Pull Q3 sales, find the five worst-declining products, check current inventory, and tell me whether it's a demand problem or a stock problem."*
- **Required infrastructure**:
  1. Code execution environment
  2. Access to Cymbal's storage/data
  3. Reachability to a live inventory system
  4. Scoped credentials to access both
- **Enterprise security questions**: Where does data sit? What can the agent touch? What can it reach on the network?

## Code-First vs Infrastructure-First

| Dimension | Code-First (Developer Frameworks / ADK) | Infrastructure-First (Managed Agents API) |
|---|---|---|
| **Order** | Build app code first; add infrastructure later | Start with an isolated Linux sandbox; add agent logic on top |
| **Out-of-the-box** | Agent orchestration logic | Managed container with reasoning, planning, bash, and file I/O |
| **Priority** | Maximum runtime control and deploy-anywhere flexibility | Security-first isolation limiting actions and access |
| **Choose when** | You want full runtime ownership and portability | You want a pre-secured sandbox without operating infra yourself |
