"""Pure advisory scheduler for already authorized, ready work; never dispatches."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Candidate:
    job: str
    chat: str
    host: str
    resource: str
    priority: int
    queued_at: int
    ready: bool = True
    consent_current: bool = True
    idle: bool = True
    host_available: bool = True
    manual: bool = False
    approval_blocked: bool = False
    predecessor_matches: bool = True

def plan(candidates, *, now, active_chats, active_resources, slots):
    """Rank vetted candidates; reserve nothing. Active locks include uncertain sends."""
    blocked_chats = set(active_chats)
    blocked_resources = set(active_resources)
    seen_jobs = set()
    if slots < 0:
        raise ValueError("negative slot count")
    ranked = []
    for c in candidates:
        if (not all((c.job, c.chat, c.host, c.resource))
                or not 0 <= c.priority <= 3 or c.queued_at > now):
            raise ValueError("invalid candidate")
        if c.job in seen_jobs:
            raise ValueError("duplicate job identifier")
        seen_jobs.add(c.job)
        if (c.ready and c.consent_current and c.idle and c.host_available
                and not c.manual and not c.approval_blocked and c.predecessor_matches):
            ranked.append(c)
    ranked.sort(key=lambda c: (-(c.priority + (now - c.queued_at)//60),
                               c.queued_at, c.job))
    result = []
    for c in ranked:
        if len(result) >= slots:
            break
        if c.chat in blocked_chats or c.resource in blocked_resources:
            continue
        result.append(c)
        blocked_chats.add(c.chat)
        blocked_resources.add(c.resource)
    return tuple(result)
