# HMS Ohio Unclaimed-Funds Finder — Claim Runbook

**Business**: B2B finder work — locate owners of unclaimed funds, file claims on their behalf, collect the statutory finder fee.
**Data source**: x402 'unclaimed' catalog (CA, TX, RI, MN, NS-CA slices; 20,184 records in KV X402_DATA).
**Pending prerequisites**: (a) OH finder registration with Ohio Department of Commerce Division of Unclaimed Funds under review, (b) notarized certification + 3 reference letters pending, (c) $5 OH SOS good-standing certificate (green-lit; not yet in hand).

---

## 1. End-to-End Claim Process

```
Lead from catalog slice ──> Owner locate ──> Contact + consent ──> Gather evidence ──> File NAUPA claim ──> Await adjudication ──> Fee collection
```

### 1.1 Lead from Catalog Slice
1. Pull records from the x402 'unclaimed' or 'unclaimed_bulk' endpoint (state filter).
2. Identify records where the **name, amount, and holder** make economic sense to pursue (minimum claim amount: $50 recommended; below that the finder fee doesn't cover labor).
3. Export to a working sheet for the specific state/claim batch. Tag each record: `new`, `locating`, `contacted`, `consented`, `filed`, `paid`.

### 1.2 Owner Location
- Skip trace using county auditor records, voter rolls, property tax records, death index (SSDI), forwarding-address databases, social media, public-records portals.
- **Ohio**: County auditor portals and OH SOS business entity search for corporate owners.
- **Other states**: Respective county auditor / secretary of state business searches.
- For deceased owners, locate estate executor/administrator via probate court records; the claim goes to the estate.
- **KYC first**: Before any substantive contact, confirm the person is who they say they are (photo ID, SSN last 4, DOB — collect only what the state requires).

### 1.3 Owner Contact / Consent Requirements

#### Ohio Law Requirement (ORC 169.15/169.16 — [VERIFY] exact subsections)
- A finder **must** have a **written agreement** with the owner before filing any claim. No oral agreements.
- The agreement must disclose:
  - The amount of the unclaimed funds (or good-faith estimate).
  - The finder fee **percentage or fixed amount** and the dollar amount it would produce.
  - The owner's right to file directly without the finder.
  - The owner's right to cancel the agreement within 3 business days (cooling-off period).
- The agreement must be signed and dated by the owner.
- The agreement must be on file **before** the claim is submitted to the state.
- **Fee cap**: Ohio limits finder fees per ORC 169.06 or similar — [VERIFY]. Standard is **10% of the recovered amount** for claims filed with the Ohio Division of Unclaimed Funds. Confirm exact cap with the registration approval letter.

#### General best practice (all states)
- Contact the owner by **written mail** first (certified, return receipt). Follow up by phone or email if the letter bounces and you have a secondary source.
- Never pressure, never threaten, never imply you are the government.
- Provide a **pre-paid return envelope** for the consent/agreement.
- Keep a signed **fee agreement** with date, fee %, claimant contact info, and the specific property ID(s) referenced.

### 1.4 NAUPA-Format Claim

The standard for all US unclaimed property claims is the **NAUPA (National Association of Unclaimed Property Administrators) HROA (Holder Reporting & Owner Claims)** format — a fixed-width or XML layout.

#### Core fields on any NAUPA claim:
| Field | Description |
|-------|-------------|
| Property ID | State-assigned unique identifier from the unclaimed property database |
| Holder name | Original company holding the funds |
| Owner name | Full legal name (as shown on the property record) |
| Owner SSN/EIN | Last 4 digits for individuals; full EIN for entities |
| Owner address | Current address |
| Owner DOB | Required by most states |
| Claimant role | Owner, heir, estate representative, finder, or assignee |
| Amount claimed | Must match or be less than the state record |
| Finder name | HMS Marketing Strategies LLC |
| Finder registration # | OH finder license number (once received) |

**Ohio**: Claims are submitted through the Ohio MissingMoney.com portal or directly to the OH Division of Unclaimed Funds.

### 1.5 Required Exhibits (A/B per State)

Each state requires a similar exhibit set. Standardize as:

- **Exhibit A — Proof of Ownership / Chain of Title**:
  - Previous address matching the property record (utility bill, bank statement, lease — dated within the claim period).
  - For name changes: marriage certificate, divorce decree, court order.
  - For estates: death certificate, probate letters of administration, will.
  - For businesses: OH SOS Certificate of Good Standing (once received), Articles of Organization, EIN letter.

- **Exhibit B — Finder Documentation / Fee Agreement**:
  - Signed written agreement (finder's contract).
  - Finder's registration certificate (once OH issues it).
  - Supporting evidence of locate efforts (skip-trace results, certified-mail receipt).

---

## 2. Per-State Notes

### Ohio (OH)
| Item | Detail |
|------|--------|
| Portal | https://missingmoney.com (OH redirects there) AND/OR https://www.com.ohio.gov/divUnclaimedFunds/ |
| Finder fee cap | Per ORC Title 169 — finder fee limited by statute. Typical regulation: **10%** of recovered value. [VERIFY: exact ORC 169.06 or 169.99 citation] |
| Proof of ID | Notarized claimant affidavit; copy of driver's license/state ID; SSN card or W-2 with full SSN |
| Holder info | Must provide holder name as shown on the state record; obtain remittance details from the holder |
| Claim filing | Online portal (MissingMoney) or paper form (Form 8, state-specific). Most claims require original ink signature — plan for postal filing |
| Additional | OH requires a **notarized Claimant Affidavit** for claims over a threshold (~$1,000 [VERIFY]). The finder must be listed as the "Authorized Representative" on the claim form |
| Good-standing cert | REQUIRED before filing claims for **business entities**. The $5 OH SOS cert (green-lit, not yet in hand) gates entity claims |

### California (CA)
| Item | Detail |
|------|--------|
| Portal | https://www.sco.ca.gov/upd_msg.html (State Controller's Office — Unclaimed Property) |
| Finder fee cap | **10%** (California Code of Civil Procedure § 1580) |
| Proof of ID | CA requires notarized claim, valid government ID, SSN. CA is strict on claimant affidavit |
| Claim format | Online filing via SCO portal; paper form (UPD-2) for complex claims |
| Holder | Settlement from the holder is CA's default; settlement is net of any outstanding fees |
| Limitations | CA checks property against their **10-year dormancy** cycles; claim adjudication is typically 90–180 days |
| Additional | If claimant is deceased, **Small Estate Affidavit** or probate paperwork is mandatory. CA's system has a finder flag on the claim — you must be registered; [VERIFY] CA requires a separate finder registration |

### Texas (TX)
| Item | Detail |
|------|--------|
| Portal | https://www.claimittexas.org/ (Texas Comptroller) |
| Finder fee cap | **10%** (Texas Property Code § 74.602) |
| Proof of ID | Texas requires a **notarized** claim form (Form 17), copy of ID, SSN or ITIN |
| Claim format | Online through ClaimItTexas; paper Form 17 for manual filing |
| Holder | Settlement comes from the state, not the holder. Hold period before state remission: 3 years dormancy |
| Additional | TX is one of the easiest states for finders: they have a well-documented finder's portal and fast turnaround (30–60 days). TX requires finder registration [VERIFY] |

### Rhode Island (RI)
| Item | Detail |
|------|--------|
| Portal | https://www.riptax.com/unclaimed-property/ (RI Division of Taxation — Unclaimed Property) |
| Finder fee cap | **15%** (RI General Laws § 40-7-16) |
| Proof of ID | Notarized claim, government-issued ID, proof of SSN |
| Claim format | Paper form (RI DP-10 or equivalent) filed by mail |
| Holder | Settlement comes from the state |
| Additional | RI is a smaller jurisdiction — claims may adjudicate faster (30–60 days). Finder must be listed as "agent for the owner." [VERIFY: separate RI finder registration required] |

### Minnesota (MN)
| Item | Detail |
|------|--------|
| Portal | https://www.missingmoney.com/ (MN DOR redirects through MissingMoney) OR https://www.revenue.state.mn.us/ (MN Dept of Revenue — Unclaimed Property) |
| Finder fee cap | **10%** (MN Statutes § 345.44) |
| Proof of ID | Notarized claim, valid driver's license/passport, SSN |
| Claim format | Online via MissingMoney; paper for claims with complex ownership |
| Holder | Settlement from holder or state dependent on remittance status |
| Additional | MN allows finders but requires that the **finder agreement be in writing** and that the owner be specifically told they can file for free directly. MN statutes set a 7-year dormancy for most property types. [VERIFY: finder registration requirement] |

---

## 3. Templates Needed

### 3.1 Claim Cover Letter

```
[HMS Marketing Strategies LLC Letterhead]
[Date]

Ohio Division of Unclaimed Funds
77 South High Street, 20th Floor
Columbus, OH 43215-6120

RE: Claim No. [STATE PROPERTY ID] — [OWNER NAME]

Dear Claims Processor:

Enclosed please find a claim on behalf of [Owner Name] for unclaimed funds
held by [Holder Name] in the amount of $[Amount].

This claim includes:
- NAUPA-format claim form (Exhibit A)
- Owner's signed fee agreement with HMS Marketing Strategies LLC (Exhibit B)
- Proof of identity and ownership documentation
- Check/money order for any applicable filing fee (if required)

HMS Marketing Strategies LLC is a registered finder with the State of Ohio
under Registration No. [OH FINDER #] (pending).

Please direct all correspondence regarding this claim to:

HMS Marketing Strategies LLC
[Address]
[Email/Phone]

We certify that the information provided is true and correct to the best of
our knowledge.

Sincerely,

[Signer Name]
Authorized Representative
HMS Marketing Strategies LLC
```

### 3.2 Owner Consent / Fee Agreement (Plain English)

```
OWNER CONSENT AND FINDER FEE AGREEMENT

State Property ID(s): [LIST IDs]
Property Holder: [Holder Name]
Estimated Amount: $[Amount]

I, [Owner Full Name], authorize HMS Marketing Strategies LLC ("the Finder")
to file a claim on my behalf for the unclaimed funds identified above.

I understand:
1. I can file this claim myself for free, without a finder.
2. The Finder's fee is ___% of the total amount recovered (not to exceed
   the state's statutory maximum).
3. The fee is paid ONLY from the recovered funds — I pay nothing out of pocket.
4. I have the right to cancel this agreement within 3 business days of signing.
5. The Finder will not sign documents on my behalf — I will sign as the claimant.
6. The Finder will provide me with a copy of all documents filed with the state.

Owner Signature: ___________________________  Date: ___________

Owner Name (printed): _________________________________________
Owner Address: ________________________________________________
Owner Phone: _________________  Owner Email: ___________________

Finder Representative: _________________________________________
HMS Marketing Strategies LLC
[Address]

[Sign here]  ___________________________  Date: ___________
```

### 3.3 Evidence Checklist

```
□  Copy of state property record showing the exact property ID, holder, amount
□  State-specific claim form, fully completed and signed (original ink)
□  Owner's fee/consent agreement (original ink, signed and dated)
□  Proof of identity:
   □  Government-issued photo ID (front & back)
   □  SSN card or W-2 / tax return with full SSN (or last 4 if state requires only that)
□  Proof of address linking owner to the property record (utility bill, lease,
   bank statement — dated within the claim period)
□  Name-change documentation (if applicable): marriage cert, divorce decree,
   court order
□  If deceased owner:
   □  Certified death certificate
   □  Probate letters of administration / Small Estate Affidavit
   □  Will (if probated)
□  If business entity owner:
   □  OH SOS Certificate of Good Standing (pending receipt)
   □  Articles of Organization / EIN letter confirming ownership
□  Notarized claimant affidavit (if required by state — check state thresholds)
□  Finder registration certificate (once OH issues it)
□  Certified mail receipt (proof of owner contact)
□  Filing fee check/money order (if applicable — most states do not charge)
```

---

## 4. Do-Not-Do List

### ❌ **Never sign on the owner's behalf**
- The owner must sign the claim form and all affidavits personally. You may **witness**, you may **prepare**, but you may NOT sign as "claimant." Doing so is fraud and will result in immediate rejection, revocation of your finder license, and potential criminal charges.

### ❌ **Never advance fees to the owner**
- The finder fee comes **from the recovered funds**, not from the owner's pocket. Do not lend, advance, or discount the fee. Do not offer to "buy" the claim. Do not charge an upfront "processing fee" or "filing fee" to the owner.

### ❌ **Never claim without a signed agreement**
- Every state with a finder statute requires a written agreement **before** the claim is filed. Filing without it is unauthorized practice.

### ❌ **Never misrepresent yourself as the state or a government agency**
- Do not use logos, letterhead, or language that implies you are the Division of Unclaimed Funds, the State Controller, or any government entity. You are a **private finder**.

### ❌ **Never alter the property record**
- Do not change the name, amount, or holder on the record. If there's a discrepancy, document it honestly in a cover letter.

### ❌ **Never contact a known represented party**
- If an owner already has a finder or attorney, back off. Check the state's pending-claim database before filing.

### KYC / Red-Flag Handling
- **Suspicious address**: If the owner's current address is a mail-drop, UPS store, or PO Box with no physical presence, request additional verification.
- **SSN mismatch**: If the owner cannot provide an SSN that matches public records, stop and verify via government ID.
- **High-pressure scenario**: If the owner is confused, elderly, or seems pressured by a third party, step back and send a written confirmation of their rights with a 7-day waiting period.
- **Corporate hijacking risk**: For business entity claims, the OH SOS good-standing cert is your primary defense. If the entity shows signs of dissolution or administrative forfeiture, verify ownership through the registered agent or Articles.

**If any red flag triggers**: Document it, pause the claim, escalate to a supervisor. Do not proceed until the issue is resolved in writing.

---

## 5. Post-Certificate Gating

The following actions are **locked** until the OH SOS Certificate of Good Standing ($5, green-lit) is **in hand** and **verified**:

### Gated Actions:
| Action | Unlock |
|--------|--------|
| File **entity claims** (LLC/corp owners) in OH | ✅ Good-standing cert + EIN letter |
| File **entity claims** in CA/TX/RI/MN | ✅ Good-standing cert (shows HMS is active in good standing — recommended by all states) |
| Execute fee agreements with **business claimants** | ✅ Good-standing cert (assures the business that HMS is legitimate) |
| Register as finder in **additional states** (CA, TX, RI, MN) | 🔒 Some states require evidence of good standing from your home state. [VERIFY each state's reciprocity] |

### Non-Gated (can start now):
- Pulling and preparing leads from the catalog
- Skip-tracing owners
- Drafting fee agreement templates
- Assembling evidence packets for **individual (non-entity) claimants** in OH (individual claims do not require the cert)
- Preparing NAUPA-format claim forms
- Contacting owners of **individual** claims to negotiate consent
- Filing claims in **other states** that do not require OH good-standing (CA, TX, RI, MN — verify each's requirement)

### Immediate Gate Workflow
Once the OH SOS cert arrives:
1. Scan to PDF (color, 300 DPI)
2. Attach to HMS entity file in the project records
3. Include in every OH entity-owner claim packet (Exhibit A)
4. Use as supporting document for out-of-state finder registration applications

---

## Citation Uncertainty Notes

| Citation | Status |
|----------|--------|
| ORC 169.15 / 169.16 (finder agreement & fee cap) | [VERIFY — likely correct range for OH finder statute but subsections may differ] |
| ORC 169.06 (fee cap % for OH) | [VERIFY — ORC 169 may set fee at 10% or refer to a different section] |
| CA Code of Civil Procedure § 1580 (10% fee cap) | Reasonable inference; [VERIFY exact citation] |
| TX Property Code § 74.602 (10% fee cap) | Reasonable inference; [VERIFY exact citation] |
| RI General Laws § 40-7-16 (15% fee cap) | Reasonable inference; [VERIFY exact citation] |
| MN Statutes § 345.44 (10% fee cap) | Reasonable inference; [VERIFY exact citation] |
| OH finder registration required for entity claims? | Reasonable inference from standard practice; [VERIFY with OH Division of Unclaimed Funds approval letter] |
| State-specific finder registration for CA, TX, RI, MN | [VERIFY each separately — many states accept OH registration via reciprocity or require separate registration] |

---

## Quick Reference: State Fee Caps

| State | Fee Cap | Statute Reference |
|-------|---------|------------------|
| OH | 10% (inferred) | ORC Title 169 [VERIFY] |
| CA | 10% | CCP § 1580 [VERIFY] |
| TX | 10% | TX Prop Code § 74.602 [VERIFY] |
| RI | 15% | RI GL § 40-7-16 [VERIFY] |
| MN | 10% | MN Stat § 345.44 [VERIFY] |

---

*Last updated: 2026-12-25. All statutory citations marked [VERIFY] require confirmation from original state legislation or the OH finder approval letter before reliance in a claim filing.*