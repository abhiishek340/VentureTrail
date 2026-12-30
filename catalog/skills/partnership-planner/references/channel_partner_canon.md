> Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# Channel Partner Canon

Curated, opinionated knowledge base behind `partner_tier_classifier.py`'s scoring rules
and the 5-tier model. This is the source material; the script encodes the deterministic
floors derived from it.

## Core principle

A partner is not a discount channel. A partner brings independent demand, owns
end-customer relationships, and changes your distribution math. Anyone asking for
preferential commercial terms without those three is not a partner — they are a
discount hunter wearing a partnership-deck costume.

The 5-tier model exists to absorb the spectrum without giving away margin: REFERRAL is
the polite no, RESELLER and OEM are economic structures, SI/CONSULTING is a services
attach, STRATEGIC is reserved for the rare case where the partnership genuinely
re-shapes the market.

---

## The 5 tiers

### REFERRAL

Informal intro. No exclusivity. Small finder's fee (5-10% of first-year ARR, one-time).
No certification required. No co-marketing commitment. 2-quarter auto-sunset if no
qualified intros.

When you use this: Most inbound "partnership requests" at early-stage SaaS belong
here. A REFERRAL agreement says "we appreciate the intro, here's a finder's fee, we are
not building a joint motion."

### RESELLER

Transactional resale with margin. Partner's customer pays partner; partner remits net of
revshare. Floor: end_customer_relationships_pct ≥ 40%, sales_team_size ≥ 3 (someone has
to actually sell). Margin band 20-35%. Basic product certification required. Joint
target account list. Channel conflict rules of engagement signed.

Failure mode: granting reseller margin to a partner whose "customers" are actually your
inbound that they're routing through their paper. Test: of the named accounts they
sourced, how many had no prior relationship with you?

### OEM

White-label / embedded. Partner's brand on the front, your product underneath. Floor:
end_customer_relationships_pct ≥ 60%, dedicated_resources ≥ 2, certification complete.
Revshare 40-55% to compensate for the partner owning Tier-1 support and customer
relationship. Joint support runbook mandatory. End-customer NPS tracked.

Failure mode: granting OEM revshare without sufficient margin to fund your Tier-2+
support cost. If your support cost is $X per customer per year, and the OEM revshare
leaves you with less than $X net, the OEM deal is a losing trade no matter how big it
looks.

### SI_CONSULTING

Services attach. Partner sells their implementation services attached to your product.
Floor: partner_type = si_consultant, sales_team_size ≥ 5, end_customer_relationships_pct
≥ 50%. Product revshare 15-25%; services-side comp is independent.

Distinct from RESELLER: SI partners are selling THEIR services, you are pulled in. They
own customer relationship via the services scope. NEVER pay product revshare on
services-only "delivered" contribution — that's services-side compensation territory
(fixed fee or hourly).

### STRATEGIC

Multi-year co-investment. Named exec sponsors both sides. Reserved for partnerships that
genuinely change your distribution. Floors: named_accounts_sourced_count ≥ 5,
dedicated_resources ≥ 3, joint_marketing_spend ≥ $50k, multi-year commitment. Revshare
25-40% with pipeline floor + co-investment evidence.

Failure mode: "strategic" applied to any deal where the other side is big-logo and
nothing else. Big-logo without independent demand evidence is RESELLER or REFERRAL
wearing a logo. Real strategic partnerships are rare — most companies should have 0-3 at
most.

---

## Industry profile notes

- **SaaS**: floors as above
- **API**: bias toward technology/OEM partners (developer-first GTM); lower sales-team
  floors because APIs sell themselves to developers, partners sell to procurement
- **Enterprise software**: higher SI floor (8 reps) because enterprise SI is a real
  organization, not a one-person shop
- **Marketplace**: higher referral acceptance, lower reseller bar (marketplace dynamics
  reward many small partners over few big ones)
- **Hardware**: higher OEM bar (4 dedicated resources) because hardware support
  obligations are real costs

---

## Sources

The upstream text named books, analysts and case studies here. They were not verified and some were wrong, so they are left out. Treat everything above as a rule of thumb and do not cite it as research.
