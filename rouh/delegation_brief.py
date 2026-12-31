"""The email a delegate is sent for the decisions waiting on them: its address and its words."""
from __future__ import annotations


def brief_address(user_id, org_id, contact) -> str:
    """Where a delegate's briefs go: the address they last wrote to Rouh from, else the first
    one the owner ticked for them."""
    from .models import MailCase

    last = (MailCase.objects.filter(user_id=str(user_id), org_id=str(org_id),
                                    contact_id=contact.id, sender__contains="@")
            .order_by("-id").values_list("sender", flat=True).first())
    return last if last and last in contact.addresses else contact.addresses[0]


def brief_text(contact, rows_: list, public_url: str = "") -> tuple[str, str]:
    """The email a delegate is sent for the decisions waiting on them: (subject, body).

    Warm and professional: it is work, written to somebody the owner trusts with it. Its
    marks for the owner are filled in where it is sent (`brief_delegates`)."""
    from . import decisions as dmod

    first = (contact.name or "").split()[0] if contact.name else ""
    many = len(rows_) > 1
    subject = (f"{len(rows_)} decisions for you" if many else
               f"A decision for you: {rows_[0].title or rows_[0].question}"[:160])
    lines = [f"Hello {first}," if first else "Hello,", "",
             ("These are waiting for your decision" if many else
              "This is waiting for your decision")
             + ", as ‹owner› asked you to decide for this work.", ""]
    for r in rows_:
        lines.append(f"{dmod.name_of(r)} - {r.context}".strip(" -"))
        lines.append(r.question)
        if r.why:
            lines.append(f"Why it matters: {r.why}")
        for n, o in enumerate(r.options or [], 1):
            lines.append(f"  {n}. {o['label']}" + (f" - {o['detail']}" if o.get("detail") else ""))
        rec = next((o for o in r.options or [] if o.get("id") == r.recommended), None)
        if rec is not None:
            lines.append(f"Rouh would choose: {rec['label']}"
                         + (f", because {r.recommended_why}" if r.recommended_why else "") + ".")
        if r.then:
            lines.append(f"What happens next: {r.then}")
        lines.append("")
    lines += [f"To decide, reply to this email from your own address with the decision's number and your "
              f"choice in your own words, for example: \"{dmod.name_of(rows_[0])}: option 1\". "
              "You can also ask for more research, or change the plan, the same way.",
              "",
              "Anything that would spend money, send something on ‹owner›'s behalf, publish, or "
              "commit ‹him› or ‹company› to anybody stays ‹his› to decide; I will pass ‹him› your "
              "recommendation for those.",
              "", "Thank you,", "Rouh"]
    return subject, "\n".join(lines)
