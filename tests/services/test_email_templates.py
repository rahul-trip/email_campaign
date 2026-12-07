"""The platform's own emails (message standard section 5, checklist 7.4)."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import pytest

from outbound.providers.ports import OutgoingEmail
from outbound.services import email_templates as t
from outbound.services.email_layout import (
    Action,
    EmailContent,
    EmailLayout,
    first_name,
    fit_subject,
)

BASE = "https://app.outbound.example"
WHEN = datetime(2026, 12, 4, 14, 30, tzinfo=UTC)
LAYOUT = EmailLayout(
    base_url=BASE,
    support_email="support@outbound.example",
    company_address="Outbound Labs Ltd, 1 Example Lane, London EC1A 1XX, UK",
)
LINK = f"{BASE}/invite/abc123"

SECURITY = {"invite", "platform_invite", "seeker_ready", "reset", "changed", "removal", "sign_in"}


def contents() -> dict[str, EmailContent]:
    return {
        "invite": t.invitation(
            LAYOUT,
            workspace="Ferro Logistics",
            link=LINK,
            expires_at=WHEN + timedelta(days=7),
            inviter_name="Priya Shah",
            inviter_email="priya@ferro.example",
            role="member",
        ),
        "platform_invite": t.platform_invitation(LINK, WHEN + timedelta(days=7)),
        "seeker_ready": t.seeker_ready(LINK, WHEN + timedelta(days=7)),
        "workspace_ready": t.workspace_ready(LAYOUT, "Ferro Logistics"),
        "reset": t.password_reset(
            "maya@example.com",
            f"{BASE}/reset-password?token=t0k3n",
            timedelta(minutes=30),
            WHEN + timedelta(minutes=30),
        ),
        "sign_in": t.sign_in_link(
            "maya@example.com",
            f"{BASE}/sign-in-link?token=t0k3n",
            timedelta(minutes=15),
            WHEN + timedelta(minutes=15),
        ),
        "changed": t.password_changed(LAYOUT, "maya@example.com", WHEN),
        "deleted": t.account_deleted(LAYOUT, "maya@example.com"),
        "removal": t.data_removal(f"{BASE}/remove-my-data?token=t0k3n", timedelta(days=1)),
        "low": t.credits_notice(
            LAYOUT, workspace="Ferro Logistics", allowance=2000, used=1820, resets_on=WHEN
        ),
        "out": t.credits_notice(
            LAYOUT, workspace="Ferro Logistics", allowance=2000, used=2000, resets_on=WHEN
        ),
        "added": t.credits_added(LAYOUT, "Ferro Logistics", 50),
        "ending": t.access_notice(LAYOUT, workspace="Ferro Logistics", until=WHEN, ended=False),
        "ended": t.access_notice(LAYOUT, workspace="Ferro Logistics", until=WHEN, ended=True),
    }


ALL = contents()


def render(name: str, person: str = "Maya Rao") -> OutgoingEmail:
    return LAYOUT.customer("maya@example.com", ALL[name], name=person)


@pytest.mark.parametrize("name", ALL)
def test_every_email_has_text_and_html_with_the_same_facts(name: str) -> None:
    mail = render(name)
    assert mail.text.startswith("Hi Maya,\n\n") and mail.html
    assert mail.subject == ALL[name].subject
    for paragraph in ALL[name].paragraphs:  # every fact is in both parts
        assert paragraph in mail.text
        assert paragraph.replace("&", "&amp;").replace("'", "&#x27;") in mail.html
    assert mail.text.rstrip().endswith(
        "Help: support@outbound.example. You can also reply to this email."
    )
    assert mail.reply_to == "support@outbound.example"


@pytest.mark.parametrize("name", ALL)
def test_subjects_are_short_plain_sentence_case(name: str) -> None:
    subject = ALL[name].subject
    assert len(subject) <= 50, subject
    assert "!" not in subject and not subject.lower().startswith(("re:", "fwd:", "important"))
    assert subject[0].isupper()
    assert all(ord(c) < 0x2000 for c in subject), "no emoji or dash characters"


@pytest.mark.parametrize("name", ALL)
def test_no_em_dash_no_tracking_and_at_most_one_action(name: str) -> None:
    mail = render(name)
    assert "—" not in mail.text and "—" not in mail.html
    assert "<img" not in mail.html and "<script" not in mail.html
    hrefs = re.findall(r'href="([^"]+)"', mail.html)
    assert len(hrefs) == len(re.findall(r'<a class="button"', mail.html)) <= 1
    for href in hrefs:
        assert href in mail.text, "the plain text carries the full URL"
        assert href.startswith(BASE + "/"), "links go to the app, never a tracking host"
    assert not re.search(r"width=\"1\"|click\.|track", mail.html, re.IGNORECASE)


@pytest.mark.parametrize("name", [n for n in ALL if ALL[n].action])
def test_the_full_url_is_shown_under_the_button(name: str) -> None:
    mail = render(name)
    url = ALL[name].action.url  # type: ignore[union-attr]
    assert f"{ALL[name].action.label}:\n{url}" in mail.text  # type: ignore[union-attr]
    assert "Or paste this link into your browser:" in mail.html and url in mail.html


@pytest.mark.parametrize("name", sorted(SECURITY))
def test_security_emails_say_what_to_do_when_it_was_not_you(name: str) -> None:
    assert ALL[name].security
    assert ALL[name].security in render(name).text


def test_the_reset_and_the_invitation_state_their_expiry_once_and_plainly() -> None:
    reset = render("reset").text
    assert reset.count("expires in 30 minutes, at 15:00 UTC") == 1
    assert "This link works once and expires in 30 minutes" in reset
    assert "Didn't ask for this? You can ignore this email. Your password stays the same." in reset
    invite = render("invite").text
    assert invite.count("expires on 11 December 2026") == 1
    assert "Priya Shah (priya@ferro.example) invited you to join Ferro Logistics" in invite
    assert "as a member." in invite
    assert "expires" in render("removal").text and "24 hours" not in render("removal").text
    assert "expires in 1 day" in render("removal").text


def test_the_password_changed_email_exists_and_points_somewhere() -> None:
    mail = render("changed")
    assert mail.subject == "Your Outbound password was changed"
    assert "was changed on 4 December 2026 at 14:30 UTC" in mail.text
    assert f"{BASE}/forgot-password" in mail.text


def test_the_old_dead_ends_now_say_where_to_go() -> None:
    assert "write to support@outbound.example" in render("deleted").text
    quiet = EmailLayout(base_url=BASE)  # no support address set
    mail = quiet.customer("a@b.example", ALL["deleted"] and t.account_deleted(quiet, "a@b.example"))
    assert "contact the person who runs your workspace" in mail.text
    assert "support@" not in mail.text and mail.reply_to == ""
    assert "Help:" not in mail.text  # never promises a monitored address that is not there
    assert render("changed").html.count(f"{BASE}/forgot-password") >= 1
    assert f"{BASE}/sign-in" in render("workspace_ready").text


def test_the_footer_is_separate_and_has_company_why_and_help() -> None:
    text = render("reset").text
    body, footer = text.split("\n-- \n")
    assert "The Outbound team" in body
    assert (
        footer.splitlines()[0]
        == "Outbound · Outbound Labs Ltd, 1 Example Lane, London EC1A 1XX, UK"
    )
    assert footer.splitlines()[1].startswith("You're getting this because")
    assert "Help: support@outbound.example" in footer
    assert (
        EmailLayout(base_url=BASE)
        .customer("a@b.example", ALL["reset"])
        .text.split("\n-- \n")[1]
        .splitlines()[0]
        == "Outbound Team · thehumanfriend.com"
    )


def test_the_greeting_uses_a_first_name_when_known() -> None:
    assert render("reset", "Maya Rao").text.startswith("Hi Maya,")
    assert render("reset", "").text.startswith("Hi,\n")
    assert render("reset", "maya@example.com").text.startswith("Hi,\n")  # an address is no name
    assert first_name("  Jo  Jobs") == "Jo"


def test_the_html_is_accessible_and_small() -> None:
    html = render("reset").html
    assert (
        '<html lang="en" dir="ltr">' in html
        and "<title>Reset your Outbound password</title>" in html
    )
    assert html.count('role="presentation"') >= 3 and html.count("<h1") <= 1
    assert len(html.encode()) < 100_000
    sizes = [int(n) for n in re.findall(r"font-size:(\d+)px", html)]
    assert min(sizes) >= 14 and 16 in sizes  # body text is 16px; the footer 14px
    assert "<style" not in html, "inline CSS only"


def test_html_escapes_what_it_is_given() -> None:
    nasty = EmailContent(
        subject="Hello", paragraphs=("<b>x</b> & y",), why="Because <i>.", preheader="<p>"
    )
    html = LAYOUT.customer("a@b.example", nasty).html
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt; &amp; y" in html


def test_a_long_workspace_name_gets_the_short_subject() -> None:
    name = "The Extraordinarily Long Named Logistics Company"
    c = t.invitation(LAYOUT, workspace=name, link=LINK, expires_at=WHEN)
    assert c.subject == "Your invitation to Outbound"
    assert fit_subject("short", "x") == "short"
    ended = t.access_notice(LAYOUT, workspace=name, until=WHEN, ended=False)
    assert ended.subject == "Your access to your workspace ends on 4 December"


def test_credit_emails_state_the_numbers_and_the_reset() -> None:
    low = render("low").text
    assert "Ferro Logistics has 180 AI credits left, 9% of this month's 2,000." in low
    assert "reset on 4 December 2026" in low
    out = render("out")
    assert out.subject == "Your AI credits have run out" and "all 2,000" in out.text


def test_the_access_ending_subject_names_the_date() -> None:
    assert ALL["ending"].subject == "Your access to Ferro Logistics ends on 4 December"
    assert "because the plan's access period is ending" in render("ending").text
    assert ALL["ended"].subject == "Your access to Ferro Logistics has ended"


def test_staff_alerts_are_terse_with_facts_first_and_no_greeting() -> None:
    mail = LAYOUT.staff(
        "ops@outbound.example", "The hunter key is being refused",
        ("12 calls in the last day were rejected for a bad key.", "Time: 2026-12-04 14:30 UTC."),
        action=Action("Open the admin console", f"{BASE}/admin/vendors"),
    )  # fmt: skip
    assert mail.text.startswith("12 calls in the last day")
    assert "Hi" not in mail.text.split("\n")[0] and "The Outbound team" not in mail.text
    assert f"Open the admin console:\n{BASE}/admin/vendors" in mail.text
    assert f'href="{BASE}/admin/vendors"' in mail.html and len(mail.subject) <= 70
    assert mail.reply_to == ""


def test_no_email_carries_marketing() -> None:
    for name in ALL:
        text = render(name).text.lower()
        assert not any(w in text for w in ("upgrade", "discount", "% off", "you might also like"))


def test_the_html_has_a_text_wordmark_header_and_no_image() -> None:
    mail = render("reset")
    assert 'class="wordmark"' in mail.html and ">Outbound</span>" in mail.html
    assert "<img" not in mail.html and "Staff alert" not in mail.html
    assert mail.text.startswith("Hi Maya,")  # nothing extra in the plain text
    alert = LAYOUT.staff("ops@outbound.example", "Worker stopped", ("Facts.",))
    assert 'class="wordmark"' in alert.html and "Staff alert" in alert.html
    assert "<img" not in alert.html and "Staff alert" not in alert.text
