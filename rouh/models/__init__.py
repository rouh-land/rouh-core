"""Every table Rouh keeps, as Django models, in PostgreSQL.

Until 23 September 2026 these were SQLite tables each store made for itself
with `CREATE TABLE IF NOT EXISTS` and grew with `ALTER TABLE` when it found a
column missing. They are one schema now, made and changed by Django's
migrations (`rouh/migrations/`), and every table keeps the name it had, so the
history each store tells about its own tables still reads true.

The stores themselves - `memory.py`, `objects.py`, `crew.py` and the rest -
still own what their rows mean. These files only say what the rows are.
"""
from .agents import (AgentInstruction, AgentInstructionChange, AgentInstructionGroup,
                     AgentInstructionIssue)
from .accounts import (DEFAULT_ORG_ID, DEFAULT_ORG_NAME, Handover, Organisation,
                       SignInFailure, User)
from .evolution import EvolutionSetting, GeneMutation, GeneQuestion, MutationsGene, MutationsGeneEvent
from .incubator import IncubatorEvent, IncubatorIdea
from .watchlist import WatchAway, WatchEntry, WatchItem, WatchList, WatchMark
from .changes import FeedbackOutbox, RouhChange
from .trials import Trial, TrialCounter, TrialJob, TrialNote, TrialRequest, TrialProblem, TrialProblemNumber, TrialSighting, TrialStep, TrialTeam, TrialTester, TrialWave
from .builtforyou import BuiltMonth
from .genelog import (GeneEval, GeneLogCommit, GeneLogEvent, GeneLogGene, GeneMark, GeneUseDaily,
                      PoolMembership)
from .birth import RouhBirth, RouhNickname
from .guestwork import GuestRequest
from .link import LinkGrant, LinkInvite, LinkLog, LinkMessage, LinkOp, LinkPeer, LinkSelf, LinkSpace
from .files import File, FileOwner, FileVersion
from .signin import Passkey, SignInEmail, SignInLink
from .prompt_parts import PromptPart
from .llmlog import LLMCallMakeup, LLMPiece, LLMRequest, TurnTiers
from .memory import (AppState, ChatFolder, Event, Fact, LegacySession, OpenTurn,
                     RecallTimeline, RouteTimeline, ScreenCard, Spend, SuggestedReply, ToolLine, TranscriptMessage,
                     TurnRecord)
from .objects import (Artifact, ArtifactVersion, Chat, ChatFork, ChatMessage, ChatSummary, ContentFile,
                      Link, ObjectRow, Project, Run, SubtaskNote, Task, TaskAnswer, TaskChange,
                      TaskToken, TelegramFork,
                      TelegramReply, UploadedFile)
from .crew import Crewmate, WorkerNote, JobRequest, RunWords, CrewEvent, CrewTreeEvent
from .feedback import Feedback, FeatureRequest, FeedbackBoard, FeedbackFile
from .models_choice import ModelDefaults, ModelProviderKey, ModelVote, ModelDouble, ModelOutcome
from .google import GoogleClient, GoogleConnection, GoogleOAuthState
from .telegram import TelegramAccount
from .apple import AppleConnection
from .mailboxes import GmailPush, MailAlert, MailAlertSeen, ReadMailbox, GhostMark, DraftEdit
from .pages import (PublicPage, PageGuest, RequesterShare, PageComment, PageCommentMessage,
                    PageHighlight, PageDefinition, PageSourceCheck, PageRead, PageState,
                    PageSharedList, ShareEnd, PageOption, PagePlace)
from .askai import AskThread, AskMessage, AskEdit
from .settings import UserSetting, NavTap
from .browser import BrowserLogins
from .reminders import Reminder
from .brief import MorningBrief, BirthdayLink
from .heartbeat import (HeartbeatState, HeartbeatBeat, HeartbeatSubject, HeartbeatApproval,
                        LongWork, LongWorkLedger)
