"""The gate: fixed rules between any agent and the tools it calls (docs/PIVOT.md, W1).

    service.submit(GateRequest) -> GateVerdict
    service.post_result(GateResult) -> GateResultResponse

classify picks a checker, the checker returns a Check (its own floor, effect, labels it adds,
any egress, any SQL), SQL goes to the Eye, and rules.py applies the leak rule on top.
No LLM takes part in a verdict.
"""
