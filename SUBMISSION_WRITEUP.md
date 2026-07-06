# AegisInbox: Submission Write-Up

## 📝 Project Details

* **Project Title:** AegisInbox: Multi-Agent Personal Assistant & Inbox Concierge
* **Subtitle:** An intelligent email and logistics concierge built with ADK and MCP to securely automate scheduling, draft replies, and track expenses.
* **Submission Track:** Concierge Agents

---

## 1. Problem Statement

Every day, individuals experience cognitive overload managing unstructured personal administrative tasks buried within their inboxes—ranging from time-sensitive meeting requests and flight changes to hidden subscription renewals and invoices. Existing email automation relies on rigid, keyword-based filters that fail to comprehend context, handle multi-turn updates, or connect securely to productivity tools.

AegisInbox addresses this by serving as an intelligent, autonomous, and secure digital concierge. It minimizes cognitive overload by:
1. Automatically triaging incoming notifications.
2. Routing tasks to specialized domain agents (email reply drafting, calendar scheduling, or financial receipt parsing).
3. Utilizing a local MCP server to securely fetch context and execute actions.
4. Requiring explicit Human-In-The-Loop approval via the ADK review system before executing any database write operations.
5. Providing a gatekeeping security layer that checks for prompt injections, scrubs PII, and blocks credential theft vectors.

---

## 2. Architecture Diagram

```
                  ┌──────────────────┐
                  │      START       │
                  └────────┬─────────┘
                           │
             ┌─────────────▼─────────────┐
             │    security_checkpoint    │
             └─────────────┬─────────────┘
                           │ (Clean)
                           ▼
                 ┌───────────────────┐
                 │   triage_agent    │
                 └─┬───────┬───────┬─┘
                   │       │       │
      ┌────────────┘       │       └────────────┐
      │ (Email Reply)      │ (Schedule)         │ (Expense Receipt)
      ▼                    ▼                    ▼
┌────────────┐       ┌────────────┐       ┌────────────┐
│draft_agent │       │agenda_agent│       │audit_agent │
└─────┬──────┘       └─────┬──────┘       └─────┬──────┘
      │                    │                    │
      └────────────┬───────┴────────────────────┘
                   │
                   ▼
           ┌───────────────┐
           │ human_review  │
           └───────┬───────┘
                   │ (Approve/Reject)
                   ▼
           ┌───────────────┐
           │ final_output  │
           └───────────────┘
```

---

## 3. How It Works

### Flow Walkthrough
1. **Security Scan:** Payload enters the gateway and gets evaluated by the `security_checkpoint` node.
2. **Triage:** If the payload passes safety audits, the `triage_agent` uses its tools to delegate the query to the correct sub-agent.
3. **Execution & Tools:**
   * **`draft_agent`** calls the `read_email_context` MCP tool to retrieve conversation logs and draft replies.
   * **`agenda_agent`** calls the `check_calendar_conflicts` MCP tool to check schedules and draft event details.
   * **`audit_agent`** processes receipts and runs the `save_expense_to_ledger` MCP tool to register transactions.
4. **Human Review:** The workflow yields a `RequestInput` approval card, letting the user verify the proposed action.
5. **Final Output:** Once approved, the ledger/calendar action is completed, and a summary is returned.

### Safety Checkpoint Implementation
* **PII Redaction:** A regex filter automatically scrubs email addresses and phone numbers.
* **Prompt Injection Defense:** Strict keyword blocking checks for instructions override phrases.
* **Domain Security Rules:** Sensitive requests containing keywords like `wire transfer`, `social security number`, `password`, or `bank credentials` are strictly blocked.
* **Audit Logging:** Every validation step records a JSON log of type `INPUT_VALIDATION`, `PROMPT_INJECTION`, or `DOMAIN_SECURITY_VIOLATION` with the appropriate severity level (`INFO`, `WARNING`, `CRITICAL`).

### Model Context Protocol (MCP) Server
The stdio MCP server (`app/mcp_server.py`) is written using `FastMCP` and runs natively inside the project's Python virtual environment. It provides direct, sandboxed access to:
* Calendar scheduler database
* Email context retrieval engine
* Expense audit ledger

---

## 4. Local Dev & Testing Setup

### Setup Instructions
1. Clone the project and install the dependencies:
   ```bash
   uv sync
   ```
2. Configure your environment variables in `.env`:
   ```env
   GOOGLE_API_KEY="your-gemini-api-key"
   GEMINI_MODEL="gemini-2.5-flash"
   ```

### Execution Commands
* **Start Playground UI (Windows):**
  ```powershell
  uv run adk web app --host 127.0.0.1 --port 18081
  ```
* **Start Playground UI (macOS/Linux):**
  ```bash
  make playground
  ```
* **Run Tests:**
  ```bash
  make test
  ```