from .payments import PaymentSettings, BillingEntity, PaymentCard, CardCharge, StripeLink
from .shipping import ShippingOption, ShippingSituation
from .cloudflare import CloudflareZone
from .signups import SignupGrant
from .services import PaidService
from .nightly import NightlyFeatureNight, NightlyFeatureService, NightlyRefactorNight
from .switches import FeatureSwitch
from .genes_shared import GeneRegistry, SharedGene, GeneLabEvent
from .decisions import Decision, DecisionEvent, DecisionGate
from .notices import Notice
from .notion_import import NotionApp, NotionFix, NotionHint, NotionImport, NotionItem, NotionLook, NotionMark, NotionRead, NotionRun, NotionTaken, NotionThing, NotionThought
from .offline import OfflineAction
from .thoughts import Thought
from .boxes import Box, BoxHandover
from .dream_journal import Dream, DreamJournal, DreamPart, DreamPicture, DreamShare, DreamWay
from .private_memory import PrivateItem, PrivateMark, PrivateSection
from .therapist import Therapist
from .silos import Silo, SiloRule
from .relations import ContactRelation, RelationType
from .demo import DemoApproval, DemoEvent, DemoState
from .freechat import FreeChat
from .dreame import DreameConnection
from .servicekeys import ServiceCheck, ServiceKey
from .lean import LeanApplied, LeanChoice, LeanState
from .offsite import OffsiteSent
from .gates import PermissionGate
from .chiefstaff import ChiefChat, ChiefDraft, ChiefTaste
from .greetings import Greeting, GreetingPerson
from .travel import TravelGoer, TravelList, TravelPoster, TravelThing, TravelTrip
from .controlroom import ControlAway, ControlItem, ControlSlot
from .holdhelp import HoldHelpEdit, HoldHelpText
from .buildtime import BuildEstimate
from .mode import PermissionMode, PermissionModeFlip, UnrestrictedAction
from .hue import HueApp, HueConnection
from .teams import TeamsApp, TeamsConnection
from .calls import PhoneCall, PhoneSetup
from .spotify import SpotifyApp, SpotifyConnection
from .shop import ShopConnection
from .rmail import RmailFile, RmailSender, RmailThread
from .rouhmail import RouhMailbox, RouhMailMessage
from .connections import ConnectionIncident, ConnectionTrouble
from .mcp import McpServer
from .apps import AppCommand, AppServer, HostedApp, HostToken
from .youtube import YouTubeTranscript
from .slack import (SlackConnection, SlackConversation, SlackMessage, SlackPerson, SlackPromise,
                    SlackTaskDecision, SlackTaskLink)
from .trust import (CapabilityGrant, ChatAppLink, CapabilityGrantEvent, CapabilityUse, ContactGrant, ContactGroup, DelegateAct, Grant, GrantVersion,
                    InboxRead, MailApproval, MailAsk, MailCase, MailCaseAttempt, MailCaseDryRun,
                    MailCaseEvent, MailCaseFix, MailCaseNote,
                    MailCaseTrace, MailOutbox, TelegramLink, TrustedAddress,
                    TrustedContact)

