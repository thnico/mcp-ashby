# /// script
# dependencies = [
#   "mcp",
#   "requests",
#   "python-dotenv"
# ]
# ///
import asyncio
import base64
import json
from typing import Any, Optional
import os
from dotenv import load_dotenv
import requests

import mcp.types as types
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
import mcp.server.stdio


class AshbyClient:
    """Handles Ashby API communication."""

    def __init__(self):
        self.api_key: Optional[str] = None
        self.base_url = "https://api.ashbyhq.com"
        self.headers = {}

    def connect(self) -> bool:
        try:
            self.api_key = os.getenv("ASHBY_API_KEY")
            if not self.api_key:
                raise ValueError("ASHBY_API_KEY environment variable not set")
            encoded = base64.b64encode(f"{self.api_key}:".encode()).decode()
            self.headers = {
                "Authorization": f"Basic {encoded}",
                "Content-Type": "application/json",
            }
            return True
        except Exception as e:
            print(f"Ashby connection failed: {str(e)}")
            return False

    def post(self, endpoint: str, data: Optional[dict] = None) -> dict:
        if not self.api_key:
            raise ValueError("Ashby connection not established")
        url = f"{self.base_url}{endpoint}"
        response = requests.post(url, headers=self.headers, json=data or {})
        response.raise_for_status()
        return response.json()

    def pick(self, source: dict, *keys: str) -> dict:
        """Return a dict with only the listed keys that are present in source."""
        return {k: source[k] for k in keys if k in source}


# ---------------------------------------------------------------------------
# Server setup
# ---------------------------------------------------------------------------

