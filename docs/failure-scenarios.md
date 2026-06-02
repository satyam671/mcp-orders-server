# Failure Scenarios: MCP Orders Server

This document explains the eleven failure scenarios annotated inline in `mcp_server.py`. Each one represents a real class of problem that shows up in production MCP systems — not edge cases, but common patterns that teams hit when they move past the getting-started experience.

Read this alongside the companion article: **"MCP Is Not a Feature. It's an Architecture Decision."**

---

## Failure Scenario 1 — No logging at startup

**Where:** Top of `mcp_server.py`, before any tool is defined.

**What breaks:** If you skip structured logging, you have no record of which tools the model called, with what arguments, and in what order. When your agent starts making wrong decisions — picking `list_recent_orders` when it should have called `get_order`, for example — you have nothing to debug against.

**The fix:** Configure logging before your server starts accepting connections. Log every tool call with its arguments. Log every error with the full traceback. Log state-changing operations with before/after values. This is basic operational hygiene, but it's the first thing teams cut when they're moving fast.

---

## Failure Scenario 2 — Too many granular tools

**Where:** `list_tools()` in `mcp_server.py`.

**What breaks:** If you expose `get_order_status`, `get_order_items`, and `get_order_total` as three separate tools instead of one `get_order` tool, you've tripled your token budget for that capability and tripled the number of choices the model has to evaluate. As total tool count grows, selection accuracy drops — the model starts picking the wrong granular tool and your agent behaves unpredictably.

**The fix:** Group related operations. One tool that returns a full record is better than three tools that each return a piece of it. The model can extract what it needs. Think of your tool list as a menu: the fewer options, the faster and more accurately someone orders.

---

## Failure Scenario 3 — Weak tool descriptions

**Where:** `list_tools()`, inside each `Tool()` definition.

**What breaks:** The tool description is the primary signal the model uses to choose which tool to call. A weak description like "Get order information" gives the model almost nothing to work with when it has to choose between `get_order` and `list_recent_orders`. The model picks by semantic similarity to the user's request. If your description doesn't capture when to use this tool vs. the others, selections will be wrong under any realistic workload.

**The fix:** Write tool descriptions as if you're writing them for a colleague who has 30 seconds to decide. State what data the tool returns, what format it expects, and when to use it versus the alternatives. The phrase "Do NOT use this to look up a specific order" in `list_recent_orders` is doing real work — it actively steers the model away from a common misuse pattern.

---

## Failure Scenario 4 — Missing `additionalProperties: false`

**Where:** Each `inputSchema` object in `list_tools()`.

**What breaks:** Without `additionalProperties: false` in your JSON schema, the model can pass extra parameters that your handler doesn't expect. In a best case, the handler ignores them. In a worse case, they conflict with your validation logic or get passed to an underlying API that rejects them. The OWASP MCP Security Cheat Sheet explicitly recommends this constraint as a defence-in-depth measure.

**The fix:** Add `"additionalProperties": False` to every `inputSchema`. It costs you nothing and closes a class of hallucination-driven bugs.

---

## Failure Scenario 5 — No input validation before execution

**Where:** `call_tool()` dispatcher and each handler function.

**What breaks:** Tool inputs come from an LLM, not directly from a user. The model can hallucinate argument values, misformat strings, pass a string where an integer is expected, or construct values that look syntactically valid but are semantically wrong. If you execute a side-effecting operation (updating an order, writing to a database, calling an external API) without validating first, you're trusting an LLM's output with no safety net.

**The fix:** Validate before you execute. Check types. Check formats. Check that referenced entities actually exist before trying to modify them. The JSON schema constrains what the model can send, but it doesn't guarantee correctness — your handler is the last line of defence.

---

## Failure Scenario 6 — Swallowing exceptions silently

**Where:** The `try/except` block in `call_tool()`.

