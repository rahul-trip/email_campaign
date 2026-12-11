"""What each email the platform sends says (message standard section 5).

Pure functions: facts in, ``EmailContent`` out; ``EmailLayout`` turns that into text and HTML.
Every email starts with what happened and why, has at most one action, states an expiry once and
plainly, and never marketing. Security emails carry the "didn't ask for this" line.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from outbound.services.email_layout import (
    Action,
    EmailContent,
    EmailLayout,
    fit_subject,
)

WHAT_IT_IS = (
    "Outbound finds the right people at companies you choose and drafts short first emails "
    "that a person reviews before anything is sent."
)


def long_date(value: datetime) -> str:
    return f"{value.day} {value:%B %Y}"


def short_date(value: datetime) -> str:
    return f"{value.day} {value:%B}"


def duration(span: timedelta) -> str:
    """A span in plain words: "30 minutes", "7 days", "24 hours"."""
    minutes = round(span.total_seconds() / 60)
    if minutes % 1440 == 0:
        days = minutes // 1440
        return f"{days} day{'s' if days != 1 else ''}"
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour{'s' if hours != 1 else ''}"
    return f"{minutes} minutes"


# ---------------------------------------------------------------------- people and access


def invitation(
    layout: EmailLayout,
    *,
    workspace: str,
    link: str,
    expires_at: datetime,
    inviter_name: str = "",
    inviter_email: str = "",
    role: str = "member",
) -> EmailContent:
    article = "an" if role.startswith(("a", "e", "i", "o", "u")) else "a"
    if inviter_email:
        who = f"{inviter_name} ({inviter_email})" if inviter_name else inviter_email
        first = f"{who} invited you to join {workspace} on Outbound"
        why = f"You're getting this because {inviter_name or inviter_email} invited this address."
    else:
        first = f"You've been invited to join {workspace} on Outbound"
        why = "You're getting this because someone in the team invited this address."
    return EmailContent(
        subject=fit_subject(
            f"Your invitation to {workspace} on Outbound", "Your invitation to Outbound"
        ),
        preheader=f"Accept it by {long_date(expires_at)}.",
        paragraphs=(f"{first} as {article} {role}.", WHAT_IT_IS),
        action=Action("Accept invitation", link),
        expiry=f"This invitation works once and expires on {long_date(expires_at)}.",
        security="Not expecting this? You can ignore this email. No account is created "
        "unless you accept.",
        why=why,
    )


def platform_invitation(link: str, expires_at: datetime) -> EmailContent:
    return EmailContent(
        subject="Your invitation to Outbound",
        preheader=f"Accept it by {long_date(expires_at)}.",
        paragraphs=(
            "You've been invited to Outbound.",
            WHAT_IT_IS,
            "Set your password to start your own workspace, or ask to join your team's with "
            "the code they share.",
        ),
        action=Action("Accept invitation", link),
        expiry=f"This invitation works once and expires on {long_date(expires_at)}.",
        security="Not expecting this? You can ignore this email. No account is created "
        "unless you accept.",
        why="You're getting this because the Outbound team invited this address.",
    )


def seeker_ready(link: str, expires_at: datetime) -> EmailContent:
    return EmailContent(
        subject="Your Outbound workspace is ready",
        preheader=f"Set your password by {long_date(expires_at)}.",
        paragraphs=(
            "A workspace has been set up for you on Outbound. Set your password to start.",
            WHAT_IT_IS,
        ),
        action=Action("Set your password", link),
        expiry=f"This link works once and expires on {long_date(expires_at)}.",
        security="Not expecting this? You can ignore this email. No account is created "
        "unless you set a password.",
        why="You're getting this because the Outbound team set up a workspace for this address.",
    )


def workspace_ready(layout: EmailLayout, workspace: str) -> EmailContent:
    return EmailContent(
        subject="Your new Outbound workspace is ready",
        preheader="Sign in to set it up.",
        paragraphs=(
            f"The Outbound team made you a new workspace, {workspace}, and you are its admin.",
            "Sign in to set it up.",
        ),
        action=Action("Sign in", layout.url("/sign-in")),
        why="You're getting this because the Outbound team created this workspace for you.",
    )


# ---------------------------------------------------------------------- security


def password_reset(email: str, link: str, ttl: timedelta, expires_at: datetime) -> EmailContent:
    return EmailContent(
        subject="Reset your Outbound password",
        preheader=f"This link works once and expires in {duration(ttl)}.",
        paragraphs=(f"Someone asked to reset the password for {email}.",),
        action=Action("Reset password", link),
        expiry=f"This link works once and expires in {duration(ttl)}, at {expires_at:%H:%M} UTC.",
        security="Didn't ask for this? You can ignore this email. Your password stays the same.",
        why="You're getting this because someone entered this address on the Outbound "
        "sign-in page.",
    )


def sign_in_link(email: str, link: str, ttl: timedelta, expires_at: datetime) -> EmailContent:
    return EmailContent(
        subject="Your Outbound sign-in link",
        preheader=f"This link works once and expires in {duration(ttl)}.",
        paragraphs=(f"Someone asked for a link to sign in as {email}.",),
        action=Action("Sign in", link),
        expiry=f"This link works once and expires in {duration(ttl)}, at {expires_at:%H:%M} UTC.",
        security="Didn't ask for this? You can ignore this email. Nobody is signed in unless "
        "the link is used, so do not forward it.",
        why="You're getting this because someone entered this address on the Outbound "
        "sign-in page.",
    )


def password_changed(layout: EmailLayout, email: str, when: datetime) -> EmailContent:
    route = layout.help_route("contact the team that set up your account")
    return EmailContent(
        subject="Your Outbound password was changed",
        preheader="Other browsers were signed out.",
        paragraphs=(
            f"The password for {email} was changed on {long_date(when)} at {when:%H:%M} UTC.",
            "Other browsers were signed out, and chat apps need to connect again.",
        ),
        action=Action("Secure your account", layout.url("/forgot-password")),
        security=f"If this wasn't you, reset your password now and {route}.",
        why="You're getting this because the password on your Outbound account changed.",
    )


def account_deleted(layout: EmailLayout, email: str) -> EmailContent:
    route = layout.help_route("contact the person who runs your workspace")
    return EmailContent(
        subject="Your Outbound account was deleted",
        paragraphs=(
            f"The Outbound account for {email} was deleted, and its mailboxes were disconnected.",
            f"If this wasn't you, {route}.",
        ),
        why="You're getting this because your Outbound account was deleted.",
    )


def data_removal(link: str, ttl: timedelta) -> EmailContent:
    return EmailContent(
        subject="Confirm removing your details from Outbound",
        preheader=f"This link works once and expires in {duration(ttl)}.",
        paragraphs=(
            "Someone asked for your details to be removed from the lead directory that "
            "Outbound's customers share, and for your address never to be added again.",
            "To confirm that it was you, use the link below.",
        ),
        action=Action("Confirm removal", link),
        expiry=f"This link works once and expires in {duration(ttl)}.",
        security="Didn't ask for this? You can ignore this email. Nothing changes.",
        why="You're getting this because someone entered this address on the Outbound "
        "remove-my-data page.",
    )


# ---------------------------------------------------------------------- credits and access


def credits_notice(
    layout: EmailLayout,
    *,
    workspace: str,
    allowance: int,
    used: float,
    resets_on: datetime,
) -> EmailContent:
    left = max(0, int(allowance - used))
    reset = long_date(resets_on)
    if used >= allowance:
        subject = "Your AI credits have run out"
        first = f"{workspace} has used all {allowance:,} of this month's AI credits."
        second = (
            f"Research and drafting pause until the credits reset on {reset} or an admin "
            "adds more. Leads already in Review are not affected."
        )
    else:
        pct = round(left * 100 / allowance)
        subject = "Your AI credits are running low"
        first = f"{workspace} has {left:,} AI credits left, {pct}% of this month's {allowance:,}."
        second = (
            f"When they run out, research and drafting pause until the credits reset on {reset} "
            "or an admin adds more. Leads already in Review are not affected."
        )
    return EmailContent(
        subject=subject,
        preheader=f"They reset on {reset}.",
        paragraphs=(first, second),
        action=Action("View plan and usage", layout.url("/")),
        why=f"You're getting this because you're an admin of {workspace}.",
    )


def staff_reply(layout: EmailLayout, path: str) -> EmailContent:
    """The team answered a message. The message itself stays in the app: email is not private."""
    return EmailContent(
        subject="The Outbound team replied",
        paragraphs=("The Outbound team replied to your message. Open your messages to read it.",),
        action=Action("Open your messages", layout.url(path)),
        why="You're getting this because you wrote to the Outbound team.",
    )


def credits_added(layout: EmailLayout, workspace: str, amount: object) -> EmailContent:
    return EmailContent(
        subject="AI credits were added to your workspace",
        paragraphs=(f"{amount} extra AI credits were added to {workspace}.",),
        action=Action("View plan and usage", layout.url("/")),
        why=f"You're getting this because you're an admin of {workspace}.",
    )


def access_notice(
    layout: EmailLayout, *, workspace: str, until: datetime, ended: bool
) -> EmailContent:
    route = layout.help_route("ask the team that set up your account")
    day = short_date(until)
    if ended:
        subject = fit_subject(
            f"Your access to {workspace} has ended", "Your access to your workspace has ended"
        )
        first = (
            f"Your access to {workspace} on Outbound ended on {long_date(until)} because the "
            "plan's access period is over."
        )
    else:
        subject = fit_subject(
            f"Your access to {workspace} ends on {day}",
            f"Your access to your workspace ends on {day}",
        )
        first = (
            f"Your access to {workspace} on Outbound ends on {long_date(until)} because the "
            "plan's access period is ending."
        )
    return EmailContent(
        subject=subject,
        paragraphs=(
            first,
            "Your data is kept and stays readable.",
            f"To extend your access, {route}.",
        ),
        action=Action("View plan and usage", layout.url("/")),
        why=f"You're getting this because you're an admin of {workspace}.",
    )


__all__ = [
    "access_notice",
    "account_deleted",
    "credits_added",
    "credits_notice",
    "data_removal",
    "duration",
    "invitation",
    "password_changed",
    "password_reset",
    "platform_invitation",
    "seeker_ready",
    "sign_in_link",
    "workspace_ready",
]
