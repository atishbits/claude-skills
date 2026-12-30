# itr2-filing-assistant

Prepares a complete, cross-verified **ITR-2 worksheet** for an Indian resident individual —
schedule by schedule, reconciled against AIS/TIS/26AS, with a validation sweep before submission.

It captures the method from two real ITR-2 filings under the new regime covering salary, co-owned
let-out house property, capital gains, other sources, foreign assets (US brokerage + employer RSU
plan), FSI/TR/Form 67 and AIS/TIS reconciliation. **Only the method is here.** Every figure,
identifier and document from those filings was left behind.

## What it does not do

It does **not** file your return, does **not** log into or automate incometax.gov.in, and does
**not** replace a CA. It produces a worksheet you type into the portal yourself.

## How it works

Eleven phases, run in order. `SKILL.md` is only the router and the guardrails; each phase's detail
lives in `references/` and is read **when that phase starts**, so a short session never pays for the
long ones.

| Phase | | Phase | |
|---|---|---|---|
| 0 | Applicability & regime | 6 | Foreign assets & income |
| 1 | Document intake | 7 | Set-off, CFL, AL, taxes paid |
| 2 | Salary | 8 | Tax computation & regime comparison |
| 3 | House property | 9 | Reconciliation & validation sweep |
| 4 | Capital gains | 10 | Final worksheet + pre-submission checklist |
| 5 | Other sources | | |

Capital gains runs before other sources (CG output determines what to exclude from OS), and foreign
assets runs before the tax computation (FSI/TR relief changes the liability).

Each phase writes a conclusions file — computation, cross-checks, flags, a `PENDING` list and a
`DECISION LOG` — so a dead session resumes from the files rather than starting over.

## Your documents stay yours

This repo holds statutory rates, procedure and templates. **Nothing personal is ever written here.**

Point the skill at a working folder of your own and every conclusions file, worksheet and rate
lookup lands there. Your Form 16, AIS, 26AS and broker statements are read from where you keep them;
nothing is sent to any other service or shared.

**Why there is no `data/` folder here.** The repo's other skills keep their state in a working
root's `data/` folder (`docs/skill-spec.md`). This one deliberately does not: its working folder is
one assessee's folder for one assessment year, which you choose, and your documents sit directly in
it and in its cloud copy. Wrapping that in `data/raw/` would change every path in folders you
already keep, for no gain.

## Where it runs

It works in Claude Code and in Cowork. Its working files always live in a local folder:

- **Claude Code:** any path, e.g. `~/Documents/itr/AY2026-27/<assessee>/`.
- **Cowork:** a folder inside the one you shared with the session. With no folder shared, a
  temporary one, which does not outlast the session.

**A copy in your cloud storage, on request.** With a file-storage connector you can keep one
cloud folder per assessee per AY. Drop your documents into it from any device. Say "pull" and the
skill copies new or changed documents down. Say "sync" and it uploads the conclusions files and
the worksheet. It never touches cloud storage otherwise, never uploads your documents, and never
changes a folder's sharing. With a temporary folder it pulls at the start and syncs after every
phase, because nothing else would survive the session.

What moves is decided by `scripts/drive_sync.py`, which compares each file's local copy, its cloud
copy and the last sync, so an unchanged file is never moved and an edit on one side is never
overwritten by the other; a file changed on both sides is kept twice for you to reconcile. The
script is shared with other skills: its master copy is `shared/scripts/drive_sync.py` at the top of
this repository, and `scripts/drive-sync.json` sets what this skill syncs.

Either way, a later session resumes from the conclusions files already in the folder. The skill
needs Python (standard library only); it stops if the environment has none. Password-protected
PDFs (the AIS and 26AS usually are) need an unlocked copy, or a PDF-unlocking skill installed
alongside.

Install it as a plugin (see the repository README) or by symlinking this folder into
`~/.claude/skills/`.

The skill will not echo a PAN, Aadhaar, bank account or full broker account number into chat unless
you ask it to, and will not carry any of it into memory.

## Scripts

```
python3 scripts/tax_calc.py --regime new --ay 2026-27 --normal-income N \
  --ltcg-112a N --stcg-111a N --tds N --advance-tax N [--compare]
python3 scripts/tax_calc.py --selftest

python3 scripts/fx.py --amount 1200 --currency USD --date 2025-11-14 --basis rule115
```

`tax_calc.py` is a dependency-free slab / rebate / surcharge / cess calculator with the awkward bits
implemented rather than approximated: 87A marginal relief, surcharge marginal relief at each band
floor, the 15% surcharge cap on 111A/112/112A/dividend tax, unused basic exemption set against
capital gains, and 234B/234C estimates. Rate tables are keyed by AY, so a new year is one edit —
in `RATES` and in `references/08_rates_and_thresholds.md`, which must stay in step. The unit tests
in `scripts/tests/` (also run by `--selftest`) cover the rebate cliff, every surcharge band
boundary, the cap case and 234B/234C; `fx.py`'s rate-date rules are tested there too.

`fx.py` deals with the conversion date, which is where foreign figures go wrong quietly: Rule 115
(income), Rule 128 (foreign tax credit) and Schedule FA each want a different date, and none of them
is the transaction date. Give it the event date and it tells you which date's SBI TT buying rate to
look up. **It never guesses a rate** — you supply it, or keep looked-up rates in a JSON file in your
own folder.

`fa_check.py` compares the foreign-asset part of the return with the statements: the yes/no question,
values copied into the wrong row, income missing from Schedule FSI, shares that left an account
without a declared sale, and a US W-8BEN form about to run out. It reads a JSON file in your own
folder.
With `--revise-ay` it gives the last day to revise a filed return
without a fee, the last day of all, and the fee in between.

`law_check.py` keeps the skill honest about its age. In every filing the skill lists the rates, limits
and dates it holds, looks them up in the latest Finance Act, ITR-2 form and circulars, and recommends
an update when it is behind. Those searches contain only the rule and the year, nothing about you.

## Things this catches that are easy to miss

- **Foreign assets are checked in every filing, for every person**, whatever they answer: past
  employers' shares, earlier returns that left an asset out, and the "any asset outside India"
  question, which can say NO while Schedule FA is filled in.
- **Schedule FA runs on the calendar year** (1 Jan – 31 Dec), while foreign *income* runs on the
  financial year. Broker "tax reports" are frequently produced on the wrong window and cannot be
  used for peak/closing values.
- **Portal prefill is a suspect, not a source** — deduction u/s 16 showing ₹50,000 under the new
  regime, the whole year's dividend dumped into the "Upto 15/6" bucket, AIS reporting cost of
  acquisition as zero, FA rows prefilled with zero balances. The reconciliation ladder is *primary
  document > TIS > AIS > prefill*.
- **The department's own foreign data sits in a separate report** (AIS → Reports → Foreign Assets
  Information), not in the AIS PDF, TIS or 26AS. The skill asks for every year of it, even when the
  user says they hold nothing abroad, and treats a blank year as proof of nothing.
- **A disclosed foreign asset with undisclosed income** is a visible internal mismatch inside the
  same return. Check #8 of the validation sweep exists for it.

---

*General help, not formal tax advice — CA review advised before filing.*