server = Server("ashby-mcp")
load_dotenv()
ashby_client = AshbyClient()
if not ashby_client.connect():
    print("Failed to initialize Ashby connection")


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:

    def tool(name, description, properties, required=None):
        return types.Tool(
            name=name,
            description=description,
            inputSchema={
                "type": "object",
                "properties": properties,
                **({"required": required} if required else {}),
            },
        )

    return [

        # ── Candidates ──────────────────────────────────────────────────────

        tool("create_candidate",
             "Create a new candidate in Ashby.",
             {
                 "name":        {"type": "string", "description": "Full name"},
                 "email":       {"type": "string", "description": "Email address"},
                 "phoneNumber": {"type": "string", "description": "Phone number (optional)"},
                 "websiteLinks":{"type": "array", "items": {"type": "string"},
                                 "description": "List of website/portfolio URLs (optional)"},
             },
             required=["name", "email"]),

        tool("update_candidate",
             "Update an existing candidate. Only supplied fields are changed.",
             {
                 "candidateId": {"type": "string", "description": "Candidate UUID"},
                 "name":        {"type": "string", "description": "New full name"},
                 "email":       {"type": "string", "description": "New email address"},
                 "phoneNumber": {"type": "string", "description": "New phone number"},
                 "websiteLinks":{"type": "array", "items": {"type": "string"},
                                 "description": "New list of website URLs"},
             },
             required=["candidateId"]),

        tool("search_candidates",
             "Search for candidates by email and/or name.",
             {
                 "email": {"type": "string", "description": "Candidate email"},
                 "name":  {"type": "string", "description": "Candidate name"},
             }),

        tool("list_candidates",
             "List all candidates with optional pagination.",
             {
                 "cursor":   {"type": "string",  "description": "Pagination cursor"},
                 "pageSize": {"type": "integer", "description": "Results per page (default 100)"},
             }),

        tool("anonymize_candidate",
             "Permanently and irreversibly anonymise a candidate (GDPR). Cannot be undone.",
             {
                 "candidateId": {"type": "string", "description": "Candidate UUID"},
             },
             required=["candidateId"]),

        tool("add_candidate_tag",
             "Add a tag to a candidate. Call list_candidate_tags to find tag IDs.",
             {
                 "candidateId": {"type": "string", "description": "Candidate UUID"},
                 "tagId":       {"type": "string", "description": "Tag UUID"},
             },
             required=["candidateId", "tagId"]),

        tool("remove_candidate_tag",
             "Remove a tag from a candidate.",
             {
                 "candidateId": {"type": "string", "description": "Candidate UUID"},
                 "tagId":       {"type": "string", "description": "Tag UUID"},
             },
             required=["candidateId", "tagId"]),

        # ── Applications ─────────────────────────────────────────────────────

        tool("create_application",
             "Source/consider a candidate for a job. "
             "Call list_sources to find valid sourceId values.",
             {
                 "candidateId": {"type": "string", "description": "Candidate UUID"},
                 "jobId":       {"type": "string", "description": "Job UUID"},
                 "sourceId":    {"type": "string", "description": "Source UUID (optional, from list_sources)"},
                 "creditedToUserId": {"type": "string",
                                     "description": "User UUID to credit the sourcing to (optional)"},
             },
             required=["candidateId", "jobId"]),

        tool("update_application",
             "Update fields on an existing application.",
             {
                 "applicationId": {"type": "string", "description": "Application UUID"},
                 "sourceId":      {"type": "string", "description": "New source UUID (optional)"},
                 "creditedToUserId": {"type": "string", "description": "New credited user UUID (optional)"},
             },
             required=["applicationId"]),

        tool("list_applications",
             "List all applications, optionally filtered.",
             {
                 "cursor":   {"type": "string",  "description": "Pagination cursor"},
                 "pageSize": {"type": "integer", "description": "Results per page (default 100)"},
             }),

        tool("change_application_stage",
             "Move an application to a different pipeline stage. "
             "Call list_interview_plans to browse stages.",
             {
                 "applicationId":    {"type": "string", "description": "Application UUID"},
                 "interviewStageId": {"type": "string", "description": "Target stage UUID"},
             },
             required=["applicationId", "interviewStageId"]),

        tool("transfer_application",
             "Transfer an application to a different job.",
             {
                 "applicationId": {"type": "string", "description": "Application UUID"},
                 "jobId":         {"type": "string", "description": "Target job UUID"},
             },
             required=["applicationId", "jobId"]),

        tool("submit_application_feedback",
             "Submit feedback (scorecard) for an application.",
             {
                 "applicationId":      {"type": "string", "description": "Application UUID"},
                 "interviewStageId":   {"type": "string", "description": "Stage UUID the feedback is for"},
                 "feedbackFormValues": {
                     "type": "array",
                     "description": "List of {field, value} pairs",
                     "items": {"type": "object"},
                 },
             },
             required=["applicationId", "interviewStageId", "feedbackFormValues"]),

        # ── Jobs ─────────────────────────────────────────────────────────────

        tool("list_departments",
             "List all departments/teams. Use returned IDs for create_job / update_job teamId.",
             {}),

        tool("create_department",
             "Create a new department.",
             {
                 "name":     {"type": "string", "description": "Department name"},
                 "parentId": {"type": "string", "description": "Parent department UUID (optional)"},
             },
             required=["name"]),

        tool("update_department",
             "Update an existing department.",
             {
                 "departmentId": {"type": "string", "description": "Department UUID"},
                 "name":         {"type": "string", "description": "New name"},
             },
             required=["departmentId"]),

        tool("list_locations",
             "List all locations. Use returned IDs for create_job / update_job locationId.",
             {}),

        tool("create_location",
             "Create a new location.",
             {
                 "name":          {"type": "string", "description": "Location name"},
                 "isRemote":      {"type": "boolean", "description": "Whether this is a remote location"},
                 "address":       {"type": "object",  "description": "Address object (optional)"},
             },
             required=["name"]),

        tool("list_jobs",
             "List all jobs in the organisation.",
             {
                 "cursor":   {"type": "string",  "description": "Pagination cursor"},
                 "pageSize": {"type": "integer", "description": "Results per page"},
             }),

        tool("create_job",
             "Create a new job. "
             "Call list_departments and list_locations first to get teamId / locationId UUIDs.",
             {
                 "title":                  {"type": "string", "description": "Job title"},
                 "teamId":                 {"type": "string", "description": "Department UUID (from list_departments)"},
                 "locationId":             {"type": "string", "description": "Location UUID (from list_locations)"},
                 "defaultInterviewPlanId": {"type": "string", "description": "Interview plan UUID (optional)"},
                 "jobTemplateId":          {"type": "string", "description": "Active job template UUID (optional)"},
                 "brandId":                {"type": "string", "description": "Brand UUID (optional)"},
             },
             required=["title", "teamId", "locationId"]),

        tool("update_job",
             "Update an existing job. Only supplied fields are changed. "
             "Use list_departments / list_locations to resolve IDs.",
             {
                 "jobId":                  {"type": "string", "description": "Job UUID"},
                 "title":                  {"type": "string", "description": "New title"},
                 "teamId":                 {"type": "string", "description": "New department UUID"},
                 "locationId":             {"type": "string", "description": "New location UUID"},
                 "defaultInterviewPlanId": {"type": "string", "description": "New interview plan UUID"},
             },
             required=["jobId"]),

        tool("search_jobs",
             "Search for jobs by title.",
             {
                 "title":           {"type": "string",  "description": "Title to search for"},
                 "includeUnlisted": {"type": "boolean", "description": "Include unlisted jobs"},
             }),

        # ── Job Postings ──────────────────────────────────────────────────────

        tool("list_job_postings",
             "List all published job postings (public-facing, distinct from internal jobs).",
             {
                 "cursor":            {"type": "string",  "description": "Pagination cursor"},
                 "pageSize":          {"type": "integer", "description": "Results per page"},
                 "includeUnpublished":{"type": "boolean", "description": "Include unpublished postings"},
             }),

        tool("update_job_posting",
             "Update a job posting (e.g. description, title shown externally).",
             {
                 "jobPostingId": {"type": "string", "description": "Job posting UUID"},
                 "title":        {"type": "string", "description": "External posting title (optional)"},
                 "descriptionHtml": {"type": "string", "description": "HTML job description (optional)"},
                 "isListed":     {"type": "boolean", "description": "Whether the posting is publicly listed"},
             },
             required=["jobPostingId"]),

        # ── Interview Schedules ───────────────────────────────────────────────

        tool("list_interview_plans",
             "List all published interview plans (stages and structure for jobs).",
             {
                 "cursor":   {"type": "string",  "description": "Pagination cursor"},
                 "pageSize": {"type": "integer", "description": "Results per page"},
             }),

        tool("list_interviews",
             "List all interviews across the organisation.",
             {
                 "cursor":   {"type": "string",  "description": "Pagination cursor"},
                 "pageSize": {"type": "integer", "description": "Results per page"},
             }),

        tool("create_interview_schedule",
             "Schedule an interview for an application. "
             "Call list_interview_plans to find valid interviewPlanId / stage IDs.",
             {
                 "applicationId":   {"type": "string", "description": "Application UUID"},
                 "interviewPlanId": {"type": "string", "description": "Interview plan UUID"},
                 "interviewStageId":{"type": "string", "description": "Stage UUID within the plan"},
                 "interviewerUserIds": {
                     "type": "array", "items": {"type": "string"},
                     "description": "List of interviewer user UUIDs (from list_users)",
                 },
                 "startTime":  {"type": "string",  "description": "ISO 8601 start time"},
                 "endTime":    {"type": "string",  "description": "ISO 8601 end time"},
                 "location":   {"type": "string",  "description": "Meeting location or URL (optional)"},
             },
             required=["applicationId", "interviewPlanId", "interviewStageId",
                       "interviewerUserIds", "startTime", "endTime"]),

        tool("update_interview_schedule",
             "Add, cancel, or update interview events on an existing schedule.",
             {
                 "interviewScheduleId": {"type": "string", "description": "Interview schedule UUID"},
                 "interviewEvents": {
                     "type": "array",
                     "description": "Updated list of interview events",
                     "items": {"type": "object"},
                 },
             },
             required=["interviewScheduleId", "interviewEvents"]),

        tool("list_interview_schedules",
             "List all interview schedules in the organisation.",
             {
                 "cursor":   {"type": "string",  "description": "Pagination cursor"},
                 "pageSize": {"type": "integer", "description": "Results per page"},
             }),

        # ── Offers ────────────────────────────────────────────────────────────

        tool("create_offer",
             "Create a new offer for an application.",
             {
                 "applicationId": {"type": "string", "description": "Application UUID"},
             },
             required=["applicationId"]),

        tool("update_offer",
             "Update an existing offer.",
             {
                 "offerId":    {"type": "string", "description": "Offer UUID"},
                 "offerValues":{"type": "array",  "description": "List of {field, value} pairs",
                                "items": {"type": "object"}},
             },
             required=["offerId"]),

        tool("list_offers",
             "List all offers with their latest version.",
             {
                 "cursor":   {"type": "string",  "description": "Pagination cursor"},
                 "pageSize": {"type": "integer", "description": "Results per page"},
             }),

        tool("start_offer",
             "Start an offer version instance so it can be filled out before submitting.",
             {
                 "offerId": {"type": "string", "description": "Offer UUID"},
             },
             required=["offerId"]),

        # ── Users ─────────────────────────────────────────────────────────────

        tool("list_users",
             "List all Ashby users. Useful for finding user IDs for hiring team assignments.",
             {
                 "cursor":   {"type": "string",  "description": "Pagination cursor"},
                 "pageSize": {"type": "integer", "description": "Results per page"},
             }),

        tool("search_users",
             "Search for an Ashby user by email address.",
             {
                 "email": {"type": "string", "description": "User email address"},
             },
             required=["email"]),

        # ── Reference data ────────────────────────────────────────────────────

        tool("list_sources",
             "List all candidate sources. Use returned IDs for create_application sourceId.",
             {}),

        tool("list_archive_reasons",
             "List all archive/rejection reasons. Needed when archiving applications.",
             {}),

        tool("list_custom_fields",
             "List all custom fields defined in the organisation.",
             {}),

        tool("list_candidate_tags",
             "List all candidate tags. Use returned IDs for add_candidate_tag / remove_candidate_tag.",
             {}),

        tool("create_candidate_tag",
             "Create a new candidate tag.",
             {
                 "title": {"type": "string", "description": "Tag label"},
             },
             required=["title"]),

        # ── Referrals ─────────────────────────────────────────────────────────

        tool("create_referral",
             "Create a referral for a candidate.",
             {
                 "candidateId":   {"type": "string", "description": "Candidate UUID"},
                 "jobId":         {"type": "string", "description": "Job UUID"},
                 "referredByUserId": {"type": "string", "description": "Referring user UUID"},
             },
             required=["candidateId", "jobId", "referredByUserId"]),

        # ── Survey submissions ────────────────────────────────────────────────

        tool("list_survey_submissions",
             "List survey submissions. surveyType is required: CandidateExperience or Questionnaire.",
             {
                 "surveyType": {"type": "string",
                                "description": "Required. One of: CandidateExperience, Questionnaire"},
                 "cursor":     {"type": "string",  "description": "Pagination cursor"},
                 "pageSize":   {"type": "integer", "description": "Results per page"},
             },
             required=["surveyType"]),

        # ── Webhooks ──────────────────────────────────────────────────────────

        tool("create_webhook",
             "Create a webhook subscription for Ashby events.",
             {
                 "webhookType": {"type": "string",
                                 "description": "Event type to subscribe to (e.g. candidateCreated)"},
                 "url":         {"type": "string", "description": "Endpoint URL to receive events"},
                 "secretToken": {"type": "string", "description": "Secret for verifying payloads (optional)"},
             },
             required=["webhookType", "url"]),

        tool("update_webhook",
             "Update an existing webhook.",
             {
                 "webhookId":   {"type": "string", "description": "Webhook UUID"},
                 "url":         {"type": "string", "description": "New endpoint URL (optional)"},
                 "secretToken": {"type": "string", "description": "New secret token (optional)"},
                 "enabled":     {"type": "boolean", "description": "Enable or disable the webhook"},
             },
             required=["webhookId"]),

        tool("delete_webhook",
             "Delete a webhook subscription.",
             {
                 "webhookId": {"type": "string", "description": "Webhook UUID"},
             },
             required=["webhookId"]),
    ]