__all__ = [
    "Therapist",
    "FeedbackOutbox", "RouhChange",
    "ContactRelation", "RelationType",
    "ServiceCheck", "ServiceKey",
    "LeanApplied", "LeanChoice", "LeanState", "OffsiteSent",
    "PermissionGate", "PermissionMode", "PermissionModeFlip", "UnrestrictedAction",
    "IncubatorEvent", "IncubatorIdea",
    "WatchAway",
    "WatchEntry",
    "WatchItem",
    "WatchList",
    "WatchMark",
    "Trial", "TrialCounter", "TrialJob", "TrialNote", "TrialRequest", "TrialProblem", "TrialProblemNumber", "TrialSighting", "TrialStep", "TrialTeam", "TrialTester", "TrialWave",
    "DemoApproval", "DemoEvent", "DemoState",
    "CapabilityGrant", "CapabilityGrantEvent", "CapabilityUse",
    "AgentInstruction", "AgentInstructionChange", "AgentInstructionGroup", "AgentInstructionIssue",
    "DEFAULT_ORG_ID", "DEFAULT_ORG_NAME", "Handover", "Organisation", "SignInFailure", "User",
    "EvolutionSetting", "GeneMutation", "GeneQuestion", "MutationsGene", "MutationsGeneEvent",
    "GeneEval", "GeneLogCommit", "GeneLogEvent", "GeneLogGene", "GeneMark", "GeneUseDaily",
    "PoolMembership",
    "RouhBirth", "RouhNickname",
    "Passkey", "SignInEmail", "SignInLink",
    "PromptPart",
    "LLMCallMakeup", "LLMPiece", "LLMRequest", "TurnTiers",
    "AppState", "ChatFolder", "Event", "Fact", "LegacySession", "OpenTurn", "RecallTimeline", "RouteTimeline", "ScreenCard",
    "Spend", "SuggestedReply", "ToolLine", "TranscriptMessage", "TurnRecord",
    "Artifact", "ArtifactVersion", "Chat", "ChatFork", "ChatMessage", "ChatSummary", "ContentFile", "Link",
    "ObjectRow", "Project", "Run", "SubtaskNote", "Task", "TaskAnswer", "TaskChange", "TaskToken",
    "TelegramFork", "TelegramReply",
    "UploadedFile",
    "AppleConnection", "AskEdit", "AskMessage", "AskThread", "BirthdayLink",
    "BrowserLogins", "CloudflareZone",
    "CrewEvent", "Crewmate", "CrewTreeEvent", "FeatureRequest", "Feedback",
    "FeedbackBoard", "FeedbackFile", "GmailPush", "GoogleClient",
    "CardCharge", "DraftEdit", "FeatureSwitch", "GeneLabEvent", "GeneRegistry", "SharedGene", "NightlyFeatureNight", "NightlyFeatureService", "NightlyRefactorNight", "Decision", "DecisionEvent", "DecisionGate", "Notice", "NotionApp", "NotionFix", "NotionHint", "NotionImport", "NotionItem", "NotionLook", "NotionMark", "NotionRead", "NotionRun", "NotionTaken", "NotionThing", "NotionThought", "HeartbeatApproval", "JobRequest", "RunWords", "HeartbeatBeat", "HeartbeatState", "HeartbeatSubject", "LongWork",
    "LongWorkLedger", "BillingEntity", "PaidService", "PaymentCard", "PaymentSettings", "SignupGrant", "StripeLink",
    "ShippingOption", "ShippingSituation",
    "GoogleConnection", "GoogleOAuthState",
    "MailAlert", "MailAlertSeen", "ModelDefaults", "ModelDouble", "ModelOutcome", "ModelProviderKey", "ModelVote", "MorningBrief", "NavTap", "OfflineAction", "PageComment",
    "GuestRequest", "PageCommentMessage", "PageDefinition", "PageGuest", "PageHighlight", "PageRead", "PageSourceCheck", "PageState", "PageSharedList",
    "PageOption", "PagePlace", "PublicPage", "ShareEnd", "ReadMailbox", "GhostMark", "Reminder",
    "RequesterShare", "TelegramAccount", "Thought", "Box", "BoxHandover",
    "UserSetting", "WorkerNote",
    "Silo", "SiloRule",
    "LinkGrant", "LinkInvite", "LinkLog", "LinkMessage", "LinkOp", "LinkPeer", "LinkSelf", "LinkSpace",
    "DreameConnection",
    "HueApp", "HueConnection", "TeamsApp", "TeamsConnection", "PhoneCall", "PhoneSetup", "SpotifyApp", "SpotifyConnection", "RouhMailbox", "RouhMailMessage", "RmailFile", "RmailSender", "RmailThread", "McpServer",
    "YouTubeTranscript",
    "SlackConnection", "SlackConversation", "SlackMessage", "SlackPerson", "SlackPromise",
    "SlackTaskDecision", "SlackTaskLink",
    "ContactGrant", "ContactGroup", "DelegateAct", "Grant", "GrantVersion",
    "InboxRead", "MailApproval", "MailAsk", "MailCase", "MailCaseAttempt", "MailCaseDryRun", "MailCaseEvent", "MailCaseFix", "MailCaseNote", "MailCaseTrace", "MailOutbox", "TelegramLink", "ChatAppLink", "TrustedAddress",
    "TrustedContact",
    "ConnectionIncident", "ConnectionTrouble",
    "AppCommand", "AppServer", "HostedApp", "HostToken",
    "BuiltMonth",
    "ChiefChat", "ChiefDraft", "ChiefTaste", "ControlAway", "ControlItem", "ControlSlot", "Greeting", "GreetingPerson", "TravelGoer", "TravelList", "TravelPoster", "TravelThing", "TravelTrip", "HoldHelpEdit", "HoldHelpText", "BuildEstimate",
]
