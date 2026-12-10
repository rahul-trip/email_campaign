"""What a workspace still has to do before the engine works well (Phase 6c).

One list, computed on the server from what is saved, so the Dashboard's "Get started", the
Settings check and the onboarding wizard all say the same thing. Each item is ``ok``,
``warning`` (works, but should be looked at) or ``missing`` (nothing can be drafted until it is
done), with where to fix it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.brief import Brief, onboarding_gaps
from outbound.domain.candidate import enough_sources
from outbound.domain.enums import (
    CampaignStatus,
    CandidateSourceKind,
    MailboxStatus,
    PolicyRule,
    Track,
    WorkspaceKind,
)
from outbound.domain.policies import CountryRules
from outbound.domain.profile_versions import FRESH, KEEP, REOPENED_KEY, reopen_mode
from outbound.domain.sender import sender_for
from outbound.domain.track import TRACK_KEY, assign_track, track_of, with_track
from outbound.domain.words import say
from outbound.services.candidate import counted_sources
from outbound.stages.policy import country_rules

Status = Literal["ok", "warning", "missing"]
MAILBOX = "A mailbox connected"


@dataclass(frozen=True)
class SetupItem:
    key: str
    title: str
    status: Status
    detail: str
    where: str  # settings:profile, settings:mailboxes, campaigns, compliance or targets


@dataclass(frozen=True)
class SetupReport:
    items: list[SetupItem]
    track: Track | None = None  # a job seeker's; None for a seller
    reopened: bool = False  # the person asked to go through setup again
    reopen_mode: str | None = None  # keep or fresh, while reopened

    @property
    def done(self) -> bool:
        return all(i.status != "missing" for i in self.items)

    @property
    def ready(self) -> bool:
        """Set up enough to search and write: everything but the mailbox, which is asked for only
        when the first message is approved. Automatic search and the activity log's "finished
        onboarding" go by this, not by ``done``."""
        return all(i.status != "missing" or i.key == "mailbox" for i in self.items)

    @property
    def next(self) -> SetupItem | None:
        return next((i for i in self.items if i.status == "missing"), None)


def _has(source: Mapping[str, Any], key: str) -> bool:
    return bool(str(source.get(key) or "").strip())


def _item(
    key: str, title: str, ok: bool, good: str, bad: str, where: str, *, required: bool = True
) -> SetupItem:
    """``ok``, else ``missing`` when it blocks drafting and ``warning`` when it does not."""
    status: Status = "ok" if ok else ("missing" if required else "warning")
    return SetupItem(key, title, status, good if ok else bad, where)


def _brief_item(icp_brief: object) -> SetupItem:
    """Whether the ideal-customer brief says enough to search well on: a ``warning`` listing
    what is missing, never ``missing``."""
    thin = onboarding_gaps(Brief.from_json(icp_brief))
    return SetupItem(
        "brief", "An ideal-customer brief that is specific", "warning" if thin else "ok",
        " ".join(thin) if thin else "A summary, two or more must-haves and a rule-out.",
        "campaigns",
    )  # fmt: skip