# ---------------------------------------------------------------------------
# Tool handlers
# ---------------------------------------------------------------------------

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict[str, Any]) -> list[types.TextContent]:
    """Route tool calls to the appropriate Ashby API endpoint."""

    def ok(label: str, data: dict) -> list[types.TextContent]:
        return [types.TextContent(type="text", text=f"{label}: {json.dumps(data, indent=2)}")]

    try:
        # ── Candidates ────────────────────────────────────────────────────────

        if name == "create_candidate":
            payload = ashby_client.pick(arguments, "name", "email", "phoneNumber", "websiteLinks")
            return ok("Created candidate", ashby_client.post("/candidate.create", payload))

        elif name == "update_candidate":
            payload = {"candidateId": arguments["candidateId"]}
            payload.update(ashby_client.pick(arguments, "name", "email", "phoneNumber", "websiteLinks"))
            return ok("Updated candidate", ashby_client.post("/candidate.update", payload))

        elif name == "search_candidates":
            return ok("Candidates", ashby_client.post("/candidate.search", arguments))

        elif name == "list_candidates":
            return ok("Candidates", ashby_client.post("/candidate.list", arguments))

        elif name == "anonymize_candidate":
            return ok("Anonymized", ashby_client.post("/candidate.anonymize",
                                                       {"candidateId": arguments["candidateId"]}))

        elif name == "add_candidate_tag":
            return ok("Tag added", ashby_client.post("/candidate.addTag",
                                                      ashby_client.pick(arguments, "candidateId", "tagId")))

        elif name == "remove_candidate_tag":
            return ok("Tag removed", ashby_client.post("/candidate.removeTag",
                                                        ashby_client.pick(arguments, "candidateId", "tagId")))

        # ── Applications ──────────────────────────────────────────────────────

        elif name == "create_application":
            payload = ashby_client.pick(arguments, "candidateId", "jobId", "sourceId", "creditedToUserId")
            return ok("Created application", ashby_client.post("/application.create", payload))

        elif name == "update_application":
            payload = {"applicationId": arguments["applicationId"]}
            payload.update(ashby_client.pick(arguments, "sourceId", "creditedToUserId"))
            return ok("Updated application", ashby_client.post("/application.update", payload))

        elif name == "list_applications":
            return ok("Applications", ashby_client.post("/application.list", arguments))

        elif name == "change_application_stage":
            return ok("Stage changed", ashby_client.post("/application.changeStage",
                      ashby_client.pick(arguments, "applicationId", "interviewStageId")))

        elif name == "transfer_application":
            return ok("Application transferred", ashby_client.post("/application.transfer",
                      ashby_client.pick(arguments, "applicationId", "jobId")))

        elif name == "submit_application_feedback":
            return ok("Feedback submitted", ashby_client.post("/applicationFeedback.submit", arguments))

        # ── Jobs ──────────────────────────────────────────────────────────────

        elif name == "list_departments":
            return ok("Departments", ashby_client.post("/department.list"))

        elif name == "create_department":
            return ok("Created department", ashby_client.post("/department.create",
                      ashby_client.pick(arguments, "name", "parentId")))

        elif name == "update_department":
            payload = {"departmentId": arguments["departmentId"]}
            payload.update(ashby_client.pick(arguments, "name"))
            return ok("Updated department", ashby_client.post("/department.update", payload))

        elif name == "list_locations":
            return ok("Locations", ashby_client.post("/location.list"))

        elif name == "create_location":
            return ok("Created location", ashby_client.post("/location.create",
                      ashby_client.pick(arguments, "name", "isRemote", "address")))

        elif name == "list_jobs":
            return ok("Jobs", ashby_client.post("/job.list", arguments))

        elif name == "create_job":
            payload = ashby_client.pick(arguments, "title", "teamId", "locationId",
                                        "defaultInterviewPlanId", "jobTemplateId", "brandId")
            return ok("Created job", ashby_client.post("/job.create", payload))

        elif name == "update_job":
            payload = {"jobId": arguments["jobId"]}
            payload.update(ashby_client.pick(arguments, "title", "teamId", "locationId",
                                             "defaultInterviewPlanId"))
            return ok("Updated job", ashby_client.post("/job.update", payload))

        elif name == "search_jobs":
            return ok("Jobs", ashby_client.post("/job.search", arguments))

        # ── Job Postings ──────────────────────────────────────────────────────

        elif name == "list_job_postings":
            return ok("Job postings", ashby_client.post("/jobPosting.list", arguments))

        elif name == "update_job_posting":
            payload = {"jobPostingId": arguments["jobPostingId"]}
            payload.update(ashby_client.pick(arguments, "title", "descriptionHtml", "isListed"))
            return ok("Updated job posting", ashby_client.post("/jobPosting.update", payload))

        # ── Interview Schedules ───────────────────────────────────────────────

        elif name == "list_interview_plans":
            return ok("Interview plans", ashby_client.post("/interviewPlan.list", arguments))

        elif name == "list_interviews":
            return ok("Interviews", ashby_client.post("/interview.list", arguments))

        elif name == "create_interview_schedule":
            return ok("Created schedule", ashby_client.post("/interviewSchedule.create", arguments))

        elif name == "update_interview_schedule":
            return ok("Updated schedule", ashby_client.post("/interviewSchedule.update", arguments))

        elif name == "list_interview_schedules":
            return ok("Interview schedules", ashby_client.post("/interviewSchedule.list", arguments))

        # ── Offers ────────────────────────────────────────────────────────────

        elif name == "create_offer":
            return ok("Created offer", ashby_client.post("/offer.create",
                      {"applicationId": arguments["applicationId"]}))

        elif name == "update_offer":
            return ok("Updated offer", ashby_client.post("/offer.update",
                      ashby_client.pick(arguments, "offerId", "offerValues")))

        elif name == "list_offers":
            return ok("Offers", ashby_client.post("/offer.list", arguments))

        elif name == "start_offer":
            return ok("Offer started", ashby_client.post("/offer.start",
                      {"offerId": arguments["offerId"]}))

        # ── Users ─────────────────────────────────────────────────────────────

        elif name == "list_users":
            return ok("Users", ashby_client.post("/user.list", arguments))

        elif name == "search_users":
            return ok("Users", ashby_client.post("/user.search", {"email": arguments["email"]}))

        # ── Reference data ────────────────────────────────────────────────────

        elif name == "list_sources":
            return ok("Sources", ashby_client.post("/source.list"))

        elif name == "list_archive_reasons":
            return ok("Archive reasons", ashby_client.post("/archiveReason.list"))

        elif name == "list_custom_fields":
            return ok("Custom fields", ashby_client.post("/customField.list"))

        elif name == "list_candidate_tags":
            return ok("Candidate tags", ashby_client.post("/candidateTag.list"))

        elif name == "create_candidate_tag":
            return ok("Created tag", ashby_client.post("/candidateTag.create",
                      {"title": arguments["title"]}))

        # ── Referrals ─────────────────────────────────────────────────────────

        elif name == "create_referral":
            return ok("Created referral", ashby_client.post("/referral.create",
                      ashby_client.pick(arguments, "candidateId", "jobId", "referredByUserId")))

        # ── Survey submissions ────────────────────────────────────────────────

        elif name == "list_survey_submissions":
            return ok("Survey submissions", ashby_client.post("/surveySubmission.list", arguments))

        # ── Webhooks ──────────────────────────────────────────────────────────

        elif name == "create_webhook":
            return ok("Created webhook", ashby_client.post("/webhook.create",
                      ashby_client.pick(arguments, "webhookType", "url", "secretToken")))

        elif name == "update_webhook":
            payload = {"webhookId": arguments["webhookId"]}
            payload.update(ashby_client.pick(arguments, "url", "secretToken", "enabled"))
            return ok("Updated webhook", ashby_client.post("/webhook.update", payload))

        elif name == "delete_webhook":
            return ok("Deleted webhook", ashby_client.post("/webhook.delete",
                      {"webhookId": arguments["webhookId"]}))

        else:
            raise ValueError(f"Unknown tool: {name}")

    except requests.HTTPError as e:
        body = getattr(e.response, "text", "")
        return [types.TextContent(
            type="text",
            text=f"Ashby API error ({e.response.status_code}) calling {name}: {body}",
        )]
    except Exception as e:
        return [types.TextContent(type="text", text=f"Error in {name}: {str(e)}")]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def run():
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )

if __name__ == "__main__":
    asyncio.run(run())