**What breaks:** If your tool handler throws an exception and you catch it without returning a clear error response to the model, one of three things happens: the model retries with different arguments (often making the situation worse), the model tries a different tool that isn't appropriate for the task, or the model fabricates a response based on what it expected the tool to return. All three outcomes are bad. None of them are visible to you unless you're logging.

**The fix:** Always return `CallToolResult` with `isError=True` and an informative error message. Give the model enough information to understand what went wrong and — where possible — what to try instead. An error message that says "Order 'ORD-999' not found" is useful. An error message that says "Something went wrong" is not.

---

## Failure Scenario 7 — Unknown tool name reaching the handler

**Where:** The `else` branch in `call_tool()`.

**What breaks:** During development, it's easy for `list_tools()` and `call_tool()` to fall out of sync — you add a tool to the list but forget to add its handler, or vice versa. If an unknown tool name reaches the dispatcher and you don't handle it explicitly, you'll either get an unhandled exception (bad) or a None return (worse, because the model gets no feedback at all).

**The fix:** Always include an explicit `else` branch that returns `isError=True` with a message naming the unrecognised tool. The `test_startup_checks.py` tests include a consistency check that will catch this during CI before it reaches production.

---

## Failure Scenario 8 — Model passes lowercase order IDs

**Where:** `_get_order()` handler.

**What breaks:** The model doesn't reliably capitalise strings. If your order IDs are `ORD-001` but the model sends `ord-001`, a naive string match will return "not found" for a valid order. This is the kind of bug that doesn't show up in tests (because tests use correctly-formatted inputs) but shows up constantly in production.

**The fix:** Normalise at the handler boundary. Call `.upper()` before any comparison. Don't make the model responsible for case formatting — it will get it wrong some fraction of the time, and that fraction scales with usage.

---

## Failure Scenario 9 — No bounds checking on numeric inputs

**Where:** `_list_recent_orders()` handler.

**What breaks:** The JSON schema for `days` specifies `minimum: 1` and `maximum: 90`. But some MCP host implementations don't enforce schema constraints before calling your handler. The model can also hallucinate out-of-bounds values. If you treat the schema as your only bounds check and it isn't enforced, you can end up with `days=9999` hitting your database and returning every order in history.

**The fix:** Check bounds in the handler, not just in the schema. The schema is documentation for the model. The handler is where your system enforces the contract.

---

## Failure Scenario 10 — Assuming the schema enforces enum constraints

**Where:** `_update_order_status()` handler.

**What breaks:** Same class of problem as Scenario 9, but for enum values. Your schema lists five valid statuses. Some hosts won't validate that the model's response matches the enum before calling your handler. If you skip the enum check in the handler and pass an arbitrary string to your database's status field, you'll corrupt data silently.

**The fix:** Re-validate enums in the handler. It's a two-line check. The error message should list the valid options so the model can self-correct on the next attempt.

---

## Failure Scenario 11 — No startup health check

**Where:** `main()` function.

**What breaks:** If your server starts successfully but its dependencies (database, external APIs, required environment variables) are unavailable, every tool call will fail with an internal error. The model gets a stream of failures and has no way to know whether this is a transient issue, a configuration problem, or a bug. The server looks healthy from the outside (it started, it's accepting connections) but is broken at the operational level.

**The fix:** Check your dependencies before accepting connections. If the database is unreachable, raise at startup. If a required environment variable is missing, raise at startup. A server that fails loudly at startup is infinitely easier to debug than one that fails silently after deployment.

---

## Summary

Most of these failures share a common root: assuming that the happy path is the only path, and that the model will always behave as documented. It won't. Models hallucinate arguments. Hosts skip schema enforcement. Dependencies go down mid-task. Servers drift out of sync with their own tool registries.

The fix for all of them is the same posture: treat your MCP server like any other networked service. Validate inputs. Surface errors explicitly. Check dependencies at startup. Log everything. The protocol guarantees a standard interface — it doesn't guarantee correct behaviour on either side of it.
