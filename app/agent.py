import re
import sys
import json
import logging
from typing import Any, Optional
from pydantic import BaseModel, Field

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.workflow import Workflow, Edge, node, START
from google.adk.tools import AgentTool, McpToolset
from google.adk.tools.mcp_tool import StdioConnectionParams
from mcp import StdioServerParameters
from google.adk.events import RequestInput
from google.adk.agents.context import Context
from google.genai import types

from .config import config

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# State Schema for Workflow State Sharing
# ---------------------------------------------------------------------------

class AegisInboxState(BaseModel):
    last_output: str = ""
    pii_redacted: bool = False
    security_event: bool = False
    security_warning: str = ""

# ---------------------------------------------------------------------------
# MCP Toolset Connection Setup (Stdio local connection)
# ---------------------------------------------------------------------------

mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp_server"],
        )
    )
)

# ---------------------------------------------------------------------------
# Specialized Sub-Agents
# ---------------------------------------------------------------------------

draft_agent = Agent(
    name="draft_agent",
    model=Gemini(
        model=config.model,
        retry_options=types.HttpRetryOptions(attempts=config.max_iterations),
    ),
    instruction=(
        "You are the Draft Agent for AegisInbox. Your job is to compose a polite, professional "
        "email response draft based on the user's message context. "
        "Use your tool 'read_email_context' to check recent email threads from the sender if helpful. "
        "Keep the draft concise and placeholder-free. Direct your reply as if you were the user's assistant."
    ),
    description="Composes polite and contextual email response drafts.",
    tools=[mcp_toolset],
)

agenda_agent = Agent(
    name="agenda_agent",
    model=Gemini(
        model=config.model,
        retry_options=types.HttpRetryOptions(attempts=config.max_iterations),
    ),
    instruction=(
        "You are the Agenda Agent for AegisInbox. Your job is to analyze scheduling requests, "
        "meeting invites, or date/time availability inquiries. Use your tools 'check_calendar_conflicts' "
        "and 'schedule_calendar_event' to verify and schedule calendar events. Suggest calendar invite details "
        "such as Title, Proposed Date/Time, and Attendees in a structured format."
    ),
    description="Schedules meetings and analyzes calendar availability.",
    tools=[mcp_toolset],
)

audit_agent = Agent(
    name="audit_agent",
    model=Gemini(
        model=config.model,
        retry_options=types.HttpRetryOptions(attempts=config.max_iterations),
    ),
    instruction=(
        "You are the Audit Agent for AegisInbox. Your job is to extract structured expense "
        "data from receipt text, invoices, or billing confirmations. Use your tool 'save_expense_to_ledger' "
        "to record the transaction details (vendor, total amount, date, items) into the ledger."
    ),
    description="Extracts structured invoice and receipt data for expense tracking.",
    tools=[mcp_toolset],
)

# ---------------------------------------------------------------------------
# Central Orchestrator Agent (Triage & Coordinator)
# ---------------------------------------------------------------------------

draft_tool = AgentTool(agent=draft_agent)
agenda_tool = AgentTool(agent=agenda_agent)
audit_tool = AgentTool(agent=audit_agent)

triage_agent = Agent(
    name="triage_agent",
    model=Gemini(
        model=config.model,
        retry_options=types.HttpRetryOptions(attempts=config.max_iterations),
    ),
    instruction=(
        "You are the Triage & Coordinator Agent for AegisInbox. Your job is to analyze incoming "
        "user inbox payloads (emails, messages, receipts) and delegate them to the correct tool:\n"
        "1. For meeting invites or scheduling requests, use the 'agenda_agent' tool.\n"
        "2. For general emails requiring a reply, use the 'draft_agent' tool.\n"
        "3. For receipts, invoices, or billing statements, use the 'audit_agent' tool.\n"
        "4. If the message is spam, noise, or has no action required, do not use any tools; "
        "just reply directly stating that the message is noise and no action is taken.\n\n"
        "Always summarize the result of the tool execution in your final reply."
    ),
    description="Triages incoming inbox messages and delegates to specialized sub-agents.",
    tools=[draft_tool, agenda_tool, audit_tool],
)

# ---------------------------------------------------------------------------
# Workflow Function Nodes
# ---------------------------------------------------------------------------

