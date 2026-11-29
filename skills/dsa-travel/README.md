# dsa-travel

A Claude skill that gets a person or family ready for a trip. Give it an itinerary (paste it,
attach it, or ask it to find the bookings in your email) and it returns a prep pack:

- **Do now**: overdue tasks and itinerary problems (a tight connection, a night with no stay).
- **Don't miss**: sales, public holidays, closures, clock changes and events during each stay, such
  as Black Friday weekend if you are in the US then.
- **Before you leave**: a checklist dated back from departure: passport validity, visas,
  insurance, forex, eSIM, cover at home, web check-in.
- **Packing list**: fitted to the weather at each stop, to who travels (children, elders,
  regular medicines), and to what each day holds: outfits counted for work days, casual days and
  each planned event (a formal dinner, a game, a hike, a temple visit).

Claude does the judgment: reading bookings, researching weather, entry rules and local events,
and writing the lists. Tested Python scripts (standard library only) do everything with one right
answer:

| Script | Does |
|---|---|
| `trip.py summary` | connection times, nights without a stay, overlapping stays, trip dates, passport-valid-until date, weather flags, outfits per kind of day (from `references/dress.json`), the dated prep checklist |
| `events.py` | recurring events in a country and date window, from `references/events.json` (US Thanksgiving and Black Friday, Easter holidays, clock changes, Golden Weeks, Christmas and Boxing Day, and others) |
| `common.py --where` | the working folder |

Events that move each year (lunar holidays, retailer sales, festivals) are looked up for the
dates instead.

## Where the data lives

Nothing personal ships with the skill. Everything a run writes goes in a working folder's `data/`
(gitignored): `--root`, else `$TRAVEL_ROOT`, else this folder's own `data/` in a checkout.

```
data/
  notes.md                 who travels, home base, where bookings arrive (from notes-template.md)
  raw/                     booking confirmations or itineraries you drop in
  skill-data/trips/
    <id>.json              the trip: legs, stays, weather, purpose and activities, travellers by label, prep pack link
    <id>.md                short summary of the prep pack
```

Trip files hold places, dates and times only, never passport, visa, booking or card numbers.

## Cloud copy

`scripts/drive-sync.json` and `references/cloud_sync.md` keep `notes.md` and the trip files in your
cloud storage (both ways), and bring down anything you drop into the cloud folder's `raw/`, so the
Claude app on a phone can plan from the same trips. The prep pack itself is a private page,
readable anywhere you are signed in.

## Install

From this repository's marketplace, plugin `dsa-travel`. In Claude Code:

    /plugin marketplace add atishbits/claude-skills
    /plugin install dsa-travel --marketplace atishbits/claude-skills

In the Claude app, add the marketplace `atishbits/claude-skills` once and install the plugin. Or
symlink this folder into `~/.claude/skills/` from a clone. Finding bookings needs an email
connector; the cloud copy needs a file-storage connector.

## Tests

    cd scripts && python3 -m unittest discover -s tests -p 'test_*.py'