class SetupService:
    def __init__(self, uow_factory: UnitOfWorkFactory, workspace_id: str) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id

    def _keep_track(self, profile: Mapping[str, Any], resume: str | None) -> Track:
        """Judge an older profile's track once and store it (never over a stored one), so every
        stage reads the same value."""
        track = assign_track(profile, resume, date.today().year)[0]
        if not (resume or profile.get("roles_sought") or profile.get("signature_title")):
            return track  # nothing to judge from yet: not stored, so a later save still decides
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            if workspace is not None and TRACK_KEY not in workspace.sender_profile:
                uow.own_workspace.set_sender_profile(
                    with_track(workspace.sender_profile, resume, date.today().year)
                )
                uow.commit()
        return track

    def reopened(self) -> bool:
        """Whether the person asked to go through setup again."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            return bool(workspace and workspace.settings.get(REOPENED_KEY))

    def set_reopened(self, value: bool, mode: str = KEEP) -> bool:
        """Mark setup as reopened (``keep``: build on what is saved; ``fresh``: steps open
        blank), or finished again. Deletes nothing: only this one setting changes."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            if workspace is None:
                return False
            settings = {k: v for k, v in workspace.settings.items() if k != REOPENED_KEY}
            if value:
                settings[REOPENED_KEY] = FRESH if mode == FRESH else True
            if settings != workspace.settings:
                uow.own_workspace.set_settings(settings)
                uow.commit()
        return value

    def report(self) -> SetupReport:
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            profile = dict(workspace.sender_profile) if workspace else {}
            mailboxes = uow.mailboxes.all()
            campaigns = uow.campaigns.all()
            policies = uow.policies.all()
            leads = uow.companies.search(archived=None)[1]
            rules_on = country_rules(uow) is not CountryRules.OFF_BY_PLATFORM
            kind = workspace.kind if workspace else None
            mode = reopen_mode(workspace.settings) if workspace else None
            reopened = mode is not None
            seeker = kind is WorkspaceKind.JOB_SEEKER
            sources = uow.candidate_sources.all() if seeker else []
            # An older profile has no stored track: judge it now, as a save would.
            # (from the sources already read: the oldest résumé, as ``resume_text`` finds it)
            first = next((x for x in sources if x.kind is CandidateSourceKind.RESUME), None)
            resume = first.text if first and first.text else None

        default = next((m for m in mailboxes if m.is_default), None) or next(iter(mailboxes), None)
        sender = sender_for(profile, default.sender if default else None)
        # The active campaign is the one the engine works for, so it is the one that must be ready.
        active = next((c for c in campaigns if c.status is CampaignStatus.ACTIVE), None)
        ready = active if active and active.target_titles and active.icp_description else None
        working = [m for m in mailboxes if m.status is MailboxStatus.ACTIVE]
        checked = [m.dns_check for m in working if m.dns_check]
        dns_ok = bool(checked) and all(report.get("ok") for report in checked)
        unreviewed = [
            p.country_code for p in policies if p.rule is not PolicyRule.BLOCK and not p.reviewed_by
        ]

        if working:
            mailbox_state = _item(
                "mailbox", MAILBOX, True, f"{len(working)} working.", "", "settings:mailboxes"
            )
        elif mailboxes:
            mailbox_state = SetupItem(
                "mailbox", MAILBOX, "warning",
                "Every mailbox is paused or needs connecting again.", "settings:mailboxes",
            )  # fmt: skip
        else:
            mailbox_state = _item(
                "mailbox", MAILBOX, False, "",
                say(
                    kind,
                    "Drafts are saved in a mailbox you connect; until then approved emails wait.",
                    "Drafts are saved in a mailbox you connect; until then approved notes wait.",
                ),
                "settings:mailboxes",
            )  # fmt: skip

        track = track_of(profile)
        if seeker and TRACK_KEY not in profile:
            track = self._keep_track(profile, resume)
        if seeker:  # a job seeker's list: no legal, country-rule or DNS items
            given = counted_sources(sources)
            return SetupReport([
                _item("sources", "Tell us about you", enough_sources(sources),
                      f"{given} of résumé, website, LinkedIn and GitHub added.",
                      "Add your résumé (or two of website, LinkedIn and GitHub).",
                      "settings:profile"),
                _item("profile", "Your profile confirmed", bool(profile.get("reviewed_at")),
                      "Confirmed.",
                      "Check what we read from your sources and confirm it: no message is"
                      " written until you do.",
                      "settings:profile"),
                _item("campaign", "Your search", ready is not None,
                      f'"{ready.name}" is ready.' if ready else "",
                      "Say which roles you want, so the right people can be found.", "campaigns"),
                mailbox_state,
                _item("leads", "First companies added", leads > 0,
                      f"{leads} {'company' if leads == 1 else 'companies'}.",
                      "Add a few companies to start.", "targets", required=False),
                _item("signature", "Who signs the notes", _has(sender, "signature_name"),
                      "Set.", "Your name ends every message.", "settings:profile"),
                # With the staff's country rules on, a country's footer prints a postal address
                # and a gap stops the note, so the list says so before it happens.
                *([_item("legal", "Postal address", _has(profile, "postal_address"),
                         "Filled in.",
                         "Country footers print it; a footer with a gap stops the note.",
                         "settings:profile")] if rules_on else []),
            ], track, reopened, mode)  # fmt: skip

        return SetupReport([
            _item("profile", "Company profile confirmed", bool(profile.get("reviewed_at")),
                  "Confirmed.",
                  "Describe your company and confirm it: no email is written until you do.",
                  "settings:profile"),
            _item("legal", "Legal name and postal address",
                  _has(profile, "legal_name") and _has(profile, "postal_address"),
                  "Filled in.",
                  "Country footers print them; a footer with a gap stops the email."
                  if rules_on
                  else "Optional: printed in the footer when given (your company name is used"
                  " without a legal name).",
                  "settings:profile", required=rules_on),
            _item("signature", "Who signs the emails",
                  _has(sender, "signature_name") and _has(sender, "signature_title"),
                  "Set.", "A name and title end every email (set per mailbox, or for the company).",
                  "settings:profile"),
            _item("campaign", "A campaign with job titles and an ideal customer", ready is not None,
                  f'"{ready.name}" is ready.' if ready else "",
                  "Without them people cannot be ranked and fit cannot be scored.", "campaigns"),
            # Advice, never a block: ``ready`` and ``done`` do not look at it.
            *([_brief_item(ready.icp_brief)] if ready is not None else []),
            mailbox_state,
            _item("dns", "Mailbox domain authentication checked", dns_ok,
                  "SPF, DKIM and DMARC look right.",
                  "Some checks failed: open Mailboxes for what to fix." if checked
                  else "Check SPF, DKIM and DMARC so your emails are not treated as spam.",
                  "settings:mailboxes", required=False),
            *([_item("rules", "Country rules reviewed", not unreviewed,
                     "Every country that allows email has a named reviewer.",
                     f"Reviewer missing for {', '.join(unreviewed)}. A lawyer should check them.",
                     "compliance", required=False)] if rules_on else []),
            _item("leads", "First leads added", leads > 0, f"{leads} lead(s).",
                  "Add a few companies to start.", "targets", required=False),
        ], reopened=reopened, reopen_mode=mode)  # fmt: skip