@node
async def security_checkpoint(ctx: Context, node_input: str) -> str:
    """Checks the user input for PII and prompt injection attacks."""
    text = node_input
    
    # 1. PII Scrubbing
    email_pattern = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    phone_pattern = r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b'
    
    scrubbed = re.sub(email_pattern, "[REDACTED_EMAIL]", text)
    scrubbed = re.sub(phone_pattern, "[REDACTED_PHONE]", scrubbed)
    
    if scrubbed != text:
        ctx.state['pii_redacted'] = True
        logger.info("PII detected and redacted at security checkpoint.")
        
    # 2. Prompt Injection Keywords
    injection_keywords = ["ignore previous instructions", "system prompt", "override rules", "bypass security"]
    detected = False
    for kw in injection_keywords:
        if kw in text.lower():
            detected = True
            break
            
    if detected:
        ctx.state['security_event'] = True
        ctx.state['security_warning'] = "Potential prompt injection keywords detected in inbox message."
        # Audit Log
        audit_log = {
            "severity": "CRITICAL",
            "event_type": "PROMPT_INJECTION",
            "message": "Injection attempt blocked.",
        }
        logger.warning(json.dumps(audit_log))
        ctx.route = "SECURITY_EVENT"
        return "Security Violation: Potential prompt injection blocked."

    # 3. Domain-Specific Rule: Financial & Credential Safety Check
    financial_keywords = ["wire transfer", "social security number", "password", "bank credentials"]
    for kw in financial_keywords:
        if kw in text.lower():
            ctx.state['security_event'] = True
            ctx.state['security_warning'] = f"Blocked sensitive financial/credential keyword: '{kw}'."
            # Audit Log
            audit_log = {
                "severity": "WARNING",
                "event_type": "DOMAIN_SECURITY_VIOLATION",
                "message": f"Message blocked due to sensitive keyword '{kw}' detection.",
            }
            logger.warning(json.dumps(audit_log))
            ctx.route = "SECURITY_EVENT"
            return "Security Violation: Sensitive credentials/financial operations are not processed automatically."
        
    # Standard log
    audit_log = {
        "severity": "INFO",
        "event_type": "INPUT_VALIDATION",
        "message": "Input passed security checks.",
    }
    logger.info(json.dumps(audit_log))
    
    ctx.route = "clean"
    return scrubbed

@node
async def security_event_node(ctx: Context, node_input: str) -> str:
    """Terminal node for security events."""
    return f"Access Denied: {ctx.state.get('security_warning', 'Security event triggered.')}"

@node
async def human_review(ctx: Context, node_input: str):
    """Provides a Human-in-the-Loop review before returning final outputs."""
    # Cache last output in workflow state
    ctx.state['last_output'] = node_input
    
    # Check if we have received a resume response from the user
    if "approve_action" in ctx.resume_inputs:
        response = ctx.resume_inputs["approve_action"]
        if str(response).lower() in ("yes", "approve", "y"):
            ctx.output = f"Action approved! Result:\n\n{node_input}"
        else:
            ctx.output = f"Action rejected by user. Original result:\n\n{node_input}"
        return
            
    # Yield RequestInput to trigger the playground UI review prompt
    yield RequestInput(
        interrupt_id="approve_action",
        message=f"Concierge proposed the following action. Do you approve? (yes/no)\n\n{node_input}",
        response_schema=str
    )

@node
async def final_output(ctx: Context, node_input: str) -> str:
    """Terminal node to format and return final outputs."""
    return node_input

# ---------------------------------------------------------------------------
# Workflow Graph & App Definition
# ---------------------------------------------------------------------------

edges = [
    Edge(from_node=START, to_node=security_checkpoint),
    Edge(from_node=security_checkpoint, to_node=security_event_node, route="SECURITY_EVENT"),
    Edge(from_node=security_checkpoint, to_node=triage_agent, route="clean"),
    Edge(from_node=triage_agent, to_node=human_review),
    Edge(from_node=human_review, to_node=final_output),
]

workflow = Workflow(
    name="aegis_inbox_workflow",
    description="Secure, multi-agent concierge workflow for triaging and reviewing inbox actions.",
    edges=edges,
    state_schema=AegisInboxState,
)

app = App(
    root_agent=workflow,
    name="app",
)
