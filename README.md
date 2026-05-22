# AI Agent Project

A production-ready AI agent using LangGraph for processing and routing incoming emails based on SOP logic.

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Run the agent:
```bash
python main.py
```

## How It Works

### State Flow Across Nodes
The state is managed using a `TypedDict` called `AgentState`. 
- **Initialization**: The graph is invoked with an initial state containing the `subject`, `body`, and `sender` of the email.
- **Propagation**: Each node receives the current `state`, performs its specific business logic, and returns a modified state.
- **Updates**: LangGraph merges the returned dictionary from each node back into the global state, ensuring the next node receives the newly appended fields (e.g., `classification`, `sop`, `trigger_source`).

### Routing Works (Edges and Conditional Edges)
- **Standard Edges**: Standard transitions are defined using `add_edge(node_a, node_b)`. For example, `START` always flows into `classify_node`, which always flows into `decision_engine_node`.
- **Conditional Routing**: Handled using `add_conditional_edges()`. A routing function evaluates the current `state` and returns the name of the next node. 
  - The decision engine route evaluates the `sop` field. If it's `SOP3`, it routes to `process_sop3_node`. For everything else, it defaults to `out_node`.
  - The SOP3 flow route evaluates `trigger_source`. If it's `COB`, it goes to `flow_b_node`, otherwise `flow_a_node`.

### How to Extend this System
1. **Add new SOPs**: Update the logic in `app/services/sop_router.py` to identify new SOPs.
2. **Add new Nodes**: Create new node functions in `app/graph/nodes.py` to process those SOPs.
3. **Update State**: If the new SOP requires new metadata, add fields to `AgentState` in `app/graph/state.py`.
4. **Update Routes & Builder**: Add the new nodes to the `StateGraph` in `app/graph/builder.py`, update the routing logic in `app/graph/routes.py`, and link them via `add_conditional_edges`.
