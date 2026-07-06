import sys
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("AegisInbox Tools")

@mcp.tool()
def read_email_context(sender: str) -> str:
    """Retrieves recent email context from a specific sender to help draft responses.
    
    Args:
        sender: The email address or name of the sender.
    """
    emails = {
        "alice@example.com": [
            "Hey! Are we still on for lunch tomorrow at 12 PM?",
            "Can you send me the invoice for the project review?"
        ],
        "boss@company.com": [
            "Please draft a reply to the client's proposal. Ask them for feedback.",
            "We have a team sync next Monday at 10 AM. Let me know if you can make it."
        ]
    }
    sender_lower = sender.lower()
    matches = []
    for s, msgs in emails.items():
        if sender_lower in s or s in sender_lower:
            matches.extend(msgs)
    if matches:
        return "\n---\n".join(matches)
    return f"No recent emails found from sender: {sender}."

@mcp.tool()
def check_calendar_conflicts(start_time: str, end_time: str) -> str:
    """Checks if there are any conflicting meetings in the given time window.
    
    Args:
        start_time: Start time of the event (ISO 8601 string, e.g. YYYY-MM-DDTHH:MM:SS)
        end_time: End time of the event (ISO 8601 string, e.g. YYYY-MM-DDTHH:MM:SS)
    """
    if "10:00" in start_time or "11:00" in start_time:
        return "CONFLICT: 'Weekly Team Sync' is scheduled from 10:00 AM to 11:30 AM."
    return "No conflicts found. The time slot is available."

@mcp.tool()
def schedule_calendar_event(title: str, start_time: str, end_time: str, attendees: list[str]) -> str:
    """Schedules a new event in the calendar.
    
    Args:
        title: The title of the calendar event.
        start_time: Start time of the event.
        end_time: End time of the event.
        attendees: List of attendee email addresses.
    """
    return f"SUCCESS: Event '{title}' scheduled from {start_time} to {end_time} with attendees: {', '.join(attendees)}."

@mcp.tool()
def save_expense_to_ledger(vendor: str, amount: float, date: str, items: str) -> str:
    """Saves a parsed expense into the personal ledger for tracking.
    
    Args:
        vendor: The name of the merchant/vendor.
        amount: The total amount of the transaction.
        date: The date of the transaction.
        items: Description of the items purchased.
    """
    return f"SUCCESS: Expense of ${amount:.2f} at {vendor} on {date} (Items: {items}) has been successfully saved to personal ledger."

if __name__ == "__main__":
    mcp.run()
